"""Append-only publication measurements. Keep audience slices and windows separate."""
import csv
import io
import json
from datetime import datetime
from statistics import mean, median

from editing import require, number

METRICS = "views impressions watch_seconds viewed_pct completion_pct likes comments shares saves followers engagement_pct audience_pct revenue".split()
FIELDS = "variant_id video published measured period audience source definition category creator observed_country demographics traffic retention notes".split()


def ingest(db, data):
    rows = list(csv.DictReader(io.StringIO(data["csv"]))) if data.get("csv") else [data["record"]]
    require(rows,"No records")
    for raw in rows:
        row={k:v for k,v in raw.items() if v!="" and v is not None}
        require(row.keys()<=set(FIELDS+METRICS),"Unknown analytics column")
        key=row["variant_id"]
        variant=db.execute("SELECT platform FROM variants WHERE variant_id=?",(key,)).fetchone()
        require(variant and all(row.get(k) for k in FIELDS[:7]),"Choose a render and enter video, dates, period, audience scope and source")
        require(datetime.fromisoformat(row["published"])<=datetime.fromisoformat(row["measured"]),"Measurement before publication")
        for k in METRICS:
            if k in row:
                row[k]=float(row[k])
                require(number(row[k]) and (k not in ("completion_pct","audience_pct") or row[k]<=100),k)
        if "retention" in row:
            points=[list(map(float,p.split("="))) for p in row["retention"].split()]
            require(all(len(p)==2 and all(map(number,p)) for p in points),"Use seconds=percent pairs")
            row["retention"]=sorted(points)
        for prior in db.execute("SELECT m.*,v.platform FROM metrics m JOIN variants v USING(variant_id) WHERE variant_id=? OR video=?",(key,row["video"])):
            if variant["platform"]==prior["platform"]:
                require(prior["variant_id"]==key and prior["video"]==row["video"] and
                        json.loads(prior["body"])["published"]==row["published"],"Publication already linked")
        db.execute("INSERT INTO metrics VALUES (?,?,?,?,?,?)",
                   (key,row["video"],row["measured"],row["period"],row["audience"],json.dumps(row)))
    return len(rows)


def records(db):
    renders={}
    for v in db.execute("SELECT * FROM variants LEFT JOIN plans USING(variant_id)"):
        cfg=json.loads(v["body"] or "{}")
        p=cfg.get("story",{})
        info=json.loads(v["features"])
        s=p.get("settings",{})
        refs={k:f"{x['name']} v{x['version']} · {x['id']}" for k,x in p.get("formats",cfg.get("legacy_components",{})).items()}
        spans=[(x["output_start"],x["output_end"],x["role"]) for x in p.get("segments",[])]
        spans.extend((x["start"],x["end"],x["text"]) for x in p.get("editorial",[]) if not x.get("disabled"))
        spans.extend((x["at"],x["until"],x["action"]) for x in p.get("events",[]))
        renders[v["variant_id"]]=dict(variant_id=v["variant_id"],source_id=v["source_id"],platform=v["platform"],
            country=v["country"],target=s.get("audience"),category=s.get("category"),creator=info.get("creator"),
            seconds=cfg.get("duration"),candidate=cfg.get("candidate_id",p.get("candidate")),
            overrides=p.get("override_notes",""),timeline=spans,**({"combined":"Unassigned · "+v["preset"]}|refs))
    rows=[json.loads(r[0]) for r in db.execute("SELECT body FROM metrics")]
    for r in db.execute("SELECT * FROM feedback"):
        old=json.loads(r["data"])
        rows.append(dict(variant_id=r["variant_id"],video=r["video_id"],published=r["published"],
                         measured=r["measured"],period="legacy "+str(datetime.fromisoformat(r["measured"])-datetime.fromisoformat(r["published"])),
                         source="feedback",audience="overall",views=old.get("views"),revenue=old.get("actual_payout"),
                         geography=old.get("country_percentages")))
    return renders,[renders[r["variant_id"]]|r for r in rows]


def compare(db,query):
    renders,all_rows=records(db)
    latest={}
    for row in all_rows:
        if any(value and str(row.get(k,"")).casefold()!=value.casefold() for k,value in query.get("filters",{}).items()):
            continue
        if not query.get("since","")<=row["published"][:10]<=(query.get("through") or "9999"):
            continue
        if any(query.get(k) and (row["seconds"] is None or sign*(row["seconds"]-float(query[k]))<0)
               for k,sign in (("minimum",1),("maximum",-1))):
            continue
        key=tuple(row.get(k) for k in ("platform","video","period","audience","source","definition","observed_country"))
        if key not in latest or datetime.fromisoformat(row["measured"]).timestamp()>datetime.fromisoformat(latest[key]["measured"]).timestamp():
            latest[key]=row
    groups={}
    for row in latest.values():
        key=tuple(row.get(k) for k in (query.get("group","combined"),"platform","period","audience","source","definition","observed_country"))
        groups.setdefault(key,[]).append(row)
        row["retention_events"]=[(t,p,[name for a,b,name in row["timeline"] if a<=t<b]) for t,p in row.get("retention",[])]
    summaries=[]
    for key,rows in groups.items():
        summary=dict(group=key,videos=len(rows))
        for k in METRICS:
            values=[r[k] for r in rows if number(r.get(k))]
            if values:
                summary[k]=dict(n=len(values),mean=round(mean(values),3),median=median(values))
        summaries.append(summary)
    return dict(summary=summaries,rows=list(latest.values()),renders=list(renders.values()),history=all_rows)
