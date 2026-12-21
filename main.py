"""Short-form editor for ranked KeyframeAnalysis_V1 highlights."""
import argparse
import json
import os
import random
import secrets
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

from tqdm import tqdm

import editing
import learning
import media
import styles
import story


def progress(label, total, position=0):
    return tqdm(total=total, desc=label, position=position, leave=position == 0,
                disable=not sys.stderr.isatty(), mininterval=.5, smoothing=.15,
                unit="video-s", dynamic_ncols=True, ascii=" #",
                bar_format="{desc} {percentage:3.0f}%|{bar}| {elapsed} ETA {remaining} {rate_fmt}")


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def experiment_presets(presets, count, seed):
    editing.require(1 <= count <= len(presets), f"Only {len(presets)} legal presets for this highlight")
    if count == 1:
        return [random.Random(seed).choice(list(presets))]
    # Cover different interventions before testing additional assets in the same category.
    first = {}
    extra = []
    for name in presets:
        category = name.partition("/")[0]
        if category in first:
            extra.append(name)
        else:
            first[category] = name
    return [*first.values(), *extra][:count]


def prepare(args):
    """Plan the entire batch without creating a history or any output."""
    editing.require(args.analysis or args.input, "Supply --analysis HTML/JSON or --input with highlights.json")
    analysis = (args.analysis or args.input / "highlights.json").resolve()
    editing.require(analysis.is_file(), f"Analysis file not found: {analysis}")
    folder = args.input or editing.extraction(analysis)
    if not folder:
        editing.load_report(analysis, args.analysis_json)
        raise ValueError("Supply --input with the matching extraction directory containing extraction.json")
    folder = folder.resolve()
    output, history = args.output.resolve(), args.db.resolve()
    editing.require(not any(p.is_relative_to(folder) for p in (output, history)),
                    "Keep output and DB outside extraction")
    editing.require(not output.is_relative_to(history) and (not output.exists() or output.is_dir()),
                    f"Output conflicts with a file or database: {output}")
    parent = next(p for p in (output, *output.parents) if p.exists())
    editing.require(parent.is_dir() and os.access(parent, os.W_OK), f"Cannot write output under {parent}")
    editing.require(history.parent.is_dir() and os.access(history.parent, os.W_OK)
                    and (not history.exists() or history.is_file() and os.access(history, os.W_OK)),
                    f"Check SQLite file and parent directory permissions: {history}")
    with closing(learning.readonly(history) if history.exists() else learning.connect(":memory:")) as db:
        db.execute("SELECT variant_id FROM variants LIMIT 0")
        return plan_batch(args, db, folder, analysis)


def asset_library(args, rules, style_ids=None):
    assets = args.assets
    if not assets and not args.no_assets:
        if editing.DEFAULT_ASSETS.exists() or args.split:
            assets = editing.DEFAULT_ASSETS
        else:
            print(f"No library at {editing.DEFAULT_ASSETS}. Use --assets DIR or --no-assets", file=sys.stderr)
    if style_ids is None:
        library = editing.assets(assets, rules, args.platform, args.split)
    else:
        library = []
        for asset in editing.manifest(assets) if assets else []:
            if asset["id"] not in style_ids and "*" not in style_ids:
                continue
            if editing.permitted(asset, rules, args.platform):
                try:
                    library.append(editing.validate_asset(assets, asset))
                except (OSError, ValueError, subprocess.CalledProcessError) as error:
                    print(f"Skipping {asset['id']}: {error}", file=sys.stderr)
    videos = {a["id"]: a for a in library if a["kind"] == "footage"}
    if args.split is not None:
        editing.require(args.split in videos, "Split footage unavailable. Check --assets, ID, license and campaign permissions")
    return [a for a in library if a["kind"] != "footage"], videos


def video_encoder():
    encoders = subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True)
    encoder = "libx264" if "libx264" in encoders else "libopenh264"
    editing.require(encoder in encoders, "FFmpeg needs libx264 or libopenh264")
    return encoder


