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
# Home: eight bars in D minor, 3/4 at 72 BPM; twenty seconds.
# Each entry contains (pitch, beat duration); None is a deliberate rest.
APARTMENT_BPM=72
APARTMENT_MELODY=(
    ((62,1),(65,.5),(69,.5),(67,1)),
    ((64,1),(62,1),(None,1)),
    ((65,1),(69,1),(74,1)),
    ((72,1.5),(69,.5),(67,1)),
    ((65,1),(64,.5),(62,.5),(57,1)),
    ((58,1),(62,1),(65,1)),
    ((64,1),(67,1),(61,1)),
    ((62,2),(None,1)),
)
APARTMENT_HARMONY=(
    (50,57,65),(46,53,62),(48,55,64),(45,52,64),
    (50,57,65),(46,53,62),(45,55,61),(50,57,65),
)
APARTMENT_SECONDS=60/APARTMENT_BPM*3*len(APARTMENT_MELODY)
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
def apartment_music():
    """Original chamber-like cue, quiet piano over nylon-like plucked strings.

    Additive synthesis only, no recordings or modern in-world sound source.
    Natural decay and an explicit loop boundary keep the cue unobtrusive.
    """
    beat=60/APARTMENT_BPM
    total=round(APARTMENT_SECONDS*RATE)
    samples=[0.0]*total
    tau=2*math.pi
    def note(pitch,start,duration,level,voice):
        offset=round(start*beat*RATE)
        length=min(round(duration*beat*RATE),total-offset)
        f=hz(pitch)
        for i in range(length):
            t=i/RATE
            env=min(1,t/.018,(length-1-i)/(.09*RATE))
            phase=tau*f*t
            if voice=="piano":
                tone=math.sin(phase)+.24*math.sin(2*phase)*math.exp(-t*4)+.09*math.sin(3*phase)*math.exp(-t*7)
                decay=math.exp(-t*1.6)
            else:
                tone=math.sin(phase)+.31*math.sin(2*phase)*math.exp(-t*6)+.12*math.sin(3*phase)*math.exp(-t*9)
                decay=math.exp(-t*3.3)
            samples[offset+i]+=level*env*decay*tone
    for bar,(phrase,chord) in enumerate(zip(APARTMENT_MELODY,APARTMENT_HARMONY)):
        start=bar*3
        cursor=start
        for pitch,duration in phrase:
            if pitch is not None:note(pitch,cursor,duration,.145,"piano")
            cursor+=duration
        note(chord[0],start,2.7,.085,"guitar")
        note(chord[1],start+1,1.6,.052,"guitar")
        note(chord[2],start+2,.95,.047,"guitar")
    for i,sample in enumerate(samples):
        yield sample*min(1,i/(.035*RATE),(total-1-i)/(.15*RATE))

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
    yield "Audio/BGM/Imago_apartment.wav",pcm(apartment_music())
    for id,spec in EFFECTS.items():
        if id=="knock":
            tap=list(effect((.08,145,65)));silence=[0]*round(.05*RATE)
            yield "Audio/SE/Imago_knock.wav",pcm(tap+silence+tap+silence+tap)
        else:yield "Audio/SE/Imago_"+id+".wav",pcm(effect(spec))
