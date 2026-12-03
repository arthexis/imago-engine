"""Bounded ordinary dialogue and nested perception/association.

Initial authored fixture. The adapter owns transient conversation navigation;
the opening talk action is canonical. No thoughts, deception truth, hidden
entities, skill rolls, quest rewards or magical knowledge are inferred here.
"""
from .ontology import Invalid
from .interactions import Interactions
from .genesis import Genesis, effective_dots

# Each beat contains literal speech, one optional public word, an observation
# and a reviewed association. Details are not included in the initial beat.
BEATS=(
    ("Hello there.", None, "The neighbor gives a brief nod.",
     None),
    ("I heard a sound near the stairs last night.", "stairs",
     "The neighbor looks toward the entrance and pauses before continuing.",
     "You recall the landing outside the apartment. You have no evidence about the sound."),
    ("It was probably nothing. See you later.", None,
     "The neighbor gives a small shrug.", None),
)
INFERENCE="The hesitation may indicate unease; it does not establish whether the speaker is truthful."

class Dialogue:
    def __init__(self,game,actor,context,target,revision,greeting):
        self.game=game
        self.actor=actor
        self.context=dict(context)
        self.target=target
        self.revision=revision
        self.beats=((greeting,*BEATS[0][1:]),*BEATS[1:])
        self.index=0
        self.detail=False

    def _check(self):
        if self.game.w.revision!=self.revision:
            raise Invalid("conversation revision changed")
        p=self.game._body(self.actor,self.context)
        Interactions(self.game).profile_action(self.actor,p,self.target,"talk")

    def current(self):
        speech,word,_,_=self.beats[self.index]
        label=self.game._label(self.target)["label"]
        return {"kind":"dialogue","title":label,"text":speech,"word":word}

    def step(self,verb,base):
        with self.game.w.tx():
            self._check()
            if base!=self.revision:raise Invalid("stale dialogue decision")
            if verb=="dialogue_interrupt":
                return {"kind":"ended","text":"Conversation interrupted."}
            if self.detail:
                if verb!="dialogue_next":raise Invalid("return to dialogue first")
                self.detail=False
                return self.current()
            speech,word,observation,association=self.beats[self.index]
            if verb=="dialogue_next":
                if self.index+1==len(self.beats):
                    return {"kind":"ended","text":"Conversation ended."}
                self.index+=1
                return self.current()
            if verb=="dialogue_observe":
                text=observation
                sheet=Genesis(self.game.w).sheet(self.actor)
                if self.index==1 and sheet and effective_dots(sheet["skills"]["empathy"],scale=sheet["scale"])>=2:
                    text+=" "+INFERENCE
                self.detail=True
                return {"kind":"detail","title":"Observation","text":text}
            if verb=="dialogue_thread" and word and association:
                self.detail=True
                return {"kind":"detail","title":word.capitalize(),"text":association}
            raise Invalid("dialogue option unavailable")
