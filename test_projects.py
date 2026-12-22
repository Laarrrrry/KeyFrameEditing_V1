import os
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import formats
import learning
import media
import projects
import style_editor


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(projects, "ROOT", self.root/"projects"))
        self.args = style_editor.session(None)
        self.args.db = self.root/"test.sqlite"
        self.args.no_assets = True

    def setup_story(self, real=False):
        if real:
            self.args.analysis = Path(os.environ["KFE_REVIEW"]).resolve()
            self.args.input = Path(os.environ["KFE_INPUT"]).resolve()
            self.args.ranks = [1]
        self.studio = style_editor.Studio(self.args,self.root,not real)
        self.call = self.studio.handle
        settings = dict(arrangement="preview",repeat=1,preview_payoff=True,hook=1,editorial="manual")
        plan = self.call("/story",dict(index=0,settings=settings))["plan"]
        plan["editorial"] = [dict(text="Hello 💀😂",purpose="hook",timing="entire"),
                             dict(text="🔥",timing="segment",segment="hook",caption_y=15,purpose="hook")]
        self.data = dict(index=0,plan=plan,stage="story",name="A good story",refs={})
        return self.call("/story",self.data)["plan"]

    def test_labels_and_recovery(self):
        p=self.setup_story()
        p["segments"][0]["end"]-=.2
        p["editorial"].append(dict(text="👀",timing="event",anchor="segment/payoff",length=.3,
                                   caption_y=42,purpose="hook"))
        self.call("/story",self.data)
        self.assertEqual(p["editorial"][0]["end"],p["duration"])
        self.assertEqual(p["editorial"][1]["end"],.8)
        self.assertEqual(p["editorial"][2]["start"],p["segments"][-1]["output_start"])
        p["segments"].pop(0)
        with self.assertRaisesRegex(ValueError,"Missing label segment"):
            self.call("/story",self.data)
        saved=self.call("/save-project",self.data)
        self.assertNotEqual(self.call("/save-project",self.data)["name"],saved["name"])
        self.call("/open-project",saved)
        self.assertEqual(self.studio.project["plan"]["segments"],p["segments"])
        with self.assertRaisesRegex(ValueError,"changed"):
            self.call("/save-project",dict(self.data,previous=saved["name"],revision="stale"))

    def test_ai_label_timing(self):
        p=self.setup_story()
        p["editorial"]=[]
        p["settings"]["editorial"]="mixed"
        answer=dict(reason="Headline",editorial=[dict(text="👀",timing="entire",purpose="hook")])
        with patch("ai.load",return_value={"enabled":True}), patch("ai.status",return_value={}), patch("ai.ask",return_value=answer):
            result=self.call("/suggest",dict(self.data,destination={}))["plan"]
        self.assertEqual(result["editorial"][0]["end"],p["duration"])

    def test_independent_examples(self):
        p=self.setup_story()
        for kind in formats.FIELDS:
            key=self.call("/format",dict(name="Idea",kind=kind,settings=p["settings"]))["id"]
            data=dict(self.data,stage=kind,refs={kind:key},independent=True,focus=["hook"])
            self.call("/example",dict(data,state="draft",active=False))
            with closing(learning.connect(self.args.db)) as db:
                self.assertFalse(formats.guidance(db,key,p["settings"]))
                self.call("/example",dict(data,state="approved",active=True))
                guide=formats.guidance(db,key,p["settings"])
                self.assertEqual(len(guide),1)
                if kind=="story":
                    self.assertEqual([x["role"] for x in guide[0]["segments"]],["hook"])
                    self.assertFalse(guide[0]["editorial"])
                self.call("/archive",dict(id=key,archive=True))
                self.assertFalse(formats.guidance(db,key,p["settings"]))

    @unittest.skipUnless(os.getenv("KFE_REVIEW"),"Needs real report")
    def test_real_export(self):
        p=self.setup_story(True)
        record=self.call("/save-project",dict(self.data,stage="visual"))
        self.call("/open-project",record)
        for route in ("quick","movie","quality"):
            path=self.root/(route+".mp4")
            path.write_bytes(self.call("/"+route,dict(self.data,at=0)))
            length=float(media.probe(path)["format"]["duration"])
            self.assertAlmostEqual(length,5 if route=="quick" else p["duration"],delta=.12)
        with patch.object(media,"render",side_effect=AssertionError("cache miss")):
            self.call("/quality",dict(self.data,at=0))
        final=Path(self.call("/final",record)["path"])
        self.assertTrue(final.is_file())
        self.assertEqual(self.call("/library",{})["examples"],[])
        for t in (.2,p["duration"]-.2):
            subprocess.run(["ffmpeg","-loglevel","error","-ss",str(t),"-i",str(final),"-frames:v","1",
                            "-vf","scale=270:480","-y",str(self.root/"frame.png")],check=True)
            from PIL import Image
            with Image.open(self.root/"frame.png") as im:
                pixels=im.convert("RGB").crop((100,110,200,155))
                self.assertTrue(any(r>180 and g>120 and b<100 for _,(r,g,b) in pixels.getcolors(5000)))
