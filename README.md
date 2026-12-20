# Balaji's ShortsAI Studio

A lightweight Flask + FFmpeg Shorts maker with an AI video-planning workspace, configured for a small Render service.

## Existing Shorts editor

The video editor accepts authorized uploads, creates vertical 9:16 clips and offers ten caption templates: MrBeast, Neon, Karaoke, Minimal, Pop, Cinematic, Hormozi, Typewriter, 3D Text and Podcast. Font, size, text/highlight/outline colours and animation can be customized.

Automatic word captions use Groq Whisper timestamps. The app writes SRT/VTT sidecars and an ASS subtitle track, then burns styled captions into the MP4 with FFmpeg/libass.

## AI Agent workspace

The AI Agent tab generates a video package from a topic:
- Hook, narration and scene-by-scene prompts
- Adjustable durations from 60 seconds to 15 minutes
- Cinematic 3D, stickman, documentary and explainer prompt styles
- Three title ideas, description, tags and thumbnail prompt
- Optional narration audio using Edge TTS voices
- Downloadable JSON package

The AI Agent is a script and production-planning assistant. It does **not** generate finished visual footage, create a thumbnail image, or upload/publish to YouTube. Review all historical claims and generated content before use. Publishing is intentionally manual.

## Free setup on Render

1. Add `GROQ_API_KEY` to the Render service environment. Create a key from Groq's developer console; free-tier limits may apply.
2. Keep the service connected to this GitHub repository. A push to `main` triggers the existing Render auto-deploy setting.
3. Render builds with the Dockerfile, which installs FFmpeg and fonts.

## Free-tier limitations

- Render Free has limited CPU/RAM, sleeps when idle and uses an ephemeral filesystem. Generated files and in-memory jobs may disappear after a restart.
- Video encoding and caption burning are CPU intensive. Ten full Shorts per day is not guaranteed on a free instance.
- Groq usage is subject to the provider's current free-tier quotas and model availability.
- Edge TTS requires an internet connection and is a community client for Microsoft's online speech service; availability can change.
- YouTube URLs are used for metadata only. Upload a video you own or are authorized to edit.

## Local run

Install FFmpeg, install `requirements.txt`, set `GROQ_API_KEY`, then run `python app.py`.


## Stickman Shorts Maker

Open `/stickman` to create original 30–120 second vertical stickman Shorts from a topic. The workflow generates a hook, story, explanation and ending with Groq, creates a voiceover with Edge TTS, draws lightweight animated stickman scenes with Pillow, renders a 9:16 MP4 with FFmpeg, and optionally transcribes/burns word-level styled captions with Groq Whisper.

Caption presets: MrBeast, Neon, Karaoke, Minimal, Pop, Cinematic, Hormozi, Typewriter, 3D and Podcast. Custom text/highlight/outline colours and Pop/Fade/Bounce/Typewriter/None animations are supported.

### Stickman maker setup

- Set `GROQ_API_KEY` in Render Environment (used for script generation and Whisper word timestamps).
- No paid image/video-generation API is required. Stickman scenes are procedural 2D drawings, not photorealistic AI video.
- Edge TTS is a free online speech client; availability and terms can change.
- Render Free has limited CPU/RAM and ephemeral storage. A 2-minute render may take several minutes or fail under load. Download finished MP4s promptly.
- Publishing is not automatic. Review the script and factual claims before uploading.
