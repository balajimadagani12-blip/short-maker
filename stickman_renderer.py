import math, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 480, 854, 10

def _font(size=22, bold=False):
    choices = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for p in choices:
        try: return ImageFont.truetype(p, size)
        except OSError: pass
    return ImageFont.load_default()

def _scene_art(draw, prompt, t):
    p = prompt.lower()
    # Simple illustrated setting; every scene gets a different environment.
    if any(k in p for k in ("night", "dark", "moon", "war", "army", "battle")):
        sky, ground, ink = (25,35,66), (61,75,66), (246,246,238)
    elif any(k in p for k in ("forest", "tree", "jungle", "nature")):
        sky, ground, ink = (190,225,242), (90,151,92), (28,45,34)
    elif any(k in p for k in ("ocean", "sea", "water", "fish", "lake")):
        sky, ground, ink = (173,220,239), (47,128,165), (20,49,65)
    elif any(k in p for k in ("city", "building", "factory", "machine", "train", "plane")):
        sky, ground, ink = (204,218,232), (120,130,145), (32,40,54)
    else:
        sky, ground, ink = (231,239,248), (197,211,187), (28,36,48)
    draw.rectangle((0,0,W,H), fill=sky)
    draw.ellipse((355,65,425,135), fill=(255,213,104))
    draw.rectangle((0,650,W,H), fill=ground)
    draw.line((0,650,W,650), fill=ink, width=4)
    # A few environmental props chosen from the scene prompt.
    if any(k in p for k in ("forest", "tree", "jungle")):
        for x in (65,395):
            draw.rectangle((x-7,470,x+7,650), fill=(106,72,47))
            draw.ellipse((x-55,390,x+55,505), fill=(48,126,70))
    elif any(k in p for k in ("city", "building", "factory")):
        for x,hh in ((30,270),(115,350),(360,300),(420,230)):
            draw.rectangle((x,650-hh,x+62,650), fill=(91,111,139), outline=ink, width=3)
            for yy in range(650-hh+22,625,42):
                for xx in (x+13,x+37): draw.rectangle((xx,yy,xx+12,yy+17), fill=(255,220,130))
    elif any(k in p for k in ("ocean", "sea", "water", "lake")):
        for yy in (690,740,790):
            draw.arc((20,yy-18,460,yy+28), 0, 180, fill=(225,247,255), width=5)
    elif any(k in p for k in ("desk", "office", "book", "study", "plan", "map")):
        draw.rectangle((280,535,455,555), fill=(126,83,55), outline=ink, width=3)
        draw.line((305,555,295,650), fill=ink, width=8); draw.line((430,555,442,650), fill=ink, width=8)
        draw.rectangle((340,505,410,530), fill=(247,230,177), outline=ink, width=2)
    elif any(k in p for k in ("plane", "aircraft")):
        draw.polygon([(260,350),(455,315),(340,380),(300,385)], fill=(220,225,232), outline=ink)
    elif any(k in p for k in ("train", "truck", "car", "vehicle")):
        draw.rounded_rectangle((280,535,455,620), 18, fill=(218,88,67), outline=ink, width=4)
        for x in (315,420): draw.ellipse((x-18,600,x+18,636), fill=(35,39,47))
    elif any(k in p for k in ("castle", "fort", "wall")):
        draw.rectangle((290,450,455,650), fill=(145,147,154), outline=ink, width=4)
        for x in (300,380,440): draw.rectangle((x,420,x+30,465), fill=(145,147,154), outline=ink, width=3)

def _stickman(draw, x, y, phase, ink, scale=1.0, second=False):
    # y is the feet position. Arms and legs swing for a simple walk/talk cycle.
    s=scale; head=int(31*s); torso=int(100*s)
    bob=int(math.sin(phase*2)*5*s)
    cy=y-torso-head+bob
    width=max(4,int(7*s))
    draw.ellipse((x-head,cy-head,x+head,cy+head), outline=ink, width=width)
    neck=cy+head
    waist=neck+torso
    draw.line((x,neck,x,waist), fill=ink, width=width)
    swing=math.sin(phase*2.4)*38*s
    arm_y=neck+int(30*s)
    draw.line((x,arm_y,x-int(42*s),arm_y+int(22*s)+int(swing)), fill=ink, width=width)
    draw.line((x,arm_y,x+int(42*s),arm_y+int(22*s)-int(swing)), fill=ink, width=width)
    leg_swing=math.sin(phase*2.4)*27*s
    draw.line((x,waist,x-int(30*s)-int(leg_swing),y), fill=ink, width=width)
    draw.line((x,waist,x+int(30*s)+int(leg_swing),y), fill=ink, width=width)
    eye=ink
    draw.ellipse((x-int(10*s),cy-int(4*s),x-int(4*s),cy+int(2*s)), fill=eye)
    draw.ellipse((x+int(4*s),cy-int(4*s),x+int(10*s),cy+int(2*s)), fill=eye)

def make_frames(scenes, folder, duration):
    folder.mkdir(parents=True, exist_ok=True)
    total=max(1,int(duration*FPS)); per=max(1,total//max(1,len(scenes)))
    frame=0
    for si, scene in enumerate(scenes):
        prompt=str(scene.get("visual_prompt","A curious stickman explores a new idea"))
        for j in range(per if si < len(scenes)-1 else total-frame):
            t=j/FPS
            im=Image.new("RGB",(W,H),(235,240,248)); d=ImageDraw.Draw(im)
            _scene_art(d,prompt,t)
            ink=(245,245,240) if any(k in prompt.lower() for k in ("night","dark","army","war")) else (25,31,40)
            x=int(150+math.sin(t*.65)*32); _stickman(d,x,645,t+si*1.7,ink,1.25)
            # Supporting character / object silhouette for visual variety.
            if si%3==1: _stickman(d,385,645,t+2.2,ink,.72,True)
            label=str(scene.get("action","")).strip()
            if label:
                d.rounded_rectangle((22,70,458,132),18,fill=(255,255,255,205),outline=(120,130,145),width=2)
                d.text((38,88),label[:43],font=_font(20,True),fill=(28,35,47))
            im.save(folder/f"frame_{frame:06d}.jpg",quality=82,optimize=True)
            frame+=1
    return frame

def encode(frames_dir, audio, output, duration, fps=FPS):
    cmd=["ffmpeg","-y","-hide_banner","-loglevel","error","-threads","1",
         "-framerate",str(fps),"-i",str(frames_dir/"frame_%06d.jpg"),
         "-i",str(audio),"-t",str(duration),
         "-vf","scale=720:1280:flags=lanczos,setsar=1",
         "-c:v","libx264","-preset","ultrafast","-crf","27","-threads","1",
         "-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-shortest",
         "-movflags","+faststart",str(output)]
    r=subprocess.run(cmd,capture_output=True,text=True,timeout=max(300,duration*20))
    if r.returncode: raise RuntimeError("Video encoding failed: "+r.stderr[-500:])