def plan_batch(args, db, folder, analysis):
    rules = json.loads(args.campaign.read_text())
    profile, overlays = editing.campaign(rules, args.platform, args.target_country)
    video, stream, report, clips, transcript, timed = editing.inputs(folder, analysis, args.ranks, args.analysis_json)
    saved = json.loads(args.plan.read_text()) if getattr(args,"plan",None) else None
    if getattr(args,"plan",None):
        editing.require(isinstance(saved,dict),"Expected a story plan object")
    draft = getattr(args,"draft",None)
    editing.require(not draft or not draft.resolve().is_relative_to(folder),"Keep drafts outside extraction")
    if saved is not None or draft:
        editing.require(len(clips)==1 and args.style!="auto" and not (saved is not None and args.style),
                        "Use a single candidate. Saved plans include their own style")
    if saved is not None or draft and not args.style:
        settings = styles.validate(saved["settings"] if saved is not None else dict(
            layout="split" if args.split else "fit", footage=args.split or "", arrangement="chronological",
            captions="captions" not in rules.get("prohibited_edits",[])))
        items = [dict(name="plan",version=1,settings=settings)]
    else:
        items = styles.selected(args.style) if args.style is not None else []
    ids = {s["settings"][k] for s in items for k in ("footage", "music", "sfx")}
    if any(s["settings"]["auto_assets"] for s in items):
        ids.add("*")
    library, videos = asset_library(args, rules, ids if items else None)
    footage = videos.get(args.split)
    encoder = video_encoder()
    version = subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0]
    print("Selecting presets", file=sys.stderr)
    jobs = []
    experiments = {}
    rng = random.Random(args.seed)
    for clip in clips:
        data = story.evidence(report,clip,timed)
        planned = {}
        if items and (saved is not None or draft or all(styles.advanced(x["settings"]) for x in items)):
            cues,review,presets = [],[],{}
        else:
            try:
                cues, review, presets = editing.plan(clip, timed, rules, profile, overlays, library)
            except ValueError:
                if not any(styles.advanced(item["settings"]) for item in items):
                    raise
                cues,review,presets = [],[],None
        if presets and (footage or stream["width"]*16 == stream["height"]*9):
            presets.pop("blur", None)
        ctx = editing.context(report, clip, args.platform, args.target_country, args.account)
        if data["candidate"]:
            ctx.update(profile=data["settings"]["profile"], narrative_score=data["candidate"]["score"])
        if items:
            choices,errors = {},[]
            for item in items:
                key = styles.revision(item)
                try:
                    settings = item["settings"].copy()
                    if saved is not None or draft or styles.advanced(settings):
                        edit,lines,checks = story.build(data,settings,rules,args.platform,profile,library,videos,saved)
                        editing.require(not args.split or edit.get("footage",{}).get("id")==args.split,
                                        "Conflicting split selection")
                        edit["style"].update(name=item["name"],version=item["version"])
                        planned[key] = lines,checks
                        choices[key] = edit
                    else:
                        editing.require(presets is not None,"Original clip violates campaign")
                        choices.update(styles.candidates([item],rules,clip,presets,videos,args.split))
                except ValueError as error:
                    errors.append(f"{item['name']} {error}")
            editing.require(choices,"No compatible style. "+" · ".join(errors))
            presets = choices
        elif footage:
            ctx["split"] = footage["id"]
            review.append("Check secondary footage and split layout")
        seed = rng.randrange(2**31)
        if args.command == "train":
            count = args.variants
            if count is None:
                count = min(5, len(presets)) if items else 5
            chosen = experiment_presets(presets, count, seed)
            policy, observations = "experiment", None
        elif items and args.style != "auto":
            chosen, policy, observations = list(presets), "fixed style", None
        else:
            name, policy, observations = learning.choose(db, rules, presets, ctx, seed)
            chosen = [name]
        source_id = f"{report['video_id']}@{clip['start']}-{clip['end']}"
        if clip["rank"] is None:
            source_id = f"{report['video_id']}@{clip['id']}"
        experiment = args.output.resolve() / uuid4().hex
        common = dict(source_id=source_id, platform=args.platform, target_country=args.target_country,
                      campaign_id=rules["campaign_id"], features=ctx, start=clip["start"],
                      duration=round(clip["end"]-clip["start"], 6), profile=profile,
                      overlays=overlays, captions=bool(cues), layout="fit", seed=seed)
        if footage and not items:
            common.update(layout="split", footage=footage)
        if data["candidate"]:
            common["candidate_id"] = data["candidate"]["id"]
        variants = [dict(common, variant_id=uuid4().hex, preset=n) | presets[n] for n in chosen]
        details = dict(video=str(video), analysis=str(analysis), transcript=transcript,
                       highlight=clip, context=data, campaign=rules, ffmpeg=version, policy=policy,
                       observations=observations, candidates=list(presets), batch_seed=args.seed,
                       variants={v["variant_id"]:v["preset"] for v in variants})
        if analysis.suffix.lower() in (".html", ".htm"):
            details["analysis_json"] = str((args.analysis_json or analysis.with_suffix(".json")).resolve())
        experiments[experiment] = details
        for cfg in variants:
            notes = review
            lines = cues
            if cfg["preset"] in planned:
                lines,notes = planned[cfg["preset"]]
            elif items:
                cfg["captions"] = bool(cues) and cfg["style"]["settings"]["captions"]
                notes = review + ["Check custom framing, caption placement and brand visibility"]
                if cfg.get("footage"):
                    notes.append("Check secondary footage and split layout")
            cfg["ffmpeg_args"] = media.command(video, cfg, encoder)
            jobs.append((experiment, cfg, lines if cfg["captions"] else [], notes))

    return experiments, jobs


