# KeyFrameEditing V1

Render selected KeyframeAnalysis_V1 highlights for TikTok, Instagram Reels and YouTube Shorts. Build reusable formats and compare published results. Runs locally on CPU.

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

Run `python command_builder.py` from the repository. The first five options open Story Studio, Visual Studio, Composition Studio, Format Library and Analytics & Insights. Each studio runs its own private website. The default ports are Story 8766, Visual 8765 and Composition 8767. Open the full private link printed in the terminal. A busy default port switches to a free one. To keep all three running, start Command Builder in three terminals and choose the same session in each. For remote access, run each printed SSH tunnel separately. Save changes before stopping a site with Ctrl+C.

For a quick demo, run each command in its own terminal.

```bash
python style_editor.py --demo --workspace story
python style_editor.py --demo --workspace visual
python style_editor.py --demo --workspace composition
```

### Editing projects

1. Choose a candidate in **Story Studio**. **Save Project** accepts unfinished edits. Edit the suggested name when prompted. **Approve Story** validates the plan. Leave the example checkbox off for project-only approval. **Save & Continue to Visual** reopens this candidate with its current cuts in the next site on the same connection.
2. In **Visual Studio**, select a core preset or My Format. Use **Story 5s** to sample an output position in seconds, **Full draft** for the complete arrangement or **Full quality** for the slower campaign-resolution preview. The source inspector and **Preview 5s** still show the original trim. **Save & Continue to Composition** carries the actual storyboard and look forward.
3. In **Composition Studio**, adjust word colors, linked effects and audio. Use **Final Render** to save, validate, render and register a real clip. Review compliance before publishing. Sample projects support preview only.
4. **Open Project** lists recent projects. Choose **Resume** or a specific studio. The same dialog provides New Project for the current source, Save As, Rename Project and Relink. For moved media, relink the matching extraction directory and report on Linux, then save. Changed analysis or transcript identities require review. To resume without finding a report first, run `.venv/bin/python style_editor.py --demo` and choose Open Project. Use one browser tab per server session. Save before leaving a site.

Projects live at `projects/<name>/project.json`. Set `KEYFRAME_PROJECTS` before launching to change the root. Relative references point to the original extraction, campaign, report, library and history. Keep them available. Each folder can contain `previews/`, `render-plan.json` and `renders/`. The project holds the shared plan with embedded versions. Save As creates an independent copy. Reopening does not call AI. The older JSON import and export options still handle individual plans.

### Labels and examples

In Story → **Commentary**, add a card, type or paste text, or use **Insert emoji**. Adjust Emoji scale as a percentage. Choose **Entire Video**, **Selected segment**, **Event** with offset and length, or **Custom duration**. Mark custom boundaries from the paused arranged preview. **Original timing** preserves older plans. Select a label below the output timeline to edit it. Use different vertical positions for simultaneous labels. The separate collision rule needs at least 16 points between speech and commentary. Validate and preview after changing cuts.

Graphical labels use Pillow, Fontconfig and the installed Noto Color Emoji font. On Fedora install `google-noto-color-emoji-fonts` and check `fc-match "Noto Color Emoji"`. No font or emoji graphics are redistributed. The installed font includes the SIL Open Font License in its system package. Color labels are rasterized as transparent PNG overlays. They stay static during their interval. Plain text still uses libass. Check complex sequences, line wrapping and safe areas in the rendered preview.

**Core presets** are the original Studio clean, Impact, Split focus and Editorial configurations. Split focus needs permitted supplementary footage. To copy a preset, select it, open Format Library, choose Visual, leave the parent empty, name it and save a version. Editing the copy leaves the preset intact. The other sites supply editing defaults and controls.

**Save Story Example**, **Save Visual Example** and **Save Composition Example** each require just the corresponding custom format. Use Draft or Approved. Story examples can focus on selected techniques. Open My Examples to filter by version, inspect, explicitly replace, reclassify or archive. Project saves never add examples. Visual suggestions require Visual permission under Python AI settings. They show proposed changes before applying them.

