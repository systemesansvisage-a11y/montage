import os, json, asyncio, subprocess, requests, edge_tts

CLIPS = json.loads(os.environ["CLIPS"])
TEXT = os.environ["TEXT"]
VOICE = os.environ.get("VOICE") or "fr-FR-HenriNeural"
W, H = 1080, 1920

def run(cmd):
    print(" ".join(cmd)[:300], flush=True)
    subprocess.run(cmd, check=True)

# 1) clips
parts = []
for i, u in enumerate(CLIPS):
    p = f"c{i}.mp4"
    r = requests.get(u, timeout=300, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    open(p, "wb").write(r.content)
    q = f"n{i}.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", p, "-vf",
         f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,setsar=1",
         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", q])
    parts.append(q)
open("list.txt", "w").write("".join(f"file '{x}'\n" for x in parts))
run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "cat.mp4"])

# 2) voix + timings des mots
words = []
async def tts():
    c = edge_tts.Communicate(TEXT, VOICE, boundary="WordBoundary")
    with open("voice.mp3", "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
asyncio.run(tts())

# 3) sous-titres ASS (3 mots par ligne, gros, centre-bas)
def t(s):
    h = int(s // 3600); m = int(s % 3600 // 60); x = s % 60
    return f"{h}:{m:02d}:{x:05.2f}"
lines, cur = [], []
for w in words:
    cur.append(w)
    if len(cur) == 3 or w[2].endswith((".", "!", "?")):
        lines.append(cur); cur = []
if cur: lines.append(cur)
ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,DejaVu Sans,78,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,6,2,2,60,60,520,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
for l in lines:
    txt = " ".join(x[2] for x in l).upper()
    ass += f"Dialogue: 0,{t(l[0][0])},{t(l[-1][1] + 0.15)},Default,,0,0,0,,{txt}\n"
open("subs.ass", "w", encoding="utf-8").write(ass)

# 4) assemblage final
run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", "cat.mp4", "-i", "voice.mp3",
     "-vf", "ass=subs.ass", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
     "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", "out.mp4"])
print("OK")
