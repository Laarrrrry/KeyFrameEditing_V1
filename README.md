# KeyFrameEditing V1

Render selected KeyframeAnalysis_V1 highlights for TikTok, Instagram Reels and YouTube Shorts. Train with controlled edits, publish manually and use measured net returns to choose later edits. Runs locally on CPU.

## Install

Tested on Fedora with Python 3.13 and FFmpeg 7.1.1. Install FFmpeg and FFprobe with source decoders, libass, AAC encoding, libx264 or libopenh264 encoding, and a suitable font such as Noto Sans. On Fedora check your build for H.264 decoding too.

```bash
ffmpeg -hide_banner -encoders | grep -E 'libx264|libopenh264|aac'
ffmpeg -hide_banner -filters | grep -w ass
ffprobe -version
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
```

## Render

Point `--input` at **one extraction directory** with extraction.json, video.*, video.info.json and optional video.*.vtt or transcript.jsonl. Pass the analyzer's JSON via `--analysis` or place highlights.json in the input directory. Video IDs and durations must agree. Both tagged and earlier untagged analyzer reports work. No upstream changes or new inference.

Edit [campaign.json](examples/campaign.json) for your real terms, mentions and costs. Its numbers and handle are examples. Then run from this directory.

```bash
source .venv/bin/activate
source_dir=/path/to/extracted/recording
analysis=/path/to/results/highlights.json

python main.py train --input "$source_dir" --analysis "$analysis" --ranks 1 \
  --campaign examples/campaign.json --platform youtube_shorts --target-country GB \
  --variants 5 --assets examples/assets

python main.py edit --input "$source_dir" --analysis "$analysis" --ranks 2 4 \
  --campaign examples/campaign.json --platform tiktok --target-country US --account creator
```

Omit `--target-country` or use `--target-country any` for no geographic preference in train or edit. Exports and status show ANY and the learner skips the target country feature. Campaign eligibility and payout thresholds still apply to actual audience data.

Rank defaults to 1. Use `--ranks 1 3` for two separate highlights. Platform choices are `tiktok`, `instagram_reels`, `youtube_shorts`. Add `--seed 42` for repeatable randomization with unchanged inputs and history. Use `--output DIR` to change the output root. Use the **same** SQLite file for every command, e.g. `python main.py --db /path/history.sqlite status`. Default is ./editing.sqlite. Keep the database and output outside extraction folders.

- Train defaults to baseline plus four distinct single changes. The available set depends on the evidence, campaign, aspect ratio and licensed assets. A request exceeding the legal set fails. Use `--variants 1` to randomize one assignment per clip. Edit chooses one automatically.
- Two terminal bars show overall render time processed and the current render, weighted by video seconds. FFmpeg supplies timestamps at 0.5 s intervals. tqdm smooths speed and ETA. Loading and validation use phase labels. Redirect stderr for plain logs. stdout lists completed paths.
- Each output/&lt;experiment&gt;/experiment.json holds the original candidate, source paths, campaign snapshot, seed, selection and planned IDs. A completed ID directory contains video.mp4, [editing_config.json](examples/editing_config.json), compliance.json and display.ass when needed. Staging prevents failed renders from appearing as completed videos. A failure stops that batch. Earlier validated folders remain usable. Reruns create new IDs.
- The config records FFmpeg arguments, source offset, selected assets and effect timing. For a replay use the same binaries, fonts and unmodified media, copy display.ass into an empty working directory, and run the recorded argument list there with subprocess.run and check=True. Only run commands from trusted configs. Keep these files private.

## Split screen

Place your authorized recording in `examples/assets/footage/gameplay.mp4`. In `examples/assets/assets.json`, edit the gameplay_01 entry with the actual license, commercial permission, campaign IDs, platforms and cost. Copy the entry with a distinct ID and path for each additional video.

Append `--assets examples/assets --split gameplay_01` to train or edit. The selected footage stays fixed across all variants. The top half fits the full highlight. The bottom half center-crops the selected video to fill, starting at zero and looping muted when necessary. Captions and grades apply over the composite. Omit --split for a single video. Campaigns can prohibit split via prohibited_edits or limit IDs via allowed_asset_ids. Feedback asset_cost overrides the combined cost of footage and added audio.

## Campaign and assets

Required keys are campaign_id, allowed_platforms and eligible_countries. See the [example](examples/campaign.json) and the supported keys in [editing.py](editing.py). Unknown keys fail. The editor preserves the highlight interval and the full image, including embedded gameplay and facecam. Time in the export equals source time minus highlight start, subject to frame and caption rounding. Audio windows use the midpoint of their overlap. Other cues use the analyzer's peak or matched content peak.

