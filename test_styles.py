import errno
import io
import json
import subprocess
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import command_builder as builder
import editing
import learning
import main
import media
import style_editor
import styles
from test_editor import CLIP, ROOT, ROW, RULES


class Styles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="style check ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(styles, "DIRECTORY", self.root/"styles"))

    def test_separate_studio_sites(self):
        sites = {"story": "story", "visual": "studio", "composition": "composition"}
        self.assertEqual(len(set(style_editor.PORTS.values())), len(sites))
        for site, entry in sites.items():
            files = style_editor.site_files(site)
            html = (style_editor.ROOT/files["/"][0]).read_text()
            self.assertIn(f'data-site="{site}"', html)
            self.assertNotIn('<dialog id="timeline"', html)
            for name in sites.values():
                script = f"/{name}.js"
                self.assertEqual(script in files, name == entry)
                self.assertEqual(script in html, name == entry)
            for filename, _ in files.values():
                self.assertTrue((style_editor.ROOT/filename).is_file())

    def test_busy_studio_port(self):
        busy = OSError(errno.EADDRINUSE, "busy")
        with patch.object(style_editor, "ThreadingHTTPServer", side_effect=[busy, object(), busy]) as bind:
            with self.assertRaises(OSError):
                style_editor.studio_server(8765)
            style_editor.studio_server(0)
            with self.assertRaises(OSError):
                style_editor.studio_server(8766)
        with patch.object(style_editor, "ThreadingHTTPServer") as bind:
            bind.side_effect = [busy, bind.return_value]
            with patch("sys.stdout", new_callable=io.StringIO):
                style_editor.studio_server()
            self.assertEqual([c.args[0] for c in bind.call_args_list], [("127.0.0.1",8765),("127.0.0.1",0)])

    def test_revisions_and_learning(self):
        one = styles.save("clean", {}, True)
        key = styles.revision(one)
        with self.assertRaisesRegex(ValueError, "Name taken"):
            styles.save("clean", {"zoom": 150}, True)
        disabled = styles.save("clean", {}, False, key)
        self.assertEqual(styles.revision(disabled), key)
        with self.assertRaisesRegex(ValueError, "No enabled style"):
            styles.selected("clean")
        two = styles.save("clean", {"zoom": 150}, True, key)
        self.assertEqual(two["version"], 2)
        self.assertEqual(two["history"][0]["settings"], one["settings"])
        self.assertNotEqual(key, styles.revision(two))
        self.assertNotEqual(key, styles.revision(dict(one, settings=two["settings"])))
        with self.assertRaisesRegex(ValueError, "version changed"):
            styles.save("clean", {}, True, key)
        with closing(learning.connect(":memory:")) as db:
            cfg = dict(variant_id="v", source_id="clip", preset=key, features={},
                       platform="tiktok", target_country="ANY")
            learning.register(db, RULES, cfg, self.root)
            learning.import_feedback(db, ROW)
            self.assertEqual(learning.status(db)[0]["preset"],key)

    def test_validation_and_permissions(self):
        for name in ("../x", "/tmp/file", ".hidden", "auto", "bad name"):
            with self.assertRaises(ValueError):
                styles.save(name, {}, True)
        for patch_data in ({"inset": -4}, {"font_size": True}, {"zoom": 530}, {"music_level": 101},
                           {"layout": "fit,scale"}, {"font": "Bad\nName"}, {"watermark": "{override}"},
                           {"text_color": "red:opacity"}, {"unsupported": "abc"}):
            with self.assertRaises(ValueError):
                styles.validate(patch_data)
        for settings, extra in [({"captions":False}, {"required_captions":True}),
                                ({"punch":10}, {"prohibited_edits":["accent"]}),
                                ({"layout":"split"}, {}), ({"music":"missing"}, {}),
                                ({"watermark":"banned"}, {"prohibited_words":["banned"]}),
                                ({"saturation":0}, {"prohibited_edits":["mono"]})]:
            with self.assertRaises(ValueError):
                styles.treatment(styles.validate(settings), RULES|extra, CLIP, {}, {})
        styles.save("blurred", {}, True)
        styles.save("plain", {"layout":"fit"}, True)
        styles.save("draft", {"layout":"fit"}, False)
        choices = styles.candidates([x for x in styles.library() if x["enabled"]], RULES|dict(prohibited_edits=["blur"]), CLIP, {}, {}, None)
        self.assertEqual(list(choices), [styles.revision(styles.load("plain"))])
        with patch("builtins.input", return_value="2"), patch("sys.stdout", new_callable=io.StringIO):
            job = dict(command="edit", split="game")
            builder.select(job, "style")
            self.assertEqual(job["style"], "blurred")
            self.assertIsNone(job["split"])


    def source(self):
        folder = self.root/"extraction"
        folder.mkdir()
        main.save(folder/"video.info.json", dict(id="demo"))
        main.save(folder/"extraction.json", dict(media="ok"))
        main.save(folder/"highlights.json", dict(video_id="demo", metadata={}, duration=5, highlights=[CLIP]))
        (folder/"transcript.jsonl").write_text('{"start":1.2,"end":4,"text":"Time to play"}\n')
        ffmpeg = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]
        subprocess.run(ffmpeg+["testsrc2=size=320x180:rate=30:duration=5", "-f", "lavfi", "-i",
                                "sine=duration=5", "-c:v", "ffv1", folder/"video.mkv"], check=True)
        subprocess.run(ffmpeg+["sine=frequency=720:duration=1", self.root/"tone.wav"], check=True)
        subprocess.run(ffmpeg+["color=red:size=160x90:duration=1", "-c:v", "ffv1", self.root/"extra.mkv"], check=True)
        assets = json.loads((ROOT/"examples/assets/assets.json").read_text())
        for a in assets:
            a.update(commercial=True, license="fixture", file="tone.wav", cost=.25)
        assets[0]["file"] = "extra.mkv"
        assets[1]["beat_seconds"] = .4
        main.save(self.root/"assets.json", assets)
        main.save(self.root/"campaign.json", dict(RULES, width=720))
        return builder.arguments(dict(command="edit", db=self.root/"history.sqlite", input=folder,
            output=self.root/"out", campaign=self.root/"campaign.json", platform="youtube_shorts",
            assets=self.root, style="gaming_clean"))

    def test_story_with_all_layers(self):
        args = main.argument_parser().parse_args(self.source())
        studio = style_editor.Studio(args,self.root)
        settings = dict(layout="split",footage="gameplay_01",music="bed_01",sfx="hit_01",
                        arrangement="preview",repeat=1,preview_payoff=True,hook=1,
                        segment_accent=40,active=True,box=True,music_mode="payoff")
        plan = studio.handle("/story",dict(index=0,settings=settings))["plan"]
        plan["segments"][0]["accent"] = 30
        plan["cues"] = dict(footage_start=1,footage_end=3,sfx=1.1)
        plan["events"]=[dict(ref="role/payoff",edge="start",offset=0,duration=.25,level=20,action=k)
                        for k in ("music level","sfx","focus")]
        path = self.root/"story.mp4"
        path.write_bytes(studio.handle("/movie",dict(index=0,plan=plan)))
        self.assertAlmostEqual(float(media.probe(path)["format"]["duration"]),plan["duration"],delta=.08)
        plan["settings"]["layout"]="pip"
        plan["events"].append(dict(ref="segment/context",edge="start",offset=0,duration=.3,action="sfx",level=45))
        path.write_bytes(studio.handle("/movie",dict(index=0,plan=plan)))
        self.assertAlmostEqual(float(media.probe(path)["format"]["duration"]),plan["duration"],delta=.08)
        self.assertFalse(args.db.exists())

    def test_studio_and_export(self):
        args = main.argument_parser().parse_args(self.source())
        studio = style_editor.Studio(args, self.root)
        state = studio.handle("/state", {})
        self.assertEqual(state["clips"][0]["assets"]["sfx"], ["hit_01"])
        settings = dict(layout="split", footage="gameplay_01", music="bed_01", sfx="hit_01",
                        share=58, primary="bottom", divider=0, panel_fit="fill", border=6, zoom=115,
                        ratio="4:3", temperature=20, caps=True, words=2, watermark="My mark", punch=10, accent=5)
        data = dict(settings=settings, index=0, at=1.1)
        frame = studio.handle("/frame", data)
        self.assertTrue(frame.startswith(b"\xff\xd8"))
        preview = self.root/"preview.mp4"
        preview.write_bytes(studio.handle("/clip", data))
        self.assertAlmostEqual(float(media.probe(preview)["format"]["duration"]), 3.1, delta=.08)
        self.assertFalse(args.db.exists())
        self.assertFalse(args.output.exists())
        studio.handle("/save", dict(data, name="gaming_clean", enabled=True))
        styles.save("plain", dict(layout="fit"), True)
        styles.save("off", {}, False)
        exp, jobs = main.prepare(args)
        self.assertEqual(len(jobs), 1)
        _, cfg, cues, _ = jobs[0]
        self.assertEqual(cfg["preset"], styles.revision(styles.load("gaming_clean")))
        self.assertEqual(cfg["style"]["settings"], styles.validate(settings))
        with closing(learning.connect(args.db)) as db, patch("sys.stdout", new_callable=io.StringIO):
            main.batch(db, exp, jobs, time.monotonic())
            self.assertEqual(db.execute("SELECT asset_cost FROM variants").fetchone()[0], .75)
        dest = next(args.output.glob("*/*/editing_config.json")).parent
        self.assertEqual(json.loads((dest/"editing_config.json").read_text())["style"], cfg["style"])
        sub = (dest/"display.ass").read_text()
        self.assertIn(r"TIME TO\NPLAY", sub)
        self.assertIn(r"@Creator\NMy mark", sub)
        args.style = "auto"
        with self.assertRaisesRegex(ValueError,"retired"):
            main.prepare(args)
        args.style="plain"
        args.no_assets, args.assets = True, None
        _, jobs = main.prepare(args)
        self.assertEqual(jobs[0][1]["style"]["name"], "plain")
        args.style = "gaming_clean"
        with self.assertRaisesRegex(ValueError, "No compatible style"):
            main.prepare(args)
