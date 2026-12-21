"""Short-form editor for ranked KeyframeAnalysis_V1 highlights."""
import argparse
import json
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


def batch(args, db):
    started = monotonic()
    print("Loading campaign and highlights", file=sys.stderr)
    rules = json.loads(args.campaign.read_text())
    profile, overlays = editing.campaign(rules, args.platform, args.target_country)
    analysis = (args.analysis or args.input / "highlights.json").resolve()
    video, stream, report, clips, transcript, timed = editing.inputs(args.input.resolve(), analysis, args.ranks)
    library = editing.assets(args.assets, rules, args.platform, args.split)
    footage = next((a for a in library if a["kind"] == "footage"), None)
    if args.split is not None:
        editing.require(footage, "Split footage unavailable. Check --assets, ID, license and campaign permissions")
        library.remove(footage)
    encoders = subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True)
    encoder = "libx264" if "libx264" in encoders else "libopenh264"
    editing.require(encoder in encoders, "FFmpeg needs libx264 or libopenh264")
    version = subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0]
    print("Selecting presets", file=sys.stderr)
    jobs = []
    experiments = {}
    rng = random.Random(args.seed)
    for clip in clips:
        cues, review, presets = editing.plan(clip, timed, rules, profile, overlays, library)
        if footage or stream["width"]*16 == stream["height"]*9:
            presets.pop("blur", None)
        ctx = editing.context(report, clip, args.platform, args.target_country, args.account)
        if footage:
            ctx["split"] = footage["id"]
            review.append("Check secondary footage and split layout")
        seed = rng.randrange(2**31)
        if args.command == "train":
            chosen = experiment_presets(presets, args.variants, seed)
            policy, observations = "experiment", None
        else:
            name, policy, observations = learning.choose(db, rules, presets, ctx, seed)
            chosen = [name]
        source_id = f"{report['video_id']}@{clip['start']}-{clip['end']}"
        experiment = args.output.resolve() / uuid4().hex
        common = dict(source_id=source_id, platform=args.platform, target_country=args.target_country,
                      campaign_id=rules["campaign_id"], features=ctx, start=clip["start"],
                      duration=round(clip["end"]-clip["start"], 6), profile=profile,
                      overlays=overlays, captions=bool(cues), layout="fit", seed=seed)
        if footage:
            common.update(layout="split", footage=footage)
        variants = [dict(common, variant_id=uuid4().hex, preset=n) | presets[n] for n in chosen]
        details = dict(video=str(video), analysis=str(analysis), transcript=transcript,
                       highlight=clip, campaign=rules, ffmpeg=version, policy=policy,
                       observations=observations, candidates=list(presets), batch_seed=args.seed,
                       variants={v["variant_id"]:v["preset"] for v in variants})
        experiments[experiment] = details
        for cfg in variants:
            jobs.append((experiment, cfg, cues, review))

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
            with TemporaryDirectory(dir=experiment) as temp:
                stage = Path(temp)
                if cues or overlays:
                    media.subtitles(stage / "display.ass", cfg, cues)
                cfg["ffmpeg_args"] = media.command(video, cfg, encoder)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("editing.sqlite"))
    sub = parser.add_subparsers(dest="command", required=True)
    for mode in ("train","edit"):
        cmd = sub.add_parser(mode)
        cmd.add_argument("--input", required=True, type=Path)
        cmd.add_argument("--analysis", type=Path)
        cmd.add_argument("--ranks", nargs="+", type=int, default=[1])
        cmd.add_argument("--campaign", required=True, type=Path)
        cmd.add_argument("--platform", choices=editing.PROFILES, required=True)
        cmd.add_argument("--target-country", type=str.upper, default="ANY",
                         help="Eligible country code or ANY for no preference (default). Payout rules still apply.")
        cmd.add_argument("--account")
        cmd.add_argument("--assets", type=Path)
        cmd.add_argument("--split", metavar="ID", help="Play this imported footage ID below the highlight")
        cmd.add_argument("--output", type=Path, default=Path("output"))
        cmd.add_argument("--seed", type=int, default=secrets.randbits(32))
        if mode == "train":
            cmd.add_argument("--variants", type=int, default=5)
    sub.add_parser("feedback").add_argument("--input", type=Path, required=True)
    sub.add_parser("status")
    args = parser.parse_args()
    try:
        if args.command in ("train","edit"):
            editing.require(not any(p.resolve().is_relative_to(args.input.resolve())
                                    for p in [args.output, args.db]), "Keep output and DB outside extraction")
        with closing(learning.connect(args.db)) as db:
            if args.command == "feedback":
                print(json.dumps(learning.feedback(db, args.input), indent=2))
            elif args.command == "status":
                print(json.dumps(learning.status(db), indent=2))
            else:
                batch(args, db)
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.CalledProcessError,
            sqlite3.Error, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
