"""Loopback-only Keyframe style editor. No preview writes to the training history."""
import argparse
import getpass
import json
import os
import secrets
import shlex
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import ai
import editing
import main
import media
import styles
import story
import learning
from contextlib import closing

ROOT = Path(__file__).resolve().parent
LAST = ROOT / ".keyframe/last-edit.args"


def demo(folder):
    """A small disposable source for working before the first editing session."""
    video = folder / "demo.mkv"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    "gradients=s=640x360:r=30:d=6:seed=17:type=spiral:speed=0.045:n=5:"
                    "c0=0x082837:c1=0x17bfa0:c2=0xffc464:c3=0xf65b66:c4=0x462679",
                    "-f", "lavfi", "-i", "sine=frequency=220:duration=6", "-pix_fmt", "yuv420p",
                    "-c:v", "ffv1", "-c:a", "pcm_s16le", str(video)], check=True)
    clip = dict(start=0, peak=2.75, end=6, rank=1, peak_type="sample")
    timed = [(0, 2, "Set the scene"), (2, 4, "Make it yours"), (4, 6, "One frame at a time")]
    return video, {"video_id": "Motion sample"}, [clip], timed


class Studio:
    def __init__(self, args, temp, sample=False):
        self.rules = json.loads(args.campaign.read_text())
        self.profile, self.overlays = editing.campaign(self.rules, args.platform, args.target_country)
        if sample:
            self.video, report, clips, timed = demo(temp)
        else:
            analysis = args.analysis or args.input / "highlights.json"
            folder = args.input or editing.extraction(analysis)
            self.video, _, report, clips, _, timed = editing.inputs(folder, analysis, args.ranks, args.analysis_json)
        audio, self.footage = main.asset_library(args, self.rules, {"*"})
        self.args,self.audio = args,audio
        if sample:
            report.update(_windows={1:[0,6]},_duration=6)
        self.contexts = [story.evidence(report,c,timed) for c in clips]
        self.encoder = main.video_encoder()
        self.scenes = []
        self.info = dict(source=report["video_id"], campaign=self.rules["campaign_id"], platform=args.platform,
                         width=self.profile["width"], overlays=self.overlays, controls=styles.CONTROLS,
                         current=args.style, split=args.split, clips=[], blocked=self.rules.get("prohibited_edits", []),
                         required=self.rules.get("required_captions", False))
        for clip in clips:
            # A source trim may need shortening before the assembled story meets campaign duration.
            source_profile = dict(self.profile,min_seconds=0,max_seconds=float("inf"))
            cues, _, presets = editing.plan(clip, timed, self.rules, source_profile, self.overlays, audio)
            assets = {k: [p.split("/", 1)[1] for p in presets if p.startswith(k+"/")] for k in ("music", "sfx")}
            assets["footage"] = list(self.footage)
            self.scenes.append((clip, cues, presets))
            self.info["clips"].append(dict(rank=clip["rank"] or clip["id"], duration=round(clip["end"]-clip["start"], 6),
                                           peak=round(clip["peak"]-clip["start"], 6), assets=assets,
                                           captions=bool(cues), event=clip["peak_type"]))

    def plan(self, index, settings):
        editing.require(type(index) is int and 0 <= index < len(self.scenes), "Choose a valid clip")
        clip, cues, presets = self.scenes[index]
        treatment = styles.treatment(settings, self.rules, clip, presets, self.footage)
        cfg = dict(start=clip["start"], duration=self.info["clips"][index]["duration"],
                   profile=self.profile, captions=bool(cues) and settings["captions"],
                   preset="preview", style=dict(settings=settings), **treatment)
        return cfg, cues if cfg["captions"] else []

    def preview(self, data, frame):
        cfg, cues = self.plan(data["index"], styles.validate(data["settings"]))
        at = data["at"]
        duration = cfg["duration"]
        editing.require(editing.number(at) and at <= duration, "Choose a time inside the clip")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            if cues or cfg["overlays"]:
                media.subtitles(folder / "display.ass", cfg, cues)
            length = min(duration, 5)
            offset = min(at, max(0, duration-.08) if frame else duration-length)
            cfg.update(start=round(cfg["start"] + offset, 6), preview_offset=offset,
                       duration=.25 if frame else length)
            cmd = media.command(self.video, cfg, self.encoder, frame=frame)
            result = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=90)
            path = folder / ("frame.jpg" if frame else "video.mp4")
            editing.require(result.returncode == 0 and path.is_file(),
                            result.stderr.decode(errors="replace")[-500:] or "No frame here. Seek earlier.")
            return path.read_bytes()

    def story_request(self,route,data):
        i = data["index"]
        editing.require(type(i) is int and 0<=i<len(self.scenes),"Invalid clip")
        context = self.contexts[i]
        plan = data.get("plan")
        if route=="/suggest":
            config = ai.load()
            editing.require(config["enabled"],"AI is disabled in Python AI settings")
            editing.require(data.get("destination")==ai.status(config),"AI settings changed. Refresh Studio")
            feedback = []
            if self.args.db.exists():
                with closing(learning.readonly(self.args.db)) as db:
                    feedback = [dict(row) for row in db.execute("""SELECT preset, count(*) samples, avg(net) mean_net
                        FROM variants JOIN campaigns ON campaign=id JOIN feedback USING(variant_id)
                        WHERE rules=? AND variants.platform=? AND mature AND net IS NOT NULL
                        GROUP BY preset ORDER BY samples DESC LIMIT 12""",
                        (learning.snapshot(self.rules),self.args.platform))]
            story.suggest(context,plan,self.rules,self.info["clips"][i]["assets"],feedback,config,data.get("card"))
        settings = styles.validate(plan["settings"] if plan is not None else data["settings"])
        cfg,lines,_ = story.build(context,settings,self.rules,self.args.platform,self.profile,self.audio,self.footage,plan)
        if route!="/movie":
            return dict(plan=cfg["story"],context=context)
        cfg.update(profile=dict(self.profile,width=540),preset="preview")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            media.subtitles(folder/"display.ass",cfg,lines)
            result = subprocess.run(media.command(self.video,cfg,self.encoder),cwd=tmp,capture_output=True,timeout=240)
            editing.require(result.returncode==0,result.stderr.decode(errors="replace")[-500:])
            return (folder/"video.mp4").read_bytes()

    def handle(self, route, data):
        if route in ("/story","/suggest","/movie"):
            return self.story_request(route,data)
        if route == "/state":
            try:
                destination = ai.status(ai.load())
            except main.ERRORS:
                destination = None
            return self.info | {"styles": catalog(), "ai": destination}
        if route == "/save":
            settings = styles.validate(data["settings"])
            if data["enabled"]:
                if styles.advanced(settings):
                    self.story_request("/story",dict(index=data["index"],settings=settings))
                else:
                    self.plan(data["index"], settings)
            saved = styles.save(data["name"], settings, data["enabled"], data.get("previous"))
            return dict(name=saved["name"], styles=catalog())
        if route in ("/frame", "/clip"):
            return self.preview(data, route == "/frame")
        raise ValueError("Unknown request")


