"""SQLite is the training record. Replay eligible rows so corrections replace old rewards."""
import csv
import json
import random
import re
import sqlite3
from datetime import datetime, timezone

from editing import number, require


def readonly(path):
    require(path.is_file(), f"History not found: {path}. Select an existing SQLite history")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
    PRAGMA foreign_keys = ON;
    CREATE TABLE IF NOT EXISTS campaigns(id INTEGER PRIMARY KEY, rules TEXT UNIQUE NOT NULL);
    CREATE TABLE IF NOT EXISTS variants(
        variant_id TEXT PRIMARY KEY, source_id TEXT, campaign INTEGER REFERENCES campaigns,
        platform TEXT, country TEXT, preset TEXT, features TEXT, asset_cost REAL, path TEXT);
    CREATE TABLE IF NOT EXISTS feedback(
        variant_id TEXT PRIMARY KEY REFERENCES variants, platform TEXT, video_id TEXT,
        published TEXT, measured TEXT, data TEXT, mature INTEGER, basis TEXT,
        eligible_estimate REAL, audience_pct REAL, gross REAL, cost REAL, net REAL,
        UNIQUE(platform, video_id));
    """)
    return db


def snapshot(rules):
    return json.dumps(rules, sort_keys=True, allow_nan=False)


def register(db, rules, cfg, folder):
    with db:
        db.execute("INSERT OR IGNORE INTO campaigns(rules) VALUES (?)", (snapshot(rules),))
        db.execute("""INSERT INTO variants SELECT ?, ?, id, ?, ?, ?, ?, ?, ?
                      FROM campaigns WHERE rules=?""",
                   (cfg["variant_id"], cfg["source_id"], cfg["platform"], cfg["target_country"],
                    cfg["preset"], snapshot(cfg["features"]),
                    sum(cfg.get(k, {}).get("cost", 0) for k in ("asset", "footage"))
                    + sum(cfg[k]["asset"]["cost"] for k in ("music", "sfx") if k in cfg),
                    str(folder), snapshot(rules)))


def reward(data, rules, asset_cost):
    views = data.get("views")
    verified = data.get("eligible_views")
    geo = data.get("country_percentages")
    pct = data.get("eligible_audience_percentage")
    if geo is not None:
        require(isinstance(geo, dict) and all(re.fullmatch("[A-Z]{2}", k) and number(v)
                for k,v in geo.items()) and sum(geo.values()) <= 100.000001, "Invalid country percentages")
        markets = set(rules["eligible_countries"])
        if pct is None and (markets <= geo.keys() or abs(sum(geo.values())-100) < .000001):
            pct = sum(v for k,v in geo.items() if k in markets)
    if verified is not None and views is not None:
        require(verified <= views, "Eligible views exceed views")
    estimate = views * pct / 100 if views is not None and pct is not None else None
    eligible = verified if verified is not None else estimate
    minimum = rules.get("minimum_eligible_audience_percentage", 0)
    threshold = rules.get("minimum_eligible_views", 0)
    approved = data.get("approval")
    require(approved in (None, "pending", "approved", "rejected"), "Invalid approval")
    gross, basis = None, "unknown"
    if "actual_payout" in data:
        gross, basis = data["actual_payout"], "actual"
    elif approved == "rejected":
        gross, basis = 0, "rejected"
    elif approved != "pending" and (not rules.get("require_approval") or approved == "approved"):
        if (pct is not None and pct < minimum) or (eligible is not None and eligible < threshold):
            gross, basis = 0, "below threshold"
        elif (not minimum or pct is not None) and (not threshold or eligible is not None):
            if "estimated_payout" in data:
                gross, basis = data["estimated_payout"], "reported estimate"
            elif eligible is not None and "payout_per_1000_eligible_views" in rules:
                gross = eligible * rules["payout_per_1000_eligible_views"] / 1000
                basis = "verified views" if verified is not None else "estimated views"
            if gross is not None:
                gross = min(gross, rules.get("payout_cap", gross))
    production = data.get("production_cost", rules.get("production_cost"))
    render = data.get("render_cost", rules.get("render_cost"))
    cost = None if production is None or render is None else production + render + data.get("asset_cost", asset_cost)
    net = None if gross is None or cost is None else round(gross-cost, 6)
    require(all(x is None or number(x) for x in (estimate, gross, cost)), "Non-finite financial result")
    return basis, estimate, pct, gross, cost, net


def utc(value):
    time = datetime.fromisoformat(value)
    require(time.tzinfo is not None, "Use timestamps with a UTC offset")
    return time.astimezone(timezone.utc)


def feedback(db, path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f)) if path.suffix.lower() == ".csv" else json.load(f)
    return import_feedback(db, rows)


def import_feedback(db, rows):
    if isinstance(rows, dict):
        rows = [rows]
    require(isinstance(rows, list) and rows, "Expected feedback rows")
    results = []
    with db:
        for row in rows:
            require(isinstance(row, dict) and None not in row, "Malformed feedback row")
            d = {k:v for k,v in row.items() if v not in ("", None)}
            require(isinstance(d.get("account", ""), str), "Invalid account")
            v = db.execute("""SELECT * FROM variants JOIN campaigns ON campaign=id
                              WHERE variant_id=?""", (d["variant_id"],)).fetchone()
            require(v, "Unknown variant ID")
            rules = json.loads(v["rules"])
            for k, expected in dict(platform=v["platform"], source_id=v["source_id"],
                                    campaign_id=rules["campaign_id"], target_country=v["country"]).items():
                require(d.get(k, expected) == expected, f"Mismatched {k}")
            for key in ("views","eligible_views","unique_viewers","likes","comments","shares","saves",
                        "production_cost","render_cost","asset_cost","estimated_payout","actual_payout",
                        "eligible_audience_percentage","average_watch_seconds","completion_rate","rewatch_rate"):
                if key in d:
                    if isinstance(d[key], str):
                        d[key] = float(d[key])
                    require(number(d[key]), f"Invalid {key}")
                    if key in ("views","eligible_views","unique_viewers","likes","comments","shares","saves"):
                        require(int(d[key]) == d[key], f"Non-integer {key}")
            require(d.get("eligible_audience_percentage", 0) <= 100, "Invalid percentage")
            if isinstance(d.get("country_percentages"), str):
                d["country_percentages"] = json.loads(d["country_percentages"])
            published, measured = utc(d["published_at"]), utc(d["measured_at"])
            hours = (measured-published).total_seconds()/3600
            require(hours >= 0, "Measurement predates publication")
            window = rules.get("window_hours", 72)
            mature = window <= hours <= window * 1.05
            old = db.execute("SELECT * FROM feedback WHERE variant_id=?", (v["variant_id"],)).fetchone()
            video = str(d["video_id"]).strip()
            require(video, "Missing publication ID")
            if old:
                require(old["video_id"] == video and old["published"] == published.isoformat(),
                        "Variant already linked to a different publication")
                require((mature and not old["mature"]) or
                        (old["measured"] <= measured.isoformat() and (not old["mature"] or mature)),
                        "Cannot replace newer or in-window data with stale or off-window data")
                require(old["basis"] != "actual" or "actual_payout" in d, "Cannot drop confirmed payout")
            values = reward(d, rules, v["asset_cost"])
            db.execute("""INSERT INTO feedback VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(variant_id) DO UPDATE SET measured=excluded.measured, data=excluded.data,
                mature=excluded.mature, basis=excluded.basis, eligible_estimate=excluded.eligible_estimate,
                audience_pct=excluded.audience_pct, gross=excluded.gross, cost=excluded.cost, net=excluded.net""",
                (v["variant_id"], v["platform"], video, published.isoformat(), measured.isoformat(),
                 snapshot(d), mature, *values))
            results.append(dict(variant_id=v["variant_id"], in_window=mature, basis=values[0], net=values[-1]))
    return results


def choose(db, rules, presets, features, seed):
    # One first publication per source segment. Later reposts stay visible for audit.
    history = db.execute("""
        SELECT * FROM (
          SELECT v.*, f.net, f.mature, f.data,
                 row_number() OVER(PARTITION BY source_id ORDER BY published, variant_id) AS position
          FROM variants v JOIN campaigns ON campaign=id JOIN feedback f USING(variant_id)
          WHERE rules=?
        ) WHERE position=1 AND mature AND net IS NOT NULL ORDER BY variant_id""", (snapshot(rules),))
    rows = [r for r in history if r["preset"] in presets]
    arms = list(presets)
    rng = random.Random(seed)
    if len(rows) < 12 or len(set(r["preset"] for r in rows)) < 2:
        return rng.choice(arms), "random", len(rows)
    from mabwiser.mab import LearningPolicy, MAB
    from sklearn.feature_extraction import DictVectorizer

    decisions = [r["preset"] for r in rows]
    # Explore new presets without allowing unobserved arms to win by default on negative returns.
    supported = [a for a in arms if decisions.count(a) >= 3]
    if len(supported) < 2 or rng.random() < .2:
        return rng.choice(arms), "exploration", len(rows)
    rows = [r for r in rows if r["preset"] in supported]
    contextual = len(rows) >= 40
    policy = LearningPolicy.LinGreedy(epsilon=0) if contextual else LearningPolicy.EpsilonGreedy(epsilon=0)
    model = MAB(supported, policy, seed=seed)
    x = future = None
    if contextual:
        contexts = []
        for r in rows:
            ctx = json.loads(r["features"])
            if account := json.loads(r["data"]).get("account"):
                ctx["account"] = account
            contexts.append(ctx)
        vectorizer = DictVectorizer(sparse=False)
        x = vectorizer.fit_transform(contexts)
        future = vectorizer.transform([features])
    model.fit([r["preset"] for r in rows], [r["net"] for r in rows], x)
    return model.predict(future), "contextual" if contextual else "mean net", len(rows)


def status(db):
    return [dict(row) for row in db.execute("""
        SELECT json_extract(rules,'$.campaign_id') AS campaign_id, campaign AS rules_version,
               v.platform, country, preset,
               count(*) AS renders, count(f.video_id) AS published,
               count(CASE WHEN mature THEN net END) AS in_window_rewards,
               avg(CASE WHEN mature AND basis='actual' THEN net END) AS mean_actual_net,
               avg(CASE WHEN mature AND basis!='actual' THEN net END) AS mean_other_net,
               avg(CASE WHEN mature THEN audience_pct END) AS mean_eligible_pct
        FROM variants v JOIN campaigns ON campaign=id LEFT JOIN feedback f USING(variant_id)
        GROUP BY campaign,v.platform,country,preset ORDER BY campaign,v.platform,country,preset""")]
