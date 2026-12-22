"""Read DataExtraction and KeyframeAnalysis_V1 sidecars. Plan legal, single-change edits."""
import json
import math
import warnings
import re
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

import webvtt

from media import probe

DEFAULT_ASSETS = Path(__file__).resolve().parent.parent / "KeyFrameEditing-private" / "assets"

# Conservative short-form envelope, including the account-independent TikTok limit.
PROFILES = {
    "youtube_shorts": dict(min_seconds=0, caption_margin=450),
    "instagram_reels": dict(min_seconds=3, caption_margin=510),
    "tiktok": dict(min_seconds=0, caption_margin=550),
}
LISTS = {"allowed_platforms", "eligible_countries", "target_countries", "required_mentions", "required_text",
         "required_hashtags", "required_spoken_phrases", "prohibited_words", "prohibited_topics",
         "prohibited_edits", "manual_review", "submission_requirements", "allowed_asset_ids"}
FLAGS = {"allow_music", "allow_sound_effects", "required_watermark", "protect_creator_reputation",
         "require_approval", "required_captions"}
NUMBERS = {"minimum_duration_seconds", "maximum_duration_seconds", "minimum_eligible_audience_percentage",
           "minimum_eligible_views", "payout_per_1000_eligible_views", "payout_cap",
           "production_cost", "render_cost", "width", "window_hours"}
