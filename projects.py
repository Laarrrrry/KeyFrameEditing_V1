"""One portable shared plan plus the inputs needed to resume it."""
from argparse import Namespace
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import time
from uuid import uuid4

import formats
import learning
import main
from editing import require

ROOT=Path(os.environ.get("KEYFRAME_PROJECTS",Path(__file__).parent/"projects")).expanduser().resolve()
PATHS=("analysis","analysis_json","input","campaign","assets","db")


def folder(name):
    require(isinstance(name,str) and re.fullmatch(r"[\w -]{1,120}",name),"Invalid project name")
    path=ROOT/name
    require(not path.is_symlink(),"Invalid project location")
    return path


def read(name):
    return json.loads((folder(name)/"project.json").read_text())


def summary(record):
    return {k:v for k,v in record.items() if k not in ("plan","inputs")}


def recent():
    items=[]
    for path in ROOT.glob("*/project.json"):
        try:
            items.append(summary(read(path.parent.name)))
        except (OSError,ValueError,KeyError):
            continue
    return sorted(items,key=lambda x:x["modified"],reverse=True)


def arguments(record,relink=None):
    opts=dict(record["inputs"])
    for k in PATHS:
        if k in ("analysis","analysis_json","input") and (relink or {}).get(k):
            opts[k]=relink[k]
        if opts.get(k):
            opts[k]=(ROOT/opts[k]).resolve()
    return Namespace(**opts,workspace=record["stage"],command="edit",output=folder(record["name"])/"renders",
                     plan=None,draft=None,style=None,split=None)


@contextmanager
def locked():
    ROOT.mkdir(exist_ok=True,parents=True)
    with (ROOT/".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        yield


def save(studio,data):
    with locked():
        return write(studio,data)


def update_output(record,**changes):
    # A long-running preview must never overwrite edits saved by another session.
    with locked():
        if not folder(record["name"]).is_dir():
            return
        latest=read(record["name"])
        if latest["revision"]==record["revision"]:
            latest.update(changes)
            store(latest)
            record.update(changes)


def write(studio,data):
    plan=data["plan"]
    context=studio.contexts[data["index"]]
    require(plan["identity"]==studio.identity(context),"Wrong candidate or campaign")
    stage=data["stage"]
    require(stage in formats.FIELDS,"Unknown studio")
    old=data.get("previous")
    name=re.sub(r"[^\w -]+","_",data["name"]).strip()[:108]
    require(name,"Enter a project name")
    if old:
        current=read(old)
        require(current["revision"]==data["revision"],"Project changed. Reopen it or Save As.")
    if old!=name:
        base=name
        n=2
        while folder(name).exists():
            name=f"{base} {n}"
            n+=1
    args=studio.args
    inputs={k:os.path.relpath(getattr(args,k).resolve(),ROOT) if getattr(args,k) else None for k in PATHS}
    inputs.update(ranks=[plan["rank"] or plan["candidate"]],platform=args.platform,target_country=args.target_country,
                  account=args.account,no_assets=args.no_assets,seed=args.seed)
    refs=data["refs"]
    items={v["id"]:v for v in plan.get("formats",{}).values()}
    if refs:
        with closing(learning.connect(args.db)) as db:
            items.update(formats.catalog(db))
    formats.bind(plan,items,refs)
    record=dict(name=name,stage=stage,inputs=inputs,plan=plan,sample=studio.sample,source=context["video"],
                modified=datetime.now(timezone.utc).isoformat(timespec="seconds"),revision=uuid4().hex,
                preset=data.get("preset"),formats={k:v["name"]+" v"+str(v["version"]) for k,v in plan["formats"].items()},
                status="Story approved" if plan.get("approved_story") else "Draft")
    record["approvals"]=data.get("approvals",{})
    if old and current["plan"]==plan:
        for key in ("preview","render","status"):
            if key in current:
                record[key]=current[key]
    if old and name!=old:
        if record.get("render"):
            record["render"]=str(folder(name)/Path(record["render"]).relative_to(folder(old)))
        folder(old).rename(folder(name))
    folder(name).mkdir(exist_ok=True)
    store(record)
    studio.project=record
    return summary(record)


def store(record):
    path=folder(record["name"])/"project.json"
    tmp=path.with_suffix("."+uuid4().hex)
    tmp.write_text(json.dumps(record,ensure_ascii=False,allow_nan=False,indent=2))
    tmp.replace(path)
    # Optional per-launch receipt. Standalone sessions only write their native project.
    if directory := os.environ.get("KEYFRAME_SAVE_RECEIPTS"):
        try:
            receipt = Path(directory) / (str(time.time_ns()) + "-" + uuid4().hex)
            receipt.write_text(json.dumps(dict(path=str(path), record=record)))
            receipt.rename(receipt.with_suffix(".json"))
        except OSError as error:
            import warnings
            warnings.warn(f"Could not report saved project: {error}")


def export(studio,data):
    record=read(data["name"])
    require(record["revision"]==data["revision"] and not record["sample"],"Save a real source project first")
    args=arguments(record)
    args.plan=folder(record["name"])/"render-plan.json"
    main.save(args.plan,record["plan"])
    experiments,jobs=main.prepare(args)
    with closing(learning.connect(args.db)) as db:
        started=time.monotonic()
        def report(seconds,total,path):
            elapsed=time.monotonic()-started
            studio.progress=dict(phase="Final render",percent=round(100*seconds/total),
                                 elapsed=round(elapsed),remaining=round(elapsed*(total/seconds-1)) if seconds else None,
                                 location=str(path))
        main.batch(db,experiments,jobs,started,report)
    out=jobs[0][0]/jobs[0][1]["variant_id"]/"video.mp4"
    update_output(record,render=str(out),status="Rendered")
    return str(out)
