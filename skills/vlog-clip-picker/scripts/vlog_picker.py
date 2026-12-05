#!/usr/bin/env python3
"""
vlog_picker.py — Reusable CLI for large raw video footage curation,
storyline preview rendering, and offline interactive HTML clip picking.

Subcommands:
  scan        Inventory all video files in raw footage folder(s) safely (external-HDD friendly).
  sheets      Generate fast LUT-converted contact sheets (folder overview or single-clip frame strip).
  audio-scan  Rank clips by human speech-band activity and optionally extract short audition MP3s.
  build       Render numbered mainline reel, curated candidate reels, individual clips, and offline HTML picker.

Zero third-party Python dependencies (Python 3 stdlib + ffmpeg/ffprobe).
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".mts", ".m2ts", ".avi", ".webm", ".insv"}
IGNORED_DIRS = {".Trashes", ".Spotlight-V100", ".fseventsd", "__MACOSX", "THM", "LRF", "Proxy"}


def die(msg: str, code: int = 1) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def check_binaries() -> None:
    for b in ("ffmpeg", "ffprobe"):
        if not shutil.which(b):
            die(f"Required binary '{b}' not found on PATH. Please install FFmpeg first.")


def detect_font(user_font: str | None = None) -> str:
    if user_font and os.path.exists(user_font):
        return user_font
    candidates = [
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/msyh.ttc",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return ""


def detect_hw_encoder(force_software: bool = False) -> tuple[list[str], list[str]]:
    """Return (input_hw_flags, video_encoder_flags)."""
    if not force_software and platform.system() == "Darwin":
        p = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
        )
        if "h264_videotoolbox" in p.stdout:
            return (["-hwaccel", "videotoolbox"], ["-c:v", "h264_videotoolbox", "-b:v", "2800k"])
    return ([], ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23"])


def esc_drawtext(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "")
        .replace("%", "\\%")
        .replace(",", "\\,")
    )


def esc_filter_path(path: str) -> str:
    return path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def fmt_mmss(sec: float) -> str:
    s = max(0, int(round(sec)))
    return f"{s // 60}:{s % 60:02d}"


def ffprobe_video(path: Path) -> dict[str, Any] | None:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries",
        "format=duration,size:format_tags=creation_time:stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt",
        "-of", "json",
        str(path),
    ]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        return None
    try:
        data = json.loads(p.stdout)
    except json.JSONDecodeError:
        return None

    fmt = data.get("format", {})
    streams = data.get("streams", [])
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not vstream:
        return None
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    fps = 0.0
    rfr = vstream.get("r_frame_rate", "0/1")
    if "/" in rfr:
        num, den = rfr.split("/", 1)
        try:
            fps = round(float(num) / float(den), 3) if float(den) else 0.0
        except ValueError:
            fps = 0.0

    dur = float(fmt.get("duration") or 0.0)
    size_bytes = int(fmt.get("size") or path.stat().st_size)
    ctime = (fmt.get("tags") or {}).get("creation_time") or ""
    if not ctime:
        mtime = path.stat().st_mtime
        ctime = f"mtime:{int(mtime)}"

    return {
        "path": str(path.resolve()),
        "filename": path.name,
        "duration": round(dur, 3),
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "width": int(vstream.get("width") or 0),
        "height": int(vstream.get("height") or 0),
        "fps": fps,
        "codec": vstream.get("codec_name", ""),
        "pix_fmt": vstream.get("pix_fmt", ""),
        "has_audio": astream is not None,
        "creation_time": ctime,
    }


def collect_video_files(inputs: list[str], recursive: bool) -> list[Path]:
    found: list[Path] = []
    for raw in inputs:
        p = Path(raw).expanduser()
        if p.is_file():
            if not p.name.startswith("._") and p.suffix.lower() in VIDEO_EXTS:
                found.append(p)
        elif p.is_dir():
            if recursive:
                for root, dirs, files in os.walk(p):
                    dirs[:] = [d for d in sorted(dirs) if d not in IGNORED_DIRS and not d.startswith(".")]
                    for fn in sorted(files):
                        if fn.startswith("._") or fn.startswith("."):
                            continue
                        fp = Path(root) / fn
                        if fp.suffix.lower() in VIDEO_EXTS:
                            found.append(fp)
            else:
                for fp in sorted(p.iterdir()):
                    if fp.is_file() and not fp.name.startswith("._") and not fp.name.startswith("."):
                        if fp.suffix.lower() in VIDEO_EXTS:
                            found.append(fp)
        else:
            print(f"WARN: Path not found, skipping: {raw}", file=sys.stderr)
    return found


# ---------------------------------------------------------------------------
# Subcommand 1: scan
# ---------------------------------------------------------------------------
def cmd_scan(args: argparse.Namespace) -> None:
    check_binaries()
    files = collect_video_files(args.input, recursive=not args.no_recursive)
    if not files:
        die("No valid video files found in the specified input path(s).")

    clips: list[dict[str, Any]] = []
    total_mb = 0.0
    total_dur = 0.0
    for idx, fp in enumerate(files, 1):
        info = ffprobe_video(fp)
        if not info:
            print(f"WARN: Failed to probe {fp.name}, skipping.", file=sys.stderr)
            continue
        if info["duration"] < args.min_duration:
            continue
        clips.append(info)
        total_mb += info["size_mb"]
        total_dur += info["duration"]
        if idx % 25 == 0:
            print(f"Scanned {idx}/{len(files)} files...", file=sys.stderr, flush=True)

    # Sort chronologically by creation_time, falling back to filename
    clips.sort(key=lambda c: (c["creation_time"], c["filename"]))
    for i, c in enumerate(clips, 1):
        c["index"] = i

    out_path = Path(args.output).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "summary": {
            "clip_count": len(clips),
            "total_gb": round(total_mb / 1024.0, 2),
            "total_minutes": round(total_dur / 60.0, 1),
            "sources": [str(Path(x).expanduser()) for x in args.input],
        },
        "clips": clips,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(
        f"SCAN_OK clips={len(clips)} total_gb={payload['summary']['total_gb']} "
        f"total_min={payload['summary']['total_minutes']} output={out_path}"
    )


# ---------------------------------------------------------------------------
# Subcommand 2: sheets
# ---------------------------------------------------------------------------
def parse_index_spec(spec: str | None) -> set[int] | None:
    if not spec:
        return None
    result: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            result.update(range(int(a), int(b) + 1))
        else:
            result.add(int(part))
    return result


def build_frame_vf(width: int, lut: str | None, font: str, label: str, color: str = "yellow") -> str:
    filters = [f"scale={width}:-2:flags=bilinear"]
    if lut:
        filters.append(f"lut3d='{esc_filter_path(lut)}'")
    if font and label:
        filters.append(
            f"drawtext=fontfile='{esc_filter_path(font)}':text='{esc_drawtext(label)}'"
            f":x=8:y=8:fontsize=18:fontcolor={color}:box=1:boxcolor=black@0.72:boxborderw=4"
        )
    return ",".join(filters)


def cmd_sheets(args: argparse.Namespace) -> None:
    check_binaries()
    font = detect_font(args.font)
    lut = str(Path(args.lut).expanduser()) if args.lut else None
    if lut and not os.path.exists(lut):
        die(f"LUT file not found: {lut}")

    out_dir = Path(args.output_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    # Mode A: Single-clip second-by-second strip (e.g., auditing face/expression timing)
    if args.clip:
        clip_path = Path(args.clip).expanduser()
        if not clip_path.exists():
            die(f"Clip not found: {clip_path}")
        info = ffprobe_video(clip_path)
        if not info:
            die(f"Could not probe clip: {clip_path}")
        start = max(0.0, args.start)
        end = min(info["duration"] - 0.1, args.end if args.end is not None else info["duration"] - 0.1)
        step = max(0.25, args.step)
        times: list[float] = []
        t = start
        while t <= end + 1e-6:
            times.append(round(t, 2))
            t += step
        if not times:
            die("Empty time range for single-clip strip.")

        strip_frames: list[Path] = []
        for idx, ts in enumerate(times):
            fp = frames_dir / f"strip_{idx:03d}.jpg"
            vf = build_frame_vf(args.thumb_width, lut, font, f"{clip_path.stem} @{ts:.1f}s")
            subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-ss", f"{ts:.2f}", "-i", str(clip_path),
                    "-frames:v", "1", "-vf", vf, "-q:v", "4", str(fp),
                ],
                check=True,
            )
            strip_frames.append(fp)

        cols = args.cols
        rows = math.ceil(len(strip_frames) / cols)
        sheet_path = out_dir / f"strip_{clip_path.stem}_{int(start)}s_{int(end)}s.jpg"
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(frames_dir / "strip_%03d.jpg"),
                "-vf", f"tile={cols}x{rows}", "-frames:v", "1", "-update", "1",
                str(sheet_path),
            ],
            check=True,
        )
        shutil.rmtree(frames_dir, ignore_errors=True)
        print(f"STRIP_OK frames={len(strip_frames)} output={sheet_path}")
        return

    # Mode B: Full inventory overview contact sheets
    if not args.inventory:
        die("Provide either --inventory <inventory.json> or --clip <video_path>.")
    inv_path = Path(args.inventory).expanduser()
    with open(inv_path, "r", encoding="utf-8") as f:
        inv = json.load(f)
    clips = inv.get("clips", [])
    selected_indices = parse_index_spec(args.indices)
    if selected_indices is not None:
        clips = [c for c in clips if c.get("index") in selected_indices]
    if not clips:
        die("No clips matched selection.")

    tile_items: list[dict[str, Any]] = []
    frame_idx = 0
    for c in clips:
        dur = float(c["duration"])
        # Sample 1 frame for short clips, 3 for medium (20-120s), 5 for very long (>=120s)
        if dur < 20:
            ratios = [0.35]
        elif dur < 120:
            ratios = [0.15, 0.50, 0.85]
        else:
            ratios = [0.10, 0.30, 0.50, 0.70, 0.90]
        if args.frames_per_clip > 0:
            if args.frames_per_clip == 1:
                ratios = [0.35]
            else:
                ratios = [
                    0.1 + 0.8 * i / (args.frames_per_clip - 1)
                    for i in range(args.frames_per_clip)
                ]

        short_name = Path(c["filename"]).stem[-18:]
        for r in ratios:
            ts = round(max(0.2, min(dur - 0.2, dur * r)), 1)
            fp = frames_dir / f"ov_{frame_idx:04d}.jpg"
            label = f"#{c['index']:03d} {short_name} ({int(dur)}s) @{ts}s"
            vf = build_frame_vf(args.thumb_width, lut, font, label)
            p = subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-ss", f"{ts:.2f}", "-i", c["path"],
                    "-frames:v", "1", "-vf", vf, "-q:v", "4", str(fp),
                ],
                capture_output=True,
                text=True,
            )
            if p.returncode == 0 and fp.exists():
                tile_items.append({"frame_idx": frame_idx, "clip_index": c["index"], "filename": c["filename"], "ts": ts})
                frame_idx += 1

    if frame_idx == 0:
        die("Failed to extract any preview frames.")

    per_sheet = args.cols * args.rows
    sheet_paths: list[str] = []
    num_sheets = math.ceil(frame_idx / per_sheet)
    for s_idx in range(num_sheets):
        start_num = s_idx * per_sheet
        count = min(per_sheet, frame_idx - start_num)
        rows_here = math.ceil(count / args.cols)
        sheet_out = out_dir / f"sheet_{s_idx + 1:02d}.jpg"
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-start_number", str(start_num),
                "-i", str(frames_dir / "ov_%04d.jpg"),
                "-vf", f"tile={args.cols}x{rows_here}",
                "-frames:v", "1", "-update", "1",
                str(sheet_out),
            ],
            check=True,
        )
        sheet_paths.append(str(sheet_out))

    shutil.rmtree(frames_dir, ignore_errors=True)
    idx_out = out_dir / "sheets_index.json"
    with open(idx_out, "w", encoding="utf-8") as f:
        json.dump({"sheets": sheet_paths, "tiles": tile_items}, f, ensure_ascii=False, indent=2)

    print(f"SHEETS_OK sheets={len(sheet_paths)} frames={frame_idx} output_dir={out_dir}")


# ---------------------------------------------------------------------------
# Subcommand 3: audio-scan
# ---------------------------------------------------------------------------
def measure_band_db(path: str, ss: float, dur: float, af: str) -> tuple[float | None, float | None]:
    cmd = [
        "ffmpeg", "-hide_banner", "-ss", f"{ss:.2f}", "-t", f"{dur:.2f}",
        "-i", path, "-vn", "-af", f"{af},volumedetect", "-f", "null", "-",
    ]
    p = subprocess.run(cmd, capture_output=True, text=True)
    m_mean = re.search(r"mean_volume:\s*([-\d.]+)", p.stderr)
    m_max = re.search(r"max_volume:\s*([-\d.]+)", p.stderr)
    return (
        float(m_mean.group(1)) if m_mean else None,
        float(m_max.group(1)) if m_max else None,
    )


def cmd_audio_scan(args: argparse.Namespace) -> None:
    check_binaries()
    with open(Path(args.inventory).expanduser(), "r", encoding="utf-8") as f:
        inv = json.load(f)
    clips = [c for c in inv.get("clips", []) if c.get("has_audio")]
    selected_indices = parse_index_spec(args.indices)
    if selected_indices is not None:
        clips = [c for c in clips if c.get("index") in selected_indices]
    if not clips:
        die("No clips with audio matched selection.")

    audition_dir = Path(args.extract_mp3_dir).expanduser() if args.extract_mp3_dir else None
    if audition_dir:
        audition_dir.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    for c in clips:
        dur = float(c["duration"])
        sample_dur = min(args.sample_seconds, dur)
        # Measure voice band (300-3000Hz) vs wind/rumble band (<150Hz)
        v_mean, v_max = measure_band_db(c["path"], 0.0, sample_dur, "highpass=f=300,lowpass=f=3000")
        w_mean, _ = measure_band_db(c["path"], 0.0, sample_dur, "lowpass=f=150")
        if v_mean is None:
            continue
        voice_vs_wind = round(v_mean - (w_mean if w_mean is not None else -60.0), 1)
        row = {
            "index": c["index"],
            "filename": c["filename"],
            "path": c["path"],
            "duration": dur,
            "voice_band_mean_db": v_mean,
            "voice_band_max_db": v_max,
            "low_rumble_mean_db": w_mean,
            "voice_clarity_score": voice_vs_wind,
        }
        if audition_dir and v_mean >= args.min_voice_db:
            mp3_out = audition_dir / f"{c['index']:03d}_{Path(c['filename']).stem}.mp3"
            subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-t", f"{sample_dur:.2f}", "-i", c["path"],
                    "-vn", "-c:a", "libmp3lame", "-b:a", "96k", str(mp3_out),
                ],
                check=False,
            )
            if mp3_out.exists():
                row["audition_mp3"] = str(mp3_out)
        results.append(row)

    results.sort(key=lambda r: (r["voice_band_mean_db"], r["voice_clarity_score"]), reverse=True)
    out_path = Path(args.output).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"clips": results}, f, ensure_ascii=False, indent=2)

    print(f"AUDIO_SCAN_OK analyzed={len(results)} output={out_path}")


# ---------------------------------------------------------------------------
# Subcommand 4: build (Preview Reels + Individual Clips + Offline HTML Picker)
# ---------------------------------------------------------------------------
def build_ducked_bgm(
    bgm_path: str,
    total_dur: float,
    voice_windows: list[tuple[float, float]],
    out_wav: Path,
    base_db: float = -3.0,
    duck_db: float = -13.0,
) -> None:
    """Create a smoothly volume-automated WAV from BGM around voice windows using ffmpeg volume expr."""
    # Build smooth linear ramp volume expression for ffmpeg
    # Base linear gain
    g_base = 10.0 ** (base_db / 20.0)
    g_duck = 10.0 ** (duck_db / 20.0)
    ramp = 0.35

    if not voice_windows:
        expr = f"{g_base:.5f}"
    else:
        # Merge overlapping/close voice windows (<0.6s apart)
        merged: list[list[float]] = []
        for s, e in sorted(voice_windows):
            if merged and s - merged[-1][1] < 0.6:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([max(0.0, s), e])

        # Compute min duck factor across windows via nested min() or conditional product
        factors = []
        ratio = g_duck / g_base
        diff = 1.0 - ratio
        for s, e in merged:
            s0 = max(0.0, s - ramp)
            e1 = e + ramp
            # Smooth ramp down [s0..s], hold [s..e], ramp up [e..e1]
            f_win = (
                f"if(between(t,{s0:.3f},{s:.3f}),1-{diff:.4f}*(t-{s0:.3f})/{ramp:.3f},"
                f"if(between(t,{s:.3f},{e:.3f}),{ratio:.4f},"
                f"if(between(t,{e:.3f},{e1:.3f}),{ratio:.4f}+{diff:.4f}*(t-{e:.3f})/{ramp:.3f},1)))"
            )
            factors.append(f_win)
        expr = f"{g_base:.5f}*" + "*".join(factors)

    fade_start = max(0.0, total_dur - 1.5)
    af = f"volume='{expr}':eval=frame,afade=t=out:st={fade_start:.2f}:d=1.5"
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-stream_loop", "-1", "-i", bgm_path,
            "-t", f"{total_dur:.3f}", "-vn",
            "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )


def encode_preview_clip(
    src: str,
    ss: float,
    tl_dur: float,
    out_path: Path,
    label: str,
    lut: str | None,
    font: str,
    width: int,
    height: int,
    hw_in: list[str],
    v_enc: list[str],
    speed: float = 1.0,
    gain_db: float = 0.0,
    mute: bool = False,
    flagged: bool = False,
) -> None:
    src_dur = tl_dur * speed
    v_parts: list[str] = []
    if abs(speed - 1.0) > 0.01:
        v_parts.append(f"setpts=PTS/{speed:.4f}")
    # Preserve aspect ratio safely inside target canvas
    v_parts.append(
        f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=bilinear,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,fps=30"
    )
    if lut:
        v_parts.append(f"lut3d='{esc_filter_path(lut)}'")
    if flagged:
        v_parts.append("drawbox=x=0:y=0:w=iw:h=ih:color=red@0.85:t=8")
    if font and label:
        color = "red" if flagged else "yellow"
        v_parts.append(
            f"drawtext=fontfile='{esc_filter_path(font)}':text='{esc_drawtext(label)}'"
            f":x=20:y=18:fontsize=26:fontcolor={color}:box=1:boxcolor=black@0.75:boxborderw=8"
        )
    vf = ",".join(v_parts)

    info = ffprobe_video(Path(src))
    has_audio = bool(info and info.get("has_audio"))

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + hw_in + [
        "-ss", f"{ss:.3f}", "-t", f"{src_dur:.3f}", "-i", src,
    ]
    if not has_audio:
        cmd += ["-f", "lavfi", "-t", f"{tl_dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        cmd += ["-map", "0:v:0", "-map", "1:a:0", "-vf", vf]
    else:
        if mute:
            af = "volume=0"
        else:
            atempo = f"atempo={speed:.4f}," if (0.5 <= speed <= 2.0 and abs(speed - 1.0) > 0.01) else ""
            af = f"{atempo}volume={gain_db:.1f}dB,afade=t=in:d=0.12"
        cmd += ["-map", "0:v:0", "-map", "0:a:0", "-vf", vf, "-af", af]

    cmd += [
        "-t", f"{tl_dur:.3f}",
        *v_enc, "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "128k",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)


def generate_html_picker(
    manifest: dict[str, Any],
    mainline_rendered: list[dict[str, Any]],
    candidate_groups_rendered: list[dict[str, Any]],
    reels_meta: list[dict[str, str]],
    out_html: Path,
) -> None:
    title = html_lib.escape(manifest.get("title") or "视频审片与选片挑选器")
    subtitle = html_lib.escape(
        manifest.get("subtitle")
        or "所有镜头已套好还原色彩并标好编号。直接播放听声，点击「选用/加入」或「删掉/换掉」（还可填单镜备注），最后点右下角一键复制结果发给我即可。"
    )
    storage_key = "vlog_picker_" + re.sub(r"[^a-zA-Z0-9_-]", "_", manifest.get("title") or "default")

    chapters = sorted({m.get("chapter", "主线") for m in mainline_rendered})

    parts: list[str] = []
    parts.append(f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  :root {{ --bg:#0e1116; --card:#171c24; --card2:#1d232e; --border:#2a3242; --text:#eef2f7; --muted:#95a2b3; --accent:#f5b841; --green:#34d399; --red:#f87171; --blue:#60a5fa; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Helvetica Neue",sans-serif; background:var(--bg); color:var(--text); padding:24px 28px 150px; }}
  h1 {{ margin:0 0 8px; font-size:24px; }}
  .sub {{ color:var(--muted); margin:0 0 20px; font-size:14px; line-height:1.6; max-width:980px; }}
  h2 {{ margin:30px 0 12px; font-size:18px; border-left:4px solid var(--accent); padding-left:10px; display:flex; align-items:center; gap:10px; }}
  .toolbar {{ display:flex; flex-wrap:wrap; gap:8px; margin:16px 0 20px; align-items:center; }}
  .tab {{ cursor:pointer; border:1px solid var(--border); background:var(--card); color:var(--text); border-radius:99px; padding:6px 14px; font-size:13px; }}
  .tab.active {{ background:var(--accent); color:#1a1304; border-color:var(--accent); font-weight:700; }}
  .stat {{ margin-left:auto; font-size:13px; color:var(--muted); }}
  .hero-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:16px; margin-bottom:20px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(280px,1fr)); gap:14px; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; overflow:hidden; transition:border-color .15s, box-shadow .15s, opacity .15s; }}
  .card.selected {{ border-color:var(--green); box-shadow:0 0 0 2px rgba(52,211,153,.35); }}
  .card.deleted {{ border-color:var(--red); opacity:.52; }}
  .card.flagged {{ border-color:var(--accent); }}
  .card.hidden {{ display:none; }}
  video {{ width:100%; display:block; background:#000; aspect-ratio:16/9; }}
  .meta {{ padding:10px 12px; }}
  .row {{ display:flex; align-items:center; justify-content:space-between; gap:6px; margin-bottom:6px; flex-wrap:wrap; }}
  .code {{ font-weight:700; color:var(--accent); font-size:15px; }}
  .badges {{ display:flex; gap:5px; flex-wrap:wrap; }}
  .tag {{ font-size:11px; padding:2px 7px; border-radius:99px; background:#252d3c; color:#cbd5e1; }}
  .tag.rec {{ background:rgba(52,211,153,.18); color:var(--green); }}
  .tag.warn {{ background:rgba(248,113,113,.18); color:var(--red); }}
  .tag.voice {{ background:rgba(96,165,250,.18); color:var(--blue); }}
  .desc {{ font-size:13px; color:#d7dee8; margin-bottom:8px; line-height:1.45; }}
  .btns {{ display:flex; gap:8px; margin-bottom:8px; }}
  button {{ cursor:pointer; border:1px solid var(--border); background:#232936; color:var(--text); border-radius:8px; padding:5px 10px; font-size:12px; }}
  button:hover {{ background:#2e3648; }}
  button.pick.active {{ background:var(--green); color:#071f16; border-color:var(--green); font-weight:700; }}
  button.drop.active {{ background:var(--red); color:#240808; border-color:var(--red); font-weight:700; }}
  .note-in {{ width:100%; background:#11151d; border:1px solid #262e3d; border-radius:7px; color:var(--text); padding:5px 8px; font-size:12px; font-family:inherit; }}
  .note-in:focus {{ outline:none; border-color:var(--accent); }}
  .bar {{ position:fixed; left:0; right:0; bottom:0; background:rgba(14,17,22,.96); backdrop-filter:blur(10px); border-top:1px solid var(--border); padding:12px 24px; display:flex; flex-direction:column; gap:8px; z-index:99; }}
  .bar-row {{ display:flex; align-items:center; gap:10px; }}
  #globalNote {{ width:260px; max-width:35vw; background:#171c24; border:1px solid var(--border); border-radius:8px; color:var(--text); padding:8px 10px; font-size:13px; font-family:inherit; }}
  #summary {{ flex:1; background:#171c24; border:1px solid var(--border); border-radius:8px; color:var(--text); padding:8px 10px; font-size:13px; font-family:inherit; }}
  .copy-btn {{ background:var(--accent); color:#1a1304; font-weight:700; padding:9px 16px; font-size:14px; border:none; border-radius:9px; white-space:nowrap; }}
  .copy-btn:hover {{ filter:brightness(1.08); }}
  .reset-btn {{ background:transparent; color:var(--muted); border:1px solid var(--border); padding:8px 12px; font-size:12px; border-radius:8px; }}
</style>
</head>
<body>
<h1>{title}</h1>
<p class="sub">{subtitle}</p>

<h2>一、整条串烧连播（最省事，先整体看一遍）</h2>
<div class="hero-grid">
""")

    for r in reels_meta:
        parts.append(
            f'  <div class="card"><video controls preload="metadata" src="./{html_lib.escape(r["file"])}"></video>'
            f'<div class="meta"><div class="row"><span class="code">{html_lib.escape(r["title"])}</span>'
            f'<span class="tag rec">{html_lib.escape(r["badge"])}</span></div>'
            f'<div class="desc">{html_lib.escape(r["desc"])}</div></div></div>\n'
        )

    parts.append("""</div>

<div class="toolbar">
  <button class="tab active" data-filter="all" onclick="setFilter('all', this)">全部镜头</button>
  <button class="tab" data-filter="mainline" onclick="setFilter('mainline', this)">只看主线 (#)</button>
  <button class="tab" data-filter="candidate" onclick="setFilter('candidate', this)">只看精选备选</button>
  <button class="tab" data-filter="marked" onclick="setFilter('marked', this)">只看已勾选/已删</button>
  <span class="stat" id="statText"></span>
</div>
""")

    # Candidate groups
    for g in candidate_groups_rendered:
        g_title = html_lib.escape(g["title"])
        parts.append(f'<h2>{g_title}</h2>\n<div class="grid">\n')
        for item in g["items"]:
            code = html_lib.escape(item["code"])
            desc = html_lib.escape(item["desc"])
            tag = html_lib.escape(item.get("tag") or "备选")
            rec_cls = "rec" if item.get("recommended") else ""
            voice_badge = '<span class="tag voice">含原声</span>' if item.get("voice") else ""
            parts.append(
                f'  <div class="card" data-kind="candidate" data-id="{code}" id="card-{code}">'
                f'<video controls preload="none" src="./clips/{html_lib.escape(item["clip_file"])}"></video>'
                f'<div class="meta"><div class="row"><span class="code">{code}</span>'
                f'<div class="badges"><span class="tag {rec_cls}">{tag}</span>{voice_badge}</div></div>'
                f'<div class="desc">{desc}</div>'
                f'<div class="btns"><button class="pick" onclick="togglePick(\'{code}\')">✓ 选用/加入</button></div>'
                f'<input class="note-in" data-note="{code}" placeholder="备注（如：替换#15 / 往后截1秒）" oninput="setNote(\'{code}\', this.value)">'
                f'</div></div>\n'
            )
        parts.append("</div>\n")

    # Mainline shots
    parts.append('<h2>主线成片逐镜审片（不喜欢的点「删掉/换掉」，或直接写单镜备注）</h2>\n<div class="grid">\n')
    for m in mainline_rendered:
        sid = html_lib.escape(m["code"])
        ts = html_lib.escape(m["ts"])
        desc = html_lib.escape(m["desc"])
        chap = html_lib.escape(m.get("chapter") or "")
        fcls = "flagged" if m.get("flagged") else ""
        badges = []
        if chap:
            badges.append(f'<span class="tag">{chap}</span>')
        if m.get("voice"):
            badges.append('<span class="tag voice">原声</span>')
        if m.get("flagged"):
            badges.append('<span class="tag warn">建议重点看</span>')
        parts.append(
            f'  <div class="card {fcls}" data-kind="mainline" data-id="{sid}" id="card-{sid}">'
            f'<video controls preload="none" src="./clips/{html_lib.escape(m["clip_file"])}"></video>'
            f'<div class="meta"><div class="row"><span class="code">{sid} · {ts}</span>'
            f'<div class="badges">{"".join(badges)}</div></div>'
            f'<div class="desc">{desc}</div>'
            f'<div class="btns"><button class="drop" onclick="toggleDrop(\'{sid}\')">✕ 删掉/换掉</button></div>'
            f'<input class="note-in" data-note="{sid}" placeholder="备注（如：往后截2秒 / 调平 / 静音）" oninput="setNote(\'{sid}\', this.value)">'
            f'</div></div>\n'
        )
    parts.append("</div>\n")

    parts.append(f"""
<div class="bar">
  <div class="bar-row">
    <input id="globalNote" placeholder="整体补充（如：时长可拉长 / 保留BGM）" oninput="saveAndUpdate()">
    <input id="summary" readonly value="">
    <button class="copy-btn" onclick="copyText()">一键复制选片结果</button>
    <button class="reset-btn" onclick="resetAll()">重置</button>
  </div>
</div>

<script>
const STORAGE_KEY = "{storage_key}";
const picks = new Set();
const drops = new Set();
const notes = {{}};
let currentFilter = "all";

// Auto-pause other videos when one starts playing
document.addEventListener("play", (e) => {{
  if (e.target && e.target.tagName === "VIDEO") {{
    document.querySelectorAll("video").forEach(v => {{
      if (v !== e.target && !v.paused) v.pause();
    }});
  }}
}}, true);

function loadState() {{
  try {{
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    const st = JSON.parse(raw);
    (st.picks || []).forEach(id => picks.add(id));
    (st.drops || []).forEach(id => drops.add(id));
    Object.assign(notes, st.notes || {{}});
    if (st.globalNote) document.getElementById("globalNote").value = st.globalNote;
    picks.forEach(id => applyCardState(id));
    drops.forEach(id => applyCardState(id));
    Object.entries(notes).forEach(([id, val]) => {{
      const inp = document.querySelector(`input[data-note="${{id}}"]`);
      if (inp) inp.value = val;
    }});
  }} catch (e) {{}}
}}

function applyCardState(id) {{
  const card = document.getElementById("card-" + id);
  if (!card) return;
  const pickBtn = card.querySelector("button.pick");
  const dropBtn = card.querySelector("button.drop");
  card.classList.toggle("selected", picks.has(id));
  card.classList.toggle("deleted", drops.has(id));
  if (pickBtn) pickBtn.classList.toggle("active", picks.has(id));
  if (dropBtn) dropBtn.classList.toggle("active", drops.has(id));
}}

function saveAndUpdate() {{
  const gNote = document.getElementById("globalNote").value.trim();
  try {{
    localStorage.setItem(STORAGE_KEY, JSON.stringify({{
      picks: [...picks], drops: [...drops], notes, globalNote: gNote
    }}));
  }} catch (e) {{}}

  const segs = [];
  if (picks.size) segs.push("选用/新增：" + [...picks].join("、"));
  if (drops.size) segs.push("删掉/换掉：" + [...drops].join("、"));
  const noteList = Object.entries(notes)
    .filter(([_, v]) => v && v.trim())
    .map(([k, v]) => `${{k}}(${{v.trim()}})`);
  if (noteList.length) segs.push("单镜备注：" + noteList.join("；"));
  if (gNote) segs.push("整体要求：" + gNote);

  document.getElementById("summary").value = segs.length
    ? segs.join("；") + "，其余保留。"
    : "暂未勾选（点击上方卡片按钮选择，底部会自动生成汇总）";

  document.getElementById("statText").textContent =
    `已选用 ${{picks.size}} 段 · 标记删/换 ${{drops.size}} 段 · 备注 ${{noteList.length}} 条`;
  applyFilter();
}}

function togglePick(id) {{
  if (picks.has(id)) picks.delete(id); else picks.add(id);
  applyCardState(id);
  saveAndUpdate();
}}

function toggleDrop(id) {{
  if (drops.has(id)) drops.delete(id); else drops.add(id);
  applyCardState(id);
  saveAndUpdate();
}}

function setNote(id, val) {{
  if (val && val.trim()) notes[id] = val;
  else delete notes[id];
  saveAndUpdate();
}}

function setFilter(mode, btn) {{
  currentFilter = mode;
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  applyFilter();
}}

function applyFilter() {{
  document.querySelectorAll(".card[data-kind]").forEach(card => {{
    const kind = card.getAttribute("data-kind");
    const id = card.getAttribute("data-id");
    const marked = picks.has(id) || drops.has(id) || (notes[id] && notes[id].trim());
    let show = true;
    if (currentFilter === "mainline") show = kind === "mainline";
    else if (currentFilter === "candidate") show = kind === "candidate";
    else if (currentFilter === "marked") show = marked;
    card.classList.toggle("hidden", !show);
  }});
}}

function copyText() {{
  const el = document.getElementById("summary");
  el.select();
  const done = () => {{
    const b = document.querySelector(".copy-btn");
    b.textContent = "已复制！直接粘贴发给我";
    setTimeout(() => b.textContent = "一键复制选片结果", 2000);
  }};
  if (navigator.clipboard && navigator.clipboard.writeText) {{
    navigator.clipboard.writeText(el.value).then(done).catch(() => {{ document.execCommand("copy"); done(); }});
  }} else {{
    document.execCommand("copy");
    done();
  }}
}}

function resetAll() {{
  if (!confirm("确定清空所有已勾选的选片与备注？")) return;
  picks.clear();
  drops.clear();
  Object.keys(notes).forEach(k => delete notes[k]);
  document.getElementById("globalNote").value = "";
  document.querySelectorAll(".note-in").forEach(i => i.value = "");
  document.querySelectorAll(".card[data-id]").forEach(c => applyCardState(c.getAttribute("data-id")));
  localStorage.removeItem(STORAGE_KEY);
  saveAndUpdate();
}}

loadState();
saveAndUpdate();
</script>
</body>
</html>
""")
    with open(out_html, "w", encoding="utf-8") as f:
        f.write("".join(parts))


