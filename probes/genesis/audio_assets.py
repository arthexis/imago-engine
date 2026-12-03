"""Small original, deterministic PCM fixtures; no donor or third-party music."""
import array
import io
import math
import sys
import wave

RATE=22050
# Eight-second phrases with a quiet attack/release at every bar.
# MIDI pitch classes are authored here, not copied from external compositions.
CHORDS={
    "restful": ((48,55,60,64),(45,52,57,60),(41,48,53,57),(43,50,55,62)),
    "domestic": ((50,57,62,65),(55,62,67,71),(48,55,60,64),(50,57,62,69)),
    "transit": ((45,52,57),(43,50,55),(41,48,53),(47,54,59)),
}
# Separate short envelopes for distinct action and interface feedback.
EFFECTS={
    "knock": (.28,145,65),
    "door_open": (0.22,170,85), "door_close": (0.13,105,42),
    "transition": (0.24,330,550), "pickup": (0.13,450,760),
    "place": (0.12,210,130), "paper": (0.18,790,230),
    "talk": (0.15,340,430), "computer": (0.16,600,880),
    "fabric": (0.12,115,65), "step": (0.07,90,45),
    "look": (0.11,650,780), "menu": (0.10,440,520),
    "cursor": (0.055,520,620), "confirm": (0.10,660,880),
    "cancel": (0.10,420,250), "error": (0.16,180,110),
}
def pcm(samples):
    a=array.array("h",(max(-32767,min(32767,round(s*32767))) for s in samples))
    if sys.byteorder!="little":a.byteswap()
    out=io.BytesIO()
    with wave.open(out,"wb") as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE);w.writeframes(a.tobytes())
    return out.getvalue()
def hz(note):return 440*2**((note-69)/12)
def music(chords):
    bar=2*RATE
    for chord in chords:
        freqs=tuple(hz(n) for n in chord)
        for n in range(bar):
            t=n/RATE
            env=min(1,n/(.2*RATE),(bar-1-n)/(.3*RATE))
            pad=sum(math.sin(2*math.pi*f*t)+.18*math.sin(4*math.pi*f*t) for f in freqs)/len(freqs)
            beat=t%.5
            melody=math.sin(2*math.pi*freqs[int(t*2)%len(freqs)]*2*t)*math.exp(-beat*8)
            yield env*(.18*pad+.035*melody)
def effect(spec):
    length,start,end=spec;nframes=round(length*RATE)
    for n in range(nframes):
        t=n/RATE
        phase=2*math.pi*(start*t+(end-start)*t*t/(2*length))
        env=min(1,n/(.005*RATE),(nframes-1-n)/(.018*RATE))*math.exp(-3*t/length)
        yield .38*env*(math.sin(phase)+.18*math.sin(phase*2.01))
def assets():
    for id,chords in CHORDS.items():
        yield "Audio/BGM/Imago_"+id+".wav",pcm(music(chords))
    for id,spec in EFFECTS.items():
        if id=="knock":
            tap=list(effect((.08,145,65)));silence=[0]*round(.05*RATE)
            yield "Audio/SE/Imago_knock.wav",pcm(tap+silence+tap+silence+tap)
        else:yield "Audio/SE/Imago_"+id+".wav",pcm(effect(spec))
