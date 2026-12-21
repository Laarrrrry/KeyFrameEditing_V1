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

## Interactive workflow

Activate the environment and run `python command_builder.py`. Press Enter for a displayed default, 0 to go back in a menu, or `/back` at a text prompt. Enter paths with spaces directly. Relative paths start in your terminal's working directory and `~` expands to your home directory.

1. Choose **Create edited clips** or **Train editing system**. For training, create a fresh SQLite history or continue an existing one. Both modes start from ranked reports. Training renders controlled variants, publication feedback supplies rewards, and editing uses the selected history.
2. Select a report by path, directory or previous selection. Supply any missing companion JSON and extraction directory. Choose a campaign and one permitted platform, then enter ranks separated by spaces. Each rank produces one edit or the chosen number of training variants.
3. **Modify settings** changes individual inputs, output, history, library and split footage. Advanced settings include account, country, seed and the companion JSON for HTML. **Save campaign copy** lets you adjust duration limits, width, caption requirements, audio permissions and prohibited edits in a new `.keyframe/campaigns/` JSON file. Follow the actual campaign terms. Changed rules have separate learning histories. The builder defaults to the repository's `output/` and `editing.sqlite`.
4. **Save preset** stores the CLI arguments in Git-ignored `.keyframe/*.args`. Open **Campaigns and presets** to reload them. **Reuse previous session** restores the last printed or launched edit or training job separately. The builder remembers absolute input paths. Reselect moved files and save again after relocating them.
5. **Print command only** validates and prints a shell-quoted command without rendering. **Execute** checks the plan, shows the planned edits and asks for confirmation. Commands run in the current Python environment with normal progress, errors and Ctrl+C. The CLI remains independent of the menu.

Use **Provide publication feedback** to pick a registered clip and enter real measurements or import CSV/JSON. Review the reward preview before confirming a write. Generated feedback files stay in `.keyframe/`, including print-only drafts. **Evaluate results** runs read-only `status`. **Inspect training data** shows registered clips, missing exports, feedback, and report tags. The builder discovers local histories, campaigns in `campaigns/` or the private directory, and performance files in the private `reports/` directory. Custom paths also work.

## Visual style editor

Select **10 · Visual style editor** in `python command_builder.py`. Pick your last session, a saved preset, a report and one or more ranks, or the temporary motion sample. From an edit or train job, **Review → 6** opens the selected clips directly. The studio uses that job's source, campaign, platform and asset library. It never publishes, registers a training sample or writes into the output directory.

You can also start it directly on the Linux laptop.

```bash
source .venv/bin/activate
python style_editor.py                         # Last edit, or a motion sample on a fresh install
python style_editor.py --session .keyframe/last-train.args
python style_editor.py --demo --port 8766      # Use another port if 8765 is busy
```

Run one command at a time. The studio listens only on `127.0.0.1`. On Linux, open the full private URL printed in the terminal. **From your Mac**, keep the Linux session running and paste the printed SSH tunnel command into a second Mac Terminal. If you normally use an SSH alias such as `clipping`, you can instead use the following with the default port.

```bash
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 clipping
```

Leave the tunnel open. A quiet terminal is normal. Open the full URL from the first terminal in the Mac browser, including the key after `#`. Keep that link private. The key changes each time you start the studio. Press Ctrl+C in the Linux terminal to return to the menu and in the tunnel terminal to close the connection.

### Design, preview and approve