def batch(db, experiments, jobs, started):
    for experiment, details in experiments.items():
        experiment.mkdir(parents=True)
        save(experiment / "experiment.json", details)
    total = sum(cfg["duration"] for _,cfg,_,_ in jobs)
    with progress("Overall", total) as overall:
        done = 0
        for i, (experiment, cfg, cues, review) in enumerate(jobs, 1):
            label = f"[{i}/{len(jobs)}] {cfg['preset']}"
            if overall.disable:
                print(f"{label} Rendering", file=sys.stderr)
            dest = experiment / cfg["variant_id"]
            rules = experiments[experiment]["campaign"]
            overlays = cfg["overlays"]
            with TemporaryDirectory(dir=experiment) as temp:
                stage = Path(temp)
                if cfg["captions"] or overlays:
                    media.subtitles(stage / "display.ass", cfg, cues)
                save(stage / "editing_config.json", cfg)
                effect = cfg["preset"].partition("/")[0]
                with progress(f"{i}/{len(jobs)} Render {effect}", cfg["duration"], 1) as current:
                    def advance(seconds):
                        current.update(max(0, seconds-current.n))
                        overall.update(max(0, done+seconds-overall.n))

                    media.render(stage, cfg["ffmpeg_args"], advance, cfg["duration"])
                    advance(cfg["duration"])
                    current.refresh()
                overall.set_description_str(f"{i}/{len(jobs)} Validate")
                result = media.validate(stage / "video.mp4", cfg)
                result.update(status="review" if review else "passed", review=review,
                              overlay_text=overlays, publication_hashtags=rules.get("required_hashtags", []),
                              post_publication=["approval", "audience eligibility", "payout"])
                save(stage / "compliance.json", result)
                stage.rename(dest)
                try:
                    learning.register(db, rules, cfg, dest)
                except Exception:
                    dest.rename(stage)
                    raise
            done += cfg["duration"]
            overall.set_description_str("Overall", refresh=False)
            tqdm.write(f"{label} Validated – {result['status']}", file=sys.stderr)
            tqdm.write(str(dest / "video.mp4"), file=sys.stdout)
            sys.stdout.flush()
    print(f"Exported {len(jobs)} in {monotonic()-started:.1f}s", file=sys.stderr)


def path_arg(value):
    return Path(value).expanduser()


def argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=path_arg, default=Path("editing.sqlite"))
    sub = parser.add_subparsers(dest="command", required=True)
    for mode in ("train","edit"):
        cmd = sub.add_parser(mode)
        cmd.add_argument("--input", type=path_arg, help="Extraction directory (auto beside report or in extraction/)")
        cmd.add_argument("--analysis", type=path_arg, help="HTML review or full JSON (default: INPUT/highlights.json)")
        cmd.add_argument("--analysis-json", type=path_arg, help="Full analysis if separate from the HTML review")
        cmd.add_argument("--ranks", nargs="+", type=editing.selector, default=[1])
        cmd.add_argument("--campaign", required=True, type=path_arg)
        cmd.add_argument("--platform", choices=editing.PROFILES, required=True)
        cmd.add_argument("--target-country", type=str.upper, default="ANY",
                         help="Eligible country code or ANY for no preference (default). Payout rules still apply.")
        cmd.add_argument("--account")
        assets = cmd.add_mutually_exclusive_group()
        assets.add_argument("--assets", type=path_arg, help="Override sibling KeyFrameEditing-private/assets")
        assets.add_argument("--no-assets", action="store_true", help="Disable the external library")
        cmd.add_argument("--split", metavar="ID", help="Play this imported footage ID below the highlight")
        cmd.add_argument("--style", help="Enabled style name or auto for adaptive selection among enabled styles")
        cmd.add_argument("--output", type=path_arg, default=Path("output"))
        cmd.add_argument("--seed", type=int, default=secrets.randbits(32))
        if mode == "edit":
            plans = cmd.add_mutually_exclusive_group()
            plans.add_argument("--draft",type=path_arg,help="Write one editable story plan without rendering")
            plans.add_argument("--plan",type=path_arg,help="Revalidate and render a saved story plan")
        if mode == "train":
            cmd.add_argument("--variants", type=int, help="Default 5, capped at the number of compatible custom styles")
    sub.add_parser("feedback").add_argument("--input", type=path_arg, required=True)
    sub.add_parser("status")
    return parser


ERRORS = (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError,
          subprocess.CalledProcessError, sqlite3.Error, RuntimeError, ImportError, editing.webvtt.WebVTTError)


def main():
    parser = argument_parser()
    args = parser.parse_args()
    try:
        if args.command in ("train", "edit"):
            started = monotonic()
            print("Loading campaign and highlights", file=sys.stderr)
            experiments, jobs = prepare(args)
            if getattr(args,"draft",None):
                with args.draft.open("x") as output:
                    json.dump(jobs[0][1]["story"],output,indent=2,allow_nan=False)
                print(args.draft)
                return
            with closing(learning.connect(args.db)) as db:
                batch(db, experiments, jobs, started)
        elif args.command == "status":
            with closing(learning.readonly(args.db)) as db:
                print(json.dumps(learning.status(db), indent=2))
        else:
            editing.require(args.db.is_file(), f"Select an existing history for feedback: {args.db}")
            with closing(learning.connect(args.db)) as db:
                print(json.dumps(learning.feedback(db, args.input), indent=2))
    except ERRORS as error:
        parser.error(f"Missing field {error}" if isinstance(error, KeyError) else str(error))


if __name__ == "__main__":
    main()
