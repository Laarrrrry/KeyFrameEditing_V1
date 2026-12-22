"""Interactive front end for main.py. Presets contain only its CLI arguments."""
import getpass
import glob
import json
import os
import re
import socket
import shlex
import sqlite3
import subprocess
import sys
import warnings
from collections import Counter
from datetime import datetime
from contextlib import closing
from pathlib import Path
from uuid import uuid4

try:
    import ai
    import main
    import editing
    import learning
    import projects
    import style_editor
    import styles
except ImportError as error:
    sys.exit(f"{error}. Activate the project environment and install requirements.txt")

ROOT = Path(__file__).resolve().parent
PRIVATE = editing.DEFAULT_ASSETS.parent
LOCAL = ROOT / ".keyframe"
HISTORY = ROOT / "editing.sqlite"
PLATFORMS = {"tiktok": "TikTok", "instagram_reels": "Instagram Reels", "youtube_shorts": "YouTube Shorts"}


def menu(title, options, default=None, back="Back"):
    print(f"\n{title}")
    for i, label in enumerate(options, 1):
        print(f"[{i}] {label}")
    print(f"[0] {back}")
    while True:
        value = input(f"Selection [{default}] > " if default else "Selection > ").strip()
        if not value and default:
            return default
        if value.isdecimal() and int(value) <= len(options):
            return int(value)
        print("Choose a listed number.")


def ask(label, default="", optional=False):
    hint = "optional, - clears" if optional else "required"
    while True:
        value = input(f"{label} ({hint}, /back) [{default}] > ").strip() or str(default)
        if value == "/back":
            return None
        if optional and value == "-":
            return ""
        if value or optional:
            return value


def path_prompt(label, default=""):
    value = ask(label, default)
    if value is not None:
        if value[:1] in ("'", '"') and value[-1:] == value[:1]:
            value = value[1:-1]
        return Path(value).expanduser().resolve()


def pick_path(label, paths, default=None):
    paths = list(dict.fromkeys(p for p in paths if p and p.exists()))
    if default and default.exists() and default not in paths:
        paths.insert(0, default)
    i = menu(label, [*paths, "Enter custom path"], paths.index(default)+1 if default in paths else None)
    if i:
        return paths[i-1] if i <= len(paths) else path_prompt(label, default or "")


def campaigns():
    return [*sorted(PRIVATE.glob("*campaign*.json")), *sorted((PRIVATE/"campaigns").glob("*.json")),
            *sorted((ROOT/"campaigns").glob("*.json")), ROOT/"examples/campaign.json",
            *sorted((LOCAL/"campaigns").glob("*.json"))]


def campaign_copy(path, *, in_place=False):
    original = path.read_bytes()
    data = json.loads(original)
    title = f"Edit campaign · {path.name}" if in_place else "Campaign copy"
    keys = ["minimum_duration_seconds", "maximum_duration_seconds", "width", "required_captions",
            "allow_music", "allow_sound_effects", "prohibited_edits"]
    print("Keep the campaign's actual terms. Changed rules use separate learning history.")
    while True:
        i = menu(title, [*(f"{k} · {data.get(k, 'default')}" for k in keys),
                                   f"Target countries · {editing.target_country(data)}",
                                   "Save changes" if in_place else "Save new copy"])
        if not i:
            return
        try:
            if i == len(keys) + 1:
                eligible = ", ".join(data["eligible_countries"])
                answer = ask(f"Target countries (comma-separated from {eligible}, or ANY)",
                             editing.target_country(data))
                if answer is None:
                    continue
                targets = editing.target_country(data, answer.upper())
                if targets == "ANY":
                    data.pop("target_countries", None)
                else:
                    data["target_countries"] = targets.split(",")
                continue
            if i > len(keys):
                platforms = [p for p in data["allowed_platforms"] if p in PLATFORMS]
                editing.require(platforms, "No supported platform")
                for platform in platforms:
                    editing.campaign(data, platform, "ANY")
                if in_place:
                    temp = path.with_name(f".{uuid4().hex}.tmp")
                    try:
                        with temp.open("x") as stream:
                            temp.chmod(path.stat().st_mode & 0o777)
                            json.dump(data, stream, indent=2, allow_nan=False)
                            stream.write("\n")
                        editing.require(path.read_bytes() == original,
                                        "Campaign changed on disk. Reopen it before editing.")
                        temp.replace(path)
                    finally:
                        temp.unlink(missing_ok=True)
                    print(f"Saved changes to {path}")
                    return path
                name = ask("New campaign filename without extension")
                if not name:
                    continue
                editing.require(Path(name).name == name, "Use a filename without directories")
                dest = LOCAL/"campaigns"/f"{name}.json"
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("x") as stream:
                    json.dump(data, stream, indent=2, allow_nan=False)
                print(f"Saved {dest}")
                return dest
            key = keys[i-1]
            if key in editing.FLAGS:
                choice = menu(key, ["Yes", "No", "Campaign default"])
                if choice in (1, 2):
                    data[key] = choice == 1
                elif choice == 3:
                    data.pop(key, None)
            elif key == "prohibited_edits":
                blocked = set(data.get(key, []))
                effects = sorted(editing.EDITS)
                j = menu("Toggle a restriction", [f"{e} · {'blocked' if e in blocked else 'allowed'}" for e in effects])
                if j:
                    data[key] = sorted(blocked ^ {effects[j-1]})
            else:
                value = ask(key, data.get(key, ""), optional=True)
                if value == "":
                    data.pop(key, None)
                elif value:
                    data[key] = int(value) if key == "width" else float(value)
        except main.ERRORS as error:
            error_message(error)


