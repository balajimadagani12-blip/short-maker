import os, json, re, uuid, asyncio
from pathlib import Path
import requests
from flask import Blueprint, request, jsonify
agent = Blueprint("agent", __name__)
OUTPUTS = Path(__file__).parent / "outputs"
OUTPUTS.mkdir(exist_ok=True)
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
DURATIONS = {60, 90, 120, 300, 600, 900}
STYLES = {"cinematic_3d", "stickman", "documentary", "explainer"}
SYSTEM = """You are a professional YouTube documentary producer. Return ONLY valid JSON with keys: topic, angle, hook, narration, scenes, titles, description, tags, thumbnail_text, thumbnail_prompt. Each scene: number, start_seconds, duration_seconds, visual_prompt, voiceover, sound_design. Accurate, original, no fabricated quotes or facts. Each scene describes visible action, camera, setting and lighting. Scene voiceovers combine into the narration. Shorts need a strong opening hook and satisfying ending. Visual prompts must be independently usable, no subtitles or text in frame."""
def clean(value, limit=12000):
    return re.sub(r"\\s+", " ", str(value or "")).strip()[:limit]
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
