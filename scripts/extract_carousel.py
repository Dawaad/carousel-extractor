#!/usr/bin/env python3
"""
Extract all slides and metadata from an Instagram carousel post.

Uses yt-dlp to download every slide (image or video) and its metadata,
tesseract (via pytesseract) to OCR on-slide text, openai-whisper to
transcribe any video slides, and ShazamAPI to identify music on video
slides.

Usage:
    python3 scripts/extract_carousel.py <carousel_url> [--save-dir ./extractions]

Dependencies (install via setup.sh or manually):
    brew install yt-dlp ffmpeg tesseract
    pip3 install openai-whisper ShazamAPI pytesseract Pillow
"""

import sys
import os
import json
import argparse
import subprocess
import tempfile
import re
from datetime import datetime, timezone


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}


def download_carousel(url: str, output_dir: str, cookies_from: str = None,
                      cookies_file: str = None) -> tuple:
    """Download every slide of a carousel via gallery-dl. Returns (post_meta, [slide_paths], [per_slide_meta]).

    gallery-dl handles IG carousels (sidecars) cleanly — yt-dlp's IG extractor currently
    returns empty formats for carousel children even with valid cookies. gallery-dl writes
    one image/video per slide plus a sidecar .json with per-slide metadata.
    """
    cmd = [
        sys.executable, "-m", "gallery_dl",
        "--write-metadata",
        "-d", output_dir,
    ]
    if cookies_file:
        cmd.extend(["--cookies", cookies_file])
    elif cookies_from:
        cmd.extend(["--cookies-from-browser", cookies_from])
    cmd.append(url)

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"gallery-dl stderr: {result.stderr}", file=sys.stderr)
        raise RuntimeError(f"gallery-dl failed: {result.stderr.strip()}")

    # gallery-dl drops files into output_dir/instagram/<user>/ — find media + sidecar JSONs.
    media_files = []
    sidecar_files = []
    for root, _dirs, files in os.walk(output_dir):
        for f in files:
            full = os.path.join(root, f)
            if f.endswith(".json"):
                sidecar_files.append(full)
            else:
                ext = os.path.splitext(f)[1].lower()
                if ext in IMAGE_EXTS or ext in VIDEO_EXTS:
                    media_files.append(full)

    # Pair each media file with its sidecar (<media>.json lives next to it).
    per_slide_meta = []
    for m in media_files:
        sidecar = m + ".json"
        if os.path.exists(sidecar):
            with open(sidecar) as fh:
                meta = json.load(fh)
            meta["_media_path"] = m
            per_slide_meta.append(meta)

    # Sort by slide position (`num` field — 1-indexed slide order in the carousel).
    per_slide_meta.sort(key=lambda m: m.get("num", 0))
    slide_files = [m["_media_path"] for m in per_slide_meta]

    # Derive post-level metadata from any sidecar (they all carry it).
    post_meta = {}
    if per_slide_meta:
        s = per_slide_meta[0]
        post_meta = {
            "author": s.get("fullname") or s.get("username", "Unknown"),
            "author_handle": s.get("username", ""),
            "author_id": str(s.get("owner_id", "")),
            "title": "",
            "caption": s.get("description", ""),
            "view_count": s.get("video_view_count"),
            "like_count": s.get("likes"),
            "comment_count": s.get("comments"),
            "upload_date": (s.get("post_date", "") or "")[:10].replace("-", ""),
            "url": s.get("post_url", url),
            "hashtags": _extract_hashtags(s.get("description", "")),
            "thumbnail": s.get("display_url", ""),
            "comments": [],  # gallery-dl's IG extractor doesn't pull comments.
        }

    post_meta["slide_count"] = len(slide_files)
    return post_meta, slide_files, per_slide_meta


def _extract_hashtags(caption: str) -> list:
    return re.findall(r"#(\w+)", caption or "")