def histories():
    return sorted({p for root in (ROOT, PRIVATE, ROOT/"output", PRIVATE/"history")
                   for ext in ("*.sqlite", "*.sqlite3", "*.db") for p in root.glob(ext)}
                  | set((ROOT/"output").glob("*/*.sqlite")))


def history(existing=False, new=False, current=None):
    if not new:
        paths = histories()
        default = current or HISTORY
        if not existing:
            i = menu("Editing history", [f"Use {default}", "Choose existing history", "Start new history"], 1)
            if i == 3:
                return history(new=True)
            if i != 2:
                return default if i else None
        path = pick_path("Existing SQLite history", paths, default)
        if path:
            with closing(learning.readonly(path)) as db:
                learning.status(db)
        return path
    path = path_prompt("New SQLite history", HISTORY if not HISTORY.exists() else "")
    editing.require(not path or not path.exists(), "File exists. Continue that history or choose a new filename")
    return path


def reports(directory):
    editing.require(directory.is_dir(), f"Directory not found: {directory}")
    matches = []
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.suffix.lower() in (".html", ".htm"):
            try:
                editing.review_data(path)
                matches.append(path)
            except (ValueError, OSError) as error:
                print(error)
    return matches


def select_report(previous=None):
    while True:
        i = menu("Keyframe analysis report", ["Enter HTML or JSON file path", "Browse a directory for HTML",
                                            *([f"Reuse {previous}"] if previous else [])],
                 3 if previous and os.environ.get("KEYFRAME_ANALYSIS") else None)
        if not i:
            return
        if i == 2:
            folder = path_prompt("Directory", PRIVATE/"reports" if (PRIVATE/"reports").is_dir() else Path.cwd())
            if not folder:
                continue
            path = pick_path("HTML reviews", reports(folder))
        else:
            path = previous if i == 3 else path_prompt("Analysis file")
        if not path:
            continue
        companion = None
        try:
            report = editing.load_report(path)
        except (ValueError, OSError) as error:
            if path.suffix.lower() not in (".html", ".htm"):
                raise
            editing.review_data(path)
            print(error)
            companion = path_prompt("Matching full analysis JSON (peak data)")
            if not companion:
                continue
            report = editing.load_report(path, companion)
        return dict(analysis=path, analysis_json=companion, input=editing.extraction(path)), report


def choose_ranks(report, current):
    clips = report["highlights"]
    print(f"{len(clips)} highlights for {report['video_id']}. Enter one or more ranks separated by spaces.")
    for c in clips[:10]:
        print(f"[{c['rank']}] {c['end']-c['start']:.2f}s  {c['peak_type']}  {' '.join(c.get('vibes', []))}")
    for key,c in editing.extras(report).items():
        print(f"[{key}] transcript at {c['anchor']}s")
    value = ask("Ranks or transcript IDs", " ".join(map(str, current)))
    if value:
        ranks = list(map(editing.selector, value.replace(",", " ").split()))
        editing.require(ranks and len(set(ranks)) == len(ranks) and set(ranks) <= {c["rank"] for c in clips} | editing.extras(report).keys(),
                        "Choose distinct ranks from this report")
        return ranks


def library(current=None):
    folders = [editing.DEFAULT_ASSETS, *sorted(PRIVATE.glob("*/assets.json"))]
    paths = [p.parent if p.name == "assets.json" else p for p in folders]
    return pick_path("Asset directory", [*paths, ROOT/"examples/assets"], current or editing.DEFAULT_ASSETS)


def rules(job):
    return json.loads(job["campaign"].read_text())


