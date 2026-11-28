import os, uuid, subprocess, threading
from pathlib import Path
from urllib.parse import urlparse
from flask import Flask, render_template, request, jsonify, send_from_directory
import requests
B=Path(__file__).parent; U=B/"uploads"; O=B/"outputs"; U.mkdir(exist_ok=True); O.mkdir(exist_ok=True)
app=Flask(__name__); app.config["MAX_CONTENT_LENGTH"]=250*1024*1024
jobs={}; lock=threading.Lock(); ALLOWED={".mp4",".mov",".mkv",".webm",".m4v"}
def valid(url):
 try:
  p=urlparse(url); h=(p.hostname or "").lower()
  return h in {"youtube.com","www.youtube.com","m.youtube.com","youtu.be","www.youtu.be"} and (p.path=="/watch" or p.path.startswith(("/shorts/","/live/")) or h.endswith("youtu.be"))
 except: return False
def status(j,**kw):
 with lock: jobs.setdefault(j,{}).update(kw)
def render(src,out,start,length):
 return subprocess.run(["ffmpeg","-y","-hide_banner","-loglevel","error","-threads","1","-ss",str(start),"-i",str(src),"-t",str(length),"-vf","scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1,fps=30","-c:v","libx264","-preset","ultrafast","-crf","28","-threads","1","-c:a","aac","-b:a","96k","-ac","2","-movflags","+faststart",str(out)],capture_output=True,text=True,timeout=600)
def worker(j,src,cl):
 try:
  status(j,status="processing",progress=5,message="Reading video…")
  p=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(src)],capture_output=True,text=True,timeout=20)
  if p.returncode: raise RuntimeError("Cannot read video. Try MP4.")
  dur=float(p.stdout.strip())
  if dur<3: raise ValueError("Video is too short.")
  n=min(4,max(1,int(dur//cl) or 1)); starts=[0] if dur<=cl else [min((dur-cl)*i/max(1,n-1),dur-cl) for i in range(n)]
  clips=[]
  for i,s in enumerate(starts,1):
   status(j,progress=10+int(80*(i-1)/len(starts)),message=f"Rendering clip {i}/{len(starts)}…")
   out=O/f"{j}_short_{i}.mp4"; length=min(cl,dur-s); x=render(src,out,s,length)
   if x.returncode: raise RuntimeError("FFmpeg error: "+x.stderr[-300:])
   clips.append({"name":out.name,"url":f"/outputs/{out.name}","start":round(s,1),"duration":round(length,1)})
  status(j,status="done",progress=100,message="Your clips are ready.",clips=clips)
 except Exception as e: status(j,status="error",progress=100,message=str(e))
 finally: src.unlink(missing_ok=True)
@app.get("/")
def home(): return render_template("index.html")
@app.post("/api/youtube-info")
def info():
 url=(request.json or {}).get("url","").strip()
 if not valid(url): return jsonify(error="Enter a valid YouTube URL."),400
 try:
  d=requests.get("https://www.youtube.com/oembed",params={"url":url,"format":"json"},timeout=8).json()
  return jsonify(title=d.get("title","Video"),author=d.get("author_name",""),note="Metadata only. Upload a video you own or may edit.")
 except: return jsonify(error="Could not retrieve video information."),400
@app.post("/api/create")
def create():
 f=request.files.get("video")
 if not f or not f.filename: return jsonify(error="Choose an authorized video file."),400
 ext=Path(f.filename).suffix.lower()
 if ext not in ALLOWED: return jsonify(error="Use MP4, MOV, MKV, WEBM or M4V."),400
 j=uuid.uuid4().hex[:10]; src=U/f"{j}{ext}"; f.save(src)
 try: cl=max(15,min(60,int(request.form.get("clip_length","30"))))
 except: cl=30
 with lock: jobs[j]={"status":"queued","progress":0,"message":"Upload complete. Starting render…"}
 threading.Thread(target=worker,args=(j,src,cl),daemon=True).start()
 return jsonify(job=j)
@app.get("/api/jobs/<j>")
def job(j):
 with lock: d=jobs.get(j)
 return (jsonify(d),200) if d else (jsonify(error="Job unavailable; server may have restarted."),404)
@app.get("/outputs/<path:name>")
def output(name): return send_from_directory(O,name,as_attachment=True)
@app.get("/health")
def health(): return jsonify(status="ok")
if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)))
