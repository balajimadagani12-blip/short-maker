const $ = id => document.getElementById(id);
let tab = "link", timer, selectedStyle = "mrbeast";

document.querySelectorAll("nav button").forEach(button => button.onclick = () => {
  tab = button.dataset.tab;
  document.querySelectorAll("nav button").forEach(item => item.classList.toggle("active", item === button));
  $("link").hidden = tab !== "link"; $("upload").hidden = tab !== "upload";
});
$("file").onchange = () => $("fname").textContent = $("file").files[0]?.name || "Choose video";

const defaults = {
  mrbeast: ["#ffffff", "#ffe600", "#111111", "pop"], neon: ["#00f5ff", "#ff39df", "#101020", "fade"],
  karaoke: ["#ffffff", "#39e75f", "#111111", "pop"], minimal: ["#ffffff", "#ffffff", "#111111", "fade"],
  pop: ["#ffffff", "#ff4ac8", "#24102c", "bounce"], cinematic: ["#f3dfb0", "#d8b56d", "#17120c", "fade"],
  hormozi: ["#ffffff", "#ff3939", "#080808", "pop"], typewriter: ["#ffffff", "#9be7ff", "#111111", "typewriter"],
  "3d": ["#ffffff", "#9d7bff", "#25104a", "bounce"], podcast: ["#ffffff", "#ffe45e", "#111111", "pop"]
};
function updatePreview() {
  const p = $("captionPreview"), text = $("textColor").value, hi = $("highlightColor").value, outline = $("outlineColor").value;
  p.style.setProperty("--caption-color", text); p.style.setProperty("--highlight-color", hi); p.style.setProperty("--outline-color", outline);
  p.style.fontFamily = $("font").value; p.style.fontSize = Math.max(16, Number($("fontSize").value) * .42) + "px";
  p.dataset.animation = $("animation").value; p.dataset.style = selectedStyle;
  p.querySelector("strong").style.color = hi;
  p.querySelectorAll("span").forEach(el => el.style.color = text);
  p.className = "caption-preview style-" + selectedStyle;
}
document.querySelectorAll(".template").forEach(btn => btn.addEventListener("click", () => {
  selectedStyle = btn.dataset.style;
  document.querySelectorAll(".template").forEach(x => x.classList.toggle("active", x === btn));
  const d = defaults[selectedStyle]; $("textColor").value = d[0]; $("highlightColor").value = d[1]; $("outlineColor").value = d[2]; $("animation").value = d[3]; updatePreview();
}));
["font", "fontSize", "textColor", "highlightColor", "outlineColor", "animation"].forEach(id => $(id).addEventListener("input", updatePreview));
updatePreview();

$("check").onclick = async () => {
  try { const response = await fetch("/api/youtube-info", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({url:$ ("url").value})}); const data = await response.json(); $("info").textContent = response.ok ? `${data.title} · ${data.author}. ${data.note}` : data.error; }
  catch (error) { $("info").textContent = error.message; }
};
function addLink(parent, url, label) { const link=document.createElement("a"); link.href=url; link.textContent=label; link.style.marginRight="14px"; parent.append(link); }
function showResults(clips) {
  $("results").replaceChildren();
  clips.forEach(clip => {
    const card=document.createElement("article"), title=document.createElement("h3"); title.textContent=`${clip.name} · ${clip.duration}s`; card.append(title);
    const video=document.createElement("video"); video.controls=true; video.playsInline=true; video.preload="metadata"; video.src=clip.preview_url;
    video.style.width="100%"; video.style.maxWidth="360px"; card.append(video);
    const links=document.createElement("p"); addLink(links,clip.url,"Download MP4");
    if(clip.srt_url) addLink(links,clip.srt_url,"Download SRT"); if(clip.vtt_url) addLink(links,clip.vtt_url,"Download VTT"); card.append(links);
    if(clip.captions_burned){const note=document.createElement("small");note.className="burned-note";note.textContent="✓ Captions permanently burned into this video";card.append(note);}
    $("results").append(card);
  });
}
$("go").onclick = async () => {
  const file=$("file").files[0]; if(!file){$("status").textContent="Choose an authorized video file first.";return;}
  if(file.size>250*1024*1024){$("status").textContent="File is larger than 250 MB.";return;}
  clearInterval(timer); $("go").disabled=true; $("results").replaceChildren(); $("status").textContent="Uploading..."; $("progress").style.width="0%";
  const form=new FormData(); form.append("video",file); form.append("clip_length",$("len").value); form.append("captions",$("captions").checked?"on":"off");
  form.append("caption_style",selectedStyle); form.append("caption_font",$("font").value); form.append("caption_size",$("fontSize").value); form.append("caption_text_color",$("textColor").value); form.append("caption_highlight_color",$("highlightColor").value); form.append("caption_outline_color",$("outlineColor").value); form.append("caption_animation",$("animation").value);
  try { const response=await fetch("/api/create",{method:"POST",body:form}); const data=await response.json(); if(!response.ok)throw new Error(data.error); timer=setInterval(()=>poll(data.job),2500); poll(data.job); }
  catch(error){$("status").textContent=error.message;$("go").disabled=false;}
};
async function poll(job){
  try{const response=await fetch("/api/jobs/"+job),data=await response.json();if(!response.ok)throw new Error(data.error);$("status").textContent=data.message;$("progress").style.width=(data.progress||0)+"%";
    if(data.status==="done"){clearInterval(timer);$("go").disabled=false;showResults(data.clips);}
    if(data.status==="error"){clearInterval(timer);$("go").disabled=false;}
  }catch(error){clearInterval(timer);$("status").textContent=error.message;$("go").disabled=false;}
}


