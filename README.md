# Instagram Carousel Extractor

A Claude Code skill that extracts every slide, caption, metadata, on-slide text (OCR), and visual structure from an Instagram carousel post — so the layout, hook, and swipe flow can be studied without manually scrolling slide by slide.

## The Problem

You find an Instagram carousel with a killer hook and a swipe flow you want to study. To actually use it you have to:

- **Screenshot every slide** one at a time
- **Manually retype any text overlays** — fonts fight your copy/paste
- **Copy-paste the caption** and fish hashtags out of it
- **Scroll through comments** to see what landed
- **Rewatch any embedded video slides** to catch the audio

All of that, per carousel. It doesn't scale.

## The Solution

Paste a carousel URL and get every slide, every text overlay, the caption, hashtags, comments, and (for video slides) transcripts and music — saved as one structured markdown file:

```
/instagram-carousel-extractor https://www.instagram.com/p/ABC123/
```

## What Gets Extracted

| Feature | How It Works |
|---------|-------------|
| **All slides downloaded** | yt-dlp fetches every slide image or video in order |
| **On-slide text (OCR)** | Tesseract OCR pulls rendered text off each image |
| **Video slide transcripts** | OpenAI Whisper transcribes any video slide audio |
| **Music on video slides** | Shazam audio fingerprinting |
| **Key frames for video slides** | Screenshots every N seconds |
| **Aspect & dimensions per slide** | Flags portrait vs. square vs. mixed (photo dump style) |
| **Caption, hashtags, comments** | Full post metadata |
| **Original URL** | Always linked at top |

## Use Cases

- **Carousel teardown** — Study why a carousel works: where the hook sits, how info paces across slides, where the CTA lands.
- **Template extraction** — Pull the text and structure of a high-performing carousel to adapt as your own template.
- **Competitor research** — Build a library of competitor carousels with full text, so they're searchable.
- **Content repurposing** — Turn a 10-slide carousel into a thread, a blog post, or a video script.
- **Accessibility** — Get the text off slides that would otherwise be image-only.

## Install

```bash
bash setup.sh
```

Or manually:

```bash
brew install yt-dlp ffmpeg tesseract
pip3 install openai-whisper ShazamAPI pytesseract Pillow
```

## Usage

```
Extract this carousel: https://www.instagram.com/p/ABC123/
```

Save to a folder:

```
Extract this carousel and save to ~/obsidian/carousels/
```

Skip OCR for speed:

```
Extract this carousel with no OCR: https://www.instagram.com/p/ABC123/
```

Private post:

```bash
python3 scripts/extract_carousel.py "URL" --cookies-from chrome
```

## Options

| Flag | Description |
|------|-------------|
| `--save-dir PATH` | Save extraction markdown to this directory |
| `--whisper-model MODEL` | tiny, base (default), small, medium, large |
| `--frame-interval N` | Seconds between frames on video slides (default 2.0) |
| `--no-ocr` | Skip OCR (faster) |
| `--no-shazam` | Skip music ID on video slides |
| `--no-frames` | Skip key-frame extraction on video slides |
| `--cookies-from BROWSER` | Browser cookies for auth (chrome, firefox) |
| `--json` | Raw JSON output |

## Example Output Structure

```markdown
# Instagram Carousel Extraction

**Source:** https://instagram.com/p/ABC123/
**Extracted:** 2026-04-23 14:02 UTC

## Metadata
- Creator: @garyvee
- Slide Count: 8
- Likes: 42,100

## Caption
Stop overthinking carousels. Here's the 8-slide template...

## Slides

### Slide 1 — image (portrait 1080x1350)
**On-slide text (OCR):**
```
THE 8-SLIDE CAROUSEL
THAT GOT 40K SAVES
```

### Slide 2 — image (portrait 1080x1350)
**On-slide text (OCR):**
```
Slide 1 = the hook
Big text. One idea.
```

...

### Slide 8 — video (portrait 1080x1920)
**Transcript:** Follow for more content breakdowns...
**Music:** Kanye West — Runaway
```

## License

MIT