- Set width to 1080 (default) or 720. Output is vertical 9:16, 30 fps H.264, yuv420p, AAC stereo at 48 kHz, fast-start MP4. FFprobe checks the actual streams, durations, dimensions, size and bitrate. The product caps clips at 180 s and requires at least 3 s for Reels. Shorter campaign limits apply. Text margins vary by platform and are conservative design choices. Check previews after app changes. See [YouTube Shorts](https://support.google.com/youtube/answer/12779649), [encoding](https://support.google.com/youtube/answer/1722171), [TikTok](https://developers.tiktok.com/docs/en/content-posting-api-media-requirements) and [Meta Reels](https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api?entity=request-23987686-ab559ffb-8e2c-4b0a-b43a-5737b6d2f672).
- required_mentions and required_text are lists. watermark is a text string. Up to three short lines combined. required_watermark needs watermark. required_hashtags go in publication metadata for manual posting. required_captions needs usable cues. required_spoken_phrases checks complete cues. prohibited_words checks overlapping cues and overlays. Speech rules with missing evidence, visibility, prohibited_topics, protect_creator_reputation, submission_requirements and manual_review require human checks. Review every flagged video before release. Verify source rights and embedded audio separately.
- prohibited_edits accepts split, music, sfx, accent (brief event contrast and saturation), gold (caption color), color, mono, warm, blur (background) and captions. The baseline uses fit, original audio and available captions. No automatic silence cuts, reordered speech or blind foreground crops.
- [assets.json](examples/assets/assets.json) ships disabled with empty media directories. Add your authorized local audio, set commercial true, give license details, platforms, campaigns, positive volume up to 0.3 and per-use cost. Use stable unique IDs and change ID if the file or treatment changes. The campaign must opt in via allow_music or allow_sound_effects. Optionally restrict allowed_asset_ids. Rights declarations are trusted. A native platform library license may exclude embedded distribution.
- Tag each track manually in assets.json. Use genre for musical style (ambient, hip-hop), mood for feel (calm, tense, playful, triumphant), intensity for energy (low, medium, high) and bpm for known tempo. Leave unknown tags out. These labels are saved with the selected asset. Learning compares track IDs.
- Optional events lists match exact analyzer sound labels or metrics. SFX start on the matched event or the main peak and last up to 2 s. Music loops and ducks under source audio. An optional beat_seconds marker aligns a known beat to the event. No beat inference or bundled licensed tracks.

## Publish and learn

Publish selectively. Avoid near-duplicate uploads to the same audience. Randomize across comparable clips, balance posting times and accounts and log publication order. The [example CSV](examples/performance.csv) is synthetic. Replace its row with real data including the variant directory ID. JSON objects or arrays work too.

```bash
python main.py feedback --input performance.csv
python main.py status
```

- Required fields are variant_id, video_id (published post), published_at and measured_at with time zones. Use blank or null for unknowns. Use country percentages from 0 to 100 and fractions for completion and rewatch. Extra columns such as publication_order and rejection_reason are retained. One publication per variant and one variant per platform post. Reimport a **complete corrected row** with the same IDs and publication time. For a payout correction keep the original analytics collection time. Imports are transactional.
- window_hours accepts 24, 72 (default) or 168. The training window runs from that age to 5% later. Earlier and late-only readings are stored but excluded. One current snapshot per publication. In-window measurements take priority. Keep raw exports if you need a time series.
- Net equals actual payout less production, rendering and asset costs. Use one currency per campaign and enter explicit zeroes for free work. If actuals are absent, rejection earns zero gross. Otherwise approval rules, minimum eligible percentage and eligible views apply, then reported estimate or eligible views × rate / 1,000, capped per post. Verified eligible views take priority. Geography estimates require explicit eligible percentage, all eligible countries reported or a full distribution. Missing required inputs leave reward unknown.
- Status summarizes all publications by rule version, platform, country and preset. Learning uses only the earliest publication per source interval under identical campaign rules, across platforms. SQLite persists the evidence. The next edit automatically replays corrected rows. At 12 usable intervals and three observations each for at least two available presets, MABWiser compares mean net. At 40 supported intervals it fits a shared linear contextual policy using creator, account, platform, target country, duration, score, vibes, sound confidence and signal ranks where present. 20% random exploration includes new presets. Before these gates assignment is random. These are initial heuristics. Sparse or biased data can mislead, and estimates may differ from final payouts. No demonstrated revenue lift.

## Reuse and limits

[FFmpeg and FFprobe](https://ffmpeg.org/legal.html) (LGPL 2.1+ or GPL depending on build), [libass](https://github.com/libass/libass) (ISC), [OpenH264](https://github.com/cisco/openh264/blob/master/LICENSE) (BSD-2-Clause) or [x264](https://code.videolan.org/videolan/x264) (GPL 2+ for the open-source build) handle media. The analyzer's rolling-caption logic uses [webvtt-py](https://github.com/glut23/webvtt-py) (MIT). [tqdm](https://github.com/tqdm/tqdm) (MPL 2.0 and MIT) handles progress. [MABWiser](https://github.com/fidelity/mabwiser) (Apache 2.0) and its [scikit-learn](https://github.com/scikit-learn/scikit-learn) dependency (BSD-3-Clause) handle learning. SQLite is public domain.

[Clips AI](https://github.com/ClipsAI/clipsai) adds diarization for speaker crops. [Auto-Editor](https://github.com/WyattBlue/auto-editor) adds automatic cuts. Neither is needed for already ranked intervals. Smaller clipping apps informed the review only. MABWiser supports continuous returns and contextual policies. Binary Thompson sampling needs a different reward, and LinUCB requires tuning exploration to reward scale. Combinatorial optimization and a second online learner would add complexity before independent data exists.

- shortcut: fit preserves the whole frame but can shrink gameplay, add tracking only with reliable subject evidence.
- shortcut: one intervention per preset and manually supplied beats, expand after controlled trials justify combinations or beat analysis.
- shortcut: replay small campaign histories on selection, cache incremental state if profiling shows material cost.
- shortcut: no publishing APIs, dashboards or semantic inference, revisit when manual publication or review limits throughput.