// Balaji YouTube AI Agent
document.querySelectorAll("nav button").forEach(button => button.addEventListener("click", () => {
  const tab=button.dataset.tab, isAgent=tab==="agent";
  $("agent").hidden=!isAgent; $("link").hidden=tab!=="link"; $("upload").hidden=tab!=="upload";
  const go=$("go"); if(go)go.hidden=isAgent;
  document.querySelectorAll(".settings,.caption-panel").forEach(el=>el.hidden=isAgent);
}));
$("agentGenerate").addEventListener("click", async () => {
  const topic=$("agentTopic").value.trim(), btn=$("agentGenerate");
  if(topic.length<3){$("agentStatus").textContent="Enter a topic first.";return;}
  btn.disabled=true; $("agentStatus").textContent="Writing your video package..."; $("agentResults").replaceChildren();
  try{
    const response=await fetch("/api/agent/generate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({topic,duration:Number($("agentDuration").value),style:$("agentStyle").value})});
    const data=await response.json(); if(!response.ok)throw new Error(data.error||"Generation failed.");
    renderAgentPackage(data); $("agentStatus").textContent="Draft created. Review it before production or publishing.";
  }catch(e){$("agentStatus").textContent=e.message;}finally{btn.disabled=false;}
});
function agentText(parent,tag,value){const el=document.createElement(tag);el.textContent=value||"";parent.append(el);return el;}
function renderAgentPackage(data){
 const root=$("agentResults"),card=document.createElement("article");card.className="agent-package";root.replaceChildren();
 agentText(card,"h2",data.topic);agentText(card,"p",data.angle);
 const actions=document.createElement("div");actions.className="agent-actions";
 const voiceBtn=document.createElement("button");voiceBtn.textContent="Generate narration audio";
 const jsonBtn=document.createElement("button");jsonBtn.textContent="Download package JSON";
 jsonBtn.onclick=()=>downloadAgent(JSON.stringify(data,null,2),"balaji-video-package.json","application/json");
 voiceBtn.onclick=async()=>{voiceBtn.disabled=true;voiceBtn.textContent="Generating audio...";try{const r=await fetch("/api/agent/voice",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text:data.narration,voice:$("agentVoice").value})});const v=await r.json();if(!r.ok)throw new Error(v.error);const audio=document.createElement("audio");audio.controls=true;audio.src=v.audio_url;audio.className="agent-audio";card.insertBefore(audio,sceneTitle);voiceBtn.textContent="Narration ready";}catch(e){voiceBtn.textContent=e.message;}finally{voiceBtn.disabled=false;}};
 actions.append(voiceBtn,jsonBtn);card.append(actions);
 const sceneTitle=agentText(card,"h3","Scene-by-scene video prompts");
 (data.scenes||[]).forEach(scene=>{const block=document.createElement("div");block.className="scene-card";agentText(block,"h4","Scene "+scene.number+" · "+scene.start_seconds+"s · "+scene.duration_seconds+"s");agentText(block,"p","VISUAL PROMPT: "+scene.visual_prompt);agentText(block,"p","VOICEOVER: "+scene.voiceover);if(scene.sound_design)agentText(block,"p","SOUND: "+scene.sound_design);card.append(block);});
 agentText(card,"h3","Full narration");const narration=document.createElement("textarea");narration.rows=8;narration.readOnly=true;narration.value=data.narration;card.append(narration);
 agentText(card,"h3","YouTube publishing package");agentText(card,"p","TITLE OPTIONS: "+(data.titles||[]).join(" | "));agentText(card,"p","DESCRIPTION: "+data.description);agentText(card,"p","TAGS: "+(data.tags||[]).join(", "));agentText(card,"p","THUMBNAIL TEXT: "+data.thumbnail_text);agentText(card,"p","THUMBNAIL PROMPT: "+data.thumbnail_prompt);
 const note=agentText(card,"p","DRAFT ONLY — nothing is uploaded or published automatically.");note.className="approval-note";root.append(card);
}
function downloadAgent(content,name,type){const url=URL.createObjectURL(new Blob([content],{type})),a=document.createElement("a");a.href=url;a.download=name;a.click();URL.revokeObjectURL(url);}