def select(job, key, previous=None):
    """Change one setting. Return False on Back, leaving the draft intact."""
    current = job.get(key)
    if key == "analysis":
        selected = select_report(current or previous)
        if not selected:
            return False
        fields, _ = selected
        if not fields["input"] and job.get("input"):
            fields["input"] = job["input"]
        job.update(fields)
        return True
    if key == "input":
        folder = job["analysis"].parent
        candidates = [p.parent for p in (folder/"extraction.json", *sorted(folder.glob("*/extraction.json")))
                      if p.is_file()]
        value = pick_path("Matching extraction directory", candidates, previous if os.environ.get("KEYFRAME_INPUT") and previous else current or previous)
        editing.require(not value or (value/"extraction.json").is_file(), "Choose the folder containing extraction.json")
    elif key == "campaign":
        paths = campaigns()
        value = pick_path("Campaign JSON", paths, current or paths[0])
        if value:
            data = json.loads(value.read_text())
            editing.require(isinstance(data, dict) and isinstance(data.get("allowed_platforms"), list)
                            and any(p in PLATFORMS for p in data["allowed_platforms"]), "No supported platforms")
    elif key == "save campaign copy":
        value = campaign_copy(job["campaign"])
        key = "campaign"
    elif key in ("platform", "target_country"):
        data = rules(job)
        choices = ([p for p in data["allowed_platforms"] if p in PLATFORMS] if key == "platform"
                   else list(dict.fromkeys([editing.target_country(data), "ANY", *data["eligible_countries"]])))
        i = menu(key.replace("_", " ").title(), [PLATFORMS.get(p, p) for p in choices],
                 choices.index(current)+1 if current in choices else 1)
        value = choices[i-1] if i else None
    elif key == "ranks":
        value = choose_ranks(editing.load_report(job["analysis"], job.get("analysis_json")), current)
    elif key == "db":
        value = history(existing=previous == "continue", new=previous == "new", current=current)
    elif key == "style":
        items = [s for s in styles.library() if s["enabled"]]
        names = [None, *(s["name"] for s in items)]
        labels = ["Baseline",
                  *(f"{s['name']} · v{s['version']} · {s['settings']['layout']}" for s in items)]
        if not items:
            print("Save and enable styles in the style editor first.")
            names, labels = names[:1], labels[:1]
        i = menu("Visual style", labels, names.index(current)+1 if current in names else 1)
        if not i:
            return False
        job["style"] = names[i-1]
        if job["style"] != current:
            if job["style"] and job.get("split"):
                print("Custom styles control split footage. Cleared the separate split selection.")
                job["split"] = None
        return True
    elif key == "assets":
        i = menu("Asset library",
                 ["Use sibling library", "Choose manifest directory", "Disable external assets"])
        if not i:
            return False
        value = library(current) if i == 2 else None
        if i == 2 and not value:
            return False
        job.update(assets=value, no_assets=i == 3, split=None)
        return True
    elif key == "split":
        editing.require(not job.get("no_assets"), "Enable an asset library first")
        folder = job.get("assets") or editing.DEFAULT_ASSETS
        data = rules(job)
        videos = [a for a in editing.manifest(folder) if a["kind"] == "footage"
                  and editing.permitted(a, data, job["platform"]) and (folder/a["file"]).is_file()]
        ids = [None, *(a["id"] for a in videos)]
        i = menu("Split footage", ["None", *(f"{a['id']} · {a['file']} · {a['license']}" for a in videos)],
                 ids.index(current)+1 if current in ids else 1)
        if not i:
            return False
        job["split"] = ids[i-1]
        return True
    elif key == "output":
        value = path_prompt("Output directory", current)
    elif key == "analysis_json":
        value = path_prompt("Matching analysis JSON", current or job["analysis"].with_suffix(".json"))
    else:
        value = ask("Random seed for repeatable choices" if key == "seed" else "Publishing account",
                    "" if current is None else current, optional=True)
        if value is not None:
            job[key] = int(value) if value and key == "seed" else value or None
            return True
    if value is None:
        return False
    if key == "campaign":
        job["target_country"] = editing.target_country(json.loads(value.read_text()))
    job[key] = value
    return True


def arguments(job):
    args = ["--db", str(job["db"]), job["command"]]
    for key, value in job.items():
        if key in ("db", "command") or value is None or value is False:
            continue
        flag = "--" + key.replace("_", "-")
        if value is True:
            args.append(flag)
        elif key == "ranks":
            args.extend([flag, *map(str, value)])
        else:
            args.append(f"{flag}={value}")
    return args


def command(args):
    return [sys.executable, str(ROOT/"main.py"), *args]


def save_preset(job, last=False):
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    if last:
        name = "last-" + job["command"]
    else:
        name = ask("Preset name")
        if not name:
            return
        editing.require(Path(name).name == name and not name.startswith(("last-", ".")), "Use a simple preset name")
    path = LOCAL / (name + ".args")
    if not last and path.exists() and menu(f"Replace {path.name}?", ["Replace"], back="Cancel") != 1:
        return
    temp = LOCAL / (uuid4().hex + ".tmp")
    temp.write_text(shlex.join(arguments(job)) + "\n")
    temp.replace(path)
    if directory := os.environ.get("KEYFRAME_SAVE_RECEIPTS"):
        try:
            snapshot = Path(directory) / (path.stem + "-" + uuid4().hex + ".args")
            tmp = snapshot.with_suffix(".tmp")
            tmp.write_bytes(path.read_bytes())
            tmp.replace(snapshot)
        except OSError as error:
            warnings.warn(f"Could not report saved preset: {error}")
    if not last:
        print(f"Saved {path}")


def load_preset(path):
    args = shlex.split(path.read_text())
    job = vars(main.argument_parser().parse_args(args))
    editing.require(job["command"]=="edit" and job["analysis"], "Expected an edit preset")
    job["input"] = job["input"] or editing.extraction(job["analysis"])
    if not any(arg.startswith("--seed") for arg in args):
        job["seed"] = None
    return job


def error_message(error):
    print(f"Missing field {error}" if isinstance(error, KeyError) else f"Check settings → {error}")


def modify(job):
    keys = ["analysis", "input", "campaign", "platform", "ranks"]
    keys += ["db", "assets", "split", "output", "style"]
    while True:
        advanced = ["target_country", "account", "seed", "save campaign copy"]
        if job["analysis"].suffix.lower() in (".html", ".htm"):
            advanced.append("analysis_json")
        i = menu("Modify settings", [*(f"{k.replace('_',' ')} · {job.get(k) or 'default'}" for k in keys),
                                     "Advanced"], back="Review")
        if not i:
            return
        try:
            if i > len(keys):
                j = menu("Advanced", advanced)
                if not j:
                    continue
                key = advanced[j-1]
            else:
                key = keys[i-1]
            select(job, key)
        except main.ERRORS as error:
            error_message(error)


