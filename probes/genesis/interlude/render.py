"""Render an original, deterministic 1967 courtyard reel and quiet rain bed."""
import argparse
import math
from pathlib import Path
import random
import subprocess
import tempfile
import wave
from array import array

from PIL import Image, ImageDraw

W, H, FPS, SECONDS = 256, 144, 24, 8


def view():
    im = Image.new("RGB", (W, H), (99, 112, 118))
    d = ImageDraw.Draw(im)
    for y in range(H):
        d.line((0, y, W, y), fill=(99-y//8,112-y//9,118-y//12))
    # Slab housing, exposed concrete, recessed galleries and glazed stair bay.
    d.polygon([(8,25),(157,30),(157,118),(8,116)], fill=(137,136,119))
    d.polygon([(157,30),(170,24),(170,113),(157,118)], fill=(91,98,93))
    d.polygon([(153,30),(168,23),(243,27),(243,112),(168,113),(168,32)], fill=(114,118,108))
    for y in range(37, 109, 12):
        d.rectangle((12,y,154,y+8), fill=(66,79,78))
        d.line((12,y+9,154,y+9), fill=(180,167,135), width=2)
        for x in range(18,151,13):
            d.rectangle((x,y+1,x+5,y+6), fill=(150,145,115) if (x+y)%4==0 else (78,103,109))
            d.line((x-3,y+1,x-3,y+9), fill=(151,144,121))
        d.rectangle((177,y,238,y+7), fill=(65,81,84))
        for x in range(181,239,12):
            d.rectangle((x,y+1,x+4,y+6), fill=(113,133,132))
    d.rectangle((162,35,170,108), fill=(64,99,108))
    for y in range(37,110,6):
        d.line((163,y,169,y),fill=(106,132,133))
    d.polygon([(0,101),(76,106),(168,98),(255,100),(255,144),(0,144)], fill=(74,87,76))
    d.polygon([(122,102),(137,101),(229,144),(75,144)], fill=(105,112,103))
    d.line((121,106,79,144), fill=(134,136,122))
    rng = random.Random(1967)
    for side in (56,198):
        d.line((side,122,side-4,84), fill=(79,71,57), width=3)
        for _ in range(110):
            x = side+rng.randint(-24,20)
            y = 88+rng.randint(-15,13)
            if (x-side)**2/24**2+(y-88)**2/15**2 <= 1:
                d.rectangle((x,y,x+rng.randint(2,5),y+1),fill=rng.choice(
                    [(67,92,76),(81,107,86),(94,113,88),(57,85,72)]))
    return im


def frame(base, n, drops):
    im = base.copy()
    d = ImageDraw.Draw(im)
    for x, y, speed, light in drops:
        px, py = (x+n//9)%W, (y+n*speed) % H
        d.line((px,py,px+1,py+3+speed), fill=(107+light,124+light,127+light))
    for x,y,phase in ((103,126,0),(151,113,8),(162,135,17),(123,115,12),(193,136,22),(94,135,5)):
        a=(n+phase)%31
        if a<13:
            w=1+a//2
            d.ellipse((x-w,y-1,x+w,y+1), outline=(119,132,125))
    # Interior teak casement and its worn sill. Keep the view quiet, with no UI.
    for x in (0,126,249):
        d.rectangle((x,0,x+5,H),fill=(63,53,41))
        d.line((x+4,0,x+4,H), fill=(137,104,71))
    d.rectangle((0,0,W,6),fill=(64,53,41))
    d.rectangle((0,134,W,H),fill=(71,58,43))
    d.line((0,135,W,135),fill=(149,117,78),width=2)
    return im


def sound(path):
    rng = random.Random(42)
    sm = 0.
    buf = array("h")
    hz = 22050
    for i in range(hz*SECONDS):
        noise = rng.uniform(-1, 1)
        sm = .91*sm + .09*noise
        seconds = i/hz
        env = min(1, seconds/.5, (SECONDS-seconds)/.65)
        buf.append(round(env*(noise*530+sm*(1000+180*math.sin(seconds*2.2)))))
    import sys
    if sys.byteorder != "little":
        buf.byteswap()
    with wave.open(str(path), "wb") as f:
        f.setparams((1,2,hz,0,"NONE","not compressed"))
        f.writeframes(buf.tobytes())


def render(out):
    if not out.is_dir() or any((out/name).exists() for name in ("poster.png","rain.mp4","icon.png")):
        raise ValueError("provide an existing app stage with no rendered assets")
    rng = random.Random(1923)
    drops = [(rng.randrange(W),rng.randrange(H),rng.randrange(1,4),rng.randrange(8,26))
             for _ in range(106)]
    base = view()
    poster = frame(base,0,drops)
    poster.resize((1024,576),Image.Resampling.NEAREST).save(out/"poster.png")
    poster.crop((57,3,201,147)).resize((80,80),Image.Resampling.NEAREST).save(out/"icon.png")
    with tempfile.TemporaryDirectory() as temp:
        wav = Path(temp)/"rain.wav"
        sound(wav)
        cmd = ["ffmpeg","-hide_banner","-loglevel","error","-n","-f","rawvideo","-pixel_format","rgb24",
               "-video_size",f"{W}x{H}","-framerate",str(FPS),"-i","pipe:0","-i",str(wav),
               "-vf","scale=1024:576:flags=neighbor","-c:v","libx264","-pix_fmt","yuv420p",
               "-profile:v","baseline","-threads","2","-preset","fast","-crf","20",
               "-c:a","aac","-b:a","48k","-movflags","+faststart","-shortest",str(out/"rain.mp4")]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
            for n in range(FPS*SECONDS):
                p.stdin.write(frame(base,n,drops).tobytes())
            p.stdin.close()
            if p.wait():
                raise RuntimeError("ffmpeg failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("app",type=Path)
    render(parser.parse_args().app)
