import os
import uuid
import subprocess
import threading
from pathlib import Path
from urllib.parse import urlparse

import requests
from flask import Flask, render_template, request, jsonify, send_from_directory

BASE = Path(__file__).parent
UPLOADS = BASE / "uploads"
OUTPUTS = BASE / "outputs"
UPLOADS.mkdir(exist_ok=True)
OUTPUTS.mkdir(exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 250 * 1024 * 1024

jobs = {}
lock = threading.Lock()
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

ALLOWED = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def valid(url):
    try:
        p = urlparse(url)
        h = (p.hostname or "").lower()
        return h in {
            "youtube.com", "www.youtube.com",
            "m.youtube.com", "youtu.be", "www.youtu.be"
        } and (
            p.path == "/watch"
            or p.path.startswith(("/shorts/", "/live/"))
            or h.endswith("youtu.be")
        )
    except Exception:
        return False


def status(job_id, **kwargs):
    with lock:
        jobs.setdefault(job_id, {}).update(kwargs)


def render(src, out, start, length):
    return subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-threads", "1", "-ss", str(start), "-i", str(src),
        "-t", str(length),
        "-vf", "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1,fps=30",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-threads", "1", "-c:a", "aac", "-b:a", "96k", "-ac", "2",
        "-movflags", "+faststart", str(out)
    ], capture_output=True, text=True, timeout=600)


def transcribe_words(audio_path):
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is missing in Render Environment.")

    data = [
        ("model", "whisper-large-v3-turbo"),
        ("response_format", "verbose_json"),
        ("timestamp_granularities[]", "word"),
        ("temperature", "0")
    ]

    with open(audio_path, "rb") as audio:
        response = requests.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            data=data,
            files={"file": (audio_path.name, audio, "audio/mpeg")},
            timeout=(15, 120)
        )

    response.raise_for_status()
    result = response.json()
    words = result.get("words", [])

    if not words:
        raise RuntimeError("No word timestamps returned by transcription.")

    return words, result.get("language", "en")


def timestamp(seconds, separator):
    milliseconds = max(0, round(float(seconds) * 1000))
    hours, remainder = divmod(milliseconds, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    seconds, milliseconds = divmod(remainder, 1000)

    return (
        f"{hours:02}:{minutes:02}:{seconds:02}"
        f"{separator}{milliseconds:03}"
    )


def write_subtitles(words, srt_path, vtt_path):
    srt = []
    vtt = ["WEBVTT", ""]
    index = 1

    for item in words:
        word = str(item.get("word", "")).strip()
        if not word:
            continue

        start = float(item.get("start", 0))
        end = float(item.get("end", start + 0.2))

        if end <= start:
            end = start + 0.15

        start_srt = timestamp(start, ",")
        end_srt = timestamp(end, ",")
        start_vtt = timestamp(start, ".")
        end_vtt = timestamp(end, ".")

        srt.extend([
            str(index),
            f"{start_srt} --> {end_srt}",
            word,
            ""
        ])

        vtt.extend([
            f"{start_vtt} --> {end_vtt}",
            word,
            ""
        ])

        index += 1

    if index == 1:
        raise RuntimeError("No usable words found.")

    srt_path.write_text("\n".join(srt), encoding="utf-8")
    vtt_path.write_text("\n".join(vtt), encoding="utf-8")


CAPTION_STYLES = {"mrbeast", "neon", "karaoke", "minimal", "pop", "cinematic", "hormozi", "typewriter", "3d", "podcast"}
SAFE_FONTS = {"Arial", "DejaVu Sans", "Liberation Sans", "DejaVu Serif", "DejaVu Sans Mono"}
SAFE_ANIMATIONS = {"pop", "fade", "bounce", "none", "typewriter"}


def safe_hex(value, fallback):
    value = str(value or "")
    if len(value) == 7 and value.startswith("#"):
        try:
            int(value[1:], 16)
            return value.upper()
        except ValueError:
            pass
    return fallback


def ass_color(hex_color):
    value = hex_color.lstrip("#")
    red, green, blue = value[0:2], value[2:4], value[4:6]
    return f"&H{blue}{green}{red}&"


def ass_escape(value):
    return str(value).replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", " ").strip()


def write_ass(words, ass_path, options):
    style = options["style"]
    text_color = ass_color(options["text_color"])
    highlight_color = ass_color(options["highlight_color"])
    outline_color = ass_color(options["outline_color"])
    font = options["font"]
    size = options["size"]
    bold = 0 if style in {"minimal", "cinematic", "typewriter"} else -1
    outline = 1.2 if style == "minimal" else (4 if style in {"mrbeast", "hormozi", "3d"} else 2.5)
    shadow = 0 if style == "minimal" else 1.5
    if style == "cinematic":
        font = "DejaVu Serif"
    if style == "typewriter":
        font = "DejaVu Sans Mono"
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},{text_color},{highlight_color},{outline_color},&H90000000&,{bold},0,0,0,100,100,0,0,1,{outline},{shadow},2,45,45,175,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for index, item in enumerate(words):
        word = ass_escape(item.get("word", ""))
        if not word:
            continue
        start = max(0.0, float(item.get("start", 0)))
        end = max(start + 0.12, float(item.get("end", start + 0.2)))
        # A short word-by-word highlight gives the viewer a clear reading cue.
        color = highlight_color if style in {"mrbeast", "karaoke", "hormozi", "podcast", "pop", "3d"} or index % 3 == 1 else text_color
        tags = [f"\\c{color}"]
        animation = options["animation"]
        if animation == "fade":
            tags.append("\\fad(100,70)")
        elif animation == "pop":
            tags.append("\\fscx75\\fscy75\\t(0,100,\\fscx110\\fscy110)\\t(100,170,\\fscx100\\fscy100)")
        elif animation == "bounce":
            tags.append("\\fscx90\\fscy90\\t(0,120,\\fscx108\\fscy108)\\t(120,220,\\fscx100\\fscy100)")
        elif animation == "typewriter":
            tags.append("\\fad(30,0)")
        if style == "neon":
            tags.append("\\blur1.2")
        elif style == "3d":
            tags.append("\\bord4\\shad3")
        elif style == "cinematic":
            tags.append("\\fsp1.5")
        text = "{" + "".join(tags) + "}" + word
        lines.append(f"Dialogue: 0,{timestamp(start, '.')[:-1]},{timestamp(end, '.')[:-1]},Default,,0,0,0,,{text}\n")
    ass_path.write_text("".join(lines), encoding="utf-8")


