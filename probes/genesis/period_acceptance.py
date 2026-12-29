"""Reviewed map13 scenario for the actual stock runtime, not a live replay."""
from imago_engine.postures import Postures


def run_scenario(world, game, observe, step, snap):
    # Clock fixed by host harness; pulse requests cannot advance simulated time.
    def state(mid, x, y, revision, stance=0):
        return dict(scene="Scene_Map", state="idle", map=mid, x=x, y=y,
                    revision=revision, moving=0, pending=0, transfer=0,
                    stance=stance, grip=0)

    initial = observe(scene="Scene_Map", state="idle", map=1, x=6, y=5,
                      pending=0, transfer=0, moving=0)
    rev = initial["revision"]
    assert rev == world.revision and rev > 1
    snap("period-initial", initial)
    step("confirm", "period-inner-menu", scene="Scene_ImagoContext",
         state="menu", revision=rev, map=1, x=6, y=5)
    step("cancel", **state(1, 6, 5, rev))
    step("right", **state(1, 7, 5, rev+1))
    rev += 1
    step("right", **state(1, 8, 5, rev+1))
    rev += 1
    step("interact", scene="Scene_ImagoContext", state="menu",
         commands="open", revision=rev)
    step("interact", scene="Scene_ImagoContext", state="message", revision=rev+1)
    rev += 1
    step("cancel", **state(1, 8, 5, rev))
    # Hold the first portal response until a new direction is sampled.
    # The first observation is explicitly nonterminal; the second must cross
    # and apply the deferred step, exactly once.
    step("right", hold=True, scene="Scene_Map", state="waiting", map=1,
         x=8, y=5, revision=rev, pending=1, portal=1)
    step("right", "period-buffered-arrival", release=True, **state(2, 6, 5, rev+2))
    rev += 2
    assert game.g.placement("sleeper.body")["frame"] == "living"
    assert game.g.placement("sleeper.body")["position"] == [1, 2, 0]
    step("right", **state(2, 7, 5, rev+1))
    rev += 1
    # Face the chair without entering its solid footprint.
    step("up", **state(2, 7, 5, rev), direction=8)
    step("interact", scene="Scene_ImagoContext", state="menu",
         revision=rev)
    step("interact", scene="Scene_ImagoContext", state="message",
         revision=rev+1)
    rev += 1
    step("cancel", "period-seated", **state(2, 7, 4, rev, stance=2))
    assert Postures(game).state(game.g.placement("sleeper.body"))["support"] == "chair"
    step("cancel", "period-standing", **state(2, 7, 5, rev+1))
    assert game.g.placement("sleeper.body")["position"] == [2, 2, 0]
    assert world.revision == rev+1