The one-time cleanup placed four custom records (Split_Focus v1 in Story, Visual and Composition, plus Hook_V1 v1 in Story), six rank-10 Story examples, the legacy Split_Focus style, former session arguments and sample/verification outputs under `.keyframe/inactive-creative-reset/`. Registered exports, their history and assets stay in place. This folder is outside project and example discovery.

### Assisted story review

A format describes the whole story. Hook, context, buildup, payoff and reaction are roles within a story. You can give two occurrences of the same footage different roles, markers and downstream effects.

- **Algorithm only** compares terms in the source transcript, signals and metadata with active, eligible format versions and approved examples from other videos. Weak or tied evidence can leave the clip unclassified. The ranking is a heuristic. Similar language does not establish narrative meaning.
- **Manual** skips classification. Pick a format yourself. For a single initial highlight choose Manual structure. Remove or replace it as you mark the story. The initial sequence shown before selection is a working draft.
- **AI assisted** requires an enabled Story provider in Python AI settings. Click **Ask AI to classify** to request a semantic comparison. Choosing a version creates a local proposal first. You can then authorize a separate AI proposal and review it before accepting. The AI receives evidence and text, without raw video. Review causality and wording yourself.
- Local proposals use the chosen structure, timing limits, candidate boundaries and similar approved examples. The hook brief can favor matching transcript cues. Select **Payoff preview** under Opening, allow payoff preview and set Extra plays to at least one for a repeated hook. Buildup and reaction can split a lead-in or ending. Verify these inferred roles. **Opening card** supplies optional reusable wording for mixed or AI commentary. Free-form creative instructions receive fuller interpretation through AI. You control new versions and approval of any suggested principles.

Click a transcript cue to seek or Shift-click through the last cue of a range. Available word or cue boundaries set the marks. Alternatively use **Mark start**, **Mark end**, then a role button. Assigning appends an occurrence. It preserves all existing segments. Gray track space shows unused time. Select a segment to inspect, play, reorder or reset an edge to the playhead. Drag either end of its source bar to trim. Use **Zoom at playhead** for short cuts. Browse the entire recording, but keep exported cuts within the candidate window shown under evidence and retain the highlight peak.

Use **Validate** after changing cuts to rebuild the output clock and check attached commentary, dialogue and composition events. Resolve conflicts before confirming timing. Use Save & Continue or reopen the project to work on the same plan in another studio.

**Review metrics** counts the first Story example per source video with a recorded review, grouped by the final format version. Classification acceptance uses only reviews with a suggestion. Narrative changes compare proposed role order, times, transitions and commentary with the final plan. Time is elapsed session time, including pauses. Counts are descriptive, separate from publication results and never tune a format. Use unseen recordings to judge improvements.

### Library and approvals

The selected history holds version snapshots in `formats`, whole-clip examples in `examples`, render configurations in `plans`, and publication measurements in `metrics`. A format has a family ID, version ID, parent and explicit version number. Selecting a parent and saving with a new name records a rename in that version. Duplicate starts another family. Restore creates a version from the earlier snapshot. Archive hides a version from normal selection. Use the parent selector to restore visibility. Compare the parent with the selection. Export the library for a JSON backup including examples. Import into a clean history to restore it. Preserve media, reports, campaigns, fonts and assets separately.

Drafts live in the browser by candidate and selected versions until saved. Use the examples list to inspect, reclassify, exclude or load a saved clip after selecting its original source. AI requests can include up to three active examples of the exact selected version, prioritized by category, tone and audience. This is prompt guidance. No model weights change. Ask about recurring principles from the library and copy only the instructions you approve into a new version. AI proposals require explicit acceptance. Historical results never drive rendering.

### Publication measurements

Select a registered render, enter the platform post ID, ISO publication and collection dates, observation window, metric scope and source. Use a consistent timezone. Use `overall` for whole-video metrics. Enter a country-specific scope only for measurements actually reported for that population. Target country, observed country and audience share are separate fields. Keep definitions and units consistent. Leave unavailable measurements blank. Use seconds for watch duration, percentages on a 0–100 scale and consistent currency for revenue. Retention accepts space-separated `seconds=percentage` pairs.

Use this header for CSV imports. Only the first seven columns are required. The variant ID is the export directory ID. Imports are transactional. Each distinct collection time, period and audience scope may be recorded once per render. Keep raw platform exports.