1. Start with **Studio clean**, **Impact**, **Split focus**, **Editorial**, a saved style, or **+**. Each starting point is an editable draft. Choose a rank under **Preview source** if the session has several.
2. Adjust the inspector. **Captions** controls available timed text. **Framing** crops and positions the source, controls padding, border and blur, or places a licensed gameplay panel above or below the main image. The final canvas stays 9:16. **Color** sets the grade. **Peak effect** sets the punch-in and color boost at the analyzer's peak. **Audio** lets you combine an eligible music bed and sound effect, adjust their levels relative to manifest volume, duck the bed under speech and fade out. **Branding** positions and sizes the campaign text and lets you add a short watermark within the combined three-line limit. The campaign’s required wording is preserved.
3. Scrub the timeline or click the diamond to jump to the peak. **Guides** are a composition aid and never appear in exports. **Compare** shows another starting point or saved style at the same timestamp. **Preview 5s** renders a temporary H.264/AAC sample with FFmpeg. Near the end it backs up to fit the sample, or uses the whole clip if shorter. Playback needs an MP4-capable browser. Stills use the same filters at reduced display resolution. Check faces, text wrapping, brand visibility and audio before publishing. Linux font availability affects rendering.
4. **Save style** with a short name such as `gaming_clean`. Turn on **Enable for editing and training** to make it selectable. Keep unfinished designs disabled. **Manage style** changes availability. **Duplicate** creates a separate design. Editing and saving a style increments its version. **Version history** loads earlier settings as a draft. Saving a restored draft creates a new revision. Undo and redo work within the current draft.
5. Close the studio with Ctrl+C, then choose **Review → 5 · Choose visual style** on your edit or training job. Select a name, **Auto** or the original built-in presets. A saved job references the current enabled version by name. If you update a style, review the job again before running it.

Private style files are created on first save in `../KeyFrameEditing-private/styles/<name>.json`. Each export includes a snapshot in editing_config.json. The existing feedback and status commands identify style choices by name, version and a settings fingerprint. Adjusting a design starts a separate reward history. Disabling and enabling an unchanged style preserves its history.

### Direct style commands

After enabling your styles, replace the paths and example terms with your own.

```bash
common=(--analysis "/path/to/highlights.html" --input "/path/to/extraction"
        --campaign examples/campaign.json --platform youtube_shorts --ranks 3)

python main.py --db editing.sqlite edit "${common[@]}" --style gaming_clean
python main.py --db editing.sqlite train "${common[@]}" --style auto --variants 2
python main.py --db editing.sqlite edit "${common[@]}" --style auto
```

- Omit `--style` for the original built-in presets. A named style fixes the complete treatment. `--style auto` uses the existing adaptive selection policy over enabled, compatible styles only. With little feedback selection is random. Rewards apply to the entire style.
- Training with styles defaults to up to five compatible designs per rank. Use `--variants 1` for one randomized choice, or specify how many to compare. Requesting two requires two compatible designs. Explicit counts above the available number fail.
- Source cues, campaign restrictions, split permissions, license declarations and audio event tags still apply. A style with unavailable media is excluded from auto selection. An invalid named style or empty eligible set stops the job. Styles store asset IDs. Use the same library on each run and change IDs if the underlying media changes. Split styles select their own footage. Omit `--split` unless it matches the style.

## Private library and migration

Keep the two folders together under any parent directory.

```text
Desktop/
├── KeyFrameEditing_V1/
│   ├── main.py
│   ├── command_builder.py
│   └── examples/
└── KeyFrameEditing-private/
    ├── campaign.json          (optional)
    ├── reports/               (optional)
    ├── styles/                (created on first style save)
    └── assets/
        ├── assets.json
        ├── footage/
        ├── music/
        └── sound_effects/     (or sfx/ if the manifest uses it)
```

The default library is resolved from the editor's location. Use `--assets "/other/library"` to select another directory containing assets.json, or `--no-assets` to disable it. Without a default directory, ordinary jobs warn and continue without assets. A missing explicit library, required split, manifest, or eligible file fails validation.

### Upload and label assets from a Mac

Run the builder on Linux. Use a separate Terminal window **on the Mac** for the printed commands. The Mac needs modern OpenSSH scp with SFTP support and SSH access to the laptop. Confirm the suggested Linux username, host and port. When launched over SSH, the builder suggests the server address and port from that connection. Override them if the Mac connects another way.