def review(job):
    while True:
        args = arguments(job)
        print(f"\n{job['command'].upper()} · {PLATFORMS[job['platform']]} · {job['campaign'].name}")
        print(f"Report {job['analysis']}\nSource {job['input']}\nHistory {job['db']}")
        count = len(job["ranks"])
        look = f"style {job['style']}" if job.get("style") else (
            f"split {job.get('split') or 'off'}")
        print("Target countries", job.get("target_country") or editing.target_country(rules(job)))
        print(f"Ranks {job['ranks']} · {count} exports · {look}")
        print(shlex.join(command(args)))
        i = menu("Review", ["Execute", "Modify settings", "Save preset", "Print command only",
                            "Choose visual style", "Open a studio website",
                            *(["Load or clear saved story plan"] if job["command"]=="edit" else [])], back="Cancel")
        if not i:
            return
        try:
            if i == 2:
                modify(job)
                continue
            if i == 5:
                select(job, "style")
                continue
            if i == 7:
                value = ask("Plan JSON path",optional=True)
                if value is not None:
                    job["plan"] = main.path_arg(value) if value else None
                    if value:
                        job["style"] = job["split"] = None
                continue
            parsed = main.argument_parser().parse_args(args)
            if i == 6:
                sites = ("story", "visual", "composition")
                choice = menu("Open a studio website", [site.title()+" Studio" for site in sites])
                if choice:
                    parsed.workspace = sites[choice-1]
                    style_editor.serve(parsed)
                continue
            experiments, _ = main.prepare(parsed)
            if i == 1 and job.get("seed") is None:
                args.extend(["--seed", str(parsed.seed)])
                print(shlex.join(command(args)))
            for details in experiments.values():
                c = details["highlight"]
                print(f"Rank {c['rank']} · {c['end']-c['start']:.2f}s · {c['peak_type']} · "
                      f"{' '.join(c.get('vibes', []))} · {details['policy']} · "
                      f"{len(details['candidates'])} eligible presets")
                if i == 1:
                    print("Planned edits", ", ".join(details["variants"].values()))
            if i == 3:
                save_preset(job)
                continue
            if i == 1 and not menu("Append new variants to history?" if job["db"].exists()
                                   else f"Create history {job['db']}?", ["Run"], back="Cancel"):
                continue
            save_preset(job, last=True)
            if i == 4:
                print(shlex.join(command(args)))
                return
            return execute(args)
        except main.ERRORS as error:
            error_message(error)


def configure(mode, preview=False):
    job = dict(command=mode, output=Path(os.environ.get("KEYFRAME_OUTPUT", ROOT/"output")), ranks=[1])
    keys = ["analysis", "input", "campaign", "platform", "ranks"]
    if not preview:
        keys.append("db")
    last = LOCAL/f"last-{mode}.args"
    try:
        previous = load_preset(last) if last.exists() else {}
    except main.ERRORS + (SystemExit,) as error:
        error_message(error)
        previous = {}
    for key in ("analysis", "input"):
        if value := os.environ.get("KEYFRAME_" + key.upper()):
            previous[key] = Path(value)
    step = 0
    while step < len(keys):
        key = keys[step]
        if key == "input" and editing.extraction(job["analysis"]) and not os.environ.get("KEYFRAME_INPUT"):
            step += 1
            continue
        try:
            if select(job, key, previous.get(key)):
                step += 1
            elif not step:
                return
            else:
                step -= 1
                if step == 1 and editing.extraction(job["analysis"]) and not os.environ.get("KEYFRAME_INPUT"):
                    step -= 1
        except main.ERRORS as error:
            error_message(error)
    if preview:
        job["db"] = HISTORY
        args=main.argument_parser().parse_args(arguments(job))
        args.workspace=preview
        return style_editor.serve(args)
    return review(job)


def visual_styles(workspace="visual"):
    if workspace in ("formats","insights"):
        path=history()
        if path:
            args=style_editor.session(None)
            args.db=path
            args.workspace=workspace
            args.no_assets=True
            style_editor.serve(args,sample=True)
        return
    paths = sorted(LOCAL.glob("*.args"), key=lambda p: p.stat().st_mtime, reverse=True)
    i = menu("Style editor · choose preview material",
             [*(f"Session · {p.stem}" for p in paths), "Select a report and ranks", "Motion sample"],
             len(paths)+1 if os.environ.get("KEYFRAME_ANALYSIS") else 1)
    if i == len(paths)+1:
        configure("edit", preview=workspace)
    elif i:
        path = paths[i-1] if i <= len(paths) else None
        args=style_editor.session(path)
        args.workspace=workspace
        style_editor.serve(args, sample=path is None)


def execute(args):
    result = subprocess.run(command(args))
    if result.returncode:
        print(f"Command exited with {result.returncode}", file=sys.stderr)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


def status():
    path = history(existing=True)
    if path:
        args = ["--db", str(path), "status"]
        print(shlex.join(command(args)))
        if menu("Read-only results by campaign, platform and preset", ["Show metrics"], 1):
            return execute(args)


def variants(db):
    return db.execute("""SELECT v.variant_id, v.source_id, v.platform, v.preset, v.path,
                         f.data, f.mature, f.net FROM variants v LEFT JOIN feedback f USING(variant_id)
                         ORDER BY v.rowid DESC""").fetchall()


def describe(row):
    missing = "" if (Path(row["path"])/"video.mp4").is_file() else " · video missing"
    return (f"{row['source_id']} · {row['platform']} · {row['preset']} · {row['variant_id']}"
            f"{' · feedback recorded' if row['data'] else ''}{missing}")


