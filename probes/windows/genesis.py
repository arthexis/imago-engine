"""Windows desktop projection of the disposable map13 apartment."""
import argparse
from contextlib import closing
from functools import lru_cache
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import time

import pygame as pg
from pygame._sdl2 import controller

from imago_engine.gameplay import Gameplay
from imago_engine.genesis_fixture import playable_apartment_operations
from imago_engine.interactions import Interactions
from imago_engine.ontology import Invalid
from imago_engine.period1967 import MOTION_PHASES, RESIDENT, options, state
from imago_engine.world import World
from probes.genesis.build_stock import assets
from probes.genesis.context_bridge import (
    PERIOD_ARRIVAL_DELAY, PERIOD_MINUTE_SECONDS, PERIOD_STRIDE_SECONDS,
)
from probes.genesis.map_contract import (
    PERIOD_EVENTS, PERIOD_HEIGHT, move_intent, snapshot,
)
from probes.genesis.period_cutaway import backdrops, camera_x, furniture_pivot

CTX = dict(controller="sleeper.npc", principal=None, generation=1)
ACCESS = dict(context=CTX, role="adapter")
ACTIONS = {"open", "close", "read", "operate", "talk", "refill", "drink"}
VISIT = {"visit_request": "Answer knock", "visit_fetch": "Fetch water",
         "visit_invite": "Invite in", "visit_refuse": "Refuse",
         "visit_dismiss": "Say goodbye", "visit_return": "Return jug",
         "pour_glass": "Fill glass"}
KEYS = {pg.K_LEFT: "left", pg.K_RIGHT: "right", pg.K_UP: "up", pg.K_DOWN: "down",
        pg.K_RETURN: "use", pg.K_TAB: "next", pg.K_ESCAPE: "quit"}
BUTTONS = {pg.CONTROLLER_BUTTON_DPAD_LEFT: "left", pg.CONTROLLER_BUTTON_DPAD_RIGHT: "right",
           pg.CONTROLLER_BUTTON_DPAD_UP: "up", pg.CONTROLLER_BUTTON_DPAD_DOWN: "down",
           pg.CONTROLLER_BUTTON_A: "use", pg.CONTROLLER_BUTTON_B: "next"}


class Session:
    def __init__(self, world):
        self.world = world
        self.game = Gameplay(world)
        self.actions = Interactions(self.game)
        if world.revision == 0:
            self.commit(playable_apartment_operations())
        if not state(world.db):
            if world.revision != 1:
                raise Invalid("Expected a Genesis 1967 save")
            self.commit([dict(op="period.setup", actor=RESIDENT, context=CTX)])
        from imago_engine.simulation import Simulation
        if not Simulation(world).enabled():
            self.commit([dict(op="simulation.enable")])
        self.minute_due = PERIOD_MINUTE_SECONDS
        self.stride_due = PERIOD_ARRIVAL_DELAY
        self.facing = 0
        self.message = "A day off. Somewhere in the building, the pipes have gone quiet."
        self.refresh()

    def commit(self, ops):
        self.world.commit(secrets.token_hex(16), "operator", self.world.revision,
                          ops, role="operator")

    def refresh(self):
        self.map = snapshot(self.game, RESIDENT, CTX, extended=True, carrying=True,
                            manipulation=True, live=True, supplies=True, refills=True, period=True)
        self.view = self.game.view(RESIDENT, **ACCESS)
        if self.map["revision"] != self.view["revision"]:
            raise Invalid("Another writer changed the save")
        self.room = self.view["frame"]
        self.choices = []
        self.index = 0
        self.phase = state(self.world.db)["phase"]
        for item in self.view["visible"] + self.view["inventory"]:
            target = item["id"]
            menu = self.actions.menu(RESIDENT, target, **ACCESS)
            if menu["revision"] != self.map["revision"]:
                raise Invalid("Stale menu")
            for cmd in menu["commands"]:
                intent = cmd["intent"]
                if intent["action"] in ACTIONS:
                    self.choices.append((cmd["label"] + " / " + item["label"], intent))
            with self.world.tx():
                body = self.game._body(RESIDENT, CTX)
                extra = options(self.game, RESIDENT, body, target)
            for action in extra:
                self.choices.insert(0, (VISIT[action], dict(action=action, target=target)))
        self.choices.sort(key=lambda pair: pair[1]["action"] != "open"
                          and pair[1]["action"] not in VISIT)
        for item in self.view["visible"] + self.view["inventory"]:
            self.choices.append(("Inspect / " + item["label"], dict(action="look", target=item["id"])))

    def update(self, elapsed):
        self.minute_due -= elapsed
        self.stride_due -= elapsed
        ops = []
        if self.minute_due <= 0:
            ops.append(dict(op="period.minute"))
            self.minute_due = PERIOD_MINUTE_SECONDS
        if self.phase in MOTION_PHASES and self.stride_due <= 0:
            ops.append(dict(op="period.walk"))
            self.stride_due = PERIOD_STRIDE_SECONDS
        if ops:
            previous = self.choices[self.index] if self.choices else None
            self.commit(ops)
            self.refresh()
            if previous in self.choices:
                self.index = self.choices.index(previous)

    def input(self, command):
        if command == "next":
            self.index = (self.index + 1) % max(1, len(self.choices))
            return
        try:
            if command == "use":
                if not self.choices:
                    return
                label, intent = self.choices[self.index]
                if intent["action"] == "look":
                    obj = self.actions.look(RESIDENT, intent["target"], **ACCESS)["object"]
                    self.message = obj["description"]
                    return
                if intent["action"] == "visit_request":
                    self.message = "Could I have some water? The pipes have failed again."
                    self.choices = [(VISIT[k], dict(action=k, target=intent["target"]))
                                    for k in ("visit_fetch", "visit_invite", "visit_refuse")]
                    self.index = 0
                    return
            else:
                self.facing = ("down", "left", "right", "up").index(command)
                intent = move_intent(self.game, RESIDENT, CTX, command, period=True)
                label = "Entered." if intent["action"] == "traverse" else ""
            result = self.game.execute(secrets.token_hex(16), RESIDENT, self.map["revision"],
                                       intent, **ACCESS)
            self.message = result["outcome"].get("message") or label
        except Invalid:
            self.message = "Unavailable. Check the doorway or move closer."
        self.refresh()