1. Choose **7 · Manage external assets**, select the private library and open or create your destination folder. The folder menu also supports inspection and confirmed removal of empty folders.
2. Choose **Upload asset here from Mac**. Enter a Mac path such as `~/Downloads/Game play.mp4`. Paste the printed command into Mac Terminal. Wait for a successful transfer before selecting **Verify and label upload** on Linux.
3. Choose footage, music or SFX. Give it a stable unique ID, category, cost, license details, permitted campaign IDs and platform numbers. For audio enter volume and optional event labels. Music also supports genre, mood, intensity, BPM and a beat marker. Unknown commercial permission leaves the entry disabled.
4. Review and confirm. The builder checks the media with FFprobe, names the upload after the ID in the selected folder and adds the relative path and labels to assets.json. Existing registered files are protected. **Label existing file / finish upload** handles files already in the folder, including temporary `.upload-…` files left when you finish later. Check that the transfer completed before registering one.

**Remove asset and metadata** lists all registered entries at the library root or just the current subfolder's entries inside a folder. Review the file and labels before confirming permanent removal. If another entry uses the same file, the file stays. For a missing file you can clean up its stale entry. Deleting files manually outside the builder does not update assets.json. Historical experiments and feedback remain unchanged. Avoid reusing deleted IDs for different media.

### Retrieve an edited video

Choose **9 · Retrieve generated video to Mac Downloads**. Browse an output directory or select an existing SQLite history, choose a completed variant and confirm the connection details. Paste the printed command into Mac Terminal. It copies the video to `~/Downloads/clip-<variant_id>.mp4` and skips existing downloads. If a transfer is interrupted, move the partial download aside before retrying.

### Migrate a library

For an old home-directory library, run this once from the repository root on a system with GNU cp and copy-on-write support. Skip it if the sibling already exists. This leaves the original intact and shares media blocks until either copy changes.

```bash
old="$HOME/KeyFrameEditing-private"
new="../KeyFrameEditing-private"
if [ -d "$old/assets" ] && [ ! -e "$new" ] && [ ! -L "$new" ]; then
  cp -a --reflink=always -T -n "$old" "$new" && diff -qr "$old" "$new"
fi
```

If reflinks are unavailable, keep using `--assets "$old/assets"` until you can transfer the directory with a verified backup. Compare the files, inspect the sibling library and check a job before retiring the old copy. Preserve relative file names, asset IDs, costs and license metadata. For a fresh library, copy the [disabled template](examples/assets/assets.json) into a new private assets directory and add authorized files there. Never place private media in `examples/`.

## Report and source files

Use `--analysis` for an exported **HTML review** anywhere on disk. The analyzer embeds a clip summary in the JSON script with ID `data`. Full peak timing, signals, source flags and creator metadata live in the companion JSON. Keep `highlights.html` and `highlights.json` together with matching base names. For separate or renamed files add `--analysis-json "/path/to/full analysis.json"`. The editor verifies the video ID and ranked clip summaries against that file. Invalid HTML never falls back to another report. No scripts are executed.

The original recording is separate. Use `--input` for **one extraction directory** containing successful `extraction.json`, one `video.*` media file with audio, and `video.info.json` (otherwise the directory name must match the video ID). Keep any VTT captions or `transcript.jsonl` there too. Campaigns requiring captions need usable timed text. Video IDs and durations must agree. With an explicit report, the editor can find extraction.json beside it or in an adjacent `extraction/` subdirectory. Supply `--input` for other locations or ambiguous matches. Neither upstream program needs to be installed.

Direct `--analysis /path/to/highlights.json` still works for tagged and older untagged results. Omitting `--analysis` with explicit `--input` still reads `INPUT/highlights.json`.

## Story plans

Open **Review → 6** in the Python command builder. Choose a style and set **Story**, **Emphasis** and **Commentary** in the inspector. The original viewer previews the source trim. **Story plan** opens the assembled sequence. **New from style** rebuilds it from the inspector and replaces that clip's draft. Save a reusable style separately from a clip's plan.

