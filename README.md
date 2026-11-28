# ShortsAI Studio

A cloud-deployable starter for making vertical 9:16 clips from videos you own or are authorized to edit.

## What works in this starter
- Responsive web interface
- YouTube URL validation and public title/thumbnail metadata via YouTube oEmbed
- Upload original video files (MP4, MOV, MKV, WEBM, M4V)
- Server-side FFmpeg conversion into 1080x1920 MP4 clips
- Download generated clips
- Free-tier-oriented Docker deployment configuration

## Important YouTube limitation
A YouTube URL is **not** a downloadable media file. The YouTube Data/oEmbed APIs do not provide the video bytes. This app intentionally does not scrape or bypass YouTube download restrictions. Paste a link to identify the source, then upload the original video file from your device if you own it or have permission to edit it. For videos you own, download the original from YouTube Studio.

## Run locally
Requirements: Python 3.11+, FFmpeg and FFprobe installed.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open http://localhost:5000

## Deploy to Render (free tier)
1. Create a GitHub repository and upload this project.
2. In Render, choose **New > Blueprint**, connect the repository, and deploy `render.yaml`.
3. Wait for the Docker build and open the generated `onrender.com` URL.

Free services may sleep when idle, have limited CPU/RAM, and may use ephemeral storage. Large video jobs can exceed free-tier limits; output files may disappear after a restart/redeploy. For reliable production use, add persistent object storage and a background job queue.

## Current MVP limitations
- Clip boundaries are evenly spaced candidates, not semantic AI highlight detection.
- Captions and AI voiceover are not yet generated in this starter.
- Uploads and outputs are stored on the app filesystem and are not durable on ephemeral hosts.
- Only one worker is configured because local filesystem job state is not shared across workers.

## Suggested next upgrades
1. Add speech-to-text (Whisper) and word-level animated captions.
2. Add an opt-in TTS narration track with a selectable licensed voice.
3. Rank highlights using transcript/scene analysis.
4. Add cloud object storage and background workers for larger jobs.
