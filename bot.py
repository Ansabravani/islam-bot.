"""Daily Quran verse + hadith Reels for Instagram."""
import datetime
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import arabic_reshaper
import requests
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
OUT = Path("media")
ACCOUNT = os.getenv("ACCOUNT_NAME", "The Glossary of Islam")
GRAPH = "https://graph.facebook.com/v21.0"
TAGS = "#Quran #Islam #Muslim #Deen #Reminder"

RECITERS = [
    ("ar.alafasy", "Mishary Alafasy"),
    ("ar.abdulbasitmurattal", "Abdul Basit Abdus-Samad"),
    ("ar.husary", "Mahmoud Khalil Al-Husary"),
    ("ar.minshawi", "Mohamed Siddiq Al-Minshawi"),
    ("ar.shaatree", "Abu Bakr Ash-Shaatree"),
    ("ar.hudhaify", "Ali Al-Hudhaify"),
    ("ar.mahermuaiqly", "Maher Al-Muaiqly"),
    ("ar.ahmedajamy", "Ahmed Al-Ajamy"),
    ("ar.muhammadayyoub", "Muhammad Ayyub"),
    ("ar.saoodshuraym", "Saud Ash-Shuraim"),
    ("ar.abdurrahmaansudais", "Abdur-Rahman As-Sudais"),
    ("ar.hanirifai", "Hani Ar-Rifai"),
]

PALETTES = [
    ((8, 48, 40), (3, 20, 18), (201, 168, 76)),
    ((12, 20, 56), (4, 8, 26), (176, 196, 235)),
    ((70, 14, 32), (26, 4, 14), (224, 176, 120)),
    ((44, 18, 84), (14, 6, 34), (236, 196, 120)),
    ((6, 54, 74), (2, 22, 34), (120, 214, 214)),
    ((92, 30, 20), (28, 8, 10), (244, 180, 90)),
    ((20, 50, 28), (6, 18, 12), (214, 196, 120)),
    ((40, 40, 60), (12, 12, 24), (230, 170, 170)),
]


# ---------- content ----------
def fetch_verse(avoid=None):
    for _ in range(40):
        rid, rname = random.choice([r for r in RECITERS if r[0] != avoid])
        n = random.randint(1, 6236)
        try:
            r = requests.get(
                f"https://api.alquran.cloud/v1/ayah/{n}/editions/quran-uthmani,en.sahih,{rid}",
                timeout=30,
            )
        except requests.RequestException:
            continue
        if not r.ok:
            continue
        d = r.json()["data"]
        s = d[0]["surah"]
        words = d[0]["text"].split()
        if d[0]["numberInSurah"] == 1 and s["number"] not in (1, 9):
            words = words[4:]  # remove the Bismillah that the text adds to the first verse
        arabic = " ".join(words)
        english, audio = d[1]["text"], d[2].get("audio")
        if arabic and audio and len(arabic) <= 220 and len(english) <= 280:
            return {
                "arabic": arabic,
                "english": english,
                "audio": audio,
                "ref": f"Surah {s['englishName']} ({s['number']}:{d[0]['numberInSurah']})",
                "reciter": rname,
                "reciter_id": rid,
            }
    raise RuntimeError("Could not fetch a suitable verse")


def fetch_hadith():
    books = [("eng-bukhari", "Sahih al-Bukhari", 7000), ("eng-muslim", "Sahih Muslim", 3000)]
    for _ in range(60):
        ed, name, top = random.choice(books)
        num = random.randint(1, top)
        url = f"https://cdn.jsdelivr.net/gh/fawazahmed0/hadith-api@1/editions/{ed}/{num}.json"
        try:
            r = requests.get(url, timeout=30)
        except requests.RequestException:
            continue
        if not r.ok:
            continue
        text = " ".join(r.json()["hadiths"][0]["text"].split())
        if 60 <= len(text) <= 380:
            return {"text": text, "ref": f"{name}, Hadith {num}"}
    raise RuntimeError("Could not fetch a suitable hadith")


# ---------- image ----------
def font_path(pattern):
    return subprocess.run(["fc-match", "-f", "%{file}", pattern], capture_output=True, text=True).stdout


def star(d, cx, cy, r, color):
    for off in (45, 0):
        pts = [(cx + r * math.cos(math.radians(off + 90 * k)),
                cy + r * math.sin(math.radians(off + 90 * k))) for k in range(4)]
        d.line(pts + [pts[0]], fill=color, width=3)