def burn_ass(video_path, ass_path):
    rendered = video_path.with_name(video_path.stem + "_captioned.mp4")
    # FFmpeg filter option escaping for the generated local ASS path.
    subtitle_path = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    result = subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-threads", "1",
        "-i", str(video_path), "-vf", f"subtitles='{subtitle_path}'",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-threads", "1",
        "-c:a", "copy", "-movflags", "+faststart", str(rendered)
    ], capture_output=True, text=True, timeout=300)
    if result.returncode:
        rendered.unlink(missing_ok=True)
        raise RuntimeError("Caption rendering failed: " + result.stderr[-260:])
    rendered.replace(video_path)


def worker(job_id, src, clip_length, captions_enabled, caption_options):
    try:
        status(
            job_id,
            status="processing",
            progress=5,
            message="Reading video..."
        )

        probe = subprocess.run([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(src)
        ], capture_output=True, text=True, timeout=20)

        if probe.returncode:
            raise RuntimeError("Cannot read video. Try MP4.")

        duration = float(probe.stdout.strip())

        if duration < 3:
            raise ValueError("Video is too short.")

        count = min(4, max(1, int(duration // clip_length) or 1))

        starts = (
            [0] if duration <= clip_length else
            [
                min(
                    (duration - clip_length) * i / max(1, count - 1),
                    duration - clip_length
                )
                for i in range(count)
            ]
        )

        clips = []
        warnings = []

        for i, start in enumerate(starts, 1):
            status(
                job_id,
                progress=10 + int(60 * (i - 1) / len(starts)),
                message=f"Rendering video {i}/{len(starts)}..."
            )

            output = OUTPUTS / f"{job_id}_short_{i}.mp4"
            length = min(clip_length, duration - start)

            result = render(src, output, start, length)

            if result.returncode:
                raise RuntimeError("FFmpeg error: " + result.stderr[-300:])

            clip = {
                "name": output.name,
                "url": f"/outputs/{output.name}",
                "preview_url": f"/preview/{output.name}",
                "duration": round(length, 1),
                "start": round(start, 1)
            }

            if captions_enabled:
                if not GROQ_API_KEY:
                    warnings.append(
                        "Captions skipped: add GROQ_API_KEY in Render Environment."
                    )
                else:
                    audio_path = OUTPUTS / f"{job_id}_audio_{i}.mp3"

                    try:
                        status(
                            job_id,
                            progress=65,
                            message=f"Generating word captions for clip {i}..."
                        )

                        extraction = subprocess.run([
                            "ffmpeg", "-y", "-hide_banner",
                            "-loglevel", "error", "-threads", "1",
                            "-i", str(output), "-vn",
                            "-ac", "1", "-ar", "16000",
                            "-b:a", "48k", str(audio_path)
                        ], capture_output=True, text=True, timeout=90)

                        if extraction.returncode:
                            raise RuntimeError("Audio extraction failed.")

                        words, language = transcribe_words(audio_path)

                        srt_path = OUTPUTS / f"{job_id}_short_{i}.srt"
                        vtt_path = OUTPUTS / f"{job_id}_short_{i}.vtt"

                        write_subtitles(words, srt_path, vtt_path)
                        ass_path = OUTPUTS / f"{job_id}_short_{i}.ass"
                        write_ass(words, ass_path, caption_options)
                        status(
                            job_id,
                            progress=82,
                            message=f"Burning {caption_options['style']} captions into clip {i}..."
                        )
                        burn_ass(output, ass_path)
                        ass_path.unlink(missing_ok=True)

                        clip.update({
                            "srt_url": f"/outputs/{srt_path.name}",
                            "vtt_url": f"/captions/{vtt_path.name}",
                            "caption_language": language,
                            "captions_available": True,
                            "captions_burned": True
                        })

                    except Exception as error:
                        warnings.append(
                            f"Clip {i} captions unavailable: {str(error)[:120]}"
                        )

                    finally:
                        audio_path.unlink(missing_ok=True)

            clips.append(clip)

        message = "Your videos are ready."

        if warnings:
            message += " " + " ".join(warnings)

        status(
            job_id,
            status="done",
            progress=100,
            message=message,
            clips=clips,
            warnings=warnings
        )

    except Exception as error:
        status(
            job_id,
            status="error",
            progress=100,
            message=str(error)
        )

    finally:
        src.unlink(missing_ok=True)


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/api/youtube-info")
def info():
    url = (request.json or {}).get("url", "").strip()

    if not valid(url):
        return jsonify(error="Enter a valid YouTube URL."), 400

    try:
        data = requests.get(
            "https://www.youtube.com/oembed",
            params={"url": url, "format": "json"},
            timeout=8
        ).json()

        return jsonify(
            title=data.get("title", "Video"),
            author=data.get("author_name", ""),
            note="Metadata only. Upload a video you own or may edit."
        )

    except Exception:
        return jsonify(error="Could not retrieve video information."), 400


@app.post("/api/create")
def create():
    file = request.files.get("video")

    if not file or not file.filename:
        return jsonify(error="Choose an authorized video file."), 400

    extension = Path(file.filename).suffix.lower()

    if extension not in ALLOWED:
        return jsonify(error="Use MP4, MOV, MKV, WEBM or M4V."), 400

    job_id = uuid.uuid4().hex[:10]
    source = UPLOADS / f"{job_id}{extension}"
    file.save(source)

    try:
        clip_length = max(
            15,
            min(60, int(request.form.get("clip_length", "30")))
        )
    except ValueError:
        clip_length = 30

    captions_enabled = request.form.get("captions") == "on"
    style = request.form.get("caption_style", "mrbeast")
    if style not in CAPTION_STYLES:
        style = "mrbeast"
    font = request.form.get("caption_font", "Arial")
    if font not in SAFE_FONTS:
        font = "Arial"
    animation = request.form.get("caption_animation", "pop")
    if animation not in SAFE_ANIMATIONS:
        animation = "pop"
    try:
        font_size = max(30, min(78, int(request.form.get("caption_size", "52"))))
    except ValueError:
        font_size = 52
    caption_options = {
        "style": style,
        "font": font,
        "size": font_size,
        "text_color": safe_hex(request.form.get("caption_text_color"), "#FFFFFF"),
        "highlight_color": safe_hex(request.form.get("caption_highlight_color"), "#FFE600"),
        "outline_color": safe_hex(request.form.get("caption_outline_color"), "#111111"),
        "animation": animation
    }

    with lock:
        jobs[job_id] = {
            "status": "queued",
            "progress": 0,
            "message": "Upload complete. Starting..."
        }

    threading.Thread(
        target=worker,
        args=(job_id, source, clip_length, captions_enabled, caption_options),
        daemon=True
    ).start()

    return jsonify(job=job_id)


@app.get("/api/jobs/<job_id>")
def job(job_id):
    with lock:
        data = jobs.get(job_id)

    return (
        (jsonify(data), 200)
        if data else
        (jsonify(error="Job unavailable; server may have restarted."), 404)
    )


@app.get("/outputs/<path:name>")
def output(name):
    return send_from_directory(OUTPUTS, name, as_attachment=True)


@app.get("/preview/<path:name>")
def preview(name):
    return send_from_directory(OUTPUTS, name, as_attachment=False)


@app.get("/captions/<path:name>")
def captions(name):
    return send_from_directory(
        OUTPUTS, name, mimetype="text/vtt", as_attachment=False
    )


@app.get("/health")
def health():
    return jsonify(status="ok")


# Existing ShortsAI content-generation agent and separate YouTube publishing agent.
from agent import agent as content_agent
from youtube_agent import agent as youtube_agent
app.secret_key = os.getenv("FLASK_SECRET_KEY", "change-this-secret-in-render")
app.register_blueprint(content_agent)
app.register_blueprint(youtube_agent)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000))
    )

