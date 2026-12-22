import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ai
import editing
import main
import media
import story
import style_editor
import styles
from test_editor import RULES, ROOT


class StoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(ai,"CONFIG",self.root/"ai.json"))
        self.args = style_editor.session(None)
        self.args.no_assets = True
        self.args.db = self.root/"test.sqlite"
        self.studio = style_editor.Studio(self.args,self.root,True)

    def draft(self,**options):
        settings = dict(arrangement="preview",repeat=1,preview_payoff=True,hook=1,editorial="mixed")
        settings.update(options)
        return self.studio.handle("/story",dict(index=0,settings=settings))["plan"]

    def check(self,plan):
        return self.studio.handle("/story",dict(index=0,plan=plan))["plan"]

    def test_duration_limits_allow_timeline_edits_before_validation(self):
        self.studio.profile.update(min_seconds=4,max_seconds=5)
        data=dict(index=0,settings=dict(arrangement="manual"))
        response=self.studio.handle("/draft",data)
        self.assertIn("campaign requires 4–5s",response["duration_warning"])
        plan=response["plan"]
        self.assertEqual(len(plan["segments"]),1)
        with self.assertRaisesRegex(ValueError,"Clip outside duration limits"):
            self.check(plan)
        plan["segments"][0]["end"]=plan["segments"][0]["start"]+5
        self.assertEqual(self.check(plan)["duration"],5)

    def test_occurrences_and_conflicts(self):
        plan = self.draft()
        segments = plan["segments"]
        self.assertEqual([x["role"] for x in segments],["hook","context","payoff"])
        self.assertEqual(segments[0]["start"],segments[-1]["start"])
        self.assertEqual(segments[1]["output_start"],1)
        self.assertEqual(plan["duration"],7)
        self.assertTrue(all(not line["words"] for line in plan["dialogue"]))
        plan["editorial"] = [dict(purpose="hook",start=0,end=1,text="Look closer")]
        plan=self.check(plan)
        self.assertEqual(plan,self.check(copy.deepcopy(plan)))
        plan["segments"].reverse()
        with self.assertRaisesRegex(ValueError,"Cuts changed"):
            self.check(plan)
        plan.pop("mapping")
        plan["segments"][0]["end"] = 100
        with self.assertRaisesRegex(ValueError,"inside"):
            self.check(plan)

    def test_dialogue_follows_reordered_occurrences(self):
        plan = self.draft()
        first = plan["dialogue"][0]
        plan["overrides"][first["key"]] = {"text": "Corrected"}
        plan["segments"].reverse()
        result = self.check(plan)
        starts = {s["id"]: s["output_start"] for s in result["segments"]}
        moved = next(g for g in result["dialogue"] if g["key"] == first["key"])
        self.assertEqual(moved["text"], "Corrected")
        self.assertGreater(starts[first["segment"]], 0)
        self.assertAlmostEqual(moved["start"], first["start"] + starts[first["segment"]])
        self.assertEqual(result["dialogue"][0]["segment"], result["segments"][0]["id"])

    def test_captions_and_preview(self):
        plan = self.draft()
        key = plan["dialogue"][0]["key"]
        plan["overrides"][key] = dict(text="Corrected\nline",colors={"0":"negative"})
        plan["editorial"] = [dict(purpose="hook",start=0,end=1,text="Look closer",caption_y=68)]
        with self.assertRaisesRegex(ValueError,"Move commentary"):
            self.check(plan)
        plan["editorial"][0]["caption_y"] = 24
        plan = self.check(plan)
        self.assertEqual(plan["dialogue"][0]["precision"],"manual")
        self.assertEqual(plan["dialogue"][-1]["text"],"One frame at a time")
        path = self.root/"preview.mp4"
        path.write_bytes(self.studio.handle("/movie",dict(index=0,plan=plan)))
        self.assertAlmostEqual(float(media.probe(path)["format"]["duration"]),7,delta=.06)
        self.assertFalse(self.args.db.exists())

    @patch.dict(os.environ,KEYFRAME_MODEL="fixture")
    @patch("ai.HTTPConnection")
    def test_model_and_locks(self,connection):
        plan = self.draft(semantic=True)
        response = connection.return_value.getresponse.return_value
        response.status = 200
        def answer(**fields):
            response.read.return_value = json.dumps(dict(message=dict(content=json.dumps(fields))))
        answer(reason="Review",emphasis=[dict(line=0,colors={"0":"important"})],
               editorial=[dict(text="Watch",start=0,end=1,purpose="hook")])
        result = self.studio.handle("/suggest",dict(plan=plan,index=0,destination=ai.status(ai.load())))["plan"]
        self.assertEqual(result["dialogue"][0]["colors"],{"0":"important"})
        result["editorial"][0]["locked"]=True
        answer(reason="Rewrite",text="Changed")
        with self.assertRaisesRegex(ValueError,"Locked"):
            self.studio.handle("/suggest",dict(plan=result,index=0,destination=ai.status(ai.load()),card=0))
        result["settings"]["arrangement"]="AI"
        result["overrides"]={}
        result["editorial"]=[]
        answer(reason="Bad cut",segments=[dict(start=-3,end=6)])
        with self.assertRaises(ValueError):
            self.studio.handle("/suggest",dict(plan=result,index=0,destination=ai.status(ai.load())))

    def test_parts(self):
        path = self.root/"words.jsonl"
        path.write_text(json.dumps(dict(words=[dict(start=1,end=2,word="Won")]))+"\n")
        self.assertEqual(next(editing.cues(path,details=True))[3],"word")
        data = dict(rows={},fallback=[dict(text="Won",start=1,end=2,precision="word",repeated=True)],
                    highlight={})
        groups,_ = story.speech(data,[dict(id="x",start=1,end=2,output_start=3,output_end=4)],
                                styles.validate(dict(semantic=True)))
        self.assertEqual(groups[0]["colors"],{"0":"important"})
        self.assertEqual(groups[0]["words"],[[0,3,4]])


