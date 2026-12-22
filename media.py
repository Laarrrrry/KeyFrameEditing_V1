"""One FFmpeg pass per edit. libass handles text shaping and layout."""
import json
import labels
import subprocess
from fractions import Fraction


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_streams",
        "-show_format", "-of", "json", str(path)]))


def timestamp(seconds):
    minutes, cs = divmod(round(seconds * 100), 6000)
    return f"{minutes//60}:{minutes%60:02}:{cs//100:02}.{cs%100:02}"


def story_lines(plan,s,line):
    palette = dict(pair.split("=") for pair in s["palette"].split())
    cards = [c for c in plan["editorial"] if not c.get("disabled")]
    for editorial,items in ((False,plan["dialogue"]),(True,cards)):
        for item in items:
            if item.get("disabled") or editorial and labels.EMOJI.search(item["text"]):
                continue
            a,b = item["start"],item["end"]
            def option(key,card):
                return item.get(key,s[card if editorial else key])
            x = item.get("caption_x",48 if editorial else s["caption_x"])
            y = option("caption_y","card_y")
            color = option("text_color","card_color")
            size = option("font_size","card_size")
            font = option("font","card_font")
            anim = option("animation","card_animation")
            tags = rf"\pos({round(10.8*x)},{round(19.2*y)})\fn{font}\fs{size}"
            text = item["text"].translate(str.maketrans("{}\\", "()／"))
            if s["caps"] and not editorial:
                text = text.upper()
            words = item.get("words",[]) if s["active"] and not editorial else []
            cuts = {a,b}
            for _,start,end in words:
                cuts.update((start,end))
            suppress = cards if not editorial and s["collision"]=="hide speech" else []
            for card in suppress:
                cuts.update(t for t in (card["start"],card["end"]) if a<t<b)
            times = sorted(cuts)
            for start,end in zip(times,times[1:]):
                if timestamp(start)==timestamp(end) or any(c["start"]<=start<c["end"] for c in suppress):
                    continue
                active = {i for i,l,r in words if l<=start<r}
                extra = ""
                if start==a:
                    if anim=="fade":
                        extra = rf"\fad({min(round((end-start)*500),s['intensity']*5)},0)"
                    if anim=="pop":
                        z = 100+s["intensity"]
                        extra = rf"\fscx{z}\fscy{z}\t(0,140,\fscx100\fscy100)"
                pieces = []
                i = 0
                for paragraph in text.splitlines():
                    if pieces:
                        pieces.append(r"\N")
                    for j,word in enumerate(paragraph.split()):
                        if j:
                            pieces.append(r"\N" if j%s["words"]==0 else " ")
                        rgb = item.get("colors",{}).get(str(i),color)
                        rgb = s["active_color"] if i in active else palette.get(rgb,rgb)
                        pieces.append(rf"{{\1c&H{rgb[5:7]}{rgb[3:5]}{rgb[1:3]}&}}"+word)
                        i += 1
                line(start,end,"Speech","{"+tags+extra+"}"+"".join(pieces))


def splice(cmd,video,segments,frame,audio_only=False):
    """One bounded seek per occurrence, appended after the fixed split input."""
    graph,labels = [],[]
    for i,seg in enumerate(segments):
        index = 0 if i==0 else cmd.count("-i")
        if i:
            cmd.extend(["-protocol_whitelist","file","-ss",str(seg["start"]),"-t",
                        str(seg["end"]-seg["start"]),"-i",str(video)])
        frames = seg["frames"]
        v = f"[{index}:v:0]setpts=PTS-STARTPTS,fps=30,tpad=stop_mode=clone:stop=3,trim=end_frame={frames}"
        a = f"[{index}:a:0]aresample=48000:first_pts=0,apad,atrim=end_sample={frames*1600},asetpts=PTS-STARTPTS"
        if seg.get("accent"):
            strength = seg["accent"]
            v += f",eq=contrast={1+strength/300}:saturation={1+strength/100}"
        if seg["transition"]=="fade":
            fade = min(.15,frames/90)
            v += f",fade=in:d={fade}"
            a += f",afade=in:d={fade}"
        if not audio_only:
            graph.append(v+f"[cut{i}]")
            labels.append(f"[cut{i}]")
        if not frame:
            graph.append(a+f"[sound{i}]")
            labels.append(f"[sound{i}]")
    graph.append("".join(labels)+f"concat=n={len(segments)}:v={int(not audio_only)}:a={int(not frame)}"
                 +("" if audio_only else "[joined]")+("" if frame else "[voice]"))
    return ";".join(graph)+";"


