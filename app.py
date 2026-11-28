import os, re, uuid, subprocess, shutil, json
from pathlib import Path
from urllib.parse import urlparse
from flask import Flask, render_template, request, jsonify, send_from_directory
import requests

BASE = Path(__file__).parent
UPLOADS = BASE / "uploads"
OUTPUTS = BASE / "outputs"
UPLOADS.mkdir(exist_ok=True); OUTPUTS.mkdir(exist_ok=True)
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 800 * 1024 * 1024
ALLOWED = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}

def valid_youtube(url):
    try:
        p = urlparse(url)
        host = (p.hostname or "").lower()
        return host in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"} and (
            p.path == "/watch" or p.path.startswith("/shorts/") or p.path.startswith("/live/") or host.endswith("youtu.be"))
    except Exception:
        return False

def ffmpeg(*args):
    return subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *map(str,args)],
                          capture_output=True, text=True, timeout=900)

@app.get("/")
def home():
    return render_template("index.html")

@app.post("/api/youtube-info")
def youtube_info():
    url = request.json.get("url", "").strip()
    if not valid_youtube(url):
        return jsonify(error="Please enter a valid YouTube URL."), 400
    # YouTube oEmbed provides metadata only; it does not download the video.
    try:
        r = requests.get("https://www.youtube.com/oembed", params={"url":url, "format":"json"}, timeout=12)
        r.raise_for_status()
        d = r.json()
        return jsonify(title=d.get("title","YouTube video"), author=d.get("author_name",""), thumbnail=d.get("thumbnail_url",""),
                       note="For copyright and YouTube Terms compliance, upload the original video file you own or are authorized to edit.")
    except Exception:
        return jsonify(error="Could not retrieve public video details. You can still upload an authorized video file."), 400

@app.post("/api/create")
def create():
    f = request.files.get("video")
    if not f or not f.filename:
        return jsonify(error="Upload the original video file you own or have permission to edit."), 400
    ext = Path(f.filename).suffix.lower()
    if ext not in ALLOWED:
        return jsonify(error="Supported formats: MP4, MOV, MKV, WEBM, M4V."), 400
    job = uuid.uuid4().hex[:10]
    source = UPLOADS / f"{job}{ext}"
    f.save(source)
    try:
        duration_out = subprocess.check_output([
            "ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(source)
        ], text=True, timeout=20).strip()
        duration = float(duration_out)
        clip_len = int(request.form.get("clip_length", "30"))
        clip_len = max(15, min(60, clip_len))
        if duration < 3:
            raise ValueError("The video is too short.")
        count = min(8, max(1, int(duration // clip_len) or 1))
        # A lightweight cloud-friendly first version: evenly spaced candidate highlights.
        # For best results, upload source material with clear speech and action.
        starts = []
        if duration <= clip_len:
            starts = [0]
        else:
            count = min(8, max(1, int(duration / clip_len)))
            for i in range(count):
                starts.append(min(max(0, (duration - clip_len) * i / max(1,count-1)), duration-clip_len))
        results = []
        for i, start in enumerate(starts, 1):
            out = OUTPUTS / f"{job}_short_{i}.mp4"
            # Center crop to 9:16, scale to 1080x1920; preserve original audio.
            cmd = ffmpeg("-ss", f"{start:.2f}", "-i", source, "-t", str(min(clip_len, duration-start)),
                         "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1",
                         "-c:v","libx264","-preset","veryfast","-crf","24","-c:a","aac","-b:a","128k",
                         "-movflags","+faststart", out)
            if cmd.returncode != 0:
                raise RuntimeError("FFmpeg could not process this file: " + cmd.stderr[-500:])
            results.append({"name":out.name,"url":f"/outputs/{out.name}","start":round(start,1),"duration":round(min(clip_len,duration-start),1)})
        return jsonify(job=job, clips=results,
                       message="Your vertical clips are ready. Automatic AI voiceover/caption generation is an optional next processing stage; this free-tier starter keeps rendering lightweight.")
    except Exception as e:
        return jsonify(error=str(e)), 500
    finally:
        try: source.unlink(missing_ok=True)
        except Exception: pass

@app.get("/outputs/<path:name>")
def output(name):
    return send_from_directory(OUTPUTS, name, as_attachment=True)

@app.get("/health")
def health():
    return jsonify(status="ok")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",5000)), debug=False)
