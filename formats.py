"""Versioned components and explicit example approvals in the selected history."""
import json
from uuid import uuid4

import styles
import narrative
from editing import require

STORY = (set(styles.CONTROLS["Story"]) - {"music_mode","auto_assets","segment_accent","footage_categories"}) | {
    "editorial","comment_tone","purposes","frequency","characters","shortest","longest"}
COMPOSITION = set(styles.CONTROLS["Peak effect"]) | set(styles.CONTROLS["Audio"]) | {
    "music_mode","auto_assets","segment_accent","palette","semantic","evidence","highlights","active","active_color"}
FIELDS = {"story": STORY, "composition": COMPOSITION, "visual": styles.FIELDS.keys()-STORY-COMPOSITION}


def catalog(db):
    return {row["id"]:dict(json.loads(row["body"]), archived=bool(row["archived"]))
            for row in db.execute("SELECT * FROM formats ORDER BY rowid")}


def resolve(items, refs):
    require(refs.keys()==FIELDS.keys(),"Select one version of each component")
    settings = {}
    for kind,key in refs.items():
        require(key in items and items[key]["kind"]==kind, f"Missing {kind} version")
        settings.update(items[key]["settings"])
    return styles.validate(settings)


def story_defaults(cuts):
    """Capture pacing without storing source timestamps or dialogue."""
    settings = {"arrangement": "story"}
    if not cuts:
        return settings
    durations = {}
    for cut in cuts:
        length = cut["end"] - cut["start"]
        require(0 < length <= 86400, "Check segment duration")
        role = cut["role"]
        durations[role] = durations.get(role, 0) + length
    durations["target"] = sum(durations.values())
    for key in ("hook", "context", "payoff", "target"):
        if key in durations:
            low, high = styles.FIELDS[key][2:4]
            settings[key] = max(low, min(high, round(durations[key])))
    return settings


def save(db,data):
    items = catalog(db)
    name,kind = data["name"].strip(),data["kind"]
    require(name and len(name)<=80 and name.isprintable(),"Choose a format name")
    parent = data.get("parent")
    if parent:
        require(items[parent]["kind"]==kind,"Wrong parent type")
    family = items[parent]["family"] if parent and not data.get("duplicate") else uuid4().hex
    peers = [x for x in items.values() if x["family"]==family]
    version = len(peers)+1
    entry = dict(id=uuid4().hex, family=family,version=version,parent=parent,name=name,kind=kind,
                 notes=data.get("notes",""),instructions=data.get("instructions",""),target=data.get("target",{}))
    if kind=="story":
        entry["principles"]=data.get("principles",{})
    if kind=="combined":
        entry["refs"]=data["refs"]
        entry["settings"]=resolve(items,entry["refs"])
    else:
        settings = (story_defaults(data.get("cuts")) if kind == "story" and "settings" not in data
                    else data["settings"])
        s = styles.validate(settings)
        entry["settings"]={k:s[k] for k in FIELDS[kind]}
    if kind=="composition":
        entry["rules"]=data.get("rules",[])
    db.execute("INSERT INTO formats VALUES (?,?,?,0)",(entry["id"],family+"@"+str(version),json.dumps(entry)))
    return entry


def bind(plan,items,refs):
    """Embed immutable versions so the downloaded plan can move without its database."""
    snapshots = {}
    for kind,key in refs.items():
        if not key:
            continue
        require(items[key]["kind"]==kind,"Wrong component type")
        snapshots[kind]={k:v for k,v in items[key].items() if k!="archived"}
    if "combined" in snapshots:
        require(all(refs.get(k)==v for k,v in snapshots["combined"]["refs"].items()),
                "Components changed. Save a new combined version or clear the combination")
    if "combined" in snapshots:
        require({k:v for k,v in snapshots.items() if k!="combined"}.keys()==FIELDS.keys(),"Missing components")
        require(resolve(items,snapshots["combined"]["refs"])==snapshots["combined"]["settings"],"Combination mismatch")
    plan["formats"]=snapshots
    plan["differences"]={k:plan["settings"][k] for kind,item in snapshots.items() if kind!="combined"
                          for k,v in item["settings"].items() if plan["settings"][k]!=v}


def examples(db):
    return [dict(json.loads(row["body"]),id=row["id"],format=row["format"],active=bool(row["active"]))
            for row in db.execute("SELECT * FROM examples ORDER BY rowid DESC")]