def feedback_form(db, preview):
    rows = variants(db)
    editing.require(rows, "No registered clips in this history")
    i = menu("Published clip", [describe(row) for row in rows])
    if not i:
        return
    row = rows[i-1]
    print(Path(row["path"])/"video.mp4")
    data = json.loads(row["data"]) if row["data"] else {"variant_id": row["variant_id"]}
    required = ["video_id", "published_at", "measured_at"]
    optional = ["actual_payout", "views", "eligible_views", "eligible_audience_percentage", "approval",
                "country_percentages", "estimated_payout", "production_cost", "render_cost", "asset_cost",
                "account", "unique_viewers", "likes", "comments", "shares", "saves", "average_watch_seconds",
                "completion_rate", "rewatch_rate", "rejection_reason"]
    print("Use the platform post ID and timestamps with UTC offset, e.g. 2026-01-01T13:00:00Z.")
    for key in required:
        value = ask(key, data.get(key, ""))
        if value is None:
            return
        data[key] = value
    while True:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        i = menu("Publication measurements · actual payout or eligible analytics inform net reward",
                 ["Review import", "Change required field", *optional[:5], "More optional metrics"])
        if not i:
            return
        if i == 1:
            try:
                results = learning.import_feedback(preview, data)
            except main.ERRORS as error:
                error_message(error)
                continue
            LOCAL.mkdir(mode=0o700, exist_ok=True)
            path = LOCAL/f"feedback-{uuid4().hex}.json"
            main.save(path, data)
            return path, results
        if i in (2, 8):
            fields = required if i == 2 else optional[5:]
            j = menu("Choose field", fields)
            if not j:
                continue
            key = fields[j-1]
        else:
            key = optional[i-3]
        label = {"approval": "approval (pending, approved, rejected)",
                 "country_percentages": 'country_percentages JSON e.g. {"US":80,"FR":20}'}.get(key, key)
        current = data.get(key, "")
        value = ask(label, json.dumps(current) if isinstance(current, dict) else current, optional=key in optional)
        if value == "":
            data.pop(key, None)
        elif value is not None:
            data[key] = value


def feedback():
    path = history(existing=True)
    if not path:
        return
    with closing(learning.readonly(path)) as db:
        while True:
            i = menu("Feedback", ["Enter measurements for a registered clip", "Import CSV or JSON"])
            if not i:
                return
            try:
                # Run the real importer on a disposable snapshot, including correction checks.
                with closing(sqlite3.connect(":memory:")) as preview:
                    db.backup(preview)
                    preview.row_factory = sqlite3.Row
                    if i == 1:
                        entry = feedback_form(db, preview)
                        if not entry:
                            continue
                        source, results = entry
                    else:
                        files = [*sorted((PRIVATE/"reports").glob("*.csv")), *sorted((PRIVATE/"reports").glob("*.json")),
                                 *sorted(LOCAL.glob("feedback-*.json")), *sorted(ROOT.glob("*.csv"))]
                        source = pick_path("Performance file", files)
                        if not source:
                            continue
                        results = learning.feedback(preview, source)
                print(json.dumps(results, indent=2))
                args = ["--db", str(path), "feedback", "--input", str(source)]
                print(shlex.join(command(args)))
                action = menu("Existing rows for these IDs will be replaced by complete corrections",
                              ["Confirm import", "Print only"])
                if action == 1:
                    return execute(args)
                if action == 2:
                    return
            except main.ERRORS as error:
                error_message(error)


def inspect_data():
    i = menu("Training data", ["History, registered clips and feedback", "Inspect ranked dataset"])
    if i == 1:
        path = history(existing=True)
        if not path:
            return
        with closing(learning.readonly(path)) as db:
            rows = variants(db)
            print(f"{len(rows)} registered clips · {sum(bool(r['data']) for r in rows)} feedback rows")
            print("Platforms", dict(Counter(r["platform"] for r in rows)))
            j = menu("Select a clip for details", [describe(r) for r in rows])
            if j:
                row = rows[j-1]
                print(row["path"], f"\nIn window {row['mature']} · net {row['net']}")
                print(row["data"] or "No feedback")
                experiment = Path(row["path"]).parent/"experiment.json"
                if experiment.is_file():
                    details = json.loads(experiment.read_text())
                    print({key: details.get(key) for key in ("analysis", "policy", "observations", "variants")})
    elif i == 2:
        selected = select_report()
        if selected:
            fields, report = selected
            clips = report["highlights"]
            print(f"{report['video_id']} · {len(clips)} ranks · extraction {fields['input'] or 'supply --input'}")
            print("Vibes", dict(Counter(v for c in clips for v in c.get("vibes", []))))
            print("Peaks", dict(Counter(c["peak_type"] for c in clips)))


def ssh_target():
    session = os.environ.get("SSH_CONNECTION", "").split()
    address, port = session[2:] if len(session) == 4 else (socket.gethostname(), "22")
    if ":" in address:
        address = f"[{address}]"
    host = ask("Linux SSH user@host or Mac SSH alias", f"{getpass.getuser()}@{address}")
    if not host:
        return
    editing.require(re.fullmatch(r"(?:[\w.][\w.-]*@)?(?:[\w][\w.-]*|\[[\da-fA-F:]+\])", host),
                    "Use user@hostname, user@IP or an SSH config alias")
    port = ask("SSH port", port)
    if port:
        editing.require(port.isdecimal() and 1 <= int(port) <= 65535, "Invalid SSH port")
        return shlex.join(["scp", "-P", port]), host


def upload_command(target, source, destination):
    scp, host = target
    if source.startswith("~/"):
        local = '"$HOME"/' + shlex.quote(source[2:])
    else:
        editing.require(source.startswith("/"), "Use an absolute Mac path or ~/folder/file")
        local = shlex.quote(source)
    return f"{scp} {local} {shlex.quote(f'{host}:{destination}')}"


