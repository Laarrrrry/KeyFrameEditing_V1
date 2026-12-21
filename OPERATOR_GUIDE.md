---
aliases:
  - KeyFrameEditing operator guide
  - Short-form editing and training
tags:
  - clipping
  - video-editing
  - reference
---

# KeyFrameEditing · Personal guide

> [!tip] Daily workflow
> [[#Start here|Open a terminal]] → [[#Render recipes|Render]] → [[#Publication checklist|Review and publish]] → [[#When to collect|Collect analytics]] → [[#What to submit|Import feedback]] → [[#Read status|Check results]]

## Quick links

- **Setup** · [[#Start here]] · [[#Campaigns]] · [[#Asset library]]
- **Editing** · [[#Music and sound effects]] · [[#Split footage]] · [[#Render recipes]]
- **Publishing** · [[#Publication checklist]] · [[#Post log template]] · [[#When to collect]]
- **Feedback** · [[#What to submit]] · [[#Check the reward]] · [[#Correct a payment or statistic]]
- **Training** · [[#How training works]] · [[#Which posts actually count?]] · [[#Read status]]
- **Maintenance** · [[#Back up before a large import]] · [[#Troubleshooting]]

## Start here

Open Bash in the editor repository. Use the menu or set the variables below for direct commands. Select a matching extraction and exported review from any directory.

```bash
source .venv/bin/activate
python command_builder.py
src="/path/to/extracted recording"
report="/path/to/review/highlights.html"
work="$(dirname "$PWD")/KeyFrameEditing-private"
db="$PWD/editing.sqlite"
```

Keep the matching JSON next to the HTML or add `--analysis-json "/path/to/full.json"` to the render command. A full JSON report can also be used directly. See [README.md](README.md) for installation, migration and saved presets. Run `python main.py train --help` or `python main.py edit --help` for flags.

> [!example] Try one short highlight in isolation
> This uses the example rules and writes to a separate practice database. The rendered mention is a placeholder. Keep this run private.

```bash
python main.py --db practice.sqlite train \
  --input "$src" --analysis "$report" --ranks 1 \
  --campaign examples/campaign.json --platform youtube_shorts \
  --variants 5 --output output/practice
python main.py --db practice.sqlite status
```

If the [existing sample](output/sample) is still on disk, you can inspect it without rendering again. Its database is `output/sample/sample.sqlite`.

**Choose a rank.** Open the HTML review or list the first ten candidates in your terminal. For a separate JSON path, pass it as the second argument after the report.

```bash
python - "$report" <<'PY'
import sys, editing
from pathlib import Path
clips = editing.load_report(*map(Path, sys.argv[1:]))["highlights"]
for c in clips[:10]:
    print(c["rank"], round(c["end"]-c["start"], 2), "seconds",
          c["peak_type"], c.get("vibes", []))
PY
```

Use the rank from this report. The analyzer's chronological ID can differ. The editor expects **one extraction directory**, its successful extraction.json, video file and matching analysis. Keep video.info.json and the VTT or transcript.jsonl beside the source. If highlights.json is there too, omit `--analysis`. No transcription or highlight detection runs during editing.

[[#Quick links|↑ Quick links]]

## Campaigns

Create private working copies once. These commands use a folder outside the repository and preserve existing files.

```bash
mkdir -p "$work/assets/"{music,sound_effects,footage} "$work/reports"
cp -n examples/campaign.json "$work/campaign.json"
cp -n examples/assets/assets.json "$work/assets/assets.json"
```

In later sessions restore the `work` variable along with the startup variables. Open the copied files in your text editor. Replace the demo campaign terms **before publishing**. Validate JSON syntax with `python -m json.tool "$work/campaign.json"`. The render command checks supported fields and values.

| Setting | What to enter |
|---|---|
| campaign_id | Stable campaign name. Use the exact same spelling in asset permissions. |
| allowed_platforms | List drawn from youtube_shorts, tiktok, instagram_reels. |
| eligible_countries | Nonempty list of two-letter uppercase market codes, e.g. US, GB, CA. |
| minimum_duration_seconds, maximum_duration_seconds | Allowed clip length. Choose a suitable rank. The editor rejects clips outside the limits. |
| width | 1080 by default or 720 for a smaller file. Height follows 9:16. |
| required_mentions, required_text | Lists of short lines to burn into the video. |
| required_watermark, watermark | Boolean requirement and actual watermark text. Overlays together allow up to three lines of 20 characters each. |
| required_hashtags | List including the # symbol. Copy these into the post yourself. |
| required_captions | True requires available timed text. Check spelling and coverage. |
| required_spoken_phrases, prohibited_words | Lists checked against transcript evidence. Listen to the clip if evidence is incomplete. |
| protect_creator_reputation, prohibited_topics | Boolean and list of topics requiring human judgment. |
| manual_review, submission_requirements | Lists of reminders to check before posting or submitting. |
| allow_music, allow_sound_effects | Set each permission explicitly. Omission disables the corresponding added audio. |
| allowed_asset_ids | Optional list restricting all added assets, including split footage. An empty list allows none. |
| prohibited_edits | List drawn from split, music, sfx, accent, gold, color, mono, warm, blur, captions. |
| require_approval | If true, an estimate waits for approval. Rejection gives zero gross unless an actual payout is supplied. |
| minimum_eligible_audience_percentage, minimum_eligible_views | Percentage from 0 to 100 and qualifying view count. |
| payout_per_1000_eligible_views, payout_cap | Rate and optional per-post maximum, in one consistent currency. |
| production_cost, render_cost | Separate per-post amounts. Use explicit zeroes for free work. Asset costs are added separately. |
| window_hours | 24, 72 or 168. Defaults to 72. |

> [!info] Country preference and payout eligibility are separate
> Omit `--target-country` or use `--target-country any` to skip country targeting. Use `--target-country GB` to supply a specific eligible market. ANY does not make every view payable. The current campaign format still requires an eligible country list. It has no worldwide wildcard.

> [!warning] Keep campaign rules stable
> Each render stores the complete rules. Editing the rate, cost, mention or even a list order can create a separate learning history under the same campaign ID. Use feedback cost overrides for varying per-post expenses. Preserve old campaign copies so you can reproduce earlier decisions. Changing the file does not rewrite prior publication terms.

[[#Quick links|↑ Quick links]]

## Asset library

1. Copy authorized media into the appropriate folder under `$work/assets`.
2. Edit `$work/assets/assets.json`. Keep one JSON array of entries. Use [the template](examples/assets/assets.json) as a starting point. File paths are relative to the manifest directory.
3. Give every asset a unique ID using letters, numbers, underscores, periods or hyphens. Keep that ID tied to the same file and treatment. Use a fresh ID when replacing a track or changing its mix substantially.
4. Supply the actual license description, commercial permission, allowed platforms, campaign IDs and per-use cost. The program trusts these declarations. Leave unauthorized entries disabled. Check rights to the original recording and its existing audio separately.
5. The editor automatically uses the sibling library. Override it with `--assets DIR` or disable it with `--no-assets`.

### Music and sound effects

For a track named night.ogg in the music folder, an entry could look like this. The example stays disabled until you verify permission and update its fields.

```json
{
  "id": "night_01", "kind": "music", "file": "music/night.ogg",
  "genre": "ambient", "mood": "tense", "intensity": "low", "bpm": 90,
  "volume": 0.08, "beat_seconds": 2.5,
  "commercial": false, "license": "", "cost": 0,
  "platforms": ["youtube_shorts"], "campaigns": ["demo"]
}
```

- **Genre** describes the musical style, e.g. ambient, electronic or hip-hop. **Mood** describes the feeling, e.g. playful, tense, calm or triumphant. **Intensity** describes energy. A tense track can have low intensity. Use consistent spellings and omit unknown labels.
- BPM is optional descriptive metadata. `beat_seconds` is a timestamp inside the track, in seconds. Set it to a beat you want aligned to an event. Music loops and ducks under the source audio. Omit the marker if unsure.
- Both audio kinds require a volume greater than 0 and at most 0.3. Preview the mix on a phone. The learner compares asset IDs. It does not classify songs or transfer performance to other songs based on their mood.
- For `kind: sfx`, use a short file in sound_effects. The editor plays up to two seconds. Optional `"events": ["Applause", "rise_db"]` restricts either audio kind to matching event labels or metrics. Copy the exact spelling from the highlight. Without a restriction, timing uses the main peak.
- Adding a track makes it a candidate. To select a particular permitted track or sound effect, save a custom style in the visual editor. The built-in presets choose among eligible assets automatically.

### Split footage

Copy the file into footage, register it as kind **footage**, and select its ID with `--split gameplay_01`. Use the exact file name and extension in the manifest. The top half fits the full highlight. The lower half center-crops the secondary video, starts at zero, loops if needed and stays muted. The split is fixed across the batch, including the baseline. Omit the flag for a single image. Check cropping and caption placement. Custom styles can store the footage ID, change the split ratio and swap panel order. Use the Framing controls for these settings.

[[#Quick links|↑ Quick links]]

## Visual styles

From the menu choose **10 · Visual style editor**, or use **Review → 6** while building an edit or training command. Pick a preview session. On the Mac, paste the printed SSH tunnel command into a second terminal and leave it running. Open the complete private URL printed on Linux. See [studio instructions](README.md#visual-style-editor) for other startup options.

- Choose a starting point and try Captions, Framing, Color, Peak effect, Audio and Branding. Scrub and compare at the same instant, then check the five-second sample with sound. Review how cropping affects faces and overlays. The example campaign includes a placeholder mention.
- Save the style and enable it for editing and training. Exit the editor with Ctrl+C on Linux. **Review → 5** selects the saved style. For direct commands append `--style gaming_clean` to use that enabled name or `--style auto` to use the learner. Omit `--style` to keep using the original recipes.
- Styles and revisions live under `$work/styles`. The learner compares whole revisions. A changed style gets a new history. Each rendered configuration retains its exact settings. Disabled styles stay available for adjustment in the editor.

## Render recipes

After editing the private campaign, define a Bash array of common options. Replace the account placeholder with the stable name you use in feedback. Recreate the array after changing the source, report, platform or account.

```bash
common=(--input "$src" --analysis "$report" --campaign "$work/campaign.json"
        --platform youtube_shorts --account my_account)
```

Choose **one** of these recipes for a run. Adjust ranks to the current report.

```bash
# Compare five versions of one interval
python main.py --db "$db" train "${common[@]}" --ranks 1 --variants 5

# Assign one random legal preset to each of three different highlights
python main.py --db "$db" train "${common[@]}" --ranks 2 4 7 --variants 1

# Let the current policy select one version
python main.py --db "$db" edit "${common[@]}" --ranks 3

# Fix the lower video and let the policy choose the remaining edit
python main.py --db "$db" edit "${common[@]}" --ranks 6 --split gameplay_01
```

- Put `--db` **before** the subcommand. Use the same database throughout. The default is editing.sqlite in the current directory. A typo can create a fresh database.
- Omitted ranks default to 1. Five variants for three ranks means 15 exports. Start small. Each batch is planned before rendering. One incompatible highlight can block the batch.
- `--output DIR` changes the export root. Keep it and the database outside the source directory. `--seed 42` helps repeat an experiment with unchanged inputs and history. Avoid reusing one seed for independent random assignments.
- Progress shows overall video seconds and the active render. Loading and validation show labels. Redirecting stderr suppresses redraws. stdout lists completed video paths.
- The baseline includes available captions, mandatory overlays and any requested split. Other presets change one aspect such as music, SFX, a short event accent, gold captions, color, blurred background, monochrome or warmth. Blur is unavailable for split or native 9:16 input.

[[#Quick links|↑ Quick links]]

## Publication checklist

Each rank creates an experiment folder under output. The **variant ID is the folder immediately containing video.mp4**.

| File | What to look for |
|---|---|
| experiment.json | Original rank, boundaries, signals, candidates, policy, observation count, planned variant IDs and campaign snapshot |
| VARIANT_ID/video.mp4 | Finished video for manual upload |
| VARIANT_ID/editing_config.json | Exact variant ID, source ID, platform, target, preset, assets, timeline and FFmpeg arguments |
| VARIANT_ID/compliance.json | Technical checks, review reminders and publication hashtags |
| VARIANT_ID/display.ass | Timed captions and overlays when present |

- [ ] Watch the entire file with audio. Check context, rights, speech accuracy, visibility, platform preview, campaign text and any secondary footage. Resolve every review item. A technical pass cannot establish campaign approval.
- [ ] Publish selectively. For comparable experiments use one version per source interval. Avoid posting all five near-duplicates. Apply required hashtags, mentions and submission steps manually.
- [ ] Save the variant ID, **published platform post ID**, account, exact publication time with UTC offset, platform and post URL immediately. Keep IDs as text in spreadsheets to prevent rounding.
- [ ] Schedule collection for the campaign window. Keep original analytics exports and payment records separately.
- [ ] Report successful, unsuccessful and rejected posts consistently. Omitting poor outcomes can bias selection.

> [!warning] Manual edits count when the saved configuration describes the published video
> Choosing a generated variant or specifying split footage is fine. If you replace music, recut the video or add effects in another editor, keep that result in a separate log. Importing it under the original ID would credit the wrong edit. External videos without a registered variant cannot be imported directly.

### Post log template

Copy this block into a new note for each published clip. Use the [[#When to collect|measurement window]] to set the collection time. The log is for personal tracking. Import the actual results with [[#What to submit|CSV or JSON]].

```markdown
## Post record

- Campaign and rules version —
- Platform and account —
- Highlight rank and source ID —
- Variant ID and preset —
- Split footage or added audio —
- Post ID and URL —
- Published at with UTC offset —
- Analytics window opens / closes —
- Measured at with UTC offset —
- Approval or rejection reason —
- Estimated payout / actual payout —
- Production / render / asset costs —
- Feedback file and net result —

- [ ] Reviewed the final upload and checked campaign requirements
- [ ] Saved post and variant IDs
- [ ] Collected analytics inside the window
- [ ] Imported feedback and checked in_window and net
- [ ] Updated confirmed payment when available
```

[[#Quick links|↑ Quick links]]

## Feedback

### When to collect

The program computes elapsed time from published_at to measured_at. Both need a timezone. Use UTC timestamps ending in Z or local timestamps with the correct offset. The accepted interval includes both endpoints.

| Campaign window | Earliest reading | Latest reading |
|---|---|---|
| 24 hours | 24 h | 25 h 12 min |
| 72 hours | 72 h | 75 h 36 min |
| 168 hours | 168 h | 176 h 24 min |

For a Monday 13:00 UTC post with a 72-hour window, collect Thursday from 13:00 through 16:36 UTC. Aim for the beginning. Earlier or late-only readings can be stored but do not train the policy. Waiting longer after importing an early reading does not mature it automatically. Collect and import a new reading.

### What to submit

Use [the CSV template](examples/performance.csv) or a JSON object or array. Replace the fictional data. JSON is convenient for country distributions. Below is a synthetic example using the demo rules.

```json
{
  "variant_id": "REPLACE_WITH_VARIANT_ID",
  "video_id": "REPLACE_WITH_PLATFORM_POST_ID",
  "account": "my_account",
  "published_at": "2026-01-01T13:00:00Z",
  "measured_at": "2026-01-04T13:00:00Z",
  "views": 40000,
  "country_percentages": {"US": 65, "GB": 15, "FR": 20},
  "approval": "approved",
  "production_cost": 0.50,
  "render_cost": 0.02
}
```

| Fields | How to fill them |
|---|---|
| variant_id, video_id, published_at, measured_at | Required. video_id identifies the published post, distinct from the extraction recording ID. |
| platform, campaign_id, source_id, target_country | Optional checks. Copy exactly from editing_config.json if included. Use ANY for untargeted renders. |
| account | Actual publishing account. Keep naming consistent across runs. |
| views, unique_viewers, eligible_views | Whole counts. Reserve eligible_views for verified figures. |
| country_percentages, eligible_audience_percentage | Percentages from 0 to 100. Use uppercase country codes and omit unknown countries. An explicit eligible percentage takes priority. |
| average_watch_seconds, completion_rate, rewatch_rate | Record seconds and use fractions for rates, e.g. 0.8 for 80%. |
| likes, comments, shares, saves | Whole counts. Extra fields such as publication_order and post_url are retained. |
| approval, rejection_reason | pending, approved or rejected. Record why a rejection occurred. |
| estimated_payout, actual_payout | Gross amounts before expenses. Enter confirmed zero only when verified. |
| production_cost, render_cost, asset_cost | Per-post overrides. Asset cost overrides the combined added audio and footage costs. Avoid double counting. |

Blank CSV fields and JSON null mean missing. Use plain numbers without currency signs, thousands separators or percent signs. The CSV example demonstrates quoting a JSON country mapping.

Save the completed file in your private reports directory. Run the matching import command.

```bash
python main.py --db "$db" feedback --input "$work/reports/post.json"
# Or import a batch
python main.py --db "$db" feedback --input "$work/reports/batch.csv"
python main.py --db "$db" status
```

An import returns the variant ID, in_window, basis and net. A whole batch rolls back if any row fails. Correct the bad row and retry.

### Check the reward

> [!summary] Net = gross payout − production cost − render cost − asset cost
> The policy uses this net amount. Views and engagement alone do not train it.

1. Confirmed actual payout takes precedence. Without one, rejection gives zero gross. Pending approval, or missing required approval, leaves gross unknown.
2. For estimates, verified eligible views take priority. Otherwise the editor multiplies total views by eligible audience share. It can derive that share when all eligible markets are reported or the distribution totals 100%. A verified view count alone cannot prove a separate audience percentage requirement.
3. A known failed minimum gives zero gross. When requirements are met, the program uses reported estimated payout or eligible views × rate / 1,000, subject to the cap.
4. Missing necessary amounts leave net unknown. A rejected post with costs can have negative net.

In the synthetic example above, 80% of 40,000 gives 32,000 estimated eligible views. At 2 per thousand, gross is 64. With no paid assets and costs of 0.52, net is **63.48**. A later confirmed gross of 58 changes net to **57.48**.

### Correct a payment or statistic

Keep a copy of the earlier file. Resubmit the **entire row** with the same variant ID, post ID and publication time. Add actual_payout or correct the relevant fields. For a payment arriving later, retain the original analytics measurement timestamp. Never backdate a new reading. Omitted fields can disappear during replacement.

The database keeps one current snapshot per variant. A valid in-window reading takes priority over off-window data. A stale or off-window replacement of an in-window reading is rejected. A confirmed payout cannot be dropped. One variant links to one post and a platform post cannot be assigned to two variants.

[[#Quick links|↑ Quick links]]

## How training works

**Rendering creates choices. Feedback supplies evidence. Edit uses that evidence.** There is no separate model-training command.

- `train --variants 5` helps compare alternatives visually. With multiple built-in variants the planner includes baseline, then one preset from each available category before extras. The first eligible library entries can appear repeatedly. Five renders alone provide zero observations.
- `train --variants 1` selects a random candidate for each rank, possibly baseline. This is useful for gathering data without hand-picking winners. Spread comparable clips across similar accounts and time slots. Track posting order and avoid assigning all promising clips to one style.
- `edit` works from the first day. It reads the database each run, so a correction affects the next selection. Keep submitting results from edit as well as train. Publication and analytics collection remain manual. There are no manual or auto subcommands.

### Which posts actually count?

For the exact same campaign rules, the earliest reported publication of each source interval wins, even across platforms. An interval is the recording ID plus start and end times. Selection of the first publication happens **before** checking the window, reward or preset. A later duplicate cannot rescue an incomplete first record. Only an in-window first publication with known net and a currently available preset qualifies.

| Condition | Selection |
|---|---|
| Fewer than 12 eligible records or fewer than two observed presets | Random legal preset |
| Fewer than two presets with at least three records each | Continue exploring |
| Enough evidence | 20% chance of random exploration across all available presets |
| Remaining choices with fewer than 40 records on supported presets | Compare mean net among presets with at least three records |
| Remaining choices with at least 40 supported records | Contextual linear selection among supported presets |

These are operating thresholds, not proof of a reliable winner. The contextual model can use creator, posting account, platform, country when specified, duration, peak, score, vibes, sound scores, signal ranks and selected split ID. It chooses a preset. You still choose the source, campaign, platform and split. Mood labels, personal judgment and outside edits are not inferred. Estimated and actual net both participate. Treat apparent improvements cautiously when accounts, source quality or posting conditions differ.

### Read status

`python main.py --db "$db" status` groups by rules version, platform, country and preset. Compare like groups. An empty list means this database has no registered renders.

- renders counts completed variants. published counts variants with an imported report.
- in_window_rewards counts in-window records with a known net, including duplicates that selection may exclude.
- mean_actual_net uses confirmed payouts. mean_other_net includes estimates and non-actual zero-gross outcomes. mean_eligible_pct averages available in-window audience percentages. Null means no applicable value.
- For an individual decision, open experiment.json. Read policy, observations and candidates. The observation count for a contextual or mean-net choice reflects supported presets. Training batches have no selection history count.

[[#Quick links|↑ Quick links]]

## Maintenance

### Back up before a large import

Preserve the SQLite database, campaign versions, manifests, media, render folders and raw reports. The database contains the mapping from variant IDs to historical terms. A video alone cannot restore it. Run this after defining the session variables.

```bash
python - "$db" "$work" <<'PY'
import sqlite3, sys
from contextlib import closing
from datetime import datetime
from pathlib import Path
src, folder = map(Path, sys.argv[1:])
dest = folder / datetime.now().strftime("editing-%Y%m%d-%H%M%S-%f.sqlite")
with closing(sqlite3.connect(src.as_uri() + "?mode=ro", uri=True)) as original:
    with closing(sqlite3.connect(dest)) as backup:
        original.backup(backup)
print(dest)
PY
```

Check a backup using `python main.py --db /full/path/to/backup.sqlite status` after confirming the filename. To resume from it, point the db variable at a working copy. Keep the original backup untouched.

### Troubleshooting

| Symptom | First check |
|---|---|
| Missing Python package | Activate .venv in the project directory. Check `python -m pip check`. |
| Unknown rank or ID mismatch | Open the matching report for that extraction. Check for duplicate rank arguments. |
| Duration violation | Pick a different highlight within the actual limits. |
| Too few legal presets | Reduce --variants. Check captions, available events, asset permissions and prohibited edits. |
| Music or SFX missing | Check --assets, campaign switches, commercial flag, license, exact platform and campaign lists, event spelling and selected preset. |
| Split unavailable | Check --split ID, manifest kind, allowed_asset_ids, prohibited_edits and file path. |
| Render failed halfway | Inspect stderr. Keep previously completed folders. Rerun only necessary ranks. Reruns produce fresh IDs. |
| Unknown variant ID or empty status | Check the exact database path and use the variant folder ID. The experiment ID identifies the batch. |
| Net is null | Check required approval, audience data, payout rate and separate production and rendering costs. |
| Editor keeps choosing randomly | Check campaign changes, duplicate intervals, measurement age, missing rewards and whether old presets are available. Exploration continues after training. |
| Already linked to another post | Check your saved IDs and publication time. There is no CLI command to relink an incorrectly assigned post. Preserve the database before attempting recovery. |

For an offline self-check run `python -m unittest -v`. Tests use temporary data. Keep synthetic feedback in a separate database and preserve the real publication history.

[[#Quick links|↑ Quick links]]
