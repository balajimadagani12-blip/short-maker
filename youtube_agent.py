import json, os, uuid
from pathlib import Path
import requests
from flask import Blueprint, jsonify, request, render_template, redirect, session
from werkzeug.utils import secure_filename

agent = Blueprint("youtube_agent", __name__)
DRAFTS = {}
TOKEN_PATH = Path(__file__).parent / "youtube_token.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def groq_chat(messages):
    key=os.getenv("GROQ_API_KEY")
    if not key: raise RuntimeError("Add GROQ_API_KEY to Render Environment.")
    r=requests.post("https://api.groq.com/openai/v1/chat/completions",
      headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},
      json={"model":os.getenv("GROQ_MODEL","llama-3.3-70b-versatile"),"messages":messages,
            "temperature":0.7,"response_format":{"type":"json_object"}},timeout=90)
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])

def oauth_flow():
    from google_auth_oauthlib.flow import Flow
    cid=os.getenv("GOOGLE_CLIENT_ID"); secret=os.getenv("GOOGLE_CLIENT_SECRET")
    if not cid or not secret: raise RuntimeError("Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in Render.")
    uri=request.url_root.rstrip("/")+"/youtube/oauth/callback"
    cfg={"web":{"client_id":cid,"client_secret":secret,"auth_uri":"https://accounts.google.com/o/oauth2/auth",
                "token_uri":"https://oauth2.googleapis.com/token","redirect_uris":[uri]}}
    return Flow.from_client_config(cfg,scopes=SCOPES,redirect_uri=uri)

@agent.get("/agent")
def home(): return render_template("youtube_agent.html")

@agent.post("/api/agent/ideas")
def ideas():
    d=request.get_json(silent=True) or {}
    try:
        out=groq_chat([
          {"role":"system","content":"Return JSON with an ideas array of exactly 5 objects, each with title, hook, angle, fact_check_note. Be original and specific. Never claim ideas are trending or invent facts; flag claims needing verification."},
          {"role":"user","content":"Create five distinct 1-2 minute YouTube documentary Shorts ideas. Niche: "+str(d.get("niche","history and fascinating facts"))[:120]+". Audience: "+str(d.get("audience","general audience"))[:100]+". Language: "+str(d.get("language","English"))[:40]+". Curiosity hooks, not misleading clickbait."}])
        return jsonify(out)
    except Exception as e: return jsonify(error=str(e)[:300]),502

@agent.post("/api/agent/script")
def make_script():
    d=request.get_json(silent=True) or {}; topic=str(d.get("topic","")).strip()[:300]
    if not topic: return jsonify(error="Enter a topic first."),400
    try: duration=max(30,min(120,int(d.get("duration",60))))
    except: duration=60
    try:
        out=groq_chat([
          {"role":"system","content":"Return JSON keys title, opening_hook, narration, scenes, description, hashtags, verification_notes. narration is complete voiceover. scenes is an array of objects with seconds, visual_prompt, narration_line, covering requested duration. Original work only; no copied scripts or fabricated quotes. Flag facts to verify."},
          {"role":"user","content":"Write a complete "+str(duration)+" second YouTube Short about "+topic+". Language: "+str(d.get("language","English"))[:40]+". Visual style: "+str(d.get("style","cinematic documentary"))[:80]+". Strong opening, clear explanation, satisfying ending. About "+str(int(duration*2.2))+" spoken words. 5-10 second scene beats. Each visual prompt independently usable, vertical 9:16, no subtitles or on-screen text."}])
        out["id"]=uuid.uuid4().hex[:12]; out["duration"]=duration; DRAFTS[out["id"]]=out
        return jsonify(out)
    except Exception as e: return jsonify(error=str(e)[:300]),502

@agent.get("/api/agent/videos")
def videos():
    folder=Path(__file__).parent/"outputs"
    return jsonify(videos=[{"name":p.name,"size_mb":round(p.stat().st_size/1048576,1)}
      for p in sorted(folder.glob("*.mp4"),key=lambda x:x.stat().st_mtime,reverse=True)
      if p.is_file() and secure_filename(p.name)==p.name])

@agent.get("/youtube/connect")
def connect():
    try:
        f=oauth_flow(); url,state=f.authorization_url(access_type="offline",include_granted_scopes="true",prompt="consent")
        session["youtube_oauth_state"]=state
        return redirect(url)
    except Exception as e: return jsonify(error=str(e)),400

@agent.get("/youtube/oauth/callback")
def callback():
    try:
        f=oauth_flow()
        if request.args.get("state") != session.pop("youtube_oauth_state",None): return "OAuth state mismatch. Reconnect.",400
        f.fetch_token(authorization_response=request.url)
        TOKEN_PATH.write_text(f.credentials.to_json(),encoding="utf-8")
        return redirect("/agent?youtube=connected")
    except Exception as e: return "YouTube connection failed: "+str(e)[:300],400

@agent.post("/api/agent/publish")
def publish():
    d=request.get_json(silent=True) or {}; draft=DRAFTS.get(str(d.get("draft_id","")))
    name=secure_filename(str(d.get("video","")))
    if not d.get("approved"): return jsonify(error="Explicit approval is required."),400
    if not draft: return jsonify(error="Draft not found. Generate it again."),404
    if not name.endswith(".mp4"): return jsonify(error="Select an MP4 created by this studio."),400
    path=Path(__file__).parent/"outputs"/name
    if not path.is_file(): return jsonify(error="Selected MP4 is unavailable."),404
    if not TOKEN_PATH.exists(): return jsonify(error="Connect your YouTube channel first."),401
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        creds=Credentials.from_authorized_user_file(str(TOKEN_PATH),SCOPES)
        yt=build("youtube","v3",credentials=creds)
        desc=str(draft.get("description",""))[:4500]+"\n\n"+" ".join(draft.get("hashtags",[]))[:450]
        body={"snippet":{"title":str(draft.get("title","New Short"))[:100],"description":desc,"categoryId":"27"},
              "status":{"privacyStatus":"private","selfDeclaredMadeForKids":False}}
        req=yt.videos().insert(part="snippet,status",body=body,
             media_body=MediaFileUpload(str(path),chunksize=-1,resumable=True))
        result=req.execute()
        return jsonify(success=True,video_id=result.get("id"),url="https://www.youtube.com/watch?v="+result.get("id",""),privacy="private")
    except Exception as e: return jsonify(error=str(e)[:400]),502