def background():
    top, bottom, accent = random.choice(PALETTES)
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    img = img.convert("RGBA")

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx, cy = random.choice([(W // 2, 420), (W // 2, H // 2), (W // 2, H - 420)])
    ImageDraw.Draw(glow).ellipse([cx - 420, cy - 420, cx + 420, cy + 420], fill=accent + (70,))
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(130)))

    pat = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pat)
    step = random.choice([150, 180, 210])
    style = random.choice(["stars", "rings"])
    for row in range(-1, H // step + 2):
        for col in range(-1, W // step + 2):
            x = col * step + (step // 2 if row % 2 else 0)
            y = row * step
            if style == "stars":
                star(pd, x, y, step * 0.42, accent + (55,))
            else:
                pd.ellipse([x - step // 2, y - step // 2, x + step // 2, y + step // 2],
                           outline=accent + (45,), width=2)
    img = Image.alpha_composite(img, pat)

    d = ImageDraw.Draw(img)
    d.rectangle([60, 60, W - 60, H - 60], outline=accent + (255,), width=4)
    d.rectangle([80, 80, W - 80, H - 80], outline=accent + (120,), width=2)
    return img.convert("RGB"), accent


def shape(s, arabic):
    return get_display(arabic_reshaper.reshape(s)) if arabic else s


def wrap(d, text, font, maxw, arabic=False):
    lines, cur = [], ""
    for w in text.split():
        test = (cur + " " + w).strip()
        if d.textlength(shape(test, arabic), font=font) <= maxw or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def draw_block(d, y, lines, font, fill, arabic=False, gap=1.5):
    for ln in lines:
        s = shape(ln, arabic)
        w = d.textlength(s, font=font)
        d.text(((W - w) / 2, y), s, font=font, fill=fill)
        y += int(font.size * gap)
    return y


def make_card(path, label, arabic, body, ref_lines):
    img, accent = background()
    d = ImageDraw.Draw(img)
    f_ar = ImageFont.truetype(font_path("Amiri"), 74)
    f_body = ImageFont.truetype(font_path("DejaVu Sans"), 46 if len(body) < 220 else 40)
    f_small = ImageFont.truetype(font_path("DejaVu Sans"), 34)
    white = (240, 240, 235)
    maxw = W - 260

    ar_lines = wrap(d, arabic, f_ar, maxw, True) if arabic else []
    body_lines = wrap(d, body, f_body, maxw)
    ar_h = len(ar_lines) * int(74 * 1.8) + 60 if ar_lines else 0
    body_h = len(body_lines) * int(f_body.size * 1.5) + 50
    ref_h = len(ref_lines) * int(34 * 1.5)
    total = ar_h + body_h + ref_h
    y = max(300, (H - total) // 2)

    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(panel).rounded_rectangle([110, y - 60, W - 110, y + total + 40], radius=40, fill=(0, 0, 0, 110))
    img = Image.alpha_composite(img.convert("RGBA"), panel).convert("RGB")
    d = ImageDraw.Draw(img)

    draw_block(d, 200, [label], f_small, accent)
    if ar_lines:
        y = draw_block(d, y, ar_lines, f_ar, white, True, 1.8) + 60
    y = draw_block(d, y, body_lines, f_body, white) + 50
    draw_block(d, y, ref_lines, f_small, accent)
    draw_block(d, H - 200, [ACCOUNT], f_small, accent)
    img.save(path)


# ---------- video ----------
def audio_len(p):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
        capture_output=True, text=True,
    ).stdout
    return float(out.strip())


def make_video(img, audio, out, duration, loop_audio, volume):
    cmd = ["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", img]
    if loop_audio:
        cmd += ["-stream_loop", "-1"]
    cmd += [
        "-i", audio, "-t", f"{duration:.2f}", "-af", f"volume={volume},apad",
        "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out,
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def download(url, path):
    path.write_bytes(requests.get(url, timeout=60).content)
    return path


def build():
    OUT.mkdir(exist_ok=True)
    for f in OUT.glob("*"):
        f.unlink()
    today = datetime.date.today().isoformat()
    verse = fetch_verse()
    hadith = fetch_hadith()
    bg = fetch_verse(avoid=verse["reciter_id"])  # different reciter for the hadith background
    tmp = Path(tempfile.mkdtemp())

    v_audio = download(verse["audio"], tmp / "verse.mp3")
    h_audio = download(bg["audio"], tmp / "bg.mp3")

    make_card(tmp / "v.png", "VERSE OF THE DAY", verse["arabic"], verse["english"],
              [verse["ref"], "Recitation: " + verse["reciter"]])
    make_card(tmp / "h.png", "HADITH OF THE DAY", None, hadith["text"], [hadith["ref"]])

    vfile, hfile = f"{today}-verse.mp4", f"{today}-hadith.mp4"
    make_video(str(tmp / "v.png"), str(v_audio), str(OUT / vfile),
               max(8, audio_len(str(v_audio)) + 1.5), False, 1.0)
    hdur = min(30, max(10, len(hadith["text"].split()) * 0.45 + 3))
    make_video(str(tmp / "h.png"), str(h_audio), str(OUT / hfile), hdur, True, 0.35)

    meta = [
        {"file": vfile,
         "caption": f"{verse['english']}\n\n{verse['ref']}\nRecitation: {verse['reciter']}\n\n{TAGS} #Ayah"},
        {"file": hfile,
         "caption": f"{hadith['text']}\n\n{hadith['ref']}\n\n{TAGS} #Hadith #Sunnah"},
    ]
    (OUT / "meta.json").write_text(json.dumps(meta, indent=2))
    print("Built", vfile, hfile)


# ---------- instagram ----------
def post_reel(video_url, caption):
    token, uid = os.environ["IG_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
    r = requests.post(f"{GRAPH}/{uid}/media", data={
        "media_type": "REELS", "video_url": video_url, "caption": caption,
        "share_to_feed": "true", "access_token": token}, timeout=60)
    if not r.ok:
        sys.exit(f"Create container failed: {r.text}")
    cid = r.json()["id"]
    for _ in range(60):
        s = requests.get(f"{GRAPH}/{cid}", params={"fields": "status_code,status", "access_token": token}, timeout=30).json()
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            sys.exit(f"Instagram processing error: {s}")
        time.sleep(5)
    else:
        sys.exit("Timed out waiting for Instagram to process the video")
    r = requests.post(f"{GRAPH}/{uid}/media_publish", data={"creation_id": cid, "access_token": token}, timeout=60)
    if not r.ok:
        sys.exit(f"Publish failed: {r.text}")
    print("Published", r.json())


def publish():
    base = os.environ["MEDIA_BASE_URL"].rstrip("/")
    for item in json.loads((OUT / "meta.json").read_text()):
        post_reel(f"{base}/media/{item['file']}", item["caption"])
        time.sleep(10)


if __name__ == "__main__":
    {"build": build, "publish": publish}[sys.argv[1]]()
