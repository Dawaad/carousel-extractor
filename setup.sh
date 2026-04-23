#!/bin/bash
# Setup script for instagram-carousel-extractor
# Installs all required dependencies

set -e

echo "Installing instagram-carousel-extractor dependencies..."

if ! command -v brew &> /dev/null; then
    echo "Error: Homebrew is required. Install it from https://brew.sh"
    exit 1
fi

echo "Installing yt-dlp, ffmpeg, tesseract..."
brew install yt-dlp ffmpeg tesseract 2>/dev/null || echo "Already installed"

echo "Installing Python packages..."
pip3 install openai-whisper ShazamAPI pytesseract Pillow gallery-dl audioop-lts 2>/dev/null || {
    echo ""
    echo "pip3 install failed. Try a virtual environment:"
    echo "  python3 -m venv .venv"
    echo "  source .venv/bin/activate"
    echo "  pip install openai-whisper ShazamAPI pytesseract Pillow"
    exit 1
}

echo ""
echo "Setup complete! You can now use the instagram-carousel-extractor."