* Expand the evidence to see source seconds, transcript precision, speakers, missing inputs and detected roles. Numeric ranks still select the original highlights. The builder also lists transcript-only IDs. Paste an entire ID in place of a rank. They keep their original null rank.
* **Legacy** keeps the original trim. **Chronological** uses the suggested trim. **Story** looks for an earlier hook, related context and a resolution near the anchor. **Preview** can repeat the payoff opening when both preview and repeat are allowed. **Direct** starts near the anchor. **Manual** starts from the original. **AI** starts with a deterministic story until you request a proposal.
* Add, move, duplicate or remove occurrences. Start and end on a segment are half-open source seconds. Keep the anchor inside a segment. Source edits stay inside the analysis window, or up to 30 seconds either side of a legacy trim. The output clock accumulates whole 30 fps frames. A fade uses the start of the incoming segment and adds no time. Segment accent affects the primary source before compositing. The peak effect applies to the assembled frame.
* Dialogue follows each occurrence. Use the text field for corrections and line breaks. Under **Appearance and word colors**, select a phrase, choose a color and apply it. Text and timing corrections drop automatic word tracking for that line. An unsplittable cue can exceed the word target. Its original timing takes precedence. Automatic emphasis uses keywords, punctuation and repeated words for importance. Polarity comes from manual or model choices.
* Commentary, explicit timing corrections and cues use output seconds. After a cut change, check their placement before choosing **Confirm output timing**. Restore or clear orphaned dialogue corrections. Revalidate to refresh dialogue and segment output times. Check safe areas and line wrapping in **Preview all**, especially with large fonts. Collision checks compare time and vertical positions and cannot measure the final glyphs.
* Asset matching uses the existing permission checks, event labels, category, genre, mood and intensity. Select split layout to enable supplementary footage. Leave an asset empty and enable matching for automatic selection. Comma-separated footage categories restrict choices. The plan supports one ducked music bed, one sound effect and one split video. Use output cues for their timing. Outside the footage interval the secondary panel shows the background.
* **Save JSON** downloads the validated plan. Keep it private because it includes dialogue. Use **Import** to resume. On a remote session, transfer the JSON back to the editing machine and use **Review → 7** in an edit job for the same single candidate. The saved style travels with the plan. Export rebuilds filters and rechecks the source, evidence, campaign, platform and library. Keep the media, fonts, asset files and FFmpeg version unchanged for repeatable results.

Example with a single candidate and no external assets

```bash
args=(edit --analysis /path/to/report.html --input /path/to/extraction --ranks 2
      --campaign examples/campaign.json --platform youtube_shorts --no-assets)
python main.py "${args[@]}" --draft story.json
python main.py "${args[@]}" --plan story.json
```

A draft uses chronological timing by default. Add `--style NAME` when drafting to use an enabled format. CLI edits belong in `segments`, `settings`, `editorial`, `cues` or `overrides` keyed by a dialogue line's `key`. Colors map zero-based word indices to palette names or hex colors. Dialogue and output boundaries are rebuilt. Keep the identity unchanged. Review generated edits for factual accuracy, timing and context. Rendering still writes the experiment, configuration, compliance report and feedback record.

### AI settings

Run `python command_builder.py` on the editing machine and choose **11 · AI settings**. AI starts off unless you already opted into Ollama with `KEYFRAME_MODEL`. Saved settings take precedence over that legacy variable.

1. Choose **Configure or switch provider**. Pick a provider, enter the exact model ID and paste your key at the hidden prompt. Custom servers also ask for the API root. Each provider remembers its own connection. Changing a custom server address clears its previous saved key.
2. Choose **Save and enable AI** or **Save with AI disabled**. **Test** sends a tiny JSON request when enabled. It can incur a charge and uses no clip data.
3. Open or refresh Studio. Select **Story plan → Suggest**. Confirm the destination before sending. Use the AI arrangement for suggested cuts, mixed or AI commentary for cards and semantic coloring for emphasis. Lock approved cuts and cards. Existing dialogue corrections or commentary prevent AI rearrangement. **Rewrite** targets one unlocked card.
4. **Disable AI** blocks all model calls, including requests from previously opened tabs. Refresh the browser to hide AI actions. Manual editing, automatic rules, saved plans and the existing rewards learner still work. Disabling keeps saved credentials. **Forget saved key** removes the current provider's key and disables AI.

