import os, json, re, uuid, asyncio
from pathlib import Path
import requests
from flask import Blueprint, request, jsonify
agent = Blueprint("agent", __name__)
OUTPUTS = Path(__file__).parent / "outputs"
OUTPUTS.mkdir(exist_ok=True)
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
DURATIONS = {60, 90, 120, 300, 600, 900}
STYLES = {"cinematic_3d", "stickman", "documentary", "explainer"}
SYSTEM = """You are a professional YouTube documentary producer. Return ONLY valid JSON with keys: topic, angle, hook, narration, scenes, titles, description, tags, thumbnail_text, thumbnail_prompt. Each scene: number, start_seconds, duration_seconds, visual_prompt, voiceover, sound_design. Accurate, original, no fabricated quotes or facts. Each scene describes visible action, camera, setting and lighting. Scene voiceovers combine into the narration. Shorts need a strong opening hook and satisfying ending. Visual prompts must be independently usable, no subtitles or text in frame."""
def clean(value, limit=12000):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]
@agent.post("/api/agent/generate")
def generate():
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return jsonify(error="GROQ_API_KEY is missing. Add a free Groq API key in Render → Environment and redeploy."), 503
    data = request.get_json(silent=True) or {}
    topic = clean(data.get("topic"), 240)
    if len(topic) < 3: return jsonify(error="Enter a topic with at least 3 characters."), 400
    try: duration = int(data.get("duration", 60))
    except (TypeError, ValueError): duration = 60
    if duration not in DURATIONS: return jsonify(error="Choose a supported duration."), 400
    style = str(data.get("style", "cinematic_3d"))
    if style not in STYLES: style = "cinematic_3d"
    count = (duration + 9) // 10
    prompt = f"""Create a full YouTube video package. Topic: {topic}. Duration: {duration} seconds. Visual style: {style}. Aspect ratio: {"9:16 vertical" if duration <= 120 else "16:9 widescreen"}. Return exactly {count} scenes of about 10 seconds (last can be shorter). Natural narration fits duration. Scene voiceovers must be sequential segments of full narration. Each prompt has action, setting, camera and lighting. Explain facts accurately; no made-up details."""
    try:
        r = requests.post(GROQ_URL, headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"}, json={"model":MODEL,"temperature":0.7,"response_format":{"type":"json_object"},"messages":[{"role":"system","content":SYSTEM},{"role":"user","content":prompt}]}, timeout=(15,120))
        r.raise_for_status()
        result = json.loads(r.json()["choices"][0]["message"]["content"])
        if not result.get("narration") or not isinstance(result.get("scenes"), list): raise ValueError("AI returned an incomplete package.")
        result["scenes"] = result["scenes"][:count]
        result.update({"duration_seconds":duration,"visual_style":style,"aspect_ratio":"9:16" if duration<=120 else "16:9","publishing":{"status":"draft","requires_manual_approval":True}})
        draft_id=uuid.uuid4().hex[:12]; result["draft_id"]=draft_id
        (OUTPUTS/("agent_"+draft_id+".json")).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        return jsonify(result)
    except requests.HTTPError as e:
        try: detail=e.response.json().get("error",{}).get("message","")
        except Exception: detail=""
        return jsonify(error=("AI provider error: "+detail)[:350] or "AI provider rejected the request."),502
    except (requests.RequestException,ValueError,KeyError,json.JSONDecodeError) as e:
        return jsonify(error=("Could not generate package: "+str(e))[:300]),502
@agent.post("/api/agent/voice")
def voice():
    data=request.get_json(silent=True) or {}; narration=clean(data.get("text"),12000)
    voice=str(data.get("voice","en-US-ChristopherNeural"))
    allowed={"en-US-ChristopherNeural","en-US-GuyNeural","en-US-EricNeural","en-IN-PrabhatNeural"}
    if voice not in allowed: voice="en-US-ChristopherNeural"
    if len(narration)<10: return jsonify(error="Narration is too short."),400
    try:
        import edge_tts
        filename="narration_"+uuid.uuid4().hex[:12]+".mp3"; path=OUTPUTS/filename
        async def make_audio(): await edge_tts.Communicate(narration,voice,rate="-5%").save(str(path))
        asyncio.run(make_audio())
        return jsonify(audio_url="/outputs/"+filename,filename=filename,voice=voice)
    except Exception as e: return jsonify(error=("Voice generation failed: "+str(e))[:240]),502


# ---------------------------------------------------------------------------
# Stickman Shorts Maker: free/open-source production path (Groq + Edge TTS + Pillow + FFmpeg)
# ---------------------------------------------------------------------------
import threading
import subprocess
from flask import send_from_directory, render_template
from stickman_renderer import make_frames, encode as encode_stickman

STICKMAN_JOBS = {}
STICKMAN_LOCK = threading.Lock()
STICKMAN_STYLES = {"mrbeast","neon","karaoke","minimal","pop","cinematic","hormozi","typewriter","3d","podcast"}
STICKMAN_ANIMATIONS = {"pop","fade","bounce","none","typewriter"}
STICKMAN_VOICES = {"en-US-ChristopherNeural","en-US-GuyNeural","en-US-EricNeural","en-IN-PrabhatNeural","en-US-AriaNeural"}

def _stickman_status(job_id, **values):
    with STICKMAN_LOCK:
        STICKMAN_JOBS.setdefault(job_id, {}).update(values)

def _ass_time(seconds):
    seconds=max(0.0,float(seconds)); h=int(seconds//3600); m=int((seconds%3600)//60); s=seconds%60
    return f"{h}:{m:02}:{s:05.2f}"

def _hex_ass(value, fallback):
    value=str(value or "")
    if len(value)==7 and value.startswith("#"):
        try: int(value[1:],16); return "&H"+value[5:7]+value[3:5]+value[1:3]+"&"
        except ValueError: pass
    return _hex_ass(fallback, "#FFFFFF") if value != fallback else "&H00FFFFFF&"

def _make_ass(words, path, opts):
    styles = {
      "mrbeast":("#FFFFFF","#FFE600",4,1),
      "neon":("#00F5FF","#FF39DF",2,1),
      "karaoke":("#FFFFFF","#39E75F",3,1),
      "minimal":("#FFFFFF","#FFFFFF",1,0),
      "pop":("#FFFFFF","#FF4AC8",3,1),
      "cinematic":("#F3DFB0","#D8B56D",1,0),
      "hormozi":("#FFFFFF","#FF3939",4,1),
      "typewriter":("#FFFFFF","#9BE7FF",2,0),
      "3d":("#FFFFFF","#9D7BFF",4,1),
      "podcast":("#FFFFFF","#FFE45E",3,1)
    }
    style=opts["style"]; base,hi,outline,bold=styles.get(style,styles["mrbeast"])
    primary=_hex_ass(opts.get("text_color"),base); highlight=_hex_ass(opts.get("highlight_color"),hi)
    border=_hex_ass(opts.get("outline_color"),"#111111")
    font="DejaVu Sans Mono" if style=="typewriter" else ("DejaVu Serif" if style=="cinematic" else "Arial")
    size=52
    header=f"""[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},{primary},{highlight},{border},&H90000000&,{bold},0,0,0,100,100,0,0,1,{outline},1.5,2,45,45,175,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines=[header]
    for i,item in enumerate(words):
        word=str(item.get("word","")).strip().replace("{","").replace("}","").replace("\\","")
        if not word: continue
        start=max(0,float(item.get("start",0))); end=max(start+.12,float(item.get("end",start+.2)))
        color=highlight if style in {"mrbeast","karaoke","hormozi","podcast","pop","3d"} or i%3==1 else primary
        tags=f"{{\\c{color}}}"
        anim=opts["animation"]
        if anim=="fade": tags+="{\\fad(100,60)}"
        elif anim=="pop": tags+="{\\fscx80\\fscy80\\t(0,120,\\fscx110\\fscy110)\\t(120,220,\\fscx100\\fscy100)}"
        elif anim=="bounce": tags+="{\\fscx90\\fscy90\\t(0,120,\\fscx108\\fscy108)\\t(120,220,\\fscx100\\fscy100)}"
        elif anim=="typewriter": tags+="{\\fad(30,0)}"
        if style=="neon": tags+="{\\blur1.2}"
        if style=="3d": tags+="{\\bord4\\shad3}"
        lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{tags}{word}\n")
    path.write_text("".join(lines),encoding="utf-8")

def _stickman_worker(job_id, payload):
    import shutil
    from stickman_renderer import make_frames, encode as encode_stickman
    folder=OUTPUTS/("stickman_"+job_id)
    audio=OUTPUTS/("stickman_"+job_id+".mp3")
    video=OUTPUTS/("stickman_"+job_id+".mp4")
    try:
        _stickman_status(job_id,status="processing",progress=5,message="Writing the hook, story and explanation...")
        topic=payload["topic"]; duration=payload["duration"]; key=os.getenv("GROQ_API_KEY")
        count=(duration+9)//10
        prompt=f"""Create an original, accurate YouTube Short script. Topic: {topic}. Exact duration: {duration} seconds. Output JSON only with keys hook, story, explanation, ending, narration, scenes. narration is the complete spoken script and must begin with hook, then story, explanation and ending. scenes must contain exactly {count} sequential scenes, each with number, action (short visible action label), visual_prompt (simple 2D stickman animation scene with setting, props, clear physical action; no text or subtitles in image), voiceover (segment of narration), start_seconds and duration_seconds. The hook must create curiosity in first 2 seconds. Story should make sense to a viewer who knows nothing. Explanation must clearly explain how/why. Use concise natural language, factual claims only when well-established, no fabricated quotes. Target about {int(duration*2.25)} spoken words."""
        request_body={"model":MODEL,"response_format":{"type":"json_object"},
          "messages":[{"role":"system","content":"You are an expert short-form storyteller and educational scriptwriter. Return valid JSON only."},{"role":"user","content":prompt}]}
        # GPT-OSS is a reasoning model; avoid model-specific sampling validation errors.
        if MODEL.startswith("openai/gpt-oss"):
            request_body["reasoning_effort"]="low"
        else:
            request_body["temperature"]=0.65
        r=requests.post(GROQ_URL,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},
          json=request_body,timeout=(15,120))
        if not r.ok:
            try: detail=r.json().get("error",{}).get("message",r.text)
            except Exception: detail=r.text
            raise RuntimeError("Groq rejected the script request (HTTP "+str(r.status_code)+"): "+str(detail)[:260])
        script=json.loads(r.json()["choices"][0]["message"]["content"])
        scenes=script.get("scenes",[])
        if not script.get("narration") or len(scenes)<1: raise ValueError("The AI returned an incomplete script. Try again.")
        scenes=scenes[:count]
        while len(scenes)<count:
            scenes.append({"number":len(scenes)+1,"action":"The stickman explains the next step","visual_prompt":"A stickman points to a simple diagram on a clean background","voiceover":""})
        _stickman_status(job_id,progress=18,message="Creating the voiceover...")
        import edge_tts
        async def voice_job():
            await edge_tts.Communicate(script["narration"],payload["voice"],rate="-4%").save(str(audio))
        asyncio.run(voice_job())
        _stickman_status(job_id,progress=28,message="Drawing animated stickman scenes...")
        make_frames(scenes,folder,duration)
        _stickman_status(job_id,progress=65,message="Rendering the vertical 9:16 video...")
        encode_stickman(folder,audio,video,duration)
        captioned=False; srt_url=None
        if payload["burn_captions"]:
            _stickman_status(job_id,progress=78,message="Transcribing voiceover and styling subtitles...")
            with open(audio,"rb") as f:
                tr=requests.post("https://api.groq.com/openai/v1/audio/transcriptions",
                  headers={"Authorization":"Bearer "+key},
                  data=[("model","whisper-large-v3-turbo"),("response_format","verbose_json"),("timestamp_granularities[]","word")],
                  files={"file":("voice.mp3",f,"audio/mpeg")},timeout=(15,180))
            tr.raise_for_status()
            words=tr.json().get("words",[])
            if not words: raise RuntimeError("Speech transcription returned no word timings.")
            srt=[]
            for i,w in enumerate(words,1):
                word=str(w.get("word","")).strip()
                if not word: continue
                def srt_ts(v):
                    ms=max(0,round(float(v)*1000)); hh,ms=divmod(ms,3600000); mm,ms=divmod(ms,60000); ss,ms=divmod(ms,1000)
                    return f"{hh:02}:{mm:02}:{ss:02},{ms:03}"
                srt.extend([str(i),srt_ts(w.get("start",0))+" --> "+srt_ts(w.get("end",w.get("start",0)+.2)),word,""])
            srt_path=OUTPUTS/("stickman_"+job_id+".srt"); srt_path.write_text("\n".join(srt),encoding="utf-8"); srt_url="/outputs/"+srt_path.name
            ass=OUTPUTS/("stickman_"+job_id+".ass"); _make_ass(words,ass,payload)
            cap=OUTPUTS/("stickman_"+job_id+"_captioned.mp4")
            ass_path=str(ass.resolve()).replace("\\","/").replace(":","\\:")
            cr=subprocess.run(["ffmpeg","-y","-hide_banner","-loglevel","error","-threads","1","-i",str(video),"-vf",f"subtitles='{ass_path}'","-c:v","libx264","-preset","ultrafast","-crf","27","-threads","1","-c:a","copy","-movflags","+faststart",str(cap)],capture_output=True,text=True,timeout=max(300,duration*10))
            if cr.returncode: raise RuntimeError("Subtitle burn failed: "+cr.stderr[-350:])
            cap.replace(video); ass.unlink(missing_ok=True); captioned=True
        _stickman_status(job_id,status="done",progress=100,message="Your stickman Short is ready.",video="/preview/"+video.name,
          download="/outputs/"+video.name,srt=srt_url,captioned=captioned,script={k:script.get(k,"") for k in ("hook","story","explanation","ending","narration")})
    except Exception as e:
        _stickman_status(job_id,status="error",progress=100,message=(str(e)[:350] or "Video generation failed."))
    finally:
        shutil.rmtree(folder,ignore_errors=True); audio.unlink(missing_ok=True)

@agent.get("/stickman")
def stickman_page():
    return render_template("stickman.html")

@agent.post("/api/agent/stickman/create")
def stickman_create():
    data=request.get_json(silent=True) or {}; topic=clean(data.get("topic"),240)
    if len(topic)<4: return jsonify(error="Enter a topic with at least four characters."),400
    if not os.getenv("GROQ_API_KEY"): return jsonify(error="GROQ_API_KEY is missing. Add your free Groq API key in Render Environment and redeploy."),503
    try: duration=int(data.get("duration",60))
    except (TypeError,ValueError): duration=60
    if duration not in {30,45,60,90,120}: return jsonify(error="Choose 30, 45, 60, 90 or 120 seconds."),400
    voice=str(data.get("voice","en-US-ChristopherNeural"))
    if voice not in STICKMAN_VOICES: voice="en-US-ChristopherNeural"
    style=str(data.get("caption_style","mrbeast"))
    if style not in STICKMAN_STYLES: style="mrbeast"
    animation=str(data.get("caption_animation","pop"))
    if animation not in STICKMAN_ANIMATIONS: animation="pop"
    def color(v,default):
        v=str(v or "")
        try: int(v[1:],16); return v.upper() if len(v)==7 and v[0]=="#" else default
        except Exception: return default
    job_id=uuid.uuid4().hex[:10]
    payload={"topic":topic,"duration":duration,"voice":voice,"style":style,"animation":animation,
      "text_color":color(data.get("caption_color"),"#FFFFFF"),"highlight_color":color(data.get("highlight_color"),"#FFE600"),
      "outline_color":color(data.get("outline_color"),"#111111"),"burn_captions":bool(data.get("burn_captions",True))}
    with STICKMAN_LOCK: STICKMAN_JOBS[job_id]={"status":"queued","progress":0,"message":"Queued..."}
    threading.Thread(target=_stickman_worker,args=(job_id,payload),daemon=True).start()
    return jsonify(job=job_id)

@agent.get("/api/agent/stickman/jobs/<job_id>")
def stickman_job(job_id):
    with STICKMAN_LOCK: data=STICKMAN_JOBS.get(job_id)
    return (jsonify(data),200) if data else (jsonify(error="Job unavailable. The free server may have restarted."),404)