def _fetch_missing_image_slides(output_dir: str) -> None:
    """For each slide_N.info.json that has no sibling media file, fetch the image URL."""
    import urllib.request

    for f in sorted(os.listdir(output_dir)):
        if not f.endswith(".info.json"):
            continue
        stem = f[: -len(".info.json")]
        # Skip the playlist-level info.json (stem often "slide_0" or similar with no media).
        info_path = os.path.join(output_dir, f)
        with open(info_path) as fh:
            meta = json.load(fh)
        if meta.get("_type") == "playlist":
            continue
        # Already have a media file alongside?
        existing = [x for x in os.listdir(output_dir)
                    if x.startswith(stem + ".") and not x.endswith(".info.json")]
        if existing:
            continue
        # Pull an image URL — IG image slides expose `url` or `thumbnails[last].url`.
        img_url = meta.get("url")
        if not img_url:
            thumbs = meta.get("thumbnails") or []
            if thumbs:
                img_url = thumbs[-1].get("url")
        if not img_url:
            img_url = meta.get("thumbnail")
        if not img_url:
            print(f"No image URL in {f}; skipping.", file=sys.stderr)
            continue
        out_path = os.path.join(output_dir, stem + ".jpg")
        try:
            req = urllib.request.Request(img_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp, open(out_path, "wb") as out:
                out.write(resp.read())
        except Exception as e:
            print(f"Failed to fetch {img_url}: {e}", file=sys.stderr)


def _slide_sort_key(path: str):
    """Sort slides by the numeric suffix yt-dlp injected."""
    name = os.path.basename(path)
    m = re.search(r"(\d+)", name)
    return int(m.group(1)) if m else 0


def _extract_post_meta(raw: dict, fallback_url: str = "") -> dict:
    return {
        "author": raw.get("uploader") or raw.get("channel") or raw.get("uploader_id", "Unknown"),
        "author_handle": raw.get("channel") or raw.get("uploader_id", ""),
        "author_id": raw.get("uploader_id") or raw.get("channel_id", ""),
        "title": raw.get("title", ""),
        "caption": raw.get("description", ""),
        "view_count": raw.get("view_count"),
        "like_count": raw.get("like_count"),
        "comment_count": raw.get("comment_count"),
        "upload_date": raw.get("upload_date", ""),
        "url": raw.get("webpage_url", fallback_url),
        "hashtags": raw.get("tags", []),
        "thumbnail": raw.get("thumbnail", ""),
        "comments": [
            {
                "author": c.get("author", ""),
                "text": c.get("text", ""),
                "like_count": c.get("like_count", 0),
            }
            for c in raw.get("comments", [])
        ],
    }


def image_dimensions(path: str) -> tuple:
    from PIL import Image
    with Image.open(path) as im:
        return im.size  # (w, h)


def video_dimensions(path: str) -> tuple:
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=s=x:p=0",
        path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return (0, 0)
    m = re.match(r"(\d+)x(\d+)", result.stdout.strip())
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def aspect_label(w: int, h: int) -> str:
    if not w or not h:
        return "unknown"
    ratio = w / h
    if abs(ratio - 1) < 0.05:
        return "square (1:1)"
    if ratio < 1:
        return f"portrait ({w}x{h})"
    return f"landscape ({w}x{h})"


def ocr_image(path: str) -> str:
    try:
        import pytesseract
        from PIL import Image
        with Image.open(path) as im:
            text = pytesseract.image_to_string(im)
        return text.strip()
    except Exception as e:
        print(f"OCR failed for {path}: {e}", file=sys.stderr)
        return ""


def ocr_video_cover(video_path: str, work_dir: str) -> str:
    """OCR the first frame of a video slide — catches title-card style text."""
    cover = os.path.join(work_dir, os.path.basename(video_path) + ".cover.jpg")
    cmd = ["ffmpeg", "-y", "-i", video_path, "-frames:v", "1", cover]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not os.path.exists(cover):
        return ""
    return ocr_image(cover)


def extract_audio(video_path: str, work_dir: str) -> str:
    audio_path = os.path.join(work_dir, os.path.basename(video_path) + ".wav")
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        audio_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return ""
    return audio_path


def identify_music(audio_path: str) -> dict:
    from ShazamAPI import Shazam
    with open(audio_path, "rb") as f:
        audio_data = f.read()
    shazam = Shazam(audio_data)
    for offset, resp in shazam.recognizeSong():
        track = resp.get("track")
        if track:
            album = ""
            for section in track.get("sections", []):
                for meta in section.get("metadata", []):
                    if meta.get("title", "").lower() == "album":
                        album = meta.get("text", "")
                        break
                if album:
                    break
            return {
                "title": track.get("title", ""),
                "artist": track.get("subtitle", ""),
                "album": album,
                "genre": track.get("genres", {}).get("primary", ""),
                "shazam_url": track.get("url", ""),
            }
    return None


def transcribe(audio_path: str, model_name: str = "base") -> dict:
    import whisper
    model = whisper.load_model(model_name)
    result = model.transcribe(audio_path)
    return {
        "text": result["text"].strip(),
        "language": result.get("language", "unknown"),
        "segments": [
            {"start": s["start"], "end": s["end"], "text": s["text"].strip()}
            for s in result.get("segments", [])
        ],
    }


def extract_video_frames(video_path: str, work_dir: str, interval: float = 2.0) -> list:
    frames_dir = os.path.join(work_dir, os.path.basename(video_path) + ".frames")
    os.makedirs(frames_dir, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vf", f"fps=1/{interval}",
        os.path.join(frames_dir, "frame_%04d.jpg"),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return []
    frames = []
    for i, fname in enumerate(sorted(f for f in os.listdir(frames_dir) if f.endswith(".jpg"))):
        frames.append({
            "timestamp": i * interval,
            "path": os.path.join(frames_dir, fname),
            "filename": fname,
        })
    return frames


def analyze_slide(slide_path: str, index: int, work_dir: str, do_ocr: bool,
                  whisper_model: str, do_shazam: bool, do_frames: bool,
                  frame_interval: float) -> dict:
    ext = os.path.splitext(slide_path)[1].lower()
    is_video = ext in VIDEO_EXTS
    slide = {
        "index": index,
        "path": slide_path,
        "filename": os.path.basename(slide_path),
        "type": "video" if is_video else "image",
    }

    if is_video:
        w, h = video_dimensions(slide_path)
    else:
        w, h = image_dimensions(slide_path)
    slide["width"] = w
    slide["height"] = h
    slide["aspect"] = aspect_label(w, h)

    if do_ocr:
        if is_video:
            slide["ocr_text"] = ocr_video_cover(slide_path, work_dir)
        else:
            slide["ocr_text"] = ocr_image(slide_path)
    else:
        slide["ocr_text"] = ""

    if is_video:
        audio = extract_audio(slide_path, work_dir)
        if audio:
            try:
                slide["transcript"] = transcribe(audio, whisper_model)
            except Exception as e:
                print(f"Whisper failed on slide {index}: {e}", file=sys.stderr)
                slide["transcript"] = None
            if do_shazam:
                try:
                    slide["music"] = identify_music(audio)
                except Exception as e:
                    print(f"Shazam failed on slide {index}: {e}", file=sys.stderr)
                    slide["music"] = None
        if do_frames:
            slide["frames"] = extract_video_frames(slide_path, work_dir, frame_interval)

    return slide


def format_output(post: dict, slides: list, original_url: str = "") -> str:
    lines = []
    lines.append("# Instagram Carousel Extraction")
    lines.append("")
    url_display = original_url or post.get("url", "")
    lines.append(f"**Source:** [{url_display}]({url_display})")
    lines.append(f"**Extracted:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    lines.append("")

    lines.append("## Metadata")
    lines.append("")
    handle = post.get("author_handle") or post.get("author_id", "")
    lines.append(f"- **Creator:** {post.get('author', 'Unknown')} (@{handle})")
    lines.append(f"- **Original URL:** [{url_display}]({url_display})")
    if post.get("upload_date"):
        d = post["upload_date"]
        formatted = f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 else d
        lines.append(f"- **Upload Date:** {formatted}")
    lines.append(f"- **Slide Count:** {post.get('slide_count', len(slides))}")
    if post.get("like_count") is not None:
        lines.append(f"- **Likes:** {post['like_count']:,}")
    if post.get("comment_count") is not None:
        lines.append(f"- **Comments:** {post['comment_count']:,}")
    if post.get("view_count") is not None:
        lines.append(f"- **Views:** {post['view_count']:,}")
    lines.append("")

    if post.get("caption"):
        lines.append("## Caption")
        lines.append("")
        lines.append(post["caption"])
        lines.append("")

    if post.get("hashtags"):
        lines.append("## Hashtags")
        lines.append("")
        lines.append(" ".join(f"#{tag}" for tag in post["hashtags"]))
        lines.append("")

    if post.get("comments"):
        lines.append("## Top Comments")
        lines.append("")
        lines.append(f"*{len(post['comments'])} comments extracted*")
        lines.append("")
        for c in post["comments"]:
            likes = c.get("like_count", 0)
            likes_str = f" ({likes} likes)" if likes else ""
            lines.append(f"- **@{c['author']}**{likes_str}: {c['text']}")
        lines.append("")

    lines.append("## Slides")
    lines.append("")
    for slide in slides:
        lines.append(f"### Slide {slide['index']} — {slide['type']} ({slide['aspect']})")
        lines.append("")
        lines.append(f"**File:** `{slide['path']}`")
        lines.append("")
        lines.append(f"![Slide {slide['index']}]({slide['path']})")
        lines.append("")
        if slide.get("ocr_text"):
            lines.append("**On-slide text (OCR):**")
            lines.append("")
            lines.append("```")
            lines.append(slide["ocr_text"])
            lines.append("```")
            lines.append("")
        if slide.get("transcript"):
            t = slide["transcript"]
            lines.append(f"**Transcript** (language: {t.get('language', 'unknown')}):")
            lines.append("")
            lines.append(t.get("text", ""))
            lines.append("")
            if t.get("segments"):
                lines.append("**Timestamped:**")
                lines.append("")
                for seg in t["segments"]:
                    mins, secs = divmod(int(seg["start"]), 60)
                    lines.append(f"[{mins:02d}:{secs:02d}] {seg['text']}")
                lines.append("")
        if slide.get("music"):
            m = slide["music"]
            lines.append(f"**Music:** {m.get('artist', '')} — {m.get('title', '')}")
            if m.get("shazam_url"):
                lines.append(f"[{m['shazam_url']}]({m['shazam_url']})")
            lines.append("")
        if slide.get("frames"):
            lines.append(f"**Video key frames** ({len(slide['frames'])}):")
            lines.append("")
            for fr in slide["frames"]:
                mins, secs = divmod(int(fr["timestamp"]), 60)
                lines.append(f"- [{mins:02d}:{secs:02d}] `{fr['path']}`")
            lines.append("")

    return "\n".join(lines)


def rename_slides_sequentially(work_dir: str, slide_paths: list) -> list:
    """Move raw gallery-dl slide files into <work_dir>/slides/ with slide_NN.<ext> names.

    Returns the new ordered path list. Original gallery-dl filenames are IG internal IDs —
    useless for skimming. Sequential names make the bundle readable and match the reel
    extractor's frames/ layout.
    """
    target_dir = os.path.join(work_dir, "slides")
    os.makedirs(target_dir, exist_ok=True)
    width = max(2, len(str(len(slide_paths))))
    new_paths = []
    for i, src in enumerate(slide_paths, start=1):
        ext = os.path.splitext(src)[1].lower()
        dest = os.path.join(target_dir, f"slide_{i:0{width}d}{ext}")
        if os.path.abspath(src) != os.path.abspath(dest):
            os.replace(src, dest)
        new_paths.append(dest)
    return new_paths


def save_extraction(output: str, post: dict, save_dir: str, slides: list, work_dir: str) -> str:
    """Save markdown + a co-located slides/ bundle, rewriting paths to be relative."""
    import shutil

    os.makedirs(save_dir, exist_ok=True)
    handle = post.get("author_handle") or post.get("author", "unknown")
    upload_date = post.get("upload_date", "")
    if len(upload_date) == 8:
        upload_date = f"{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:8]}"

    # Each extraction lives in its own folder so the .md and its slides travel together.
    bundle_name = f"{handle}-carousel-{upload_date}"
    bundle_dir = os.path.join(save_dir, bundle_name)
    counter = 2
    while os.path.exists(bundle_dir):
        bundle_dir = os.path.join(save_dir, f"{bundle_name}-{counter}")
        counter += 1
    os.makedirs(bundle_dir)

    # Copy the renamed slides/ dir and any per-video frames dirs into the bundle.
    rewritten = output
    bundled_slides_dir = os.path.join(bundle_dir, "slides")
    os.makedirs(bundled_slides_dir, exist_ok=True)
    for slide in slides:
        src = slide["path"]
        if not os.path.exists(src):
            continue
        dest = os.path.join(bundled_slides_dir, os.path.basename(src))
        shutil.copy2(src, dest)
        rewritten = rewritten.replace(src, os.path.join("slides", os.path.basename(src)))
        for fr in slide.get("frames") or []:
            fr_src = fr["path"]
            if not os.path.exists(fr_src):
                continue
            fr_rel_dir = os.path.join("slides", f"slide_{slide['index']:02d}_frames")
            os.makedirs(os.path.join(bundle_dir, fr_rel_dir), exist_ok=True)
            fr_dest = os.path.join(bundle_dir, fr_rel_dir, os.path.basename(fr_src))
            shutil.copy2(fr_src, fr_dest)
            rewritten = rewritten.replace(fr_src, os.path.join(fr_rel_dir, os.path.basename(fr_src)))

    md_path = os.path.join(bundle_dir, "extraction.md")
    with open(md_path, "w") as f:
        f.write(rewritten)
    return md_path


def main():
    parser = argparse.ArgumentParser(description="Extract all slides and metadata from an Instagram carousel")
    parser.add_argument("url", help="Instagram carousel post URL")
    parser.add_argument("--whisper-model", default="base",
                        help="Whisper model size for video slides (default: base)")
    parser.add_argument("--output-dir", default=None,
                        help="Working directory for downloaded slides (default: system temp)")
    parser.add_argument("--save-dir", default=None,
                        help="Directory to save the extraction markdown")
    parser.add_argument("--json", action="store_true",
                        help="Output raw JSON instead of markdown")
    parser.add_argument("--no-ocr", action="store_true",
                        help="Skip OCR on slides (faster)")
    parser.add_argument("--no-shazam", action="store_true",
                        help="Skip music identification on video slides")
    parser.add_argument("--no-frames", action="store_true",
                        help="Skip key-frame extraction from video slides")
    parser.add_argument("--frame-interval", type=float, default=2.0,
                        help="Seconds between frames for video slides (default: 2.0)")
    parser.add_argument("--cookies-from", default=None,
                        help="Browser to extract cookies from (e.g., chrome, firefox)")
    parser.add_argument("--cookies", default=None,
                        help="Path to a Netscape-format cookies.txt file (overrides --cookies-from)")
    args = parser.parse_args()

    work_dir = args.output_dir or tempfile.mkdtemp(prefix="carousel_")

    print("Downloading carousel slides...", file=sys.stderr)
    post, slide_paths, _per_slide = download_carousel(
        args.url, work_dir,
        cookies_from=args.cookies_from,
        cookies_file=args.cookies,
    )
    print(f"  Got {len(slide_paths)} slide(s).", file=sys.stderr)

    # Normalize filenames to slide_01.jpg … slide_NN.jpg inside work_dir/slides/.
    slide_paths = rename_slides_sequentially(work_dir, slide_paths)

    slides = []
    for i, path in enumerate(slide_paths, start=1):
        print(f"Analyzing slide {i}/{len(slide_paths)} ({os.path.basename(path)})...", file=sys.stderr)
        slides.append(analyze_slide(
            path, i, work_dir,
            do_ocr=not args.no_ocr,
            whisper_model=args.whisper_model,
            do_shazam=not args.no_shazam,
            do_frames=not args.no_frames,
            frame_interval=args.frame_interval,
        ))

    if args.json:
        output = json.dumps({"post": post, "slides": slides}, indent=2, default=str)
    else:
        output = format_output(post, slides, original_url=args.url)

    print(output)

    if args.save_dir:
        save_path = save_extraction(
            output, post, os.path.expanduser(args.save_dir),
            slides=slides, work_dir=work_dir,
        )
        print(f"\nSaved to: {save_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