def approve(db,plan,context,video,data):
    kind=data["stage"]
    require(kind in ("story","composition","visual"),"Select an example type")
    key=plan.get("formats",{}).get(kind,{}).get("id")
    require(key in catalog(db),f"Save or select a {kind} format first")
    if kind=="composition" and data.get("active") and not data.get("independent"):
        require("story" in plan["formats"] and "visual" in plan["formats"] and plan.get("approved_story"),"Approve the story and choose a visual format")
    entry=dict(kind=kind,context=context,video=str(video),plan=plan,notes=data.get("notes",""),
               evaluation=data.get("evaluation",""),focus=data.get("focus",[]),state=data.get("state","approved" if data.get("active") else "draft"))
    if data.get("replace"):
        cursor=db.execute("UPDATE examples SET format=?, body=?, active=? WHERE id=? AND format=?",
                          (key,json.dumps(entry),int(data.get("active") is True),data["replace"],key))
        require(cursor.rowcount==1,"Example no longer matches this version")
        return
    db.execute("INSERT INTO examples VALUES (?,?,?,?)",
               (uuid4().hex,key,json.dumps(entry),int(data.get("active") is True)))


def guidance(db,key,settings,context=None):
    if catalog(db).get(key,{}).get("archived",True):
        return []
    matches=[e for e in examples(db) if e["active"] and e["format"]==key]
    matches.sort(key=lambda e:narrative.relevance(e,settings,context),reverse=True)
    result=[]
    for e in matches[:3]:
        p=e["plan"]
        sample=dict(notes=e["notes"],segments=p["segments"],editorial=p["editorial"],
                    transcript=" ".join(g["text"] for g in p["dialogue"])[:1200])
        focus=e.get("focus",[])
        if e["kind"]=="story" and focus:
            sample["focus"]=focus
            if "arrangement" not in focus:
                sample["segments"]=[x for x in p["segments"] if x["role"] in focus]
            if "commentary" not in focus:
                sample["editorial"]=[x for x in p["editorial"] if ("persistent" in focus and x.get("timing")=="entire")
                                     or ("emoji" in focus and any(ord(t)>65535 for t in x["text"]))]
        if e["kind"]=="visual":
            sample=dict(notes=e["notes"],settings={k:p["settings"][k] for k in FIELDS["visual"]})
        if e["kind"]=="composition":
            sample.update(events=p.get("events",[]),emphasis=[(g["text"],g["colors"]) for g in p["dialogue"] if g["colors"]],
                          cues=p["cues"])
        result.append(sample)
    return result


def restore(db,backup):
    """Merge a local export. Never overwrite a version with a different snapshot."""
    current=catalog(db)
    for key,item in backup["items"].items():
        require(key==item["id"] and item["kind"] in (*FIELDS,"combined"),"Bad version identity")
        if key in current:
            require(current[key]==item,"Version already exists with different data")
            continue
        settings=item["settings"]
        if item["kind"]=="combined":
            require(resolve(current,item["refs"])==settings,"Combined versions do not match")
        else:
            require(settings.keys()==FIELDS[item["kind"]],"Incomplete component")
            styles.validate(settings)
        archived=item.pop("archived")
        db.execute("INSERT INTO formats VALUES (?,?,?,?)",(key,item["family"]+"@"+str(item["version"]),json.dumps(item),int(archived)))
        current[key]=item
    for example in backup["examples"]:
        key,ref,active=example.pop("id"),example.pop("format"),example.pop("active")
        require(current[ref]["kind"]==example["kind"],"Example type mismatch")
        db.execute("INSERT OR IGNORE INTO examples VALUES (?,?,?,?)",(key,ref,json.dumps(example),int(active)))


def migrate(db):
    """Recover exact local snapshots, leaving original rows and unrecognized presets untouched."""
    from pathlib import Path
    counts=dict(plans=0,components=0,unavailable=0)
    mapping={}
    for row in db.execute("SELECT * FROM variants LEFT JOIN plans USING(variant_id) WHERE body IS NULL"):
        try:
            cfg=json.loads((Path(row["path"])/"editing_config.json").read_text())
            require(all(cfg[k]==row[k] for k in ("variant_id","source_id","preset","platform")),"Unmatched export")
        except (OSError,ValueError,KeyError,TypeError):
            counts["unavailable"]+=1
            continue
        style=cfg.get("style")
        if style and styles.revision(style)==row["preset"]:
            if row["preset"] not in mapping:
                mapping[row["preset"]]={}
                for kind in FIELDS:
                    entry=save(db,dict(name=style["name"],kind=kind,settings=style["settings"],
                                       notes="Imported from "+row["preset"]))
                    mapping[row["preset"]][kind]=entry
                    counts["components"]+=1
            cfg["legacy_components"]=mapping[row["preset"]]
        db.execute("INSERT INTO plans VALUES (?,?)",(row["variant_id"],json.dumps(cfg)))
        counts["plans"]+=1
    return counts
