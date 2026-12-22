import io
import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import command_builder as builder
import main

import editing
import learning
import media

ROOT = Path(__file__).resolve().parent
RULES = json.loads((ROOT / "examples/campaign.json").read_text())
CLIP = dict(rank=1, id=2, start=1.1, peak=2.1, end=4.2, peak_type="rise_db", score=.8,
            vibes=["funny", "hype"], signals=[dict(metric="rise_db", rank_fraction=.8)],
            audio_events=[dict(label="Applause", score=.8, start=.9, end=1.5)])
ROW = dict(video_id="post", variant_id="v", published_at="2026-01-01T00:00Z",
           measured_at="2026-01-04T00:00Z", views=40000, approval="approved",
           country_percentages={"US": 80, "FR": 20})


class Editor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "test.sqlite"
        self.db = learning.connect(self.path)
        self.addCleanup(self.db.close)

    def add(self, key="v", source="original", preset="baseline", context=None):
        learning.register(self.db, RULES, dict(variant_id=key, source_id=source, preset=preset,
            platform="youtube_shorts", target_country="US", features=context or {"bias":1}), self.root)

    def record(self, rows):
        p = self.root / "stats.json"
        p.write_text(json.dumps(rows))
        return learning.feedback(self.db, p)

    def test_history_has_no_auto_selection(self):
        self.assertFalse(hasattr(learning,"choose"))
        self.assertFalse(hasattr(main,"experiment_presets"))

    def test_rewards_and_import(self):
        self.add()
        self.assertEqual(learning.reward(ROW, RULES, .5)[-1], 62.98)
        self.assertEqual(learning.reward(dict(ROW, eligible_views=100000, views=150000), RULES, 0)[-1],149.48)
        self.assertEqual(learning.reward(dict(ROW, approval="rejected"), RULES, 0)[-1], -.52)
        self.assertIsNone(learning.reward(dict(ROW, country_percentages={"GB":50}), RULES, 0)[-1])
        self.assertIsNone(learning.reward(dict(ROW,actual_payout=5), {"eligible_countries":["US"]}, 0)[-1])
        self.assertEqual(learning.reward(dict(ROW,eligible_audience_percentage=10), RULES, 0)[-1],-.52)
        csv = self.root / "stats.csv"
        csv.write_text("variant_id,video_id,published_at,measured_at,views,actual_payout\n"
                       "v,post,2026-01-01T00:00Z,2026-01-02T00:00Z,,\n")
        self.assertIsNone(learning.feedback(self.db, csv)[0]["net"])
        self.assertFalse(self.db.execute("SELECT mature FROM feedback").fetchone()[0])
        self.record(ROW)
        self.record(ROW)
        self.record(dict(ROW, actual_payout=14))
        self.assertEqual(learning.status(self.db)[0]["mean_actual_net"],13.48)
        self.assertEqual(self.db.execute("SELECT count(*) FROM feedback").fetchone()[0],1)
        with self.assertRaises(ValueError):
            self.record([dict(ROW,actual_payout=900),dict(ROW,variant_id="missing")])
        self.assertEqual(learning.status(self.db)[0]["mean_actual_net"],13.48)

    def test_any_target_keeps_payout_rules(self):
        editing.campaign(RULES, "tiktok", "ANY")
        ctx = editing.context({"metadata": {}}, CLIP, "tiktok", "ANY", None)
        self.assertNotIn("country", ctx)
        self.assertEqual(learning.reward(dict(ROW, country_percentages={"FR":100}), RULES, 0)[-1], -.52)

    def test_constraints(self):
        with self.assertRaises(ValueError):
            editing.inputs(self.root/"missing", None, [1])
        for change in [dict(allowed_platforms=[]),dict(required_watermark=True),dict(unsupported=True),
                       dict(allow_music="no"),dict(eligible_countries=["GB"])]:
            with self.assertRaises(ValueError):
                editing.campaign(RULES|change, "tiktok", "US")
        words = [(1,1.3,"before"),(2,3,"Hello"),(3,4,"world")]
        for change in [dict(prohibited_words=["hello"]),dict(minimum_duration_seconds=5),
                       dict(required_spoken_phrases=["before"])]:
            r = RULES | change
            with self.assertRaises(ValueError):
                editing.plan(CLIP,words,r,*editing.campaign(r,"tiktok","US"),[])
        r = dict(RULES, required_spoken_phrases=["Hello world"], prohibited_edits=["mono"])
        captions,review,options = editing.plan(CLIP,words,r,*editing.campaign(r,"tiktok","US"),[])
        self.assertTrue(review)
        self.assertEqual(captions[0], (0,.2,"before"))
        self.assertNotIn("mono", options)
        self.assertAlmostEqual(options["accent/Applause"]["event"]["at"],.2)
        self.assertEqual(options["accent/rise_db"]["event"]["at"],1)
        self.assertEqual(editing.assets(ROOT/"examples/assets",RULES,"youtube_shorts"),[])

    def test_render(self):
        folder = self.root/"input with spaces"
        folder.mkdir()
        media_path = folder/"video.mkv"
        ffmpeg = ["ffmpeg","-v","error","-f","lavfi","-i"]
        subprocess.run(ffmpeg+["testsrc2=size=320x180:rate=30:duration=5","-f","lavfi","-i",
                        "sine=duration=5","-c:v","ffv1","-c:a","pcm_s16le",media_path],check=True)
        original = media_path.read_bytes()
        (folder/"extraction.json").write_text('{"media":"ok"}')
        (folder/"video.info.json").write_text('{"id":"demo"}')
        (folder/"transcript.jsonl").write_text('{"words":[{"start":1.5,"end":3.5,"word":" test"}]}')
        (folder/"highlights.json").write_text(json.dumps(dict(video_id="demo",duration=5,
                    metadata={"channel":"test"},highlights=[CLIP])))
        assets = json.loads((ROOT/"examples/assets/assets.json").read_text())
        for a in assets:
            a.update(commercial=True,license="test fixture",file="tone.wav",beat_seconds=.4)
        assets[0].update(file="extra.mkv", cost=.2)
        subprocess.run(ffmpeg+["color=red:size=160x90:duration=1","-c:v","ffv1",self.root/"extra.mkv"],check=True)
        (self.root/"assets.json").write_text(json.dumps(assets))
        with self.assertRaises(ValueError):
            editing.assets(self.root, RULES,"youtube_shorts")
        subprocess.run(ffmpeg+["sine=frequency=720:duration=1", self.root/"tone.wav"],check=True)
        (self.root/"campaign.json").write_text(json.dumps(dict(RULES,width=720,required_captions=True)))
        subprocess.run([sys.executable,ROOT/"main.py","--db", self.path, "edit","--input",folder,
             "--campaign","campaign.json","--platform","youtube_shorts",
             "--assets",self.root,"--split","gameplay_01"],cwd=self.root,check=True,stdout=subprocess.PIPE)
        self.assertEqual(original,media_path.read_bytes())
        configs = list(self.root.glob("output/*/*/editing_config.json"))
        self.assertEqual(len(configs),1)
        self.assertEqual(json.loads(configs[0].read_text())["target_country"], "ANY")
        self.assertEqual({json.loads(p.read_text())["preset"] for p in configs},
                         {"baseline"})
        self.assertEqual(len({p.parent.name for p in configs}),1)
        for path in configs:
            out = path.with_name("video.mp4")
            self.assertEqual(json.loads(path.read_text())["footage"]["id"], "gameplay_01")
            pixel = subprocess.check_output(["ffmpeg","-v","error","-ss","2","-i",out,"-frames:v","1",
                "-vf","crop=4:4:100:1100,format=rgb24","-f","rawvideo","-"])
            self.assertGreater(pixel[0],200)
            self.assertLess(pixel[1],40)
            self.assertTrue(media.validate(out,json.loads(path.read_text()))["checks"]["vertical"])
            subprocess.run(["ffmpeg","-v","error","-xerror","-i",out,"-af","asetpts=N/SR/TB",
                            "-f","null","-"],check=True)
            self.assertIn("test",path.with_name("display.ass").read_text())
        self.assertEqual(len(learning.status(self.db)),1)

    def test_example_and_vtt(self):
        cfg = json.loads((ROOT/"examples/editing_config.json").read_text())
        learning.register(self.db,RULES,cfg,self.root)
        result = learning.feedback(self.db,ROOT/"examples/performance.csv")
        self.assertEqual(result[0]["net"],63.48)
        track = self.root/"video.en.vtt"
        track.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n"
                         "Ready<00:00:01.500><c> set</c>\n\n"
                         "00:00:02.000 --> 00:00:03.000\nReady set\nGo\n")
        self.assertEqual(list(editing.cues(track)),[(1,1.5,"Ready"),(1.5,2," set"),(2,3,"Go")])

    def review_pair(self):
        path = self.root/"from another machine.html"
        summary = {k: CLIP[k] for k in ("rank", "start", "end", "score", "vibes", "audio_events")}
        data = dict(id="demo", clips=[summary])
        path.write_text(f'<script type="application/json" id="data">{json.dumps(data)}</script>')
        main.save(path.with_suffix(".json"), dict(video_id="demo", metadata={}, duration=5, highlights=[CLIP]))
        return path

    def test_review_requires_matching_analysis(self):
        html = self.review_pair()
        companion = html.with_suffix(".json")
        self.assertEqual(editing.load_report(html)["highlights"], [CLIP])
        moved = companion.rename(self.root/"different name.json")
        with self.assertRaisesRegex(ValueError, "--analysis-json"):
            editing.load_report(html)
        self.assertEqual(editing.load_report(html, moved)["video_id"], "demo")
        html.write_text(html.read_text().replace('"start": 1.1', '"start": 0.3'))
        with self.assertRaisesRegex(ValueError, "disagree"):
            editing.load_report(html, moved)
        html.write_text("<html>unrelated</html>")
        with self.assertRaisesRegex(ValueError, "Missing analysis data"):
            editing.load_report(html, moved)
        with self.assertRaisesRegex(ValueError, "not found"):
            editing.load_report(self.root/"missing.html")

    def test_builder_commands(self):
        html = self.review_pair()
        folder = self.root/"extraction"
        folder.mkdir()
        main.save(folder/"extraction.json", {"media":"ok"})
        main.save(folder/"video.info.json", {"id":"demo"})
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=160x90:duration=5",
                        "-f", "lavfi", "-i", "sine=duration=5", "-c:v", "ffv1", folder/"video.mkv"], check=True)
        campaign = self.root/"my rules.json"
        main.save(campaign, dict(RULES, width=720))
        local = self.root/"local"
        output = self.root/"exports with spaces"
        with patch.object(builder, "LOCAL", local), patch.object(builder, "HISTORY", self.path), \
                patch.object(builder, "campaigns", return_value=[campaign]), patch("sys.stdout", new_callable=io.StringIO) as log:
            mode="edit"
            steps = ["2", str(self.root), "1", "", "", "99", ""]
            steps += [""]
            # Change output, disable the external library, save, then print without running.
            steps += ["2", "9", str(output),
                      "7", "3", "0", "3", mode, "4"]
            with patch("builtins.input", side_effect=steps):
                builder.configure(mode)
            cmd = shlex.split(log.getvalue().splitlines()[-1])
            self.assertEqual(cmd[:2], builder.command([]))
            self.assertFalse((self.root/"train.sqlite").exists())
            preset = builder.load_preset(local/f"{mode}.args")
            self.assertEqual(preset, builder.load_preset(local/f"last-{mode}.args"))
            self.assertEqual(preset["analysis"], html)
            self.assertEqual(preset["input"], folder)
            self.assertEqual(preset["output"], output)
            result = subprocess.run(cmd, cwd=folder, check=True, capture_output=True, text=True)
            self.assertTrue(Path(result.stdout.strip()).is_file())
            self.assertIn("Validated", result.stderr)
        self.assertEqual(len(list(output.glob("*/*/video.mp4"))), 1)

    def test_feedback_preview_and_readonly_status(self):
        self.add()
        before = self.path.read_bytes()
        steps = ["1", "1", ROW["video_id"], ROW["published_at"], ROW["measured_at"],
                 "3", "bad", "1", "3", "8", "1", "2"]
        with patch.object(builder, "LOCAL", self.root), patch.object(builder, "history", return_value=self.path), \
                patch("builtins.input", side_effect=steps), patch("sys.stdout", new_callable=io.StringIO):
            builder.feedback()
        result = subprocess.run(builder.command(["--db", str(self.path), "status"]), check=True, capture_output=True)
        self.assertEqual(json.loads(result.stdout)[0]["published"], 0)
        self.assertEqual(before, self.path.read_bytes())
        missing = self.root/"missing.sqlite"
        with self.assertRaisesRegex(ValueError, "History not found"):
            learning.readonly(missing)
        self.assertFalse(missing.exists())
        path = next(self.root.glob("feedback-*.json"))
        self.assertEqual(learning.feedback(self.db, path)[0]["net"], 7.48)

    def test_library_permissions_and_errors(self):
        self.assertEqual(editing.DEFAULT_ASSETS, ROOT.parent/"KeyFrameEditing-private/assets")
        a = dict(kind="footage", id="game", commercial=True, license="fixture",
                 campaigns=["demo"], platforms=["tiktok"], file="absent.mp4")
        main.save(self.root/"assets.json", [a])
        self.assertTrue(editing.permitted(a, RULES, "tiktok"))
        for rules in [dict(RULES, prohibited_edits=["split"]), dict(RULES, allowed_asset_ids=[])]:
            self.assertFalse(editing.permitted(a, rules, "tiktok"))
        self.assertEqual(editing.assets(self.root, RULES, "youtube_shorts", "game"), [])
        with self.assertRaisesRegex(ValueError, "absent.mp4"):
            editing.assets(self.root, RULES, "tiktok", "game")
        with self.assertRaisesRegex(ValueError, "Asset directory"):
            editing.assets(self.root/"missing", RULES, "tiktok")

    def test_manage_campaigns(self):
        path = self.root/"saved.json"
        main.save(path, RULES)
        original = path.read_bytes()

        def run(*steps):
            with patch.object(builder, "campaigns", return_value=[ROOT/"examples/campaign.json", path]), \
                    patch("builtins.input", side_effect=steps), patch("sys.stdout", new_callable=io.StringIO):
                builder.presets()

        run("4", "1", "8", "US", "0")
        self.assertEqual(path.read_bytes(), original)
        run("4", "1", "8", "US", "9")
        self.assertEqual(json.loads(path.read_text()), dict(RULES, target_countries=["US"]))
        saved = path.read_bytes()
        run("5", "1", "0")
        self.assertEqual(path.read_bytes(), saved)
        run("5", "1", "1")
        self.assertFalse(path.exists())
        backup, = (self.root/".trash").glob("*-saved.json")
        self.assertEqual(backup.read_bytes(), saved)
        run("4")

    def test_campaign_targets(self):
        path = self.root/"original.json"
        main.save(path, dict(RULES, eligible_countries=["US", "CA", "GB"]))
        job = dict(campaign=path, target_country="GB")
        with patch.object(builder, "LOCAL", self.root), patch("builtins.input",
                side_effect=["8", "FR", "8", "us, ca, US", "9", "north"]), \
                patch("sys.stdout", new_callable=io.StringIO) as log:
            self.assertTrue(builder.select(job, "save campaign copy"))
            self.assertIn("[8] Target countries · ANY", log.getvalue())
            self.assertIn("Ineligible target", log.getvalue())
            self.assertIn("[8] Target countries · CA,US", log.getvalue())
        data = builder.rules(job)
        self.assertEqual(data["target_countries"], ["CA", "US"])
        self.assertEqual(data["eligible_countries"], ["US", "CA", "GB"])
        self.assertEqual(job["target_country"], "CA,US")
        editing.campaign(data, data["allowed_platforms"][0], job["target_country"])
        self.assertEqual(editing.target_country(data, "ANY"), "ANY")
        self.assertEqual(editing.target_country(data, "GB"), "GB")

    def test_campaign_copy_and_cancel(self):
        path = self.root/"original.json"
        main.save(path, RULES)
        job = dict(campaign=path)
        steps = ["1", "70", "9", "1", "5", "4", "1", "9", "short clips"]
        with patch.object(builder, "LOCAL", self.root), patch("builtins.input", side_effect=steps), \
                patch("sys.stdout", new_callable=io.StringIO) as log:
            self.assertTrue(builder.select(job, "save campaign copy"))
            self.assertIn("Invalid campaign duration", log.getvalue())
            self.assertIn(job["campaign"], builder.campaigns())
        self.assertEqual(json.loads(path.read_text()), RULES)
        self.assertEqual(builder.rules(job), dict(RULES, minimum_duration_seconds=5, required_captions=True))
        with patch("builtins.input", return_value="0"), patch("sys.stdout", new_callable=io.StringIO):
            self.assertFalse(builder.select(job, "campaign"))
        self.assertEqual(job["campaign"].name, "short clips.json")

    def test_manage_asset_folders(self):
        library = self.root/"assets"
        library.mkdir()
        main.save(library/"assets.json", [])
        footage = library/"footage"
        footage.mkdir()
        video = footage/"video.mp4"
        video.touch()
        (library/"link").symlink_to(footage)
        steps = ["1", "2", "..", "2", "../outside", "2", "new folder", "3", "1", "0", "0"]
        with patch.object(builder, "library", return_value=library), patch("sys.stdout", new_callable=io.StringIO):
            with patch("builtins.input", side_effect=steps):
                builder.manage_assets()
            self.assertTrue((library/"new folder").is_dir())
            self.assertFalse((self.root/"outside").exists())
            with patch("builtins.input", side_effect=["3", "1", "1", "3", "4", "2", "nested", "0", "0"]):
                builder.manage_assets()
        self.assertFalse((library/"new folder").exists())
        self.assertTrue((footage/"nested").is_dir())
        self.assertTrue(video.is_file())
        self.assertEqual(editing.manifest(library), [])

    def test_mac_transfer_commands(self):
        target = ("scp -P 2222", "editor@laptop")
        remote = self.root/"game play"/"my song.mp3"
        command = builder.upload_command(target, "~/Downloads/Jay's song.mp3", remote)
        self.assertEqual(shlex.split(command), ["scp", "-P", "2222", "$HOME/Downloads/Jay's song.mp3",
                                                 f"editor@laptop:{remote}"])
        folder = self.root/"exports with spaces"/"variant"
        folder.mkdir(parents=True)
        (folder/"video.mp4").touch()
        main.save(folder/"editing_config.json", dict(variant_id="variant", source_id="clip",
                                                     platform="tiktok", preset="color"))
        with patch("builtins.input", side_effect=["4", str(self.root), "1", "editor@laptop", "2222"]), \
                patch("sys.stdout", new_callable=io.StringIO) as log:
            builder.retrieve()
        command = log.getvalue().splitlines()[-1]
        self.assertIn("$HOME/Downloads", command)
        self.assertIn("clip-variant.mp4", command)
        self.assertIn(f"editor@laptop:{folder}/video.mp4", shlex.split(command))
        subprocess.run(["sh", "-n", "-c", command], check=True)

    def test_project_retrieval(self):
        folder = self.root/"projects"/"My story"/"renders"/"batch"/"variant"
        folder.mkdir(parents=True)
        (folder/"video.mp4").write_bytes(b"test")
        main.save(folder/"editing_config.json", dict(variant_id="variant", source_id="clip",
                                                     platform="youtube_shorts", preset="fit"))
        for answers in (["1","1"], ["2","1","1"]):
            with patch.object(builder.projects,"ROOT",self.root/"projects"), patch.object(builder,"ROOT",self.root), \
                    patch("builtins.input",side_effect=answers), patch.object(builder,"ssh_target",return_value=("scp","mac")), \
                    patch("sys.stdout",new_callable=io.StringIO) as log:
                builder.retrieve()
            self.assertIn("My story · YouTube Shorts",log.getvalue())
            self.assertIn(str(folder/"video.mp4"),log.getvalue())

    def test_upload_label_remove(self):
        folder = self.root/"Sound effects"
        folder.mkdir()
        main.save(self.root/"assets.json", [])
        staged = folder/".upload-test.wav"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=duration=1", staged], check=True)
        steps = ["~/Downloads/Big Hit.wav", "editor@laptop", "22", "1", "3", "", "impact", "0.15",
                 "Applause, rise_db", "0", "fixture", "demo", "1 3", "2", "1"]
        with patch("builtins.input", side_effect=steps), patch("sys.stdout", new_callable=io.StringIO), \
                patch("command_builder.uuid4") as uid:
            uid.return_value.hex = "test"
            builder.add_asset(self.root, folder, True)
        asset, = editing.manifest(self.root)
        self.assertEqual(asset["file"], "Sound effects/Big_Hit.wav")
        self.assertEqual(asset["events"], ["Applause", "rise_db"])
        self.assertEqual(len(editing.assets(self.root, RULES, "tiktok")), 1)
        self.assertFalse(staged.exists())
        path = self.root/asset["file"]
        main.save(self.root/"assets.json", [asset, dict(asset, id="other")])
        for confirm, count in [("0", 2), ("1", 1), ("1", 0)]:
            with patch("builtins.input", side_effect=["1", confirm]), patch("sys.stdout", new_callable=io.StringIO):
                builder.remove_asset(self.root, folder)
            self.assertEqual(len(editing.manifest(self.root)), count)
            self.assertEqual(path.exists(), bool(count))