def retrieve():
    choice = menu("Retrieve a generated clip", ["Recent completed renders", "Browse saved projects",
                                               "Choose from SQLite history", "Browse output folder"])
    if not choice:
        return
    if choice in (1, 2):
        folders = sorted(projects.ROOT.glob("*/renders"), key=lambda p: p.parent.name.casefold())
        if choice == 2:
            editing.require(folders, "No project renders yet. Use Final Render in Composition Studio.")
            selected = menu("Choose a project", [p.parent.name for p in folders])
            if not selected:
                return
            folders = [folders[selected-1]]
        else:
            folders.append(ROOT/"output")
        videos = (video for folder in folders for video in folder.rglob("video.mp4"))
    elif choice == 3:
        history_path = history(existing=True)
        if not history_path:
            return
        with closing(learning.readonly(history_path)) as db:
            videos = [Path(row["path"])/"video.mp4" for row in variants(db)]
    else:
        folder = path_prompt("Output directory", ROOT/"output")
        if not folder:
            return
        editing.require(folder.is_dir(), "Choose an existing output directory")
        videos = folder.rglob("video.mp4")
    clips = []
    for video in videos:
        try:
            cfg = json.loads(video.with_name("editing_config.json").read_text())
            if not isinstance(cfg, dict) or cfg.get("variant_id") != video.parent.name or not video.is_file():
                continue
            stat = video.stat()
            name = f"{cfg['source_id']} · {cfg['preset']}"
            if video.is_relative_to(projects.ROOT):
                name = video.relative_to(projects.ROOT).parts[0]
            when = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            platform = PLATFORMS.get(cfg["platform"], cfg["platform"])
            clips.append((video, f"{name} · {platform} · {stat.st_size/1048576:.1f} MB · {when}", stat.st_mtime))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    clips.sort(key=lambda item: item[2], reverse=True)
    editing.require(clips, "No completed videos found. Check the output directory or history.")
    i = menu("Copy to Mac Downloads", [label for _, label, _ in clips])
    if not i:
        return
    video = clips[i-1][0]
    target = ssh_target()
    if target:
        scp, host = target
        dest = '"$HOME/Downloads"/' + shlex.quote(f"clip-{video.parent.name}.mp4")
        remote = shlex.quote(f"{host}:{glob.escape(str(video))}")
        print("Paste in Mac Terminal (existing downloads are protected)")
        print(f'if [ -e {dest} ] || [ -L {dest} ]; then echo "File already exists"; else {scp} {remote} {dest}; fi')


def write_manifest(root, previous, entries):
    path = root/"assets.json"
    editing.require(not path.is_symlink() and editing.manifest(root) == previous,
                    "Manifest changed or is a symlink. Reopen the library.")
    temp = root/f".assets-{uuid4().hex}.tmp"
    try:
        main.save(temp, entries)
        temp.chmod(path.stat().st_mode & 0o777)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def remove_asset(root, current):
    entries = editing.manifest(root)
    options = [a for a in entries if current == root or (root/a["file"]).parent == current]
    editing.require(options, "No registered assets here. Open the folder containing the file.")
    i = menu("Remove asset", [f"{a['id']} · {a['file']}" for a in options])
    if not i:
        return
    item = options[i-1]
    path = root/item["file"]
    editing.require(path.resolve().is_relative_to(root) and path.resolve() == path and not path.is_symlink()
                    and path.name != "assets.json" and (not path.exists() or path.is_file()),
                    "Unsafe file path. Check the manifest.")
    remaining = [a for a in entries if a != item]
    shared = any((root/a["file"]).resolve() == path.resolve() for a in remaining)
    delete = path.exists() and not shared
    print(json.dumps(item, indent=2))
    reason = "shared file will stay" if shared else "file already missing"
    action = f"Permanently delete {path} and its metadata" if delete else f"Remove metadata only ({reason})"
    if menu(action, ["Confirm removal"], back="Cancel"):
        write_manifest(root, entries, remaining)
        if delete:
            try:
                path.unlink()
            except OSError:
                write_manifest(root, remaining, entries)
                raise
        print("Removed", item["id"])


def label_asset(root, source, entries, suggested):
    kinds = ["footage", "music", "sfx"]
    i = menu("Asset type", kinds)
    if not i:
        return
    kind = kinds[i-1]
    while True:
        key = ask("Unique asset ID", suggested)
        if not key:
            return
        if re.fullmatch(r"[\w.-]+", key) and not any(a["id"] == key for a in entries):
            break
        print("Use a new ID containing letters, numbers, dots, hyphens or underscores.")
    item = dict(id=key, kind=kind, file=str(source.relative_to(root)))
    fields = ["category"]
    if kind == "music":
        fields += ["genre", "mood", "intensity", "bpm", "beat_seconds"]
    if kind != "footage":
        fields += ["volume", "events"]
    fields += ["cost", "license", "campaigns", "platforms"]
    hints = dict(cost="Cost per use", volume="Volume (0–0.3, above zero)", events="Event labels, comma separated",
                 license="License or permission details", campaigns="Allowed campaign IDs, comma separated",
                 platforms="Allowed platforms by number (1 TikTok, 2 Instagram Reels, 3 YouTube Shorts)",
                 beat_seconds="Beat marker in seconds")
    for field in fields:
        if field == "campaigns":
            print("Campaign IDs in this library", sorted({c for a in entries for c in a.get("campaigns", [])}))
        while True:
            value = ask(hints.get(field, field), {"volume":"0.1", "cost":"0"}.get(field, ""),
                        optional=field not in ("cost", "volume", "campaigns", "platforms"))
            if value is None:
                return
            if not value:
                break
            try:
                if field in ("bpm", "beat_seconds", "volume", "cost"):
                    value = float(value)
                    editing.require(editing.number(value) and (field != "volume" or 0 < value <= .3),
                                    "Enter a valid nonnegative number within range")
                if field in ("events", "campaigns"):
                    value = [s.strip() for s in value.split(",") if s.strip()]
                    editing.require(value, "Enter at least one value")
                if field == "platforms":
                    numbers = value.replace(",", " ").split()
                    editing.require(numbers and set(numbers) <= {"1","2","3"}, "Choose numbers 1 to 3")
                    value = [p for j,p in enumerate(PLATFORMS, 1) if str(j) in numbers]
                item[field] = value
                break
            except ValueError as error:
                error_message(error)
    permission = menu("Commercial usage authorized?", ["No / unknown (disabled)", "Yes"], 1)
    if not permission:
        return
    item["commercial"] = permission == 2
    if item["commercial"] and not item.get("license"):
        item["license"] = ask("Commercial license or permission details")
        if not item["license"]:
            return
    editing.validate_asset(root, item)
    return item