```csv
variant_id,video,published,measured,period,audience,source,definition,category,creator,observed_country,demographics,traffic,retention,notes,views,impressions,watch_seconds,viewed_pct,completion_pct,likes,comments,shares,saves,followers,engagement_pct,audience_pct,revenue
```

The comparison uses the latest snapshot per post within comparable groups. The table shows mean, median and available count. Expand a publication to see retention samples against roles, captions and composition events. Filters use exact case-insensitive values and inclusive publication dates. Compare similar duration, creator, niche and posting conditions. Audience share alone cannot establish subgroup performance. Sparse observations and viral outliers limit inference. The on-demand advisor receives filtered summaries and up to 30 supporting rows. Save its response as a note if useful. Check its claims against the table. No automatic platform collection, publishing or causal inference is provided.

### Upgrade existing histories

Back up each database using the [operator guide](OPERATOR_GUIDE.md#back-up-before-a-large-import). Run `python main.py --db path/to/history.sqlite migrate` with the original export directories accessible. This adds missing snapshots, imports exact fingerprint matches as components and leaves original records in place. Legacy single interventions remain unassigned. A prior style does not establish that a combined format or a creative example was approved. The old `train`, `--variants`, automatic style choice and MABWiser dependency have been retired. Use explicit selections and save new edit presets for old training jobs. Baseline is the default.

## Visual style editor

Select **2 · Visual Studio** in `python command_builder.py`. Pick your last session, a saved preset, a report and one or more ranks, or the temporary motion sample. From an edit job, **Review → 6** lets you choose a site for the selected clips. The studio uses that job's source, campaign, platform and asset library. It never publishes, registers a training sample or writes into the output directory.

You can also start it directly on the Linux laptop.

```bash
source .venv/bin/activate
python style_editor.py                         # Last edit, or a motion sample on a fresh install
python style_editor.py --session .keyframe/last-edit.args
python style_editor.py --demo --port 8766      # Use another port if 8765 is busy
```

Run one command at a time. The studio listens only on `127.0.0.1`. On Linux, open the full private URL printed in the terminal. **From your Mac**, keep the Linux session running and paste the printed SSH tunnel command into a second Mac Terminal. If you normally use an SSH alias such as `clipping`, you can instead use the following with the default port.

```bash
ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 clipping
```

Leave the tunnel open. A quiet terminal is normal. Open the full URL from the first terminal in the Mac browser, including the key after `#`. Keep that link private. The key changes each time you start the studio. Press Ctrl+C in the Linux terminal to return to the menu and in the tunnel terminal to close the connection.

### Design, preview and approve

1. Start with **Studio clean**, **Impact**, **Split focus**, **Editorial**, a saved style, or **+**. Each starting point is an editable draft. Choose a rank under **Preview source** if the session has several.
2. Adjust the inspector. **Captions** controls available timed text. **Framing** crops and positions the source, controls padding, border and blur, or places a licensed gameplay panel above or below the main image. The final canvas stays 9:16. **Color** sets the grade. In Composition Studio settings, **Peak effect** sets the punch-in and color boost at the analyzer's peak. **Audio** lets you combine an eligible music bed and sound effect, adjust their levels relative to manifest volume, duck the bed under speech and fade out. Back in Visual Studio, **Branding** positions and sizes the campaign text and lets you add a short watermark within the combined three-line limit. The campaign’s required wording is preserved.
3. Scrub the timeline or click the diamond to jump to the peak. **Guides** are a composition aid and never appear in exports. **Compare** shows another starting point or saved style at the same timestamp. **Preview 5s** renders a temporary H.264/AAC sample with FFmpeg. Near the end it backs up to fit the sample, or uses the whole clip if shorter. Playback needs an MP4-capable browser. Stills use the same filters at reduced display resolution. Check faces, text wrapping, brand visibility and audio before publishing. Linux font availability affects rendering.
4. **Save style** with a short name such as `gaming_clean`. Turn on **Enable for editing** to make it selectable. Keep unfinished designs disabled. **Manage style** changes availability. **Duplicate** creates a separate design. Editing and saving a style increments its version. **Version history** loads earlier settings as a draft. Saving a restored draft creates a new revision. Undo and redo work within the current draft.
5. Select an enabled legacy style with **Review → 5** or use `--style NAME`. Saved styles remain in the sibling private styles directory. Exports preserve the effective settings.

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

Choose **9 · Retrieve generated video to Mac Downloads**. Choose **1 · Recent completed renders** for project and output videos sorted newest first, or **2 · Browse saved projects** to select by name. Options 3 and 4 support SQLite history and manual directories. Choose a render and confirm the connection details. Paste the printed command into Mac Terminal. It copies the video to `~/Downloads/clip-<variant_id>.mp4` and skips existing downloads. If a transfer is interrupted, move the partial download aside before retrying.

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

Open **Review → 6 → Story Studio** in the Python command builder. Set structure in **Settings** and edit cards in **Commentary**. **Rebuild from settings** replaces the current sequence. Adjust emphasis in Composition Studio. Save a reusable style separately from a clip's plan.

* Expand the evidence to see source seconds, transcript precision, speakers, missing inputs and detected roles. Numeric ranks still select the original highlights. The builder also lists transcript-only IDs. Paste an entire ID in place of a rank. They keep their original null rank.
* **Legacy** keeps the original trim. **Chronological** uses the suggested trim. **Story** looks for an earlier hook, related context and a resolution near the anchor. **Preview** can repeat the payoff opening when both preview and repeat are allowed. **Direct** starts near the anchor. **Manual** starts from the original. **AI** starts with a deterministic story until you request a proposal.
* Add, move, duplicate or remove occurrences. Start and end on a segment are half-open source seconds. Keep the anchor inside a segment. Source edits stay inside the analysis window, or up to 30 seconds either side of a legacy trim. The output clock accumulates whole 30 fps frames. A fade uses the start of the incoming segment and adds no time. Segment accent affects the primary source before compositing. The peak effect applies to the assembled frame.
* Dialogue follows each occurrence. Use the text field for corrections and line breaks. Under **Appearance and word colors**, select a phrase, choose a color and apply it. Text and timing corrections drop automatic word tracking for that line. An unsplittable cue can exceed the word target. Its original timing takes precedence. Automatic emphasis uses keywords, punctuation and repeated words for importance. Polarity comes from manual or model choices.
* Commentary, explicit timing corrections and cues use output seconds. Attach a card to a segment to retain its offset when reordering. After a cut change, check their placement before choosing **Confirm output timing**. Restore or clear orphaned dialogue corrections. Revalidate to refresh dialogue and segment output times. Check safe areas and line wrapping in **Preview all**, especially with large fonts. Collision checks compare time and vertical positions and cannot measure the final glyphs.
* Asset matching uses the existing permission checks, event labels, category, genre, mood and intensity. Select split layout to enable supplementary footage. Leave an asset empty and enable matching for automatic selection. Comma-separated footage categories restrict choices. The plan supports one ducked music bed, one sound effect asset with multiple timed hits and one secondary video. Use output cues for their timing. Outside the footage interval the secondary panel shows the background.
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
3. Open or refresh Studio. Select **Story → Suggest** or **Composition → Suggest**. Confirm the destination before sending. Use the AI arrangement for suggested cuts, mixed or AI commentary for cards and semantic coloring for emphasis. Lock approved cuts and cards. Existing dialogue corrections or commentary prevent AI rearrangement. **Rewrite** targets one unlocked card.
4. **Choose AI workspaces** limits requests to one stage or advisor. **Disable AI** blocks all model calls, including requests from previously opened tabs. Refresh the browser to hide AI actions. Manual editing, automatic rules, saved plans and historical comparisons still work. Disabling keeps saved credentials. **Forget saved key** removes the current provider's key and disables AI.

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

## Direct editing

Replace the paths and example campaign terms for your recording. All commands work without the builder.

```bash
source_dir="/path/to/extracted recording"
analysis="/path/to/review/highlights.html"

python main.py --db editing.sqlite edit --input "$source_dir" --analysis "$analysis" \
  --ranks 2 4 --campaign examples/campaign.json --platform tiktok --target-country US --account creator

```

Rank defaults to 1. Pass multiple ranks to export one baseline or named treatment per highlight. Use a single rank for a saved plan. Put `--db` before the command and keep output and history outside extraction.

- Two terminal bars show overall render time processed and the current render, weighted by video seconds. FFmpeg supplies timestamps at 0.5 s intervals. tqdm smooths speed and ETA. Loading and validation use phase labels. Redirect stderr for plain logs. stdout lists completed paths.
- Each output/&lt;experiment&gt;/experiment.json holds the original candidate, source paths, campaign snapshot, seed, selection and planned IDs. A completed ID directory contains video.mp4, [editing_config.json](examples/editing_config.json), compliance.json and display.ass when needed. Staging prevents failed renders from appearing as completed videos. A failure stops that batch. Earlier validated folders remain usable. Reruns create new IDs.
- The config records FFmpeg arguments, source offset, selected assets and effect timing. For a replay use the same binaries, fonts and unmodified media, copy display.ass into an empty working directory, and run the recorded argument list there with subprocess.run and check=True. Only run commands from trusted configs. Keep these files private.

## Split screen

Place your authorized recording in `../KeyFrameEditing-private/assets/footage/gameplay.mp4`. In the private `assets.json`, edit the gameplay_01 entry with the actual license, commercial permission, campaign IDs, platforms and cost. Copy the entry with a distinct ID and path for each additional video.

Append `--split gameplay_01` to edit. The top half fits the full highlight. The bottom half center-crops the selected video to fill, starting at zero and looping muted when necessary. Captions and grades apply over the composite. Omit --split for a single video. Campaigns can prohibit split via prohibited_edits or limit IDs via allowed_asset_ids. Feedback asset_cost overrides the combined cost of footage and added audio.

## Campaign and assets

Required keys are campaign_id, allowed_platforms and eligible_countries. See the [example](examples/campaign.json) and the supported keys in [editing.py](editing.py). Unknown keys fail. The baseline preserves the highlight interval. Built-in presets keep the full image. Custom fill, crop and zoom settings can cut off embedded gameplay or facecam. For the baseline, time in the export equals source time minus highlight start, subject to frame and caption rounding. Audio windows use the midpoint of their overlap. Other cues use the analyzer's peak or matched content peak.

- Set width to 1080 (default) or 720. Output is vertical 9:16, 30 fps H.264, yuv420p, AAC stereo at 48 kHz, fast-start MP4. FFprobe checks the actual streams, durations, dimensions, size and bitrate. The product caps clips at 180 s and requires at least 3 s for Reels. Shorter campaign limits apply. Text margins vary by platform and are conservative design choices. Check previews after app changes. See [YouTube Shorts](https://support.google.com/youtube/answer/12779649), [encoding](https://support.google.com/youtube/answer/1722171), [TikTok](https://developers.tiktok.com/docs/en/content-posting-api-media-requirements) and [Meta Reels](https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api?entity=request-23987686-ab559ffb-8e2c-4b0a-b43a-5737b6d2f672).
- required_mentions and required_text are lists. watermark is a text string. Up to three short lines combined. required_watermark needs watermark. required_hashtags go in publication metadata for manual posting. required_captions needs usable cues. required_spoken_phrases checks complete cues. prohibited_words checks overlapping cues and overlays. Speech rules with missing evidence, visibility, prohibited_topics, protect_creator_reputation, submission_requirements and manual_review require human checks. Review every flagged video before release. Verify source rights and embedded audio separately.
- prohibited_edits accepts split, music, sfx, accent (brief event contrast and saturation), gold (caption color), color, mono, warm, blur (background) and captions. The baseline uses fit, original audio and available captions. No automatic silence cuts, reordered speech or blind foreground crops.
- [assets.json](examples/assets/assets.json) ships disabled with empty media directories. Add your authorized local audio, set commercial true, give license details, platforms, campaigns, positive volume up to 0.3 and per-use cost. Use stable unique IDs and change ID if the file or treatment changes. The campaign must opt in via allow_music or allow_sound_effects. Optionally restrict allowed_asset_ids. Rights declarations are trusted. A native platform library license may exclude embedded distribution.
- Tag each track manually in assets.json. Use genre for musical style (ambient, hip-hop), mood for feel (calm, tense, playful, triumphant), intensity for energy (low, medium, high) and bpm for known tempo. Leave unknown tags out. These labels are saved with the selected asset.
- Optional events lists match exact analyzer sound labels or metrics. SFX start on the matched event or the main peak and last up to 2 s. Music loops and ducks under source audio. An optional beat_seconds marker aligns a known beat to the event. No beat inference or bundled licensed tracks.

## Legacy payout feedback

Publish selectively. Avoid near-duplicate uploads to the same audience. Randomize across comparable clips, balance posting times and accounts and log publication order. The [example CSV](examples/performance.csv) is synthetic. Replace its row with real data including the variant directory ID. JSON objects or arrays work too.

```bash
python main.py feedback --input performance.csv
python main.py status
```

- Required fields are variant_id, video_id (published post), published_at and measured_at with time zones. Use blank or null for unknowns. Use country percentages from 0 to 100 and fractions for completion and rewatch. Extra columns such as publication_order and rejection_reason are retained. One publication per variant and one variant per platform post. Reimport a **complete corrected row** with the same IDs and publication time. For a payout correction keep the original analytics collection time. Imports are transactional.
- window_hours accepts 24, 72 (default) or 168. The payout window runs from that age to 5% later. Earlier and late-only readings are stored but excluded. One current snapshot per publication. In-window measurements take priority. Keep raw exports if you need a time series.
- Net equals actual payout less production, rendering and asset costs. Use one currency per campaign and enter explicit zeroes for free work. If actuals are absent, rejection earns zero gross. Otherwise approval rules, minimum eligible percentage and eligible views apply, then reported estimate or eligible views × rate / 1,000, capped per post. Verified eligible views take priority. Geography estimates require explicit eligible percentage, all eligible countries reported or a full distribution. Missing required inputs leave reward unknown.
- Status summarizes legacy payout feedback by campaign, platform and preset.

## Studio implementation and validation

- `command_builder.py` launches the five workspaces. `style_editor.py`, `studio.html`, `studio.css` and `studio.js` reuse the loopback server and browser controls. `styles.py` keeps the legacy presets and shared validation.
- `story.py` builds the shared plan from the existing `editing.py` loader. The plan includes source identity, segment occurrences, editorial cards, dialogue, overrides, events, cues and embedded format snapshots. `anchors` maps an occurrence ID to an output interval. Event time equals the chosen anchor edge plus offset. An empty reference uses output zero. Source markers store absolute source seconds. Duplicate footage gets different occurrence IDs. Changing text or grouping can invalidate word references. Resolve missing anchors before exporting.
- `media.py` uses FFmpeg and ASS for both preview and export. Focus temporarily fills the frame with the source. Zoom and accent affect the composite. Music level is a percentage of the base gain, including zero for interruption. SFX events replace the default peak hit. A regional preview encodes up to five seconds and can still decode preceding segments. Full-quality previews can be slow. The canvas is vertical, and the base layout supports one secondary input. No speed changes, frame analysis or arbitrary multi-track mixing were added.
- `formats.py` stores versions and examples. `insights.py` imports and compares measurements. `learning.py` retains the SQLite history and legacy payment calculations. `main.py` validates plans and registers one export per candidate. The existing AI client is reused. Pillow supports graphical labels.
- The upgrade check used both actual report pairs for the same recording, each with 588 ranked highlights. The upgraded run included 30 transcript candidates. The analyzer provides role rows, signal references, suggested ranges, speaker and timing precision, keywords, repetition and gaps. Information absent from the upstream output remains unavailable. Rank 202 passed FFprobe validation with the legacy baseline and a versioned composition with a word-anchored zoom.
- Both local histories were backed up and checked for unchanged original campaign, render and feedback rows. Four editing renders and one practice render were recovered. Three shared an exact Split_Focus revision. Two standalone presets remained unassigned. There were no publication measurements or approved examples to recover.
- The tests include `test_projects.py`, `test_formats.py`, updated legacy tests in `test_editor.py`, `test_story.py`, `test_styles.py`, and provider tests. Use the environment variables in Checking analyzer compatibility for the real report test. Provider and advisor tests use simulated replies. Analytics tests use fixtures. The browser layout check used demo data. Live model quality and publication outcomes remain unverified.
