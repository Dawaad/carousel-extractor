---
name: instagram-carousel-extractor
description: Extract every slide, caption, metadata, music, on-slide text (OCR), and visual layout from an Instagram carousel post. Use when the user shares an Instagram carousel or photo post URL (instagram.com/p/) and wants all slides extracted, the caption pulled, on-image text transcribed, structure analyzed, or wants to understand why/how a multi-slide post is laid out. Also use when the user wants to analyze, replicate, or repurpose a carousel's hook, slide-by-slide flow, or swipe pattern, even if they don't explicitly say "carousel."
compatibility: "Requires Python 3.10+, ffmpeg, yt-dlp, tesseract, openai-whisper, ShazamAPI."
---

# Instagram Carousel Extractor

Extract every slide (images + videos), metadata, caption, on-slide text via OCR, and visual structure from an Instagram carousel — so the layout, hook, and swipe flow can be analyzed without scrolling through the post by hand.

## Prerequisites

Must be installed on the user's machine:

- **gallery-dl** — `pip3 install gallery-dl` (primary carousel downloader)
- **yt-dlp** — `brew install yt-dlp` (fallback + reel reuse)
- **ffmpeg** — `brew install ffmpeg`
- **tesseract** — `brew install tesseract` (OCR for on-slide text)
- **Python packages** — `pip3 install openai-whisper ShazamAPI pytesseract Pillow gallery-dl audioop-lts`

`audioop-lts` is only needed on Python 3.13+ where the stdlib `audioop` module was removed (ShazamAPI's pydub dep still imports it).

Or run `bash setup.sh`.

If a dependency is missing, tell the user which ones to install before proceeding.

## Usage

Basic:

```bash
python3 scripts/extract_carousel.py "CAROUSEL_URL"
```

Save to directory:

```bash
python3 scripts/extract_carousel.py "CAROUSEL_URL" --save-dir ~/notes/carousels
```

Skip OCR (faster):

```bash
python3 scripts/extract_carousel.py "CAROUSEL_URL" --no-ocr
```

Raw JSON:

```bash
python3 scripts/extract_carousel.py "CAROUSEL_URL" --json
```

Private post auth:

```bash
python3 scripts/extract_carousel.py "CAROUSEL_URL" --cookies-from chrome
```

Larger whisper model (for video slides):

```bash
python3 scripts/extract_carousel.py "CAROUSEL_URL" --whisper-model small
```

## What Gets Extracted

Post-level:

- **Original URL** — link back to the source post (always at top)
- **Creator** — username and handle
- **Caption** — full original caption
- **Hashtags** — all tags
- **Metrics** — likes, comments count (as of extraction date)
- **Top comments** — with author and like count
- **Upload date**
- **Slide count** — total number of slides

Per-slide:

- **Slide index** — 1, 2, 3…
- **Type** — image or video
- **File path** — local saved slide (jpg or mp4)
- **Dimensions** — width × height, aspect ratio (square/portrait/landscape)
- **OCR text** — any text rendered on the image/video
- **Transcript** — for video slides, spoken text via whisper
- **Music** — for video slides, Shazam ID if applicable
- **Key frames** — for video slides, screenshots every N seconds

## Output

The script prints a structured markdown summary with the post URL at the top, then post-level metadata, then each slide in order with its OCR text, dimensions, and (for videos) transcript.

Slide files are saved to a `slides/` subdirectory with sequential names (`slide_01.jpg`, `slide_02.jpg`, …). When presenting the extraction, use the Read tool to view each slide image so visual structure (hook slide, text-over-image, photo carousel, meme format, product shots, before/after, infographic, etc.) can be described to the user. This visual description is what makes the extraction useful — the user wants to understand **why** the carousel works: where the hook lands, how info is paced slide-to-slide, which slide carries the CTA.

When `--save-dir` is provided, the extraction is saved as a self-contained bundle:

```
<save-dir>/<creator>-carousel-<upload_date>/
├── extraction.md            # relative paths so the folder is portable
└── slides/
    ├── slide_01.jpg
    ├── slide_02.jpg
    ├── ...
    └── slide_NN.jpg         # or .mp4 for video slides
```

Video slide key-frames land in `slides/slide_NN_frames/` next to the slide itself. Duplicate folders are auto-numbered (e.g., `foundr-carousel-2026-04-22-2/`).

## Auth

Instagram gates carousel sidecar enumeration behind a logged-in session. Without cookies, the script will download zero slides even though the post URL resolves. Pass one of:

- `--cookies /path/to/cookies.txt` — Netscape-format export from the user's browser (e.g., via the "Get cookies.txt LOCALLY" extension while logged into instagram.com).
- `--cookies-from chrome` / `firefox` — yt-dlp-style direct extraction. On Linux, Chrome's v11 cookie encryption often fails without gnome-keyring wired up, so prefer the file path method there.

The script uses **gallery-dl** as the download backend (not yt-dlp). yt-dlp's Instagram extractor currently returns empty `formats` for carousel children, so gallery-dl is the reliable path for multi-slide posts. Single-video reels still go through yt-dlp (in the reel extractor skill).

## Presenting the Extraction

After running the script, don't just dump the markdown. Walk the user through the structure:

1. **Hook slide (Slide 1)** — describe what the viewer sees first (big text? face? statistic? question?). This is the thumb-stopper.
2. **Body slides** — describe pacing. Is each slide one idea? Does text stack across slides? Are they visually consistent?
3. **CTA slide (often last)** — where does the creator ask for the save/share/follow/comment/link click?
4. **Visual consistency** — same font, color palette, template? Or photo dump?
5. **Aspect ratio / crop** — 4:5 portrait is standard; square is older; mixed aspect signals photo dump style.

Tie the pattern back to the caption and hashtags — the full picture is how the slides, caption, and comments work together.

## Configuring a Default Save Location

If the user wants extractions saved automatically, they can say something like "save carousel extractions to ~/my/folder". Pass `--save-dir` on future runs.

## Whisper Model Sizes (for video slides)

| Model  | Speed    | Accuracy | Memory  |
|--------|----------|----------|---------|
| tiny   | Fastest  | Lower    | ~1 GB   |
| base   | Fast     | Good     | ~1 GB   |
| small  | Moderate | Better   | ~2 GB   |
| medium | Slow     | Great    | ~5 GB   |
| large  | Slowest  | Best     | ~10 GB  |

Default `base`. Most carousels are image-only so this rarely matters.

## Troubleshooting

- **Login required errors**: Some posts need auth. Pass `--cookies-from chrome` (or `firefox`).
- **Only one slide extracted**: yt-dlp may be treating it as a single-item post. Confirm the URL is a carousel (shows arrows / dots) and update yt-dlp (`brew upgrade yt-dlp`).
- **OCR gibberish**: Stylized fonts and busy backgrounds trip tesseract. Trust the visual Read of the image over OCR when they disagree.
- **No music identified**: Shazam only works on video slides with distinct music; image-only carousels have no audio.
- **Slow run**: Pass `--no-ocr` and/or `--whisper-model tiny` to speed up. OCR is the main slowdown on big carousels.