def audio_preview(video,segments):
    first=segments[0]
    cmd=["ffmpeg","-v","error","-progress","pipe:1","-nostdin","-protocol_whitelist","file","-ss",str(first["start"]),
         "-t",str(first["end"]-first["start"]),"-i",str(video)]
    graph=splice(cmd,video,segments,False,True)
    return cmd+["-filter_complex",graph[:-1],"-map","[voice]","-c:a","aac","voice.m4a"]


def subtitles(path, config, cues):
    s = config.get("style", {}).get("settings")
    margin = config["profile"]["caption_margin"]
    color = "&H0039D9FF" if config.get("caption_color") == "gold" else "&H00FFFFFF"
    styles = f"""Style: Speech,Noto Sans,68,{color},&H00FFFFFF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,5,2,2,100,190,{margin},1
Style: Brand,Noto Sans,49,&H00FFFFFF,&H00FFFFFF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,4,2,8,100,190,270,1"""
    if s:
        def ass_color(rgb, opacity=100):
            return f"&H{round(255*(100-opacity)/100):02X}{rgb[5:7]}{rgb[3:5]}{rgb[1:3]}"
        styles = (f"Style: Speech,{s['font']},{s['font_size']},{ass_color(s['text_color'])},&H00FFFFFF,"
                  f"{ass_color(s['outline_color'])},&H80000000,{-int(s['bold'])},0,0,0,100,100,0,0,1,"
                  f"{s['outline']},{s['shadow']},5,40,40,0,1\n"
                  f"Style: Brand,Noto Sans,{s['brand_size']},{ass_color('#FFFFFF',s['opacity'])},&H00FFFFFF,"
                  f"{ass_color('#101010',s['opacity'])},&H90000000,-1,0,0,0,100,100,0,0,1,3,1,5,40,40,0,1")
    if config.get("story") and s["box"]:
        styles = styles.replace(",100,100,0,0,1,",",100,100,0,0,3,",1)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles}
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    rows = [header]
    def line(a, b, style, text):
        if s and (style=="Brand" or not config.get("story")):
            key = "caption" if style == "Speech" else "brand"
            x, y = round(10.8*s[key+"_x"]), round(19.2*s[key+"_y"])
            text = rf"{{\pos({x},{y})}}" + text
        rows.append(f"Dialogue: 0,{timestamp(a)},{timestamp(b)},{style},,0,0,0,,{text}\n")
    if config["overlays"]:
        line(0, config["duration"], "Brand", r"\N".join(config["overlays"]))
    if config.get("story"):
        story_lines(config["story"],s,line)
        for i,card in labels.graphics(config["story"]):
            labels.paint(path.parent/f"label{i}.png",card,s)
        path.write_text("".join(rows))
        return
    # Group adjacent timed words without interpolating timestamps across gaps.
    groups = []
    for a,b,t in cues:
        t = " ".join(t.translate(str.maketrans("{}\\", "()／")).split())
        if s and s["caps"]:
            t = t.upper()
        if groups and a-groups[-1][1] < .35 and b-groups[-1][0] <= 2.5 and len(groups[-1][2])+len(t) < 34 and (
                not s or len(groups[-1][2].split())+len(t.split()) <= 2*s["words"]):
            groups[-1][1:] = max(b, groups[-1][1]), groups[-1][2]+" "+t
        else:
            groups.append([a,b,t])
    for a,b,t in groups:
        if timestamp(a) != timestamp(b):
            if s:
                words, n = t.split(), s["words"]
                t = r"\N".join(" ".join(words[i:i+n]) for i in range(0, len(words), n))
            line(a,b,"Speech",t)
    path.write_text("".join(rows))


