import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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

    def test_policy(self):
        arms = ["baseline", "color"]
        ctx = dict(bias=1, peak="volume")
        self.assertEqual(learning.choose(self.db, RULES, arms, ctx, 5)[1], "random")
        for i in range(48):
            loud = i % 4 < 2
            self.add(str(i), str(i), arms[i%2], dict(ctx, peak="volume" if loud else "speech"))
            self.record(dict(ROW, variant_id=str(i), video_id=f"post{i}",
                             actual_payout=(20 if loud else 0) if i%2 else 8))
            if i == 11:
                self.assertEqual(learning.choose(self.db, RULES, arms, ctx, 5), ("color","mean net",12))
        self.add("copy", "0")
        self.record(dict(ROW, video_id="duplicate", variant_id="copy", actual_payout=10000,
                         published_at="2026-01-01T01:00Z", measured_at="2026-01-04T01:00Z"))
        with learning.connect(self.path) as reopened:
            self.assertEqual(learning.choose(reopened, RULES, arms, ctx, 5), ("color","contextual",48))
            self.assertEqual(learning.choose(reopened, RULES, arms, dict(ctx,peak="speech"), 5)[0], "baseline")
        reopened.close()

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
        subprocess.run([sys.executable,ROOT/"main.py","--db", self.path, "train","--input",folder,
             "--campaign","campaign.json","--platform","youtube_shorts",
             "--assets",self.root,"--split","gameplay_01"],cwd=self.root,check=True,stdout=subprocess.PIPE)
        self.assertEqual(original,media_path.read_bytes())
        configs = list(self.root.glob("output/*/*/editing_config.json"))
        self.assertEqual(len(configs),5)
        self.assertEqual(json.loads(configs[0].read_text())["target_country"], "ANY")
        self.assertEqual({json.loads(p.read_text())["preset"] for p in configs},
                         {"baseline","music/bed_01","sfx/hit_01","accent/Applause","gold"})
        self.assertEqual(len({p.parent.name for p in configs}),5)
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
        self.assertEqual(len(learning.status(self.db)),5)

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