| Provider | Connection | Optional environment variable |
|---|---|---|
| OpenAI | Chat Completions model with JSON mode | `OPENAI_API_KEY` |
| Anthropic Claude | Messages API | `ANTHROPIC_API_KEY` |
| Google Gemini | Gemini Developer API, model ID without `models/` | `GEMINI_API_KEY` |
| Ollama | Default `http://127.0.0.1:11434` | Key optional |
| OpenAI-compatible | Example `http://127.0.0.1:1234/v1` | Key optional |

For your own model, start a compatible inference server separately and load the model there. Enter the model ID served by that process. The editor appends `/api/chat` for Ollama and `/chat/completions` for compatible servers. Use HTTPS off-machine or forward a remote server to a loopback port. Loopback refers to the machine running Python. Only use trusted endpoints. No model is downloaded automatically.

The menu stores keys in plaintext in `~/.config/keyframe-editing/ai.json` with owner-only permissions (600). For environment-only credentials, clear any saved key with `-` and set the variable before launching the editor. Blank input keeps an existing key. Credentials stay out of Studio, editing plans and command presets.

Suggestions send the selected contextual transcript, analysis, campaign, draft, eligible asset IDs and aggregate feedback to the selected server. Audio and video stay local. Review any sensitive data before confirming. The editor checks proposed cuts, captions and assets before preview. Failed requests leave the browser draft intact. Always review meaning and accuracy manually.

### Checking analyzer compatibility

The optional JSON `narrative` extension is joined by video, rank, highlight ID and peak. HTML supplies a projection that is compared with the full JSON. A failed optional join warns and falls back to legacy highlights. A mismatched base pair still fails. Keep the full JSON with the HTML. The observed upstream release has no independent narrative file, per-word acoustic scores or scene-change track. Scores are heuristic points.

Run `python -m unittest` locally. To include the real integration test set `KFE_REVIEW` to an upgraded HTML pair's HTML path, `KFE_LEGACY` to the corresponding tagged legacy report and `KFE_INPUT` to the matching extraction. Use reports from the same extraction with unchanged ranks and at least one extra candidate. Source media and transcripts stay outside the repository.

## Direct editing and training

Replace the paths and example campaign terms for your recording. All commands work without the builder.

```bash
source_dir="/path/to/extracted recording"
analysis="/path/to/review/highlights.html"

python main.py --db editing.sqlite edit --input "$source_dir" --analysis "$analysis" \
  --ranks 2 4 --campaign examples/campaign.json --platform tiktok --target-country US --account creator

python main.py --db editing.sqlite train --input "$source_dir" --analysis "$analysis" \
  --ranks 1 --campaign examples/campaign.json --platform youtube_shorts --target-country GB --variants 5
```

Omit `--target-country` or use `--target-country any` for no geographic preference in train or edit. Exports and status show ANY and the learner skips the target country feature. Campaign eligibility and payout thresholds still apply to actual audience data.

Rank defaults to 1. Use `--ranks 1 3` for two separate highlights. Platform choices are `tiktok`, `instagram_reels`, `youtube_shorts`. Add `--seed 42` for repeatable randomization with unchanged inputs and history. Use `--output DIR` to change the output root. Use the **same** SQLite file for every command, e.g. `python main.py --db /path/history.sqlite status`. Default is ./editing.sqlite. Keep the database and output outside extraction folders.

- Train defaults to baseline plus four distinct single changes. The available set depends on the evidence, campaign, aspect ratio and licensed assets. A request exceeding the legal set fails. Use `--variants 1` to randomize one assignment per clip. Edit chooses one automatically.
- Two terminal bars show overall render time processed and the current render, weighted by video seconds. FFmpeg supplies timestamps at 0.5 s intervals. tqdm smooths speed and ETA. Loading and validation use phase labels. Redirect stderr for plain logs. stdout lists completed paths.
- Each output/&lt;experiment&gt;/experiment.json holds the original candidate, source paths, campaign snapshot, seed, selection and planned IDs. A completed ID directory contains video.mp4, [editing_config.json](examples/editing_config.json), compliance.json and display.ass when needed. Staging prevents failed renders from appearing as completed videos. A failure stops that batch. Earlier validated folders remain usable. Reruns create new IDs.
- The config records FFmpeg arguments, source offset, selected assets and effect timing. For a replay use the same binaries, fonts and unmodified media, copy display.ass into an empty working directory, and run the recorded argument list there with subprocess.run and check=True. Only run commands from trusted configs. Keep these files private.

