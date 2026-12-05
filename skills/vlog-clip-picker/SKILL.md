---
name: vlog-clip-picker
description: >-
  Curates massive raw video footage folders (tens to hundreds of GB from DJI Osmo/Action,
  GoPro, iPhone, Sony, etc., including external hard drives) into a structured narrative
  storyline plus a local offline interactive HTML Video Review & Clip Picker
  (打开审片挑选器.html) and labeled compilation preview reels. Use when the user hands over
  a large folder of raw travel/vlog/event footage and wants the agent to propose a storyline
  mainline, pre-select the best clips and alternates, let the user watch actual videos and
  click keep/drop/swap before final editing, or asks for 审片挑选器, 视频选片器, 大素材选片,
  先出主线让我挑素材, 生成选片网页, or raw footage curation.
---

# Vlog Storyline & Interactive Video Clip Picker

Turns a huge raw footage dump (50GB–300GB+) into a **two-stage human-in-the-loop editing workflow**:
1. The agent scans everything safely, constructs a coherent **Mainline Cut (`#01..#NN`)** plus a curated **Alternate / Bonus Pool (`P01..PMM`)**, and renders a fast hardware-accelerated **Offline Video Review Kit** (`打开审片挑选器.html` + stitched numbered preview MP4s).
2. The user watches actual LUT-graded, numbered videos in 1–2 minutes, clicks `✓ 选用/加入` or `✕ 删掉/换掉` (plus optional per-clip notes), and clicks **「一键复制选片结果」** to send back exact shot codes — eliminating blind full-exports and awkward face/angle rework.

## Dependencies & Requirements

- **System binaries**: `ffmpeg` and `ffprobe` on `PATH` (uses macOS `videotoolbox` hardware decode/encode automatically, falls back to `libx264` elsewhere).
- **Python**: `uv run` (or `python3`), zero third-party packages required (pure Python 3 stdlib).
- **Editor handoff (optional, Phase 4)**: Works cleanly ahead of `editroom` MCP, Premiere/FCP, `hyperframes`, `seecut`, or direct `ffmpeg` assembly.

## Quick Start

Resolve the skill directory first:

```bash
skill_dir=""
for base in "${AGENTS_HOME:-$HOME/.agents}" "$HOME/.gemini/config" "${CLAUDE_HOME:-$HOME/.claude}" "${CODEX_HOME:-$HOME/.codex}"; do
  if [ -d "$base/skills/vlog-clip-picker" ]; then
    skill_dir="$base/skills/vlog-clip-picker"
    break
  fi
done
```

## 4-Phase Workflow

### Phase 1: Safe Inventory & Visual/Audio Screening (Never Freeze External Drives!)

1. **Inventory all video files sequentially** (automatically skips macOS `._*` AppleDouble junk and proxy/thumbnail folders):
   ```bash
   uv run "$skill_dir/scripts/vlog_picker.py" scan \
     --input "/Volumes/ExternalDrive/raw_footage" \
     --min-duration 1.5 \
     --output "./scratch/inventory.json"
   ```
2. **Generate fast LUT-converted contact sheets** so you can visually survey every clip in seconds (pass `--lut` whenever the footage is Log, e.g., D-Log M / S-Log3 / Apple Log):
   ```bash
   uv run "$skill_dir/scripts/vlog_picker.py" sheets \
     --inventory "./scratch/inventory.json" \
     --lut "/path/to/D-Log_M_to_Rec709.cube" \
     --output-dir "./scratch/sheets"
   ```
   Inspect every generated `sheet_*.jpg` with `read_file` to map out the trip/event chapters, highlight hero landscapes, and spot people/interaction clips.
3. **Optional — Scan speech-band audio** on people/interaction clip indices to uncover genuine laughter, reactions, and dialogue (avoiding wind blast or background loudspeakers):
   ```bash
   uv run "$skill_dir/scripts/vlog_picker.py" audio-scan \
     --inventory "./scratch/inventory.json" \
     --indices "6,10,13-16,28-32,72-80" \
     --extract-mp3-dir "./scratch/voice_audition" \
     --output "./scratch/audio_scan.json"
   ```
   Listen to promising MP3s with `read_file` before committing them as `voice: true` clips.

### Phase 2: Architect the Storyline & Audit Every Portrait Frame

Before writing `manifest.json`, design a compelling narrative arc (e.g., Departure -> Journey/Play -> Companionship -> Climax -> Quiet Return) and apply these **mandatory quality gates**:

1. **Visual-First Face & Expression Gate (CRITICAL)**:
   - **Never choose a portrait/talking clip from audio alone.** For any multi-second human clip where you plan to use a specific slice (especially talking/laughing/selfie shots), run single-clip strip mode first to inspect 1 frame per second:
     ```bash
     uv run "$skill_dir/scripts/vlog_picker.py" sheets \
       --clip "/Volumes/ExternalDrive/raw_footage/DJI_0020_D.MP4" \
       --start 95 --end 118 --step 1 \
       --lut "/path/to/lut.cube" \
       --output-dir "./scratch/strips"
     ```
   - Inspect the strip with `read_file` to dodge hair-fixing, half-faces, lens obstructions, eyes closed, or looking away.