def add_asset(root, current, upload):
    editing.require(not root.is_relative_to(ROOT), "Select a private library outside the repository")
    entries = editing.manifest(root)
    if upload:
        raw = ask("Mac file path (e.g. ~/Downloads/My song.mp3)")
        if not raw:
            return
        if raw[:1] in ("'", '"') and raw[-1:] == raw[:1]:
            raw = raw[1:-1]
        elif "\\ " in raw:
            raw = raw.replace("\\ ", " ")
        original = Path(raw)
        editing.require(re.fullmatch(r"\.[A-Za-z0-9]+", original.suffix), "Include the media extension")
        source = current/f".upload-{uuid4().hex}{original.suffix}"
        target = ssh_target()
        if not target:
            return
        print("Paste in a separate Mac Terminal. Wait for scp to finish successfully.")
        print(upload_command(target, raw, source))
        while menu("Transfer complete?", ["Verify and label upload"], back="Finish later"):
            if source.is_file() and source.stat().st_size:
                break
            print("Upload not found yet. Check the Mac Terminal.")
        else:
            return
    else:
        registered = {(root/a["file"]).resolve() for a in entries}
        files = sorted(p for p in current.iterdir() if p.is_file() and not p.is_symlink()
                       and p.name != "assets.json" and p not in registered)
        editing.require(files, "No unregistered files in this folder")
        i = menu("Label existing file or finish upload", [p.name for p in files])
        if not i:
            return
        original = source = files[i-1]
    editing.require(not source.is_symlink() and source.resolve().is_relative_to(root), "Unsafe upload path")
    suggested = "" if original.name.startswith(".upload-") else re.sub(r"[^\w.-]+", "_", original.stem)
    item = label_asset(root, source, entries, suggested)
    if not item:
        return
    dest = source.with_name(item["id"] + source.suffix) if source.name.startswith(".upload-") else source
    editing.require(not any((root/a["file"]).resolve() == dest.resolve() for a in entries),
                    "This path already has metadata. Choose a different ID.")
    item["file"] = str(dest.relative_to(root))
    print(json.dumps(item, indent=2, ensure_ascii=False))
    if not menu("Add this entry to assets.json?", ["Confirm registration"], back="Finish later"):
        return
    if source != dest:
        dest.hardlink_to(source)
    try:
        write_manifest(root, entries, [*entries, item])
    except Exception:
        if source != dest:
            dest.unlink()
        raise
    if source != dest:
        source.unlink()
    print("Registered", dest)


def manage_assets():
    folder = library()
    if not folder:
        return
    root = folder.resolve()
    editing.require(root.is_dir(), f"Asset directory not found: {root}")
    current = root
    while True:
        folders = sorted(p for p in current.iterdir() if not p.is_symlink() and p.is_dir())
        choice = menu(f"Assets · {current}", ["Inspect manifest", "Create folder", "Remove empty folder",
                                             *(f"Open {p.name}/" for p in folders),
                                             "Upload asset here from Mac", "Label existing file / finish upload",
                                             "Remove asset and metadata"])
        try:
            if not choice:
                if current == root:
                    return
                current = current.parent
            elif choice == 1:
                for a in editing.manifest(root):
                    path = (root/a["file"]).resolve()
                    print("OK" if path.is_relative_to(root) and path.is_file() else "Missing or invalid file",
                          json.dumps(a, ensure_ascii=False))
            elif choice == 2:
                name = ask("New folder name")
                if name:
                    editing.require(Path(name).name == name and name != "..", "Enter a single folder name")
                    (current/name).mkdir()
                    print("Folder created. Register media in", root/"assets.json")
            elif choice == 3:
                empty = [p for p in folders if not any(p.iterdir())]
                if not empty:
                    print("No empty folders here. Folders containing files are protected.")
                    continue
                i = menu("Empty folders", [p.name for p in empty])
                if i and menu(f"Remove {empty[i-1]}?", ["Confirm removal"], back="Cancel"):
                    empty[i-1].rmdir()
            elif choice <= len(folders)+3:
                current = folders[choice-4]
            elif choice == len(folders)+6:
                remove_asset(root, current)
            else:
                add_asset(root, current, upload=choice == len(folders)+4)
        except main.ERRORS as error:
            error_message(error)


def manage_campaign(delete=False):
    example = ROOT/"examples/campaign.json"
    paths = sorted({p for p in campaigns() if p.is_file() and not p.is_symlink()
                    and p.resolve() != example.resolve()})
    if not paths:
        print("No saved campaigns. Use Customize a campaign copy to create one.")
        return
    choice = menu("Delete campaign" if delete else "Edit campaign", paths)
    if not choice:
        return
    path = paths[choice-1]
    if not delete:
        return campaign_copy(path, in_place=True)
    print(f"Presets and projects that use {path} will lose access to this campaign.")
    if menu(f"Delete {path.name}?", ["Move to trash"], back="Cancel") != 1:
        return
    trash = path.parent/".trash"
    trash.mkdir(mode=0o700, exist_ok=True)
    dest = trash/f"{uuid4().hex}-{path.name}"
    path.rename(dest)
    print(f"Moved campaign to {dest}")


