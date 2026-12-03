"""Bounded ordinary dialogue, observation and nested associations.

The adapter owns transient navigation; the opening talk action is canonical.
Only reviewed public narrative text and tentative skill-based observations
are exposed. No hidden thoughts or truth values are inferred.
"""
from .ontology import Invalid
from .interactions import Interactions
from .genesis import Genesis, effective_dots
from .thoughts import Thoughts

MAX_DEPTH=4
# Literal text and ordered (visible word, child frame ID) pairs.
BEATS=(
    ("Hello there.", (), "The neighbor gives a brief nod."),
    ("I heard a sound near the stairs last night.",
     (("stairs","stairs"),("night","night")), 
     "The neighbor looks toward the entrance and pauses before continuing."),
    ("It was probably nothing. See you later.", (), "The neighbor gives a small shrug."),
)
DETAILS={
    "stairs":("Stairs","You recall the landing outside the apartment. You have no evidence about the sound.",
              (("landing","landing"),)),
    "night":("Night","The neighbor places the sound last night. You cannot establish a more precise time.",()),
    "landing":("Landing","The common passage connects the apartment to the rest of the building.",()),
}
INFERENCE="The hesitation may indicate unease; it does not establish whether the speaker is truthful."

class Dialogue:
    def __init__(self,game,actor,context,target,revision,greeting,*,multiple=False,overlay=False,period=False):
        self.game=game
        self.actor=actor
        self.context=dict(context)
        self.target=target
        self.revision=revision
        self.beats=((greeting,*BEATS[0][1:]),*BEATS[1:])
        if period:self.beats=(*self.beats[:2],("It was probably nothing.",(),BEATS[2][2]))
        self.index=0
        self.stack=[]
        self.multiple=multiple
        self.overlay=overlay

    def _check(self):
        if self.game.w.revision!=self.revision:
            raise Invalid("conversation revision changed")
        p=self.game._body(self.actor,self.context)
        Interactions(self.game).profile_action(self.actor,p,self.target,"talk")

    def _known(self,key):
        try:Thoughts(self.game.w).known_locked(self.actor,self.context,"concept."+key)
        except Invalid:return False
        return True

    def current(self):
        if self.stack:
            title,speech,links=self.stack[-1]
            kind="detail"
        else:
            speech,links,_=self.beats[self.index]
            title=self.game._label(self.target)["label"]
            kind="dialogue"
        if self.overlay and kind=="dialogue":
            links=tuple(link for link in links if self._known(link[1]))
        if not self.multiple:links=links[:1] if kind=="dialogue" else ()
        if len(self.stack)>=MAX_DEPTH or (self.overlay and self.stack):links=()
        if self.overlay and self.stack and (len(speech)>180 or "\n" in speech):
            raise Invalid("context note must fit one short panel")
        words=[word for word,_ in links]
        return {"kind":kind,"title":title,"text":speech,
                "word":words[0] if words else None,"words":words}

    def step(self,verb,base,focus=None,request=None):
        with self.game.w.tx():
            self._check()
            if base!=self.revision:raise Invalid("stale dialogue decision")
            if verb=="dialogue_interrupt":
                return {"kind":"ended","text":"Conversation interrupted."}
            if verb=="dialogue_next":
                if self.stack:
                    self.stack.pop()
                elif self.index+1==len(self.beats):
                    return {"kind":"ended","text":"Conversation ended."}
                else:self.index+=1
                return self.current()
            if verb=="dialogue_observe" and not self.stack:
                text=self.beats[self.index][2]
                sheet=Genesis(self.game.w).sheet(self.actor)
                if self.index==1 and sheet and effective_dots(sheet["skills"]["empathy"],scale=sheet["scale"])>=2:
                    text+=" "+INFERENCE
                self.stack.append(("Observation",text,()))
                return self.current()
            if verb=="dialogue_thread":
                if self.overlay and self.stack:raise Invalid("context note is terminal")
                links=self.stack[-1][2] if self.stack else self.beats[self.index][1]
                words=self.current()["words"]
                i=0 if focus is None else focus
                if not 0<=i<len(words):raise Invalid("dialogue option unavailable")
                if len(self.stack)>=MAX_DEPTH:raise Invalid("dialogue depth exceeded")
                if self.overlay:
                    links=tuple(link for link in links if self._known(link[1]))
                    result=Thoughts(self.game.w).record_locked(request,self.actor,self.context,base,"concept."+links[i][1])
                    self.revision=result["revision"];thought=result["thought"]
                    self.stack.append((thought["label"],thought["text"],()))
                else:self.stack.append(DETAILS[links[i][1]])
                return self.current()
            raise Invalid("dialogue option unavailable")