## Split screen

Place your authorized recording in `../KeyFrameEditing-private/assets/footage/gameplay.mp4`. In the private `assets.json`, edit the gameplay_01 entry with the actual license, commercial permission, campaign IDs, platforms and cost. Copy the entry with a distinct ID and path for each additional video.

Append `--split gameplay_01` to train or edit. The selected footage stays fixed across all variants. The top half fits the full highlight. The bottom half center-crops the selected video to fill, starting at zero and looping muted when necessary. Captions and grades apply over the composite. Omit --split for a single video. Campaigns can prohibit split via prohibited_edits or limit IDs via allowed_asset_ids. Feedback asset_cost overrides the combined cost of footage and added audio.

## Campaign and assets

Required keys are campaign_id, allowed_platforms and eligible_countries. See the [example](examples/campaign.json) and the supported keys in [editing.py](editing.py). Unknown keys fail. The editor preserves the highlight interval. Built-in presets keep the full image. Custom fill, crop and zoom settings can cut off embedded gameplay or facecam. Time in the export equals source time minus highlight start, subject to frame and caption rounding. Audio windows use the midpoint of their overlap. Other cues use the analyzer's peak or matched content peak.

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

Each job targets one platform. Use separate commands for TikTok, Reels and Shorts. Ranks determine clip count and timing. Campaigns set duration limits and restrict captions, filters and licensed audio. The policy chooses among permitted presets. With built-in presets only split footage can be pinned by ID. A custom style can specify approved music and effects too. Story formats add manual controls and optional local suggestions. Reference-video training is unavailable. SQLite history and campaign rules are the learning state. Evaluation shows recorded metrics only. There are no separate model files, held-out scoring or subjective rating inputs. Status and feedback require an existing history.

[FFmpeg and FFprobe](https://ffmpeg.org/legal.html) (LGPL 2.1+ or GPL depending on build), [libass](https://github.com/libass/libass) (ISC), [OpenH264](https://github.com/cisco/openh264/blob/master/LICENSE) (BSD-2-Clause) or [x264](https://code.videolan.org/videolan/x264) (GPL 2+ for the open-source build) handle media. The analyzer's rolling-caption logic uses [webvtt-py](https://github.com/glut23/webvtt-py) (MIT). [tqdm](https://github.com/tqdm/tqdm) (MPL 2.0 and MIT) handles progress. [MABWiser](https://github.com/fidelity/mabwiser) (Apache 2.0) and its [scikit-learn](https://github.com/scikit-learn/scikit-learn) dependency (BSD-3-Clause) handle learning. SQLite is public domain.

[Clips AI](https://github.com/ClipsAI/clipsai) adds diarization for speaker crops. [Auto-Editor](https://github.com/WyattBlue/auto-editor) adds automatic cuts. Neither is needed for already ranked intervals. Smaller clipping apps informed the review only. MABWiser supports continuous returns and contextual policies. Binary Thompson sampling needs a different reward, and LinUCB requires tuning exploration to reward scale. Combinatorial optimization and a second online learner would add complexity before independent data exists.

- shortcut: fit preserves the whole frame but can shrink gameplay, add tracking only with reliable subject evidence.
- shortcut: one intervention per built-in preset, or a complete user-designed treatment per custom style. Beat markers are supplied manually.
- shortcut: replay small campaign histories on selection, cache incremental state if profiling shows material cost.
- shortcut: no publishing APIs, dashboards or semantic inference, revisit when manual publication or review limits throughput.