def cmd_build(args: argparse.Namespace) -> None:
    check_binaries()
    manifest_path = Path(args.manifest).expanduser()
    if not manifest_path.exists():
        die(f"Manifest file not found: {manifest_path}")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    out_dir = Path(args.output_dir).expanduser()
    clips_dir = out_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    lut = args.lut or manifest.get("lut")
    if lut:
        lut = str(Path(lut).expanduser())
        if not os.path.exists(lut):
            die(f"LUT file not found: {lut}")
    bgm = args.bgm or manifest.get("bgm")
    if bgm:
        bgm = str(Path(bgm).expanduser())
        if not os.path.exists(bgm):
            die(f"BGM file not found: {bgm}")

    font = detect_font(args.font)
    hw_in, v_enc = detect_hw_encoder(force_software=args.software)
    width, height = args.width, args.height

    reels_meta: list[dict[str, str]] = []

    # 1. Render mainline clips (#01..#NN)
    mainline = manifest.get("mainline", [])
    mainline_rendered: list[dict[str, Any]] = []
    mainline_files: list[Path] = []
    voice_windows: list[tuple[float, float]] = []
    cum_t = 0.0

    for idx, shot in enumerate(mainline, 1):
        code = f"#{idx:02d}"
        ts_str = fmt_mmss(cum_t)
        tl_dur = float(shot["duration"])
        speed = float(shot.get("speed", 1.0))
        is_voice = bool(shot.get("voice", False))
        mute = bool(shot.get("mute", not is_voice and not shot.get("ambient", False)))
        gain_db = float(shot.get("gain_db", 4.0 if is_voice else (-10.0 if shot.get("ambient") else 0.0)))
        flagged = bool(shot.get("flagged", False))
        desc = shot.get("desc") or Path(shot["src"]).stem
        clip_file = f"s{idx:02d}.mp4"
        out_clip = clips_dir / clip_file

        label = f"{code} ({ts_str}) {desc}"
        encode_preview_clip(
            src=str(Path(shot["src"]).expanduser()),
            ss=float(shot.get("start", 0.0)),
            tl_dur=tl_dur,
            out_path=out_clip,
            label=label,
            lut=lut,
            font=font,
            width=width,
            height=height,
            hw_in=hw_in,
            v_enc=v_enc,
            speed=speed,
            gain_db=gain_db,
            mute=mute,
            flagged=flagged,
        )
        mainline_files.append(out_clip)
        if is_voice:
            voice_windows.append((cum_t, cum_t + tl_dur))
        mainline_rendered.append({
            "code": code,
            "ts": ts_str,
            "desc": desc,
            "chapter": shot.get("chapter", ""),
            "voice": is_voice,
            "flagged": flagged,
            "clip_file": clip_file,
        })
        cum_t += tl_dur

    if mainline_files:
        concat_txt = clips_dir / "_mainline_concat.txt"
        with open(concat_txt, "w", encoding="utf-8") as f:
            for p in mainline_files:
                f.write(f"file '{p.resolve()}'\n")
        raw_mainline = clips_dir / "_mainline_raw.mp4"
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(raw_mainline)],
            check=True,
        )
        mainline_reel_name = "01_主线成片带编号预览.mp4"
        mainline_reel_path = out_dir / mainline_reel_name
        if bgm:
            duck_wav = clips_dir / "_bgm_ducked.wav"
            build_ducked_bgm(bgm, cum_t, voice_windows, duck_wav)
            subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(raw_mainline), "-i", str(duck_wav),
                    "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]",
                    "-map", "0:v", "-map", "[aout]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    str(mainline_reel_path),
                ],
                check=True,
            )
            duck_wav.unlink(missing_ok=True)
            raw_mainline.unlink(missing_ok=True)
        else:
            shutil.move(str(raw_mainline), str(mainline_reel_path))
        concat_txt.unlink(missing_ok=True)
        reels_meta.append({
            "file": mainline_reel_name,
            "title": f"主线成片预览 ({fmt_mmss(cum_t)})",
            "badge": "已配 BGM" if bgm else "原声版",
            "desc": f"共 {len(mainline_files)} 镜，左上角实时显示 #01–#{len(mainline_files):02d} 编号",
        })

    # 2. Render candidate groups (each group gets its own stitched reel + individual clips)
    cand_groups = manifest.get("candidate_groups", [])
    candidate_groups_rendered: list[dict[str, Any]] = []
    for g_idx, group in enumerate(cand_groups, 1):
        g_title = group.get("title") or f"备选素材组 {g_idx}"
        items_rendered: list[dict[str, Any]] = []
        g_files: list[Path] = []
        g_dur = 0.0
        for item in group.get("items", []):
            code = item["code"]
            dur = float(item.get("duration", 3.5))
            desc = item.get("desc") or Path(item["src"]).stem
            safe_code = re.sub(r"[^a-zA-Z0-9_-]", "_", code)
            clip_file = f"{safe_code}.mp4"
            out_clip = clips_dir / clip_file
            encode_preview_clip(
                src=str(Path(item["src"]).expanduser()),
                ss=float(item.get("start", 0.0)),
                tl_dur=dur,
                out_path=out_clip,
                label=f"[{code}] {desc}",
                lut=lut,
                font=font,
                width=width,
                height=height,
                hw_in=hw_in,
                v_enc=v_enc,
                speed=float(item.get("speed", 1.0)),
                gain_db=float(item.get("gain_db", 0.0)),
                mute=bool(item.get("mute", False)),
                flagged=False,
            )
            g_files.append(out_clip)
            g_dur += dur
            items_rendered.append({
                "code": code,
                "desc": desc,
                "tag": item.get("tag", "推荐" if item.get("recommended") else "备选"),
                "recommended": bool(item.get("recommended", False)),
                "voice": bool(item.get("voice", False)),
                "clip_file": clip_file,
            })

        if g_files:
            c_txt = clips_dir / f"_cand_{g_idx}_concat.txt"
            with open(c_txt, "w", encoding="utf-8") as f:
                for p in g_files:
                    f.write(f"file '{p.resolve()}'\n")
            reel_name = f"{g_idx + 1:02d}_{re.sub(r'[^0-9A-Za-z\u4e00-\u9fff_-]+', '_', g_title)[:24]}_串烧.mp4"
            subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(c_txt), "-c", "copy", str(out_dir / reel_name)],
                check=True,
            )
            c_txt.unlink(missing_ok=True)
            reels_meta.append({
                "file": reel_name,
                "title": f"{g_title} ({int(round(g_dur))}秒)",
                "badge": f"{len(g_files)} 段候选",
                "desc": "一口气连播本组全部备选镜头（带左上角编号与现场原声）",
            })
        candidate_groups_rendered.append({"title": g_title, "items": items_rendered})

    # 3. Generate interactive offline HTML picker
    out_html = out_dir / "打开审片挑选器.html"
    generate_html_picker(manifest, mainline_rendered, candidate_groups_rendered, reels_meta, out_html)

    report = {
        "output_dir": str(out_dir),
        "html_picker": str(out_html),
        "reels": [str(out_dir / r["file"]) for r in reels_meta],
        "mainline_count": len(mainline_rendered),
        "mainline_duration_s": round(cum_t, 2),
        "candidate_count": sum(len(g["items"]) for g in candidate_groups_rendered),
    }
    report_path = out_dir / "build_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(
        f"BUILD_OK html={out_html} mainline={len(mainline_rendered)} "
        f"candidates={report['candidate_count']} duration_s={report['mainline_duration_s']}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Vlog Storyline & Interactive Video Clip Picker CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Inventory raw video files safely into JSON")
    p_scan.add_argument("--input", nargs="+", required=True, help="Input directory(ies) or video file(s)")
    p_scan.add_argument("--output", required=True, help="Output inventory JSON path")
    p_scan.add_argument("--min-duration", type=float, default=1.0, help="Skip clips shorter than N seconds")
    p_scan.add_argument("--no-recursive", action="store_true", help="Do not descend into subdirectories")
    p_scan.set_defaults(func=cmd_scan)

    p_sh = sub.add_parser("sheets", help="Generate LUT-converted contact sheets or single-clip frame strip")
    p_sh.add_argument("--inventory", help="Inventory JSON from scan")
    p_sh.add_argument("--clip", help="Single clip path for frame-by-frame strip mode")
    p_sh.add_argument("--start", type=float, default=0.0, help="Strip start seconds (with --clip)")
    p_sh.add_argument("--end", type=float, default=None, help="Strip end seconds (with --clip)")
    p_sh.add_argument("--step", type=float, default=1.0, help="Seconds between strip frames (with --clip)")
    p_sh.add_argument("--indices", help="Optional clip indices filter, e.g. '1-20,35,40-50'")
    p_sh.add_argument("--frames-per-clip", type=int, default=0, help="Override auto frame count per clip (0=auto)")
    p_sh.add_argument("--cols", type=int, default=4, help="Grid columns per sheet")
    p_sh.add_argument("--rows", type=int, default=5, help="Grid rows per sheet")
    p_sh.add_argument("--thumb-width", type=int, default=380, help="Width of each thumbnail tile")
    p_sh.add_argument("--lut", help="Optional .cube LUT path")
    p_sh.add_argument("--font", help="Optional TTF/TTC font path")
    p_sh.add_argument("--output-dir", required=True, help="Directory for generated sheet JPGs")
    p_sh.set_defaults(func=cmd_sheets)

    p_au = sub.add_parser("audio-scan", help="Scan speech-band loudness and extract audition MP3s")
    p_au.add_argument("--inventory", required=True, help="Inventory JSON from scan")
    p_au.add_argument("--indices", help="Optional clip indices filter, e.g. '6,10,15-35'")
    p_au.add_argument("--sample-seconds", type=float, default=20.0, help="Max seconds to inspect per clip")
    p_au.add_argument("--min-voice-db", type=float, default=-32.0, help="Min voice-band dB to extract MP3")
    p_au.add_argument("--extract-mp3-dir", help="Optional folder to save short audition MP3s")
    p_au.add_argument("--output", required=True, help="Output audio scan JSON path")
    p_au.set_defaults(func=cmd_audio_scan)

    p_bd = sub.add_parser("build", help="Render labeled reels, individual clips, and offline HTML picker")
    p_bd.add_argument("--manifest", required=True, help="Storyline & candidate manifest JSON path")
    p_bd.add_argument("--output-dir", required=True, help="Output directory for review kit")
    p_bd.add_argument("--lut", help="Override .cube LUT path")
    p_bd.add_argument("--bgm", help="Override BGM audio file path")
    p_bd.add_argument("--font", help="Optional TTF/TTC font path")
    p_bd.add_argument("--width", type=int, default=854, help="Preview video width (default 854)")
    p_bd.add_argument("--height", type=int, default=480, help="Preview video height (default 480)")
    p_bd.add_argument("--software", action="store_true", help="Force software libx264 instead of VideoToolbox")
    p_bd.set_defaults(func=cmd_build)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
