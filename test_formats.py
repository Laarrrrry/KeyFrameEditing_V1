import copy
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import formats
import insights
import learning
import media
import style_editor
from test_editor import RULES


class Formats(unittest.TestCase):
    def setUp(self):
        self.db=self.enterContext(closing(learning.connect(":memory:")))

    def test_name_only_story_format(self):
        first=formats.save(self.db,dict(kind="story",name="Highlights"))
        self.assertEqual(first["settings"]["arrangement"],"story")
        cuts=[dict(role="hook",start=5,end=7),dict(role="context",start=0,end=5)]
        second=formats.save(self.db,dict(kind="story",name="Quick",cuts=cuts))
        self.assertEqual(second["settings"]["target"],7)
        self.assertEqual(second["settings"]["hook"],2)
        self.assertEqual(second["settings"]["context"],5)
        self.assertNotIn("cuts",second)
        self.assertEqual(formats.catalog(self.db)[first["id"]]["settings"],first["settings"])

    def test_versioning(self):
        db=self.db
        refs={k:formats.save(db,dict(name=k,kind=k,settings={}))["id"] for k in formats.FIELDS}
        first=formats.save(db,dict(name="Series",kind="combined",refs=refs.copy()))
        refs["visual"]=formats.save(db,dict(kind="visual",name="New",parent=refs["visual"],settings=dict(zoom=170)))["id"]
        second=formats.save(db,dict(name="Series",kind="combined",refs=refs,parent=first["id"]))
        self.assertEqual(second["version"],2)
        self.assertEqual(first["settings"]["zoom"],100)
        self.assertEqual(second["settings"]["zoom"],170)
        with closing(learning.connect(":memory:")) as other:
            formats.restore(other,dict(items=formats.catalog(db),examples=[]))
            self.assertEqual(formats.catalog(db),formats.catalog(other))
        with self.assertRaises(ValueError):
            formats.bind(dict(settings={}),formats.catalog(db),dict(refs,combined=first["id"]))

    def test_analytics(self):
        db=self.db
        p=dict(segments=[dict(role="hook",output_start=0,output_end=3)])
        cfg=dict(variant_id="a",source_id="source",preset="baseline",platform="tiktok",features={},
                 target_country="CA",story=p)
        learning.register(db,RULES,cfg,Path("."))
        row=dict(variant_id="a",video="post",published="2026-01-01",measured="2026-01-02",
                 period="24h",audience="overall",source="manual",views=0,retention="1=95 4=60")
        insights.ingest(db,dict(record=row))
        row.update(period="72h",measured="2026-01-04",views=50)
        insights.ingest(db,dict(csv=",".join(row)+"\n"+",".join(map(str,row.values()))))
        self.assertEqual(len(insights.compare(db,{})["summary"]),2)
        self.assertFalse(insights.compare(db,dict(filters=dict(audience="CA")))["summary"])
        result=insights.compare(db,dict(filters=dict(period="24h")))
        self.assertEqual(result["summary"][0]["views"]["mean"],0)
        self.assertNotIn("completion_pct",result["summary"][0])
        self.assertEqual(result["rows"][0]["retention_events"][0][-1],["hook"])


class SharedPlan(unittest.TestCase):
    def test_previews_examples_and_anchors(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        args=style_editor.session(None)
        args.db=root/"history.sqlite"
        args.no_assets=True
        studio=style_editor.Studio(args,root,True)
        settings=dict(arrangement="preview",repeat=1,preview_payoff=True,hook=1)
        refs={kind:studio.handle("/format",dict(kind=kind,name=kind,settings=settings))["id"]
              for kind in formats.FIELDS}
        plan=studio.handle("/story",dict(index=0,settings=settings,refs=refs))["plan"]
        group=next(x for x in plan["dialogue"] if x["segment"]=="payoff")
        token=group["tokens"][0]
        self.assertNotEqual(token["id"],plan["dialogue"][0]["tokens"][0]["id"])
        self.assertEqual(token["precision"],"phrase")
        plan["events"]=[dict(action=k,ref=token["id"],level=15,duration=.4) for k in ("focus","zoom","accent")]
        data=dict(index=0,plan=plan,refs=refs,active=True,stage="story")
        plan=studio.handle("/approve",data)["plan"]
        self.assertAlmostEqual(plan["events"][0]["at"],token["start"])
        data.update(stage="composition",plan=plan)
        studio.handle("/approve",data)
        with closing(learning.connect(args.db)) as db:
            self.assertEqual(len(formats.guidance(db,refs["composition"],plan["settings"])),1)
        for route in ("/audio","/region","/quality"):
            path=root/(route[1:]+".mp4")
            path.write_bytes(studio.handle(route,dict(data,at=2)))
            streams=media.probe(path)["streams"]
            self.assertEqual(len(streams),1 if route=="/audio" else 2)
            self.assertAlmostEqual(float(streams[0]["duration"]),5 if route=="/region" else 7,delta=.09)
        moved=copy.deepcopy(plan)
        moved["editorial"]=[dict(text="Earlier",start=1,end=2,segment="context",purpose="transition")]
        moved["settings"]["editorial"]="mixed"
        studio.handle("/story",dict(index=0,plan=moved))
        moved["segments"][0],moved["segments"][1]=moved["segments"][1],moved["segments"][0]
        moved=studio.handle("/story",dict(index=0,plan=moved))["plan"]
        self.assertAlmostEqual(moved["editorial"][0]["start"],0)
        self.assertNotIn("approved_story",moved)
        with patch("ai.load",return_value={"enabled":True}),patch("ai.status",return_value={}),patch("ai.ask") as ask:
            ask.return_value={"reason":"Test","events":[dict(ref="role/context",level=20,duration=.3,edge="start",offset=0,action="zoom")]}
            proposal=studio.handle("/suggest",dict(data,destination={},plan=copy.deepcopy(plan)))["plan"]
            self.assertEqual(len(proposal["events"]),4)
            self.assertTrue(ask.call_args.args[2]["examples"])
        plan["events"][0]["ref"]="missing"
        with self.assertRaisesRegex(ValueError,"anchor"):
            studio.handle("/story",data)

    def test_advisor_no_changes(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        studio=object.__new__(style_editor.Studio)
        studio.args=style_editor.session(None)
        studio.args.db=root/"analytics.sqlite"
        with closing(learning.connect(studio.args.db)) as db:
            learning.register(db,RULES,dict(variant_id="a",source_id="s",preset="legacy",platform="tiktok",
                              target_country="CA",features={}),root)
            with db:
                insights.ingest(db,dict(record=dict(variant_id="a",video="post",published="2026-01-01",
                    measured="2026-01-02",period="24h",audience="overall",source="manual",views=72)))
        with patch("ai.load",return_value={"enabled":True}),patch("ai.status",return_value={}),patch("ai.ask") as ask:
            before=studio.handle("/library",{})
            ask.assert_not_called()
            studio.handle("/advise",dict(question="Compare",destination={}))
            self.assertEqual(ask.call_args.args[2]["evidence"]["records"][0]["views"],72)
            self.assertEqual(before,studio.handle("/library",{}))
