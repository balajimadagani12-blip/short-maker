# Balaji's ShortsAI Studio

A lightweight Flask + FFmpeg YouTube Shorts generator, configured for a small Render web service.

## Caption editor

The web editor includes ten templates: MrBeast, Neon, Karaoke, Minimal, Pop, Cinematic, Hormozi, Typewriter, 3D Text, and Podcast. Users can customize font, size, text/highlight/outline colours, and animation (pop, fade, bounce, typewriter, or none).

When automatic captions are enabled, Groq Whisper returns word timestamps. The app creates SRT and VTT sidecar files and an ASS subtitle track, then uses FFmpeg/libass to burn the styled captions into the MP4. The exported MP4 therefore displays captions without requiring a separate subtitle file or player support.

## Deploy on Render

1. Set `GROQ_API_KEY` in the Render service environment to enable speech transcription.
2. Commit the project files to the root of the connected GitHub repository.
3. Render will rebuild using the Dockerfile. FFmpeg and DejaVu/Liberation fonts are installed in the image.

## Free-tier notes

- Portrait output is 720x1280, 30 fps, H.264 ultrafast, CRF 28, one encoder thread, AAC audio.
- Upload limit is 250 MB and up to four clips are created per job.
- Caption burning requires an additional FFmpeg encode, so it takes longer than exporting without captions. The job runs in a background thread and progress is polled by the browser.
- Render free services sleep when idle and have limited CPU/RAM. Cold starts and encoding time cannot be eliminated on the free plan.
- The free filesystem is ephemeral. A restart loses generated videos and in-memory job state.
- YouTube URLs are used for metadata only. Upload a video you own or are authorized to edit.

## Local run

Install FFmpeg, install `requirements.txt`, set `GROQ_API_KEY`, then run `python app.py`.