INK, PAPER, GOLD = "#182526", "#f3e7cc", "#e7ad58"


class Window:
    def __init__(self, screen, session):
        self.screen = screen
        self.session = session
        self.font = pg.font.Font(None, 24)
        self.heading = pg.font.Font(None, 42)
        self.last_scene = None
        self.sprites = {}
        self.frames = {}
        for path, data in assets(period=True, furniture_frames=self.frames):
            if "$Imago" in path:
                name = path.split("$Imago")[1][:-4]
                sheet = pg.image.load(BytesIO(data), "frame.png").convert_alpha()
                self.sprites[name] = sheet

    @lru_cache(maxsize=3)
    def background(self, room):
        canvas = backdrops(self.session.world, room, PERIOD_HEIGHT, self.frames)
        return pg.image.frombytes(b"".join(canvas.rows), (canvas.width, canvas.height), "RGB")

    def scene(self):
        s = self.session
        image = self.background(s.room).copy()
        dx = camera_x(s.game.g, s.room)
        x, y = s.map["x"] * 32 + 16 + dx, s.map["y"] * 32 + 32
        queue = [(y, x, "Resident", s.facing)]
        visible = {i["id"]: i for i in s.view["visible"]}
        for target, _, _, sprite, _ in PERIOD_EVENTS[s.room]:
            if not sprite or target not in visible:
                continue
            placement = s.game.g.placement(target)
            if not placement:
                continue
            sx, sy = furniture_pivot(s.game.g, s.room, placement)
            if sprite == "Door":
                sprite = "SideDoorOpen" if visible[target]["open"] else "SideDoor"
            if target == "water.bottle":
                sprite = "Thermos"
            queue.append((sy, sx + dx, sprite, 0))
        for bottom, center, sprite, row in sorted(queue):
            sheet = self.sprites[sprite]
            w = sheet.get_width() // 3
            image.blit(sheet, (center - w // 2, bottom - 36), (w, row * 32, w, 32))
        # Follow the resident without moving an interaction anchor.
        crop = pg.Rect(0, 0, 352, 280)
        crop.center = x, y - 16
        crop.clamp_ip(image.get_rect())
        return pg.transform.scale2x(image.subsurface(crop))

    def text(self, value, x, y, color=PAPER, large=False):
        font = self.heading if large else self.font
        self.screen.blit(font.render(value, True, color), (x, y))

    def draw(self):
        s = self.session
        self.screen.fill(INK)
        key = (s.map["revision"], s.facing)
        if key != self.last_scene:
            self.surface = self.scene()
            self.last_scene = key
        self.screen.blit(self.surface, (16, 16))
        h, m = divmod(s.map["extension"][11] % 1440, 60)
        self.text("GENESIS   /   1967", 746, 34, GOLD)
        self.text(s.room.title(), 746, 71, large=True)
        self.text(f"{h:02}:{m:02}   /   Saved  {s.map['revision']}", 746, 114)
        pg.draw.line(self.screen, GOLD, (746, 151), (1056, 151))
        if s.phase == "knocking" and s.room in ("bedroom", "living"):
            self.text("A knock at the entrance.", 746, 167, GOLD)
        start = max(0, s.index - 3)
        for i, (label, _) in enumerate(s.choices[start:start+6], start):
            y = 207 + (i - start) * 34
            if i == s.index:
                pg.draw.rect(self.screen, GOLD, (739, y - 6, 323, 30), border_radius=4)
            self.text(label, 746, y, INK if i == s.index else PAPER)
        line, y = "", 431
        for word in s.message.split():
            if self.font.size(line + word)[0] > 305:
                self.text(line, 746, y)
                y += 23
                line = ""
            line += word + " "
        self.text(line, 746, y)
        self.text("Arrows / D-pad   Move       Tab / B   Next       Enter / A   Choose       Esc   Exit", 24, 599, GOLD)
        pg.display.flip()


def play(path, smoke):
    pg.display.init()
    pg.font.init()
    pg.joystick.init()
    controller.init()
    screen = pg.display.set_mode((1080, 640))
    pg.display.set_caption("Imago   /   Genesis 1967")
    pads = {}
    with closing(World(path)) as world:
        session = Session(world)
        ui = Window(screen, session)
        clock = pg.time.Clock()
        running = True
        frame = 0
        inputs = [pg.event.Event(pg.KEYDOWN, key=pg.K_RIGHT),
                  pg.event.Event(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_DPAD_RIGHT),
                  pg.event.Event(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_A),
                  *[pg.event.Event(pg.KEYDOWN, key=pg.K_RIGHT) for _ in range(4)],
                  pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN),
                  pg.event.Event(pg.CONTROLLERBUTTONDOWN, button=pg.CONTROLLER_BUTTON_B),
                  pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN)]
        begin = time.monotonic()
        while running:
            elapsed = min(clock.tick(60) / 1000, .1)
            if smoke:
                if smoke == "walk" and frame < len(inputs):
                    pg.event.post(inputs[frame])
                if smoke == "walk" and frame == 8 and "tanker" not in session.message:
                    raise RuntimeError("Radio was not operated")
                if smoke == "walk" and frame == 10:
                    # Advance active time deterministically without sleeping a minute.
                    for _ in range(600):
                        session.update(.1)
                if frame == 24:
                    pg.event.post(pg.event.Event(pg.QUIT))
            for event in pg.event.get():
                if event.type == pg.QUIT:
                    running = False
                    break
                if event.type == pg.CONTROLLERDEVICEADDED:
                    pad = controller.Controller(event.device_index)
                    pads[pad.id] = pad
                if event.type == pg.CONTROLLERDEVICEREMOVED:
                    pads.pop(event.instance_id, None)
                command = None
                if event.type == pg.KEYDOWN:
                    command = KEYS.get(event.key)
                elif event.type == pg.CONTROLLERBUTTONDOWN:
                    command = BUTTONS.get(event.button)
                if command == "quit":
                    running = False
                    break
                if command:
                    session.input(command)
            session.update(elapsed)
            ui.draw()
            frame += 1
        if smoke:
            bottle = session.actions.look(RESIDENT, "water.bottle", **ACCESS)["object"]
            colors = {screen.get_at((x, y))[:3] for x in range(16, 720, 5)
                      for y in range(16, 576, 5)}
            if (frame < 25 or session.room != "living" or session.map["doors"][0] != 1
                    or session.view["tile"][:2] != [3, 2] or len(colors) < 40
                    or session.phase != "knocking" or session.map["extension"][11] != 541
                    or "Portions remaining: 2." not in bottle["description"]):
                raise RuntimeError(f"Unexpected smoke state {session.map}")
            print(json.dumps(dict(driver=pg.display.get_driver(), frames=frame,
                                  seconds=time.monotonic()-begin, revision=world.revision,
                                  room=session.room, tile=session.view["tile"], colors=len(colors),
                                  minute=session.map["extension"][11], phase=session.phase)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", choices=["walk", "reload"])
    parser.add_argument("--directory", type=Path)
    args = parser.parse_args()
    root = args.directory or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Imago" / "Genesis1967"
    root.mkdir(parents=True, exist_ok=True)
    path = root / ("smoke.sqlite3" if args.smoke else "apartment.sqlite3")
    if args.smoke and path.exists() != (args.smoke == "reload"):
        parser.error("Use a fresh smoke directory for walk and the same directory for reload")
    try:
        play(path, args.smoke)
    finally:
        pg.quit()


if __name__ == "__main__":
    main()
