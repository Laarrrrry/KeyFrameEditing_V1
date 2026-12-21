"""One FFmpeg pass per edit. libass handles text shaping and layout."""
import json
import subprocess
from fractions import Fraction


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_streams",
        "-show_format", "-of", "json", str(path)]))


def timestamp(seconds):
    minutes, cs = divmod(round(seconds * 100), 6000)
    return f"{minutes//60}:{minutes%60:02}:{cs//100:02}.{cs%100:02}"


def subtitles(path, config, cues):
    margin = config["profile"]["caption_margin"]
    color = "&H0039D9FF" if config.get("caption_color") == "gold" else "&H00FFFFFF"
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Speech,Noto Sans,68,{color},&H00FFFFFF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,5,2,2,100,190,{margin},1
Style: Brand,Noto Sans,49,&H00FFFFFF,&H00FFFFFF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,4,2,8,100,190,270,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    rows = [header]
    def line(a, b, style, text):
        rows.append(f"Dialogue: 0,{timestamp(a)},{timestamp(b)},{style},,0,0,0,,{text}\n")
    if config["overlays"]:
        line(0, config["duration"], "Brand", r"\N".join(config["overlays"]))
    # Group adjacent timed words without interpolating timestamps across gaps.
    groups = []
    for a,b,t in cues:
        t = " ".join(t.translate(str.maketrans("{}\\", "()／")).split())
        if groups and a-groups[-1][1] < .35 and b-groups[-1][0] <= 2.5 and len(groups[-1][2])+len(t) < 34:
            groups[-1][1:] = max(b, groups[-1][1]), groups[-1][2]+" "+t
        else:
            groups.append([a,b,t])
    for a,b,t in groups:
        if timestamp(a) != timestamp(b):
            line(a,b,"Speech",t)
    path.write_text("".join(rows))


def command(video, cfg, encoder):
    w = cfg["profile"]["width"]
    h = w * 16 // 9
    d = cfg["duration"]
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-stats_period", "0.5", "-progress", "pipe:1",
           "-protocol_whitelist", "file", "-ss", str(cfg["start"]), "-t", str(d), "-i", str(video)]
    split = cfg["layout"] == "split"
    panel = h // 2 if split else h
    chain = f"[0:v:0]fps=30,format=yuv420p,scale={w}:{panel}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,"
    if split:
        cmd += ["-stream_loop", "-1", "-protocol_whitelist", "file", "-i", cfg["footage"]["path"]]
        chain += (f"pad={w}:{panel}:(ow-iw)/2:(oh-ih)/2:color=0x10121B[top];"
                  f"[1:V:0]fps=30,format=yuv420p,scale={w}:{panel}:force_original_aspect_ratio=increase,"
                  f"crop={w}:{panel},setsar=1[bottom];[top][bottom]vstack=shortest=1,")
    elif cfg["layout"] == "blur":
        chain += (f"split[fg][bg];[bg]scale=180:320:force_original_aspect_ratio=increase,"
                  f"crop=180:320,gblur=sigma=14,eq=brightness=-0.18,scale={w}:{h},setsar=1[back];"
                  "[back][fg]overlay=(W-w)/2:(H-h)/2,")
    else:
        chain += f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x10121B,"
    filters = {"color": "eq=saturation=1.22:contrast=1.06,", "mono": "hue=s=0,",
               "warm": "colorbalance=rs=.08:bs=-.06:rm=.06:bm=-.04,"}
    chain += filters.get(cfg.get("grade"), "")
    if cfg["preset"].startswith("accent/"):
        a = cfg["event"]["at"]
        chain += f"eq=contrast=1.14:saturation=1.45:enable='between(t,{a},{a+cfg['length']})',"
    chain += "ass=display.ass," if cfg["captions"] or cfg["overlays"] else ""
    chain += "format=yuv420p[v];[0:a:0]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration=" + str(d)
    if asset := cfg.get("asset"):
        music = asset["kind"] == "music"
        if music:
            cmd += ["-stream_loop", "-1", "-ss", str(cfg.get("seek", 0))]
        cmd += ["-protocol_whitelist", "file", "-i", asset["path"]]
        length = d if music else cfg["length"]
        chain += " [original];" if not music else ",asplit[original][key];"
        chain += (f"[{2 if split else 1}:a:0]aresample=48000,aformat=channel_layouts=stereo,atrim=duration={length},"
                  f"asetpts=PTS-STARTPTS,volume={asset['volume']},afade=t=out:st={max(0,length-.12)}:d=0.12,")
        if music:
            chain += "anull[bed];[bed][key]sidechaincompress=threshold=.035:ratio=6:release=300"
        else:
            chain += f"adelay={round(cfg['event']['at']*1000)}:all=1"
        chain += "[extra];[original][extra]amix=inputs=2:duration=first:normalize=0,alimiter=limit=.95:level=false:latency=1"
    chain += "[a]"
    return cmd + ["-filter_complex", chain, "-map", "[v]", "-map", "[a]", "-t", str(d),
                  "-map_metadata", "-1", "-map_chapters", "-1", "-c:v", encoder,
                  *(["-preset", "veryfast"] if encoder == "libx264" else []),
                  "-b:v", "6M", "-maxrate", "10M", "-bufsize", "12M", "-g", "60",
                  "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
                  "-movflags", "+faststart", "-n", "video.mp4"]


def render(folder, cmd, progress, duration):
    with subprocess.Popen(cmd, cwd=folder, stdout=subprocess.PIPE, text=True) as process:
        for line in process.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and value.isdigit():
                progress(min(duration, int(value)/1e6))
        if process.wait():
            raise RuntimeError("FFmpeg failed")


def validate(path, cfg):
    info = probe(path)
    v,a = info["streams"]
    profile = cfg["profile"]
    duration = float(info["format"]["duration"])
    tests = dict(
        vertical=(v["width"], v["height"]) == (profile["width"], profile["width"]*16//9),
        video=v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p" and Fraction(v["avg_frame_rate"]) == 30,
        audio=a["codec_name"] == "aac" and a["channels"] == 2 and a["sample_rate"] == "48000",
        duration=profile["min_seconds"] <= duration <= profile["max_seconds"]
                 and all(abs(float(s["duration"])-cfg["duration"]) < .1 for s in (v,a)),
        size=path.stat().st_size <= 1_000_000_000 and int(v["bit_rate"]) <= 25_000_000,
    )
    if not all(tests.values()):
        raise ValueError(f"Output failed validation: {tests}, measured {duration}s")
    return dict(seconds=duration, checks=tests)