@unittest.skipUnless(os.getenv("KFE_REVIEW"),"Set KFE_REVIEW, KFE_LEGACY and KFE_INPUT for real reports")
class UpstreamTests(unittest.TestCase):
    def test_real_reports(self):
        review = Path(os.environ["KFE_REVIEW"])
        legacy = Path(os.environ["KFE_LEGACY"])
        source = Path(os.environ["KFE_INPUT"])
        old = editing.load_report(legacy)
        new = editing.load_report(review)
        self.assertNotIn("narrative",old)
        self.assertEqual([(x["id"],x["rank"],x["peak"]) for x in old["highlights"]],
                         [(x["id"],x["rank"],x["peak"]) for x in new["highlights"]])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            moved = folder/"moved.html"
            moved.write_bytes(review.read_bytes())
            companion = folder/"other.json"
            companion.write_bytes(review.with_suffix(".json").read_bytes())
            extra = next(iter(editing.extras(new)))
            _,_,report,clips,_,timed = editing.inputs(source,moved,[1,extra],companion)
            for clip in clips:
                data = story.evidence(report,clip,timed)
                self.assertEqual(data["candidate"]["anchor"],clip["peak"])
                self.assertEqual(data["candidate"]["rank"],clip["rank"])
            self.assertEqual(data["candidate"]["id"],extra)
            self.assertTrue(data["rows"])
            args = main.argument_parser().parse_args(["--db",str(folder/"history.sqlite"),"edit",
                "--analysis",str(moved),"--analysis-json",str(companion),"--input",str(source),
                "--campaign",str(ROOT/"examples/campaign.json"),"--platform","youtube_shorts",
                "--no-assets","--ranks",extra,"--draft",str(folder/"draft.json")])
            plan = main.prepare(args)[1][0][1]["story"]
            self.assertTrue(plan["dialogue"])
            main.save(args.draft,plan)
            args.plan,args.draft=args.draft,None
            self.assertEqual(main.prepare(args)[1][0][1]["story"],plan)
            new["narrative"]["candidates"][0]["anchor"]+=1
            main.save(companion,new)
            for entry in (moved,companion):
                with self.assertWarns(UserWarning):
                    self.assertNotIn("narrative",editing.load_report(entry,companion if entry==moved else None))
            new["narrative"] = None
            main.save(companion,new)
            with self.assertWarns(UserWarning):
                self.assertNotIn("narrative",editing.load_report(companion))