def catalog():
    return [s | {"revision": styles.revision(s)} for s in styles.library()]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, mime, content):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' blob: data:; media-src blob:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        files = {"/": ("studio.html", "text/html"), "/studio.js": ("studio.js", "text/javascript"),
                 "/studio.css": ("studio.css", "text/css")}
        if self.path not in files:
            return self.send_error(404)
        name, mime = files[self.path]
        self.reply(200, mime+"; charset=utf-8", (ROOT / name).read_bytes())

    def do_POST(self):
        if not secrets.compare_digest(self.headers.get("X-Studio-Key", "").encode(), self.server.key.encode()):
            return self.reply(403, "text/plain", b"Open the full link printed in your Linux terminal.")
        try:
            size = int(self.headers.get("Content-Length", 0))
            editing.require(0 < size <= 1048576, "Invalid request size")
            data = json.loads(self.rfile.read(size))
            editing.require(isinstance(data, dict), "Invalid request")
            with self.server.lock:
                payload = self.server.studio.handle(self.path, data)
            mime = {"/frame": "image/jpeg", "/clip": "video/mp4", "/movie": "video/mp4"}.get(self.path, "application/json")
            if not isinstance(payload, bytes):
                payload = json.dumps(payload, allow_nan=False).encode()
        except main.ERRORS + (subprocess.TimeoutExpired,) as exc:
            return self.reply(400, "text/plain; charset=utf-8", str(exc).encode())
        try:
            self.reply(200, mime, payload)
        except (BrokenPipeError, ConnectionResetError):
            pass


def serve(args, port=8765, sample=False):
    with TemporaryDirectory() as tmp:
        studio = Studio(args, Path(tmp), sample)
        with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
            port = server.server_port
            server.studio, server.lock, server.key = studio, threading.Lock(), secrets.token_urlsafe(24)
            print("\nKeyframe · Style studio")
            ssh = os.environ.get("SSH_CONNECTION", "").split()
            if len(ssh) == 4:
                print("In a separate Mac Terminal, leave this tunnel running")
                print(shlex.join(["ssh", "-N", "-o", "ExitOnForwardFailure=yes", "-L",
                                  f"127.0.0.1:{port}:127.0.0.1:{port}", "-p", ssh[3],
                                  f"{getpass.getuser()}@{ssh[2]}"]))
            print("Open this private link in your browser")
            print(f"http://127.0.0.1:{port}/#{server.key}", flush=True)
            print("Press Ctrl+C here to close the editor.", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("\nStyle editor closed.")


def session(path):
    if path:
        args = main.argument_parser().parse_args(shlex.split(path.read_text()))
        editing.require(args.command in ("edit", "train"), "Select an edit or train session")
        return args
    return main.argument_parser().parse_args(["edit", "--campaign", str(ROOT/"examples/campaign.json"),
                                              "--platform", "youtube_shorts"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--session", type=main.path_arg, help="Builder .args file (defaults to last edit)")
    source.add_argument("--demo", action="store_true", help="Use a temporary six-second motion sample")
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args()
    path = options.session or (LAST if LAST.exists() and not options.demo else None)
    try:
        serve(session(path), options.port, sample=path is None)
    except main.ERRORS as error:
        parser.error(str(error))
