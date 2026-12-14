"""Render each Story frame into a 10 s 1080x1920 MP4: slow zoom, animated highlight pills, Indian-style music.

Usage: python render_stories.py <audio_dir>
Audio (royalty-free, from HeyGen's stock library): hype.wav, lofi.wav, indiepop.wav in <audio_dir>.
Output: stories/<frame>.mp4. Instagram's API cannot add interactive stickers (poll, countdown, location),
so the callouts are drawn into the video itself.
"""
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "stories")
TMP = os.path.join(OUT, "_overlays")
FONT_BOLD = "C:/Windows/Fonts/seguibl.ttf"
FONT_SUB = "C:/Windows/Fonts/segoeuib.ttf"
W, H, DUR, FPS = 1080, 1920, 10, 30

# frame -> (highlight pill, optional sub-callout, centre y of pill, track, music start offset s)
PLAN = {
    "1-mon-b": ("SCAN · PAY · EARN COINS", None, 1250, "lofi", 6),
    "2-tue-a": ("SCAN · PAY · EARN", "Tap → for steps 4 & 5", 1330, "hype", 0),
    "2-tue-b": ("FREE COFFEE", "Collect 6 stamps to unlock", 960, "hype", 10),
    "3-wed-a": ("GUESS THE REWARD", "Answer on the next story →", 1350, "hype", 20),
    "3-wed-b": ("10% BACK", None, 1135, "hype", 30),
    "4-thu-a": ("SHOP LOCAL · EARN COINS", None, 1500, "lofi", 0),
    "4-thu-b": ("NOMINATE YOUR CAFÉ", "Reply with its name", 1000, "lofi", 12),
    "5-fri-a": ("SPIN & WIN", "Open Mereto → Spin", 1420, "hype", 40),
    "5-fri-b": ("THIS WEEKEND", "Spin within 5 km of you", 1000, "hype", 48),
    "6-sat-a": ("FOR CAFÉ & SHOP OWNERS", "Tap → to see what you get", 1250, "indiepop", 0),
    "6-sat-b": ("MORE REPEAT CUSTOMERS", None, 1280, "indiepop", 11),
    "7-sun-a": ("TEAM CHAI vs TEAM COFFEE", None, 1210, "indiepop", 4),
    "7-sun-b": ("FREE COFFEE ON YOUR COINS", None, 1450, "lofi", 18),
}

YELLOW, INK = (255, 200, 61, 255), (20, 12, 24, 255)


def pill(text, font, fill, fg, pad_x, pad_y, border=None):
    tw, th = font.getbbox(text)[2], font.getbbox(text)[3] - font.getbbox(text)[1]
    w, h = tw + 2 * pad_x, th + 2 * pad_y
    img = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, w + 4, h + 4), radius=h // 2, fill=fill, outline=border, width=3 if border else 0)
    d.text((4 + pad_x, 4 + pad_y - font.getbbox(text)[1]), text, font=font, fill=fg)
    return img


def render(name, audio_dir):
    text, sub, cy, track, start = PLAN[name]
    os.makedirs(TMP, exist_ok=True)
    big = pill(text, ImageFont.truetype(FONT_BOLD, 64), YELLOW, INK, 46, 24)
    big_png = os.path.join(TMP, f"{name}-pill.png")
    big.save(big_png)
    inputs = ["-loop", "1", "-framerate", str(FPS), "-i", os.path.join(HERE, f"{name}.jpg"), "-loop", "1", "-i", big_png]
    by = cy - big.height // 2
    # background: slow 4 % push-in; pill: slides up 70 px and fades in at 0.5 s
    fc = (f"[0:v]scale=w='{W}*(1+0.04*t/{DUR})':h='{H}*(1+0.04*t/{DUR})':eval=frame,crop={W}:{H},setsar=1[bg];"
          f"[1:v]format=rgba,fade=in:st=0.5:d=0.4:alpha=1[p];"
          f"[bg][p]overlay=x=(W-w)/2:y='{by}+70*max(0,1-max(0,t-0.5)/0.4)':shortest=1[v1]")
    last = "v1"
    if sub:
        sm = pill(sub, ImageFont.truetype(FONT_SUB, 40), (26, 16, 36, 215), (255, 255, 255, 255), 34, 16,
                  border=(255, 255, 255, 90))
        sm_png = os.path.join(TMP, f"{name}-sub.png")
        sm.save(sm_png)
        inputs += ["-loop", "1", "-i", sm_png]
        sy = by + big.height + 22
        fc += (f";[2:v]format=rgba,fade=in:st=1.0:d=0.4:alpha=1[s];"
               f"[v1][s]overlay=x=(W-w)/2:y='{sy}+50*max(0,1-max(0,t-1.0)/0.4)':shortest=1[v2]")
        last = "v2"
    ai = 3 if sub else 2
    inputs += ["-ss", str(start), "-i", os.path.join(audio_dir, f"{track}.wav")]
    fc += f";[{ai}:a]afade=t=in:d=0.3,afade=t=out:st={DUR - 1.2}:d=1.2,volume=0.9[a]"
    out = os.path.join(OUT, f"{name}.mp4")
    cmd = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", fc, "-map", f"[{last}]", "-map", "[a]",
           "-t", str(DUR), "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-profile:v", "high", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)
    print(f"{name}.mp4  <- '{text}'" + (f" + '{sub}'" if sub else "") + f"  [{track} @ {start}s]")


if __name__ == "__main__":
    audio = sys.argv[1]
    os.makedirs(OUT, exist_ok=True)
    for n in (sys.argv[2:] or PLAN):
        render(n, audio)