def styled_video(cfg, s, width, height):
    # Use even dimensions throughout for 4:2:0 output. Distances are on a 1080-wide canvas.
    def pixels(key):
        return 2 * round(s[key] * width / 2160)

    inset = pixels("inset")
    w, h = width - 2*inset, height - 2*inset
    split = s["layout"] == "split"
    gap = pixels("divider")
    panel = 2 * round((h-gap)*s["share"]/200) if split else h
    x, y = s["x"]/100, s["y"]/100
    bg = "0x" + s["background"][1:]
    chain = "[0:v:0]fps=30,format=yuv420p,"
    events=cfg.get("story",{}).get("events",[])
    focus=[e for e in events if e["action"]=="focus"]
    if focus:
        chain+="split[primary][full];[primary]null,"
    if s["ratio"] != "original":
        ratio = s["ratio"].replace(":", "/")
        chain += (f"crop='2*trunc(min(iw,ih*({ratio}))/2)':'2*trunc(min(ih,iw/({ratio}))/2)':"
                  f"(iw-ow)*{x}:(ih-oh)*{y},")
    if s["zoom"] != 100:
        z = s["zoom"]
        chain += f"crop=2*trunc(iw*50/{z}):2*trunc(ih*50/{z}):(iw-ow)*{x}:(ih-oh)*{y},"
    fill = s["layout"] == "fill" or (split and s["panel_fit"] == "fill")
    mode = "increase" if fill else "decrease"
    chain += f"scale={w}:{panel}:force_original_aspect_ratio={mode}:force_divisible_by=2,setsar=1,"
    if fill:
        chain += f"crop={w}:{panel}:(iw-ow)*{x}:(ih-oh)*{y},"
    elif s["layout"] == "blur":
        chain += (f"split[fg][bg];[bg]scale=180:320:force_original_aspect_ratio=increase,"
                  f"crop=180:320,gblur=sigma={s['blur']},eq=brightness={s['bg_light']/100}:"
                  f"saturation={s['bg_sat']/100},scale={w}:{h},setsar=1[back];"
                  f"[back][fg]overlay=(W-w)*{x}:(H-h)*{y}:shortest=1,")
    else:
        chain += f"pad={w}:{panel}:(ow-iw)*{x}:(oh-ih)*{y}:color={bg},"
    if split:
        other = h-panel-gap
        cues = cfg.get("story",{}).get("cues",{})
        gate = ""
        if "footage_start" in cues or "footage_end" in cues:
            gate = f"drawbox=c={bg}:t=fill:enable='not(between(t,{cues.get('footage_start',0)},{cues.get('footage_end',cfg['duration'])}))',"
        panels = "[main][extra]" if s["primary"] == "top" else "[extra][main]"
        chain += (f"pad={w}:{panel+gap}:0:{0 if s['primary']=='top' else gap}:color={bg}[main];"
                  f"[1:V:0]fps=30,format=yuv420p,scale={w}:{other}:force_original_aspect_ratio=increase,"
                  f"crop={w}:{other},{gate}setsar=1[extra];{panels}vstack=shortest=1,")
    if s["layout"]=="pip":
        pw=2*round(w*(100-s["share"])/200)
        ph=2*round(h*(100-s["share"])/200)
        pos="0" if s["primary"]=="bottom" else "H-h"
        chain+=f"null[canvas];[1:V:0]fps=30,scale={pw}:{ph}:force_original_aspect_ratio=increase,crop={pw}:{ph},setsar=1[pip];[canvas][pip]overlay=W-w:{pos}:shortest=1,"
    if focus:
        enable="+".join(f"between(t,{e['at']},{e['until']})" for e in focus)
        chain+=(f"null[normal];[full]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
                f"setsar=1[focused];[normal][focused]overlay=shortest=1:enable='{enable}',")
    for i,e in enumerate(events):
        when=f"enable='between(t,{e['at']},{e['until']})'"
        if e["action"]=="zoom":
            z=1+e["level"]/100
            chain+=(f"split[b{i}][z{i}];[z{i}]scale={2*round(w*z/2)}:{2*round(h*z/2)},crop={w}:{h},"
                    f"setsar=1[c{i}];[b{i}][c{i}]overlay=shortest=1:{when},")
        elif e["action"]=="accent":
            chain+=f"eq=saturation={1+e['level']/100}:{when},"
    chain += f"eq=brightness={s['brightness']/100}:contrast={s['contrast']/100}:saturation={s['saturation']/100},"
    if s["temperature"]:
        t = s["temperature"]/500
        chain += f"colorbalance=rs={t}:bs={-t}:rm={t}:bm={-t},"
    at = cfg["peak_at"] - cfg.get("preview_offset", 0)
    during = f"enable='between(t,{at},{at+s['effect_ms']/1000})'"
    if s["punch"]:
        z = 1 + s["punch"]/100
        chain += (f"split[base][zoom];[zoom]scale={2*round(w*z/2)}:{2*round(h*z/2)},"
                  f"crop={w}:{h}:(iw-ow)*{x}:(ih-oh)*{y},setsar=1[close];"
                  f"[base][close]overlay=shortest=1:{during},")
    if s["accent"]:
        chain += f"eq=contrast={1+s['accent']/300}:saturation={1+s['accent']/100}:{during},"
    if s["border"]:
        chain += f"drawbox=c=0x{s['border_color'][1:]}:t={max(1,pixels('border'))},"
    if inset:
        chain += f"pad={width}:{height}:{inset}:{inset}:color={bg},"
    return chain


