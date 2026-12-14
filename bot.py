"""Daily Quran verse + hadith Reels for Instagram.

  python bot.py build     -> makes media/<date>-verse.mp4, media/<date>-hadith.mp4, media/meta.json
  python bot.py publish   -> posts both files as Reels via the Instagram API
"""
import datetime
import json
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
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
OUT = Path("media")
ACCOUNT = os.getenv("ACCOUNT_NAME", "The Glossary of Islam")
RECITER = os.getenv("RECITER", "ar.alafasy")  # change to a reciter whose audio you may use
GRAPH = "https://graph.instagram.com/v21.0"
TAGS = "#Quran #Islam #Muslim #Deen #Reminder"


# ---------- content ----------
def fetch_verse():
    for _ in range(30):
        n = random.randint(1, 6236)
        r = requests.get(
            f"https://api.alquran.cloud/v1/ayah/{n}/editions/quran-uthmani,en.sahih,{RECITER}",
            timeout=30,
        )
        if not r.ok:
            continue
        d = r.json()["data"]
        arabic, english, audio = d[0]["text"], d[1]["text"], d[2].get("audio")
        if audio and len(arabic) <= 220 and len(english) <= 280:
            s = d[0]["surah"]
            return {
                "arabic": arabic,
                "english": english,
                "audio": audio,
                "ref": f"Surah {s['englishName']} ({s['number']}:{d[0]['numberInSurah']})",
            }
    raise RuntimeError("Could not fetch a suitable verse")


def fetch_hadith():
    books = [("eng-bukhari", "Sahih al-Bukhari", 7000), ("eng-muslim", "Sahih Muslim", 3000)]
    for _ in range(60):
        ed, name, top = random.choice(books)
        num = random.randint(1, top)
        url = f"https://cdn.jsdelivr.net/gh/fawazahmed0/hadith-api@1/editions/{ed}/{num}.json"
        r = requests.get(url, timeout=30)
        if not r.ok:
            continue
        text = " ".join(r.json()["hadiths"][0]["text"].split())
        if 60 <= len(text) <= 380:
            return {"text": text, "ref": f"{name}, Hadith {num}"}
    raise RuntimeError("Could not fetch a suitable hadith")


# ---------- image ----------
def font_path(pattern):
    return subprocess.run(["fc-match", "-f", "%{file}", pattern], capture_output=True, text=True).stdout


def gradient():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    top, bottom = (8, 48, 40), (3, 20, 18)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    d.rectangle([60, 60, W - 60, H - 60], outline=(201, 168, 76), width=4)
    return img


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


def make_card(path, label, arabic, body, ref):
    img = gradient()
    d = ImageDraw.Draw(img)
    f_ar = ImageFont.truetype(font_path("Amiri"), 74)
    f_body = ImageFont.truetype(font_path("DejaVu Sans"), 46 if len(body) < 220 else 40)
    f_small = ImageFont.truetype(font_path("DejaVu Sans"), 34)
    gold, white = (201, 168, 76), (240, 240, 235)
    maxw = W - 220

    ar_lines = wrap(d, arabic, f_ar, maxw, True) if arabic else []
    body_lines = wrap(d, body, f_body, maxw)
    total = (len(ar_lines) * int(74 * 1.8) + 60 if ar_lines else 0) + len(body_lines) * int(f_body.size * 1.5) + 140
    y = max(300, (H - total) // 2)

    draw_block(d, 200, [label], f_small, gold)
    if ar_lines:
        y = draw_block(d, y, ar_lines, f_ar, white, True, 1.8) + 60
    y = draw_block(d, y, body_lines, f_body, white) + 50
    draw_block(d, y, [ref], f_small, gold)
    draw_block(d, H - 200, [ACCOUNT], f_small, gold)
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


def build():
    OUT.mkdir(exist_ok=True)
    for f in OUT.glob("*"):
        f.unlink()
    today = datetime.date.today().isoformat()
    verse, hadith = fetch_verse(), fetch_hadith()
    tmp = Path(tempfile.mkdtemp())

    audio = tmp / "verse.mp3"
    audio.write_bytes(requests.get(verse["audio"], timeout=60).content)

    make_card(tmp / "v.png", "VERSE OF THE DAY", verse["arabic"], verse["english"], verse["ref"])
    make_card(tmp / "h.png", "HADITH OF THE DAY", None, hadith["text"], hadith["ref"])

    vfile, hfile = f"{today}-verse.mp4", f"{today}-hadith.mp4"
    make_video(str(tmp / "v.png"), str(audio), str(OUT / vfile),
               max(8, audio_len(str(audio)) + 1.5), False, 1.0)
    hdur = min(30, max(10, len(hadith["text"].split()) * 0.45 + 3))
    make_video(str(tmp / "h.png"), str(audio), str(OUT / hfile), hdur, True, 0.35)

    meta = [
        {"file": vfile,
         "caption": f"{verse['english']}\n\n{verse['ref']}\n\n{TAGS} #Ayah"},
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
