# ShortsAI Studio — optimized for Render free tier

## Improvements
- 720x1280 portrait output to reduce CPU and file size.
- FFmpeg ultrafast preset, CRF 28, one encoder thread, 30 fps, 96 kbps audio.
- Background rendering with a progress endpoint, so rendering does not hold the upload request open.
- 250 MB upload limit and maximum four clips per job.
- Health endpoint for Render.

## Update deployment
Extract this ZIP and upload/replace its contents in the root of your existing GitHub repository. Keep `Dockerfile`, `app.py`, `requirements.txt`, `render.yaml`, `templates/`, and `static/` at repository root. Commit to main; Render should redeploy automatically.

## Limitations
Render free services sleep when idle and have limited CPU/RAM; cold starts and uploads cannot be made instant on the free plan. Free filesystem is ephemeral, and an instance restart loses generated files and in-memory jobs. This app only creates evenly spaced clips from authorized uploaded video files. It does not download YouTube videos, detect semantic highlights, add AI voiceover, or create animated captions.