EDITS = {"split", "music", "sfx", "accent", "gold", "color", "mono", "blur", "warm", "captions"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def number(x):
    return type(x) in (float, int) and math.isfinite(x) and x >= 0


def target_country(rules, override=None):
    if override is None:
        targets = rules.get("target_countries", [])
        require(isinstance(targets, list) and all(isinstance(c, str) for c in targets),
                "Expected a list of target countries")
    elif override == "ANY":
        return "ANY"
    else:
        targets = [c.strip().upper() for c in override.split(",")]
    require(set(targets) <= set(rules["eligible_countries"]), "Ineligible target")
    return ",".join(sorted(set(targets))) or "ANY"


def campaign(rules, platform, country):
    require(isinstance(rules, dict), "Expected a campaign JSON object")
    unknown = rules.keys() - LISTS - FLAGS - NUMBERS - {"campaign_id", "watermark"}
    require(not unknown, f"Unsupported campaign rules: {sorted(unknown)}")
    for k in LISTS & rules.keys():
        require(isinstance(rules[k], list) and all(isinstance(v, str) and v.strip() for v in rules[k]), k)
    for k in FLAGS & rules.keys():
        require(type(rules[k]) is bool, k)
    for k in NUMBERS & rules.keys():
        require(number(rules[k]), k)
    require(isinstance(rules["campaign_id"], str) and rules["campaign_id"].strip(), "Missing campaign ID")
    require(platform in rules["allowed_platforms"] and platform in PROFILES, "Platform not allowed")
    require(rules["eligible_countries"], "Specify eligible countries for payout calculations")
    target_country(rules)
    target_country(rules, country)
    require(all(re.fullmatch("[A-Z]{2}", c) for c in rules["eligible_countries"]), "Use two-letter countries")
    require(rules.get("minimum_eligible_audience_percentage", 0) <= 100, "Invalid audience threshold")
    require(set(rules.get("prohibited_edits", [])) <= EDITS, "Unknown prohibited edit")
    require(type(rules.get("width", 1080)) is int and rules.get("width", 1080) in (720, 1080),
            "Choose width 720 or 1080")
    require(rules.get("window_hours", 72) in (24, 72, 168), "Unsupported measurement window")
    require(all(re.fullmatch(r"#[\w]+", tag) for tag in rules.get("required_hashtags", [])), "Bad hashtag")
    if rules.get("required_watermark"):
        require(rules.get("watermark"), "Provide watermark text")
    profile = dict(PROFILES[platform], width=rules.get("width", 1080), fps=30,
                   max_seconds=min(180, rules.get("maximum_duration_seconds", 180)))
    profile["min_seconds"] = max(profile["min_seconds"], rules.get("minimum_duration_seconds", 0))
    require(profile["max_seconds"] > 0 and profile["min_seconds"] <= profile["max_seconds"],
            "Invalid campaign duration range for this platform")
    return profile, overlay_lines(rules)


def overlay_lines(rules, label=""):
    lines = [*rules.get("required_mentions", []), *rules.get("required_text", [])]
    if "watermark" in rules:
        lines.append(rules["watermark"])
    if label:
        lines.append(label)
    require(len(lines) <= 3 and all(isinstance(s, str) and 0 < len(s.strip()) <= 20
            and s.isprintable() and not set(s) & set("{}\\") for s in lines),
            "Use up to three safe overlay lines of 20 characters each, including campaign text")
    return lines


def contains(text, phrase):
    return bool(re.search(r"(?<!\w)" + re.escape(phrase.casefold()) + r"(?!\w)", text.casefold()))


def cues(path, details=False):
    # Adapted from KeyframeAnalysis_V1.analyze.cues, including rolling YouTube lines.
    if path.suffix == ".jsonl":
        with path.open() as stream:
            for line in stream:
                segment = json.loads(line)
                for part in segment.get("words") or [segment]:
                    span = part["start"], part["end"], part.get("word", part.get("text", ""))
                    precision = "word" if segment.get("words") else "segment"
                    yield (*span,precision,part.get("speaker",segment.get("speaker"))) if details else span
        return
    previous, last_end = "", -1
    for cue in webvtt.read(str(path)):
        start, end = cue.start_in_milliseconds / 1000, cue.end_in_milliseconds / 1000
        lines = [line.strip() for line in cue.lines if line.strip()]
        if lines and start - last_end < .1 and unescape(lines[0]) == previous:
            lines.pop(0)
        last_end = end
        if not lines:
            continue
        previous = unescape(re.sub(r"<[^>]+>", "", lines[-1]))
        parts = re.split(r"<(\d{2,}:\d\d:\d\d\.\d{3})>", " ".join(lines))
        times = [start] + [webvtt.Timestamp.from_string(t).in_milliseconds() / 1000
                           for t in parts[1::2]] + [end]
        for a, b, text in zip(times, times[1:], parts[::2]):
            clean = unescape(re.sub(r"<[^>]+>", "", text))
            precision = "word" if len(times)>2 and len(clean.split())==1 else "cue"
            yield (a,b,clean,precision,None) if details else (a,b,clean)


class Review(HTMLParser):
    """Read only the analyzer's inert JSON script, never its JavaScript."""
    reading = False
    data = None

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("id") == "data":
            require(dict(attrs).get("type") == "application/json" and self.data is None,
                    "Expected a single JSON data script in HTML review")
            self.reading = True

    def handle_data(self, data):
        if self.reading:
            self.data = json.loads(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.reading = False


def review_data(path):
    parser = Review()
    try:
        parser.feed(path.read_text(encoding="utf-8"))
        parser.close()
    except ValueError as error:
        raise ValueError(f"Invalid HTML review {path}: {error}") from error
    data = parser.data
    require(not parser.reading and isinstance(data, dict) and data.get("id")
            and isinstance(data.get("clips"), list) and (data["clips"] or data.get("narrative")),
            f"Missing analysis data in {path}. Select an exported HTML review with ranked clips")
    return data


def check_extension(report, review):
    """Reject the optional layer as a unit if its joins or source ranges are unsafe."""
    n = report["narrative"]
    json.dumps(n,allow_nan=False)
    rows = n["transcript"]
    profile = n["settings"]["profile"]
    require(isinstance(profile, str) and isinstance(rows, dict), "Invalid transcript or profile")
    if review:
        view = review.get("narrative", {})
        require(view.get("profile") == profile and view.get("candidates") == n["candidates"]
                and set(view["missing"]) == {k for k,v in report["sources"].items() if v!="used"}
                and view.get("transcript") == {
                    i: dict(start=r["start"], end=r["end"], signals=r["signals"],
                            text=" ".join(p["text"] for p in r["parts"])) for i,r in rows.items()}
                and view.get("events") == {str(c["rank"]): [{k:e[k] for k in ("start","end","metric")}
                    for e in c["signals"]] for c in report["highlights"]}, "Different narrative review")
    clips = {c["rank"]: c for c in report["highlights"]}
    seen, mapped = set(), set()
    for c in n["candidates"]:
        key, rank, anchor = c["id"], c["rank"], c["anchor"]
        left, right = c["window"]
        a,b = c["suggested"]
        require(all(number(t) for t in (left,right,a,b,anchor)) and left <= a <= anchor < b <= right
                and key not in seen and number(c["score"]), "Invalid narrative bounds, score or ID")
        seen.add(key)
        if rank is None:
            seed = c["seed"]
            require(type(seed) is int and seed in c["rows"] and rows[str(seed)]["start"] == anchor
                    and key == f"text-{anchor}-{seed}", "Invalid transcript seed")
            signals = []
        else:
            clip = clips[rank]
            require(type(rank) is int and c["seed"] is None and key == f"highlight-{clip['id']}"
                    and anchor == clip["peak"] and rank not in mapped
                    and left <= clip["start"] and clip["end"] <= right, "Wrong highlight")
            mapped.add(rank)
            signals = clip["signals"]
        require(all(isinstance(c[k], list) for k in ("rows","hooks","payoffs","hook_events","payoff_events","context"))
                and c["rows"] == sorted(set(c["rows"])), "Invalid role or transcript list")
        for j in c["hook_events"] + c["payoff_events"]:
            require(type(j) is int and 0 <= j < len(signals), "Unknown signal")
        for i in c["hooks"] + c["payoffs"] + [x["row"] for x in c["context"]]:
            require(type(i) is int and i in c["rows"], "Unknown role row")
        for i in c["rows"]:
            row = rows[str(i)]
            require(type(i) is int and row["start"] < right and row["end"] > left and row["parts"]
                    and isinstance(row["signals"], list), "Row outside context")
            for p in row["parts"]:
                require(number(p["start"]) and number(p["end"])
                        and row["start"] <= p["start"] < p["end"] <= row["end"]
                        and isinstance(p["text"], str) and p["text"].strip() and p["precision"] in ("word","segment","cue"),
                        "Invalid transcript span")
    require(mapped == clips.keys(), "Missing highlight mapping")


def extras(report):
    return {c["id"]: c for c in report.get("narrative", {}).get("candidates", []) if c["rank"] is None}


def selector(value):
    return value if value.startswith("text-") else int(value)


def load_report(path, companion=None):
    require(path.is_file(), f"Analysis file not found: {path}")
    review = None
    if path.suffix.lower() in (".html", ".htm"):
        review = review_data(path)
        path = companion or path.with_suffix(".json")
        require(path.is_file(), f"Missing full analysis {path}. Supply the matching --analysis-json file")
    else:
        require(not companion, "--analysis-json requires an HTML --analysis report")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"Invalid analysis JSON {path}: {error}") from error
    require(isinstance(report, dict) and report.get("video_id") and isinstance(report.get("metadata"), dict)
            and (number(report.get("duration")) or report.get("duration_source") == "observed lower bound")
            and isinstance(report.get("highlights"), list) and (report["highlights"] or report.get("narrative")),
            f"Expected full analysis JSON with video ID, metadata, duration and highlights in {path}")
    clips = report["highlights"]
    for c in clips:
        require(isinstance(c, dict) and type(c.get("rank")) is int and c["rank"] > 0
                and all(number(c.get(k)) for k in ("start", "peak", "end"))
                and isinstance(c.get("peak_type"), str) and c["peak_type"],
                f"Invalid ranked highlight or missing peak data in {path}")
    if review:
        require(review["id"] == report["video_id"] and len(review["clips"]) == len(clips)
                and all(isinstance(summary, dict) and {"rank", "start", "end"} <= summary.keys()
                        and all(k in clip and clip[k] == v for k, v in summary.items())
                        for summary, clip in zip(review["clips"], clips)),
                f"HTML review and {path} disagree. Select the matching analysis pair")
    if "narrative" in report or review and "narrative" in review:
        try:
            check_extension(report, review)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
            report.pop("narrative", None)
            warnings.warn(f"Ignoring invalid or mismatched narrative data ({exc}). Using legacy highlights")
    require(clips or extras(report), "No usable candidates")
    return report


def extraction(analysis):
    candidates = [folder for folder in (analysis.parent, analysis.parent / "extraction")
                  if (folder / "extraction.json").is_file()]
    return candidates[0] if len(candidates) == 1 else None


def inputs(folder, analysis, ranks, companion=None):
    require(folder and folder.is_dir(), "Supply --input with the matching extraction directory")
    report = load_report(analysis, companion)
    manifest = json.loads((folder / "extraction.json").read_text())
    require(manifest.get("media") == "ok", "Extraction media did not pass validation")
    files = [p.resolve() for p in folder.glob("video.*") if p.suffix.lower() in
             (".mp4", ".mkv", ".webm", ".mov", ".m4v", ".ts", ".flv", ".avi")]
    require(len(files) == 1, "Expected exactly one extracted video")
    info = folder / "video.info.json"
    video_id = json.loads(info.read_text()).get("id") if info.exists() else folder.name
    require(video_id and video_id == report["video_id"], "Analysis and extraction IDs do not match")
    metadata = probe(files[0])
    streams = {s["codec_type"]: s for s in reversed(metadata["streams"])}
    require("audio" in streams and "video" in streams, "Missing audio or video")
    duration = float(metadata["format"]["duration"])
    if report.get("duration_source") != "observed lower bound":
        require(abs(duration - report["duration"]) <= 2, "Analysis duration mismatch")
    clips = {c["rank"]: c for c in report["highlights"]}
    require(len(clips) == len(report["highlights"]) and len(set(ranks)) == len(ranks)
            and set(ranks) <= clips.keys() | extras(report).keys(), "Unknown or duplicate rank")
    selected = []
    for i in ranks:
        if isinstance(i, int):
            selected.append(clips[i])
        else:
            c = extras(report)[i]
            a,b = c["suggested"]
            selected.append(dict(rank=None, id=i, start=a, end=b, peak=c["anchor"], peak_type="transcript"))
    for c in selected:
        require(0 <= c["start"] <= c["peak"] < c["end"] <= duration + .05, "Invalid clip bounds")
    windows = {c["rank"] or c["id"]: c["window"] for c in report.get("narrative", {}).get("candidates", [])}
    report["_duration"] = duration
    report["_windows"] = {i: windows.get(i, [max(0,c["start"]-30), min(duration,c["end"]+30)])
                          for i,c in zip(ranks,selected)}
    timed = []
    transcript = None
    for path in [*sorted(folder.glob("*.vtt")), folder / "transcript.jsonl"]:
        key = "captions" if path.suffix == ".vtt" else "transcription"
        if not path.exists() or report.get("sources", {}).get(key, "used") != "used":
            continue
        parts = []
        for a,b,raw,precision,speaker in cues(path,details=True):
            if b<=a or not any(a<end and b>start for start,end in report["_windows"].values()):
                continue
            text = re.sub(r"^>>(?!>)\s*", "", raw.strip())
            if text:
                parts.append(dict(start=a,end=b,text=text,precision=precision,speaker=speaker,turn=text!=raw.strip()))
                timed.append((a,b,text))
        report["_parts"] = parts
        transcript = str(path)
        break
    if not timed and report.get("narrative"):
        timed = sorted((p["start"],p["end"],p["text"]) for row in report["narrative"]["transcript"].values()
                       for p in row["parts"])
    return files[0], streams["video"], report, selected, transcript, timed


def manifest(folder):
    require(folder.is_dir(), f"Asset directory not found: {folder}. Check --assets")
    path = folder / "assets.json"
    require(path.is_file(), f"Missing asset manifest: {path}")
    entries = json.loads(path.read_text())
    require(isinstance(entries, list), f"Expected an array in {path}")
    ids = set()
    for a in entries:
        key = a["id"]
        require(re.fullmatch(r"[\w.-]+", key) and key not in ids, "Invalid or duplicate asset ID")
        ids.add(key)
        kind = a["kind"]
        require(kind in ("sfx", "music", "footage"), "Unknown asset kind")
    return entries


def permitted(a, rules, platform):
    kind = a["kind"]
    edit = "split" if kind == "footage" else kind
    flag = "allow_music" if kind == "music" else "allow_sound_effects"
    return (edit not in rules.get("prohibited_edits", []) and (edit == "split" or rules.get(flag))
            and a["id"] in rules.get("allowed_asset_ids", [a["id"]])
            and a.get("commercial") is True and isinstance(a.get("license"), str) and a["license"].strip()
            and all(isinstance(a.get(k), list) and v in a[k] for k, v in
                    [("platforms", platform), ("campaigns", rules["campaign_id"])]))


def assets(folder, rules, platform, split=None):
    result = []
    for a in manifest(folder) if folder else []:
        kind = a["kind"]
        if (kind == "footage" and a["id"] != split) or not permitted(a, rules, platform):
            continue
        result.append(validate_asset(folder, a))
    return result


def validate_asset(folder, a):
    kind = a["kind"]
    path = (folder / a["file"]).resolve()
    require(path.is_relative_to(folder.resolve()) and path.is_file(),
            f"Missing or invalid asset {a['id']}: {path}")
    metadata = probe(path)
    if kind == "footage":
        length = float(metadata["format"]["duration"])
        require(number(length) and length > 0 and number(a["cost"]), "Invalid footage duration or cost")
        require(any(s["codec_type"] == "video" and not s["disposition"]["attached_pic"]
                    for s in metadata["streams"]), "Split asset lacks video")
        return dict(a, path=str(path), duration=length)
    require(any(s["codec_type"] == "audio" for s in metadata["streams"]), "Asset lacks audio")
    length = float(metadata["format"]["duration"])
    require(number(length) and length > 0 and number(a["cost"]) and number(a["volume"]) and a["volume"] <= .3
            and a["volume"] > 0, "Check asset cost, duration or gain")
    require(isinstance(a.get("events", []), list), "Expected asset event list")
    if "beat_seconds" in a:
        require(number(a["beat_seconds"]) and a["beat_seconds"] < length, "Invalid beat marker")
    return dict(a, path=str(path), duration=length)


def plan(clip, timed, rules, profile, overlays, library, *, check_duration=True):
    start, end = clip["start"], clip["end"]
    duration = round(end - start, 6)
    if check_duration:
        require(profile["min_seconds"] <= duration <= profile["max_seconds"],
                f"Clip outside duration limits ({duration:g}s, campaign requires {profile['min_seconds']:g}–{profile['max_seconds']:g}s)")
    words = [(a, b, t) for a, b, t in timed if a < end and b > start]
    captions = [(round(max(a-start, 0), 6), round(min(b, end)-start, 6), t) for a,b,t in words]
    review = list(rules.get("manual_review", [])) + list(rules.get("submission_requirements", []))
    if overlays:
        review.append("Verify rendered mentions, text and watermark are visible")
    if rules.get("protect_creator_reputation"):
        review.append("Creator reputation and context")
    if rules.get("prohibited_topics"):
        review.append(f"Review topics: {rules['prohibited_topics']}")
    phrases, banned = rules.get("required_spoken_phrases", []), rules.get("prohibited_words", [])
    if phrases or banned:
        review.append("Confirm speech and transcript coverage against audio")
    spoken = " ".join(t for a,b,t in words if a >= start and b <= end)
    visible = " ".join([*(t for a,b,t in words), *overlays, *rules.get("required_hashtags", [])])
    require(not any(contains(visible, s) for s in banned), "Prohibited word")
    if words:
        require(all(contains(spoken, s) for s in phrases), "Required phrase missing from complete cues")
    blocked = set(rules.get("prohibited_edits", []))
    if "captions" in blocked:
        captions = []
    require(captions or not rules.get("required_captions"), "Required captions unavailable")
    if rules.get("required_captions"):
        review.append("Check caption accuracy and coverage")
    if any(len(t) > 36 for _,_,t in captions):
        review.append("Long caption cues")
    peak = dict(type=clip["peak_type"], source=clip["peak"], at=round(clip["peak"]-start, 6))
    events = []
    for hit in clip.get("audio_events", []):
        left, right = max(start, hit["start"]), min(end, hit["end"])
        if left < right:
            t = (left + right) / 2
            events.append(dict(type=hit["label"], source=t, at=round(t-start, 6)))
    events.append(peak)
    for signal in clip.get("signals", []):
        t = signal.get("matched_content_peak", signal.get("peak"))
        if t is not None and start <= t < end:
            events.append(dict(type=signal["metric"], source=t, at=round(t-start, 6)))
    presets = {"baseline": {}}
    for a in library:
        event = next((e for e in events if e["type"] in a.get("events", [])), None)
        if a.get("events") and not event:
            continue
        event = event or peak
        edit = dict(asset=a)
        if a["kind"] == "sfx":
            if duration - event["at"] < .05:
                continue
            edit.update(event=event, length=min(2, a["duration"], duration-event["at"]))
        elif "beat_seconds" in a:
            edit.update(event=event, seek=(a["beat_seconds"]-event["at"]) % a["duration"])
        presets[a["kind"] + "/" + a["id"]] = edit
    if "accent" not in blocked:
        for event in events:
            if duration-event["at"] >= .15:
                presets.setdefault("accent/" + event["type"], dict(event=event, length=min(.65, duration-event["at"])))
    if captions and "gold" not in blocked:
        presets["gold"] = dict(caption_color="gold")
    for name in ("color", "blur", "mono", "warm"):
        if name not in blocked:
            presets[name] = dict(layout="blur") if name == "blur" else dict(grade=name)
    return captions, review, presets


def context(report, clip, platform, country, account):
    meta = report["metadata"]
    features = dict(platform=platform, country=None if country == "ANY" else country,
                    creator=meta.get("channel") or meta.get("uploader"),
                    account=account, duration_minutes=(clip["end"]-clip["start"])/60, bias=1,
                    peak=clip["peak_type"], score=clip.get("score"))
    for tag in clip.get("vibes", []):
        features["vibe/"+tag] = 1
    for event in clip.get("audio_events", []):
        features["sound/"+event["label"]] = event["score"]
    for signal in clip.get("signals", []):
        key = "signal/" + signal["metric"]
        if signal.get("rank_fraction") is not None:
            features[key] = max(features.get(key, signal["rank_fraction"]), signal["rank_fraction"])
    return {k:v for k,v in features.items() if v is not None}