def presets(last=False):
    if not last:
        i = menu("Campaigns and presets", ["Inspect campaign", "Load saved edit settings",
                                          "Customize a campaign copy", "Edit campaign", "Delete campaign"])
        if not i:
            return
        if i in (4, 5):
            manage_campaign(delete=i == 5)
            return
        if i in (1, 3):
            path = pick_path("Campaign JSON", campaigns())
            if path:
                if i == 3:
                    campaign_copy(path)
                    return
                data = json.loads(path.read_text())
                print(json.dumps(data, indent=2))
                for platform in data["allowed_platforms"]:
                    editing.campaign(data, platform, "ANY")
            return
    paths = sorted(p for p in LOCAL.glob("*.args") if p.name.startswith("last-") == last)
    path = pick_path("Previous sessions" if last else "Presets", paths)
    if path:
        job = load_preset(path)
        if not job["db"].is_file():
            print(f"History {job['db']} does not exist. Choose or confirm a new history.")
            if not select(job, "db"):
                return
        return review(job)


def ai_settings():
    while True:
        data = ai.load()
        provider = data["provider"]
        name, default, env = ai.PROVIDERS[provider]
        profile = data["profiles"].get(provider, {})
        source = "saved locally" if profile.get("key") else (
            "environment" if env and os.getenv(env) else "none")
        print(f"\nAI {'enabled' if data['enabled'] else 'disabled'} · {name} · {profile.get('model','no model')}")
        print("Allowed workspaces", ", ".join(data.get("scopes",["story","composition","advisor"])))
        print(f"Server {profile.get('root',default)} · Key {source}")
        choice = menu("AI settings", ["Configure or switch provider", "Disable AI" if data["enabled"] else "Enable AI",
                                      "Test with a small prompt (may incur charges)", "Forget saved key", "Choose AI workspaces"])
        if not choice:
            return
        try:
            if choice == 1:
                i = menu("Provider", [v[0] for v in ai.PROVIDERS.values()])
                if not i:
                    continue
                provider = list(ai.PROVIDERS)[i-1]
                name, default, env = ai.PROVIDERS[provider]
                profile = data["profiles"].get(provider, {}).copy()
                root = profile.get("root", default)
                if provider in ai.CUSTOM:
                    previous = root
                    root = ask("Server root (include /v1 for OpenAI-compatible servers)", root)
                    if not root:
                        continue
                    root = root.rstrip("/")
                    if previous != root:
                        profile.pop("key", None)
                ai.endpoint(provider, root)
                model = ask("Exact model ID", profile.get("model",""))
                if not model:
                    continue
                profile.update(root=root, model=model)
                print(f"Destination {root}")
                print(f"Saved keys are plaintext in {ai.CONFIG} with owner-only permissions.")
                if env:
                    print(f"Leave blank to keep the saved key or use {env}.")
                else:
                    print("Leave blank to keep the saved key or use no authentication.")
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    try:
                        key = getpass.getpass("API key (hidden, - clears, /back cancels) > ").strip()
                    except getpass.GetPassWarning:
                        raise ValueError("Use an interactive terminal for hidden key entry") from None
                if key == "/back":
                    continue
                if key == "-":
                    profile.pop("key", None)
                elif key:
                    profile["key"] = key
                data["profiles"][provider] = profile
                data["provider"] = provider
                mode = menu("Save connection", ["Save and enable AI", "Save with AI disabled"])
                if not mode:
                    continue
                data["enabled"] = mode == 1
            elif choice == 2:
                data["enabled"] = not data["enabled"]
            elif choice == 3:
                reply = ai.ask(data, 'Return {"ok":true}.', {"test": True})
                editing.require(reply.get("ok") is True, "Model did not return the requested test JSON")
                print("Connection verified")
                continue
            elif choice == 5:
                choices = [["story","composition","visual","advisor"],["story"],["composition"],["advisor"],["visual"]]
                i = menu("Allow requests in",["All workspaces","Story only","Composition only","Advisor only","Visual only"])
                if not i:
                    continue
                data["scopes"]=choices[i-1]
            elif choice == 4:
                profile.pop("key", None)
                data["enabled"] = False
            if data["enabled"]:
                ai.connection(data)
            ai.save(data)
            print("Saved. Refresh any open Studio tabs.")
        except main.ERRORS as error:
            error_message(error)


def run():
    actions = {"Story Studio": lambda: visual_styles("story"), "Visual Studio": visual_styles,
               "Composition Studio": lambda: visual_styles("composition"),
               "Format Library": lambda: visual_styles("formats"),
               "Analytics & Insights": lambda: visual_styles("insights"),
               "Export edited clips": lambda: configure("edit"), "Manage external assets": manage_assets,
               "Reuse previous session": lambda: presets(True),"Retrieve generated video to Mac Downloads": retrieve,
               "Campaigns and presets": presets, "AI settings": ai_settings,
               "Legacy publication feedback":feedback, "Inspect render history":inspect_data}
    code = 0
    while True:
        try:
            i = menu("KEYFRAME EDITING", actions, back="Exit")
            if not i:
                return code
            result = list(actions.values())[i-1]()
            if result is not None:
                code = result
        except main.ERRORS + (SystemExit,) as error:
            error_message(error)
        except EOFError:
            return code


if __name__ == "__main__":
    try:
        sys.exit(run())
    except KeyboardInterrupt:
        sys.exit(130)