2. **Anti-Overlap Rule**: Avoid placing 2+ consecutive shots from the exact same spot/framing (e.g., back-to-back selfies at the same railing). Put the strongest framing in the mainline and move alternate angles/locations into `candidate_groups`.
3. **Curate a Rich Candidate Pool (`P01..P12+`)**: In addition to the proposed mainline (`#01..#NN`), select 10–18 strong unused clips (especially flattering portraits, friend interactions, dynamic POV transitions, and backup hero landscapes) grouped cleanly so the user can swap or expand the cut effortlessly.
4. **Build `manifest.json`** following [references/manifest_schema.md](./references/manifest_schema.md).
   - Keep `speed: 1.0` on all `voice: true` shots so voices sound natural.
   - Set `flagged: true` on any mainline shot where you want the user's extra eye (e.g., close-up angle, horizon tilt, borderline expression).

### Phase 3: Build & Deliver the Interactive Video Review Kit (STOP for User Selection)

Run `build` to generate individual preview clips, stitched compilation MP4 reels (with auto-ducked BGM if `--bgm` is provided), and `打开审片挑选器.html`:

```bash
uv run "$skill_dir/scripts/vlog_picker.py" build \
  --manifest "./scratch/manifest.json" \
  --output-dir "/Users/<user>/<project>/审片视频" \
  --lut "/path/to/lut.cube" \
  --bgm "/path/to/bgm.wav"
```

Verify `BUILD_OK` in stdout and visually inspect 1–2 frames from the rendered reels if needed to verify Chinese labels and LUT conversion look clean.

**Present the review kit to the user and pause for their picks**:
- Give clickable `file://` links to:
  1. `打开审片挑选器.html` (primary recommended entry: play top compilation reels OR any individual card, tick `✓ 选用/加入` / `✕ 删掉/换掉`, type optional per-clip notes, and click **「一键复制选片结果」** — state auto-saves to `localStorage` and auto-pauses other videos on play).
  2. Direct links to the stitched MP4 reels (`01_主线成片带编号预览.mp4`, `02_..._串烧.mp4`) for QuickTime/Finder playback.
- Briefly outline your storyline chapters so the user understands the flow before watching.

### Phase 4: Execute Approved Selections into Final Edit

Once the user pastes back their selection summary (e.g., `选用/新增：3A、1A、2A、P01；删掉/换掉：#06、#26、#15；单镜备注：#17(往后截2秒)；整体要求：时长可以拉长，别换BGM`):

1. **Map every code back to `manifest.json`** and re-sequence chronologically/emotionally (adjusting durations or extending BGM smoothly if the user asked for a longer cut).
2. **Apply technical polish before final export**:
   - **External-HDD + AI Voice Isolation Rule (Editroom / NLEs)**: Before turning on AI `voice_isolation` on multi-GB clips stored on an external USB HDD, **first losslessly trim just the needed 5–10s window onto local SSD** (`ffmpeg -ss ... -t ... -i src -c copy local_subclip.mp4`). Otherwise, running AI isolation across huge external-drive MP4s can stall the editor.
   - **Horizon Leveling**: Pre-level noticeably tilted horizons with `ffmpeg` (`rotate` + slight crop, preserving 10-bit Log if grading later).
   - **Static Landscape Motion**: Avoid slideshow center-zoom; prefer slow horizontal pans, vertical tilt reveals, natural motion, or `1.5x–2.0x` hyperlapse.
3. **Export and verify** both picture frames and mixed audio levels on the final delivered master(s).

## Utility Scripts Reference

All commands live in [scripts/vlog_picker.py](./scripts/vlog_picker.py) and write structured outputs to files:

| Subcommand | Purpose | Key Flags |
| :--- | :--- | :--- |
| `scan` | Safe sequential metadata inventory | `--input <dirs...> --output inventory.json [--min-duration 1.5]` |
| `sheets` | Contact sheets (overview or single-clip strip) | `--inventory ...` OR `--clip ... --start S --end E --step 1`, `--lut`, `--output-dir` |
| `audio-scan` | Speech-band vs wind scan + MP3 extraction | `--inventory ... --output audio.json [--indices ...] [--extract-mp3-dir ...]` |
| `build` | Render clips, stitched reels & offline HTML picker | `--manifest ... --output-dir ... [--lut ...] [--bgm ...] [--width 854 --height 480]` |

## Common Mistakes

- **Running parallel heavy reads on external USB HDDs**: Never fan out multiple `ffmpeg` processes or parallel NLE inspections against `/Volumes/...`. `vlog_picker.py` deliberately runs sequentially and uses fast keyframe `-ss` before `-i`.
- **Picking clips by audio without checking the exact frames**: Always run `sheets --clip ... --step 1` on talking/portrait segments so you never ship a half-face or hair-fixing moment into the mainline.
- **Importing whole folders into an NLE on macOS exFAT drives**: macOS creates `._*.MP4` AppleDouble metadata files that break imports; `scan` filters them automatically—always pass explicit file paths to editors.
- **Forgetting `-frames:v 1 -update 1` with FFmpeg `tile`**: Already handled inside `vlog_picker.py`; avoid hand-rolling ad-hoc tiling commands.
