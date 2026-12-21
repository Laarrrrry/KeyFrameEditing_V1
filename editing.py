"""Read DataExtraction and KeyframeAnalysis_V1 sidecars. Plan legal, single-change edits."""
import json
import math
import re
from html import unescape

import webvtt

from media import probe

# Conservative short-form envelope, including the account-independent TikTok limit.
PROFILES = {
    "youtube_shorts": dict(min_seconds=0, caption_margin=450),
    "instagram_reels": dict(min_seconds=3, caption_margin=510),
    "tiktok": dict(min_seconds=0, caption_margin=550),
}
LISTS = {"allowed_platforms", "eligible_countries", "required_mentions", "required_text",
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


def campaign(rules, platform, country):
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
    require(country == "ANY" or country in rules["eligible_countries"], "Ineligible target")
    require(all(re.fullmatch("[A-Z]{2}", c) for c in rules["eligible_countries"]), "Use two-letter countries")
    require(rules.get("minimum_eligible_audience_percentage", 0) <= 100, "Invalid audience threshold")
    require(set(rules.get("prohibited_edits", [])) <= EDITS, "Unknown prohibited edit")
    require(type(rules.get("width", 1080)) is int and rules.get("width", 1080) in (720, 1080),
            "Choose width 720 or 1080")
    require(rules.get("window_hours", 72) in (24, 72, 168), "Unsupported measurement window")
    require(all(re.fullmatch(r"#[\w]+", tag) for tag in rules.get("required_hashtags", [])), "Bad hashtag")
    if rules.get("required_watermark"):
        require(rules.get("watermark"), "Provide watermark text")
    lines = [*rules.get("required_mentions", []), *rules.get("required_text", [])]
    if "watermark" in rules:
        lines.append(rules["watermark"])
    require(len(lines) <= 3 and all(isinstance(s, str) and 0 < len(s.strip()) <= 20
            and s.isprintable() and not set(s) & set("{}\\") for s in lines), "Unsafe or oversized overlay")
    profile = dict(PROFILES[platform], width=rules.get("width", 1080), fps=30,
                   max_seconds=min(180, rules.get("maximum_duration_seconds", 180)))
    profile["min_seconds"] = max(profile["min_seconds"], rules.get("minimum_duration_seconds", 0))
    return profile, lines


def cues(path):
    # Adapted from KeyframeAnalysis_V1.analyze.cues, including rolling YouTube lines.
    if path.suffix == ".jsonl":
        with path.open() as stream:
            for line in stream:
                segment = json.loads(line)
                for part in segment.get("words") or [segment]:
                    yield part["start"], part["end"], part.get("word", part.get("text", ""))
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
            yield a, b, unescape(re.sub(r"<[^>]+>", "", text))


def inputs(folder, analysis, ranks):
    require(folder.is_dir(), "Input must be an extraction directory")
    report = json.loads(analysis.read_text())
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
            and set(ranks) <= clips.keys(), "Unknown or duplicate rank")
    selected = [clips[i] for i in ranks]
    for c in selected:
        require(0 <= c["start"] <= c["peak"] < c["end"] <= duration + .05, "Invalid clip bounds")
    timed = []
    transcript = None
    for path in [*sorted(folder.glob("*.vtt")), folder / "transcript.jsonl"]:
        key = "captions" if path.suffix == ".vtt" else "transcription"
        if not path.exists() or report.get("sources", {}).get(key, "used") != "used":
            continue
        timed = [(a, b, t.strip()) for a, b, t in cues(path) if b > a and t.strip()
                 and any(a < c["end"] and b > c["start"] for c in selected)]
        transcript = str(path)
        break
    return files[0], streams["video"], report, selected, transcript, timed


def assets(folder, rules, platform, split=None):
    if not folder:
        return []
    result, ids = [], set()
    for a in json.loads((folder / "assets.json").read_text()):
        key = a["id"]
        require(re.fullmatch(r"[\w.-]+", key) and key not in ids, "Invalid or duplicate asset ID")
        ids.add(key)
        kind = a["kind"]
        require(kind in ("sfx", "music", "footage"), "Unknown asset kind")
        if kind == "footage" and (key != split or "split" in rules.get("prohibited_edits", [])):
            continue
        flag = "allow_music" if kind == "music" else "allow_sound_effects"
        if kind != "footage" and (not rules.get(flag) or kind in rules.get("prohibited_edits", [])):
            continue
        if key not in rules.get("allowed_asset_ids", ids):
            continue
        if a.get("commercial") is not True or not isinstance(a.get("license"), str) or not a["license"].strip():
            continue
        if not all(isinstance(a.get(k), list) and v in a[k] for k, v in
                   [("platforms", platform), ("campaigns", rules["campaign_id"])]):
            continue
        path = (folder / a["file"]).resolve()
        require(path.is_relative_to(folder.resolve()) and path.is_file(), "Invalid asset path")
        metadata = probe(path)
        if kind == "footage":
            length = float(metadata["format"]["duration"])
            require(number(length) and length > 0 and number(a["cost"]), "Invalid footage duration or cost")
            require(any(s["codec_type"] == "video" and not s["disposition"]["attached_pic"]
                        for s in metadata["streams"]), "Split asset lacks video")
            result.append(dict(a, path=str(path), duration=length))
            continue
        require(any(s["codec_type"] == "audio" for s in metadata["streams"]), "Asset lacks audio")
        length = float(metadata["format"]["duration"])
        require(number(length) and length > 0 and number(a["cost"]) and number(a["volume"]) and a["volume"] <= .3
                and a["volume"] > 0, "Check asset cost, duration or gain")
        require(isinstance(a.get("events", []), list), "Expected asset event list")
        if "beat_seconds" in a:
            require(number(a["beat_seconds"]) and a["beat_seconds"] < length, "Invalid beat marker")
        result.append(dict(a, path=str(path), duration=length))
    return result


def plan(clip, timed, rules, profile, overlays, library):
    start, end = clip["start"], clip["end"]
    duration = round(end - start, 6)
    require(profile["min_seconds"] <= duration <= profile["max_seconds"], "Clip outside duration limits")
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
    def contains(text, phrase):
        return bool(re.search(r"(?<!\w)" + re.escape(phrase.casefold()) + r"(?!\w)", text.casefold()))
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
