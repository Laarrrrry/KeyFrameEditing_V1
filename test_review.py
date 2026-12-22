import copy
import os
from pathlib import Path
import tempfile
import unittest

import formats
import media
import narrative
import style_editor


class Review(unittest.TestCase):
    def exercise(self,real):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        args=style_editor.session(None)
        args.db=root/"review.sqlite"
        args.no_assets=True
        if real:
            args.analysis=Path(os.environ["KFE_REVIEW"])
            args.input=Path(os.environ["KFE_INPUT"])
            args.ranks=[1,2]
        studio=style_editor.Studio(args,root,not real)
        handle=studio.handle
        context=studio.contexts[0]
        self.assertIsNone(handle("/review",dict(index=0))["match"]["id"])
        settings=dict(arrangement="preview",repeat=1,preview_payoff=True,hook=1,editorial="mixed")
        first=handle("/format",dict(name=context["highlight"]["peak_type"],kind="story",settings=settings))
        second=handle("/format",dict(name="Alternate",kind="story",settings=settings))
        original=handle("/library",{})["items"]
        guess=handle("/review",dict(index=0))["match"]
        self.assertEqual(guess["id"],first["id"])
        refs=dict(story=second["id"])
        data=dict(index=0,refs=refs,settings=settings)
        p=handle("/propose",data)["plan"]
        p["prediction"]=dict(proposal=narrative.snapshot(p),proposed_format=second["id"],suggested=guess["id"])
        hook,payoff=p["segments"][0],p["segments"][-1]
        self.assertNotEqual(hook["id"],payoff["id"])
        self.assertEqual(hook["start"],payoff["start"])
        hook["end"]-=.15
        p["editorial"]=[dict(text="Watch closely",purpose="hook",start=0,end=.6,segment=hook["id"])]
        data.update(plan=p,stage="story",complete=True,seconds=25,active=True)
        p=handle("/approve",data)["plan"]
        self.assertTrue(p["approved_story"])
        result=handle("/review",dict(index=int(real)))
        row=result["metrics"][second["id"]][0]
        self.assertFalse(row["classification accepted"])
        self.assertTrue(row["hook changed"] and row["commentary changed"])
        before=handle("/library",{})
        self.assertEqual(before["items"],original)
        new=handle("/propose",dict(index=int(real),refs=refs,settings=settings))["plan"]
        self.assertIn("1 matching",new["assessment"])
        self.assertEqual(before,handle("/library",{}))
        self.assertEqual(p,handle("/story",dict(index=0,plan=copy.deepcopy(p)))["plan"])
        for route in ("source","voice","audio","movie"):
            path=root/(route+".mp4")
            body=handle("/source",dict(index=0,at=context["highlight"]["start"],audio=route=="voice")) if route in ("source","voice") else handle("/"+route,data)
            path.write_bytes(body)
            meta=media.probe(path)
            self.assertEqual(len(meta["streams"]),1 if route in ("voice","audio") else 2)
            if route in ("audio","movie"):
                self.assertAlmostEqual(float(meta["format"]["duration"]),p["duration"],delta=.12)

    def test_review(self):
        self.exercise(False)

    @unittest.skipUnless(os.getenv("KFE_REVIEW"),"Requires an analysis report and extraction")
    def test_report(self):
        self.exercise(True)