def command(video, cfg, encoder, *, frame=False):
    w = cfg["profile"]["width"]
    h = w * 16 // 9
    d = cfg["duration"]
    s = cfg.get("style", {}).get("settings")
    offset = cfg.get("preview_offset", 0)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-stats_period", "0.5", "-progress", "pipe:1",
           "-protocol_whitelist", "file", "-ss", str(cfg["start"]), "-t", str(d), "-i", str(video)]
    split = cfg["layout"] in ("split","pip")
    panel = h // 2 if split else h
    chain = f"[0:v:0]fps=30,format=yuv420p,scale={w}:{panel}:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,"
    if split:
        cmd += ["-stream_loop", "-1"]
        if offset:
            cmd += ["-ss", str(offset % cfg["footage"]["duration"])]
        cmd += ["-protocol_whitelist", "file", "-i", cfg["footage"]["path"]]
    prefix = ""
    if cfg.get("story"):
        segments = cfg["story"]["segments"]
        cmd[cmd.index("-t")+1] = str(segments[0]["end"]-segments[0]["start"])
        prefix = splice(cmd,video,segments,frame)
    if s:
        chain = styled_video(cfg, s, w, h)
    elif split:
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
    if cfg["captions"] or cfg["overlays"]:
        if offset:
            chain += f"setpts=PTS+{offset}/TB,ass=display.ass,setpts=PTS-STARTPTS,"
        else:
            chain += "ass=display.ass,"
    if cfg.get("story"):
        for i,card in labels.graphics(cfg["story"]):
            a,b=float(card["start"]),float(card["end"])
            chain += (f"null[base{i}];movie=label{i}.png,scale={w}:{h},format=rgba[icon{i}];"
                      f"[base{i}][icon{i}]overlay=repeatlast=1:enable='gte(t,{a})*lt(t,{b})',")
    if prefix:
        chain = prefix + chain.replace("[0:v:0]","[joined]")
    if frame:
        return cmd + ["-filter_complex", chain + "scale=540:960,format=yuvj420p[v]",
                      "-map", "[v]", "-frames:v", "1", "-q:v", "2", "-update", "1", "-n", "frame.jpg"]
    voice = "[voice]" if prefix else "[0:a:0]"
    chain += f"format=yuv420p[v];{voice}aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={d}"
    layers = [cfg[k] for k in ("music", "sfx") if k in cfg] if s else ([cfg] if "asset" in cfg else [])
    if cfg.get("hits"):
        layers=[x for x in layers if x["asset"]["kind"]!="sfx"]+cfg["hits"]
    for index, layer in enumerate(layers, cmd.count("-i")):
        asset = layer["asset"]
        kind = asset["kind"]
        music = kind == "music"
        level = asset["volume"]*layer.get("gain",1)
        if s:
            level *= s[kind+"_level"]/100
        if music:
            seek = (layer.get("seek", 0) + offset + layer.get("start",0)) % asset["duration"]
            cmd += ["-stream_loop", "-1", "-ss", str(seek)]
            length = layer.get("end",d)-layer.get("start",0)
        else:
            delay = layer["event"]["at"] - offset
            length = layer["length"] + min(0, delay)
            if length <= 0 or delay >= d:
                continue
            if delay < 0:
                cmd += ["-ss", str(-delay)]
        cmd += ["-protocol_whitelist", "file", "-i", asset["path"]]
        fade = min(length, s["fade_ms"]/1000) if s else .12
        chain += " [original];" if not music else ",asplit[original][key];"
        chain += (f"[{index}:a:0]aresample=48000,aformat=channel_layouts=stereo,atrim=duration={length},"
                  f"asetpts=PTS-STARTPTS,volume={level},")
        if fade:
            chain += f"afade=t=out:st={max(0,length-fade)}:d={fade},"
        if music:
            if layer.get("start"):
                chain += f"adelay={round(layer['start']*1000)}:all=1,"
            for e in cfg.get("story",{}).get("events",[]):
                if e["action"]=="music level":
                    chain+=f"volume={e['level']/100}:enable='between(t,{e['at']},{e['until']})',"
            ratio = s["duck"] if s else 6
            chain += f"anull[bed];[bed][key]sidechaincompress=threshold=.035:ratio={ratio}:release=300"
        else:
            chain += f"adelay={round(max(delay,0)*1000)}:all=1"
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
