"""Trusted adapter boundary for the explicitly provisioned Fraying rehearsal."""

from . import fraying, patterns
from .casting import digest, expected_state, snapshot
from .compiler import Factors, Imago
from .gameplay import Gameplay
from .ontology import Classification, Invalid, identifier, property_value
from .world import Conflict


def install(db):
    db.execute("""INSERT INTO property_capability VALUES
        ('integrity','matter','door','fraying','player_fraying','visible_grant')""")
    db.execute("""CREATE TABLE magic_fixture_account(
        pattern_id INTEGER PRIMARY KEY REFERENCES prime_pattern(pattern_id),
        opening INTEGER NOT NULL CHECK(opening BETWEEN 1 AND 1000000000),
        policy TEXT NOT NULL)""")
    db.execute("""CREATE TABLE magic_fraying_grant(
        id TEXT PRIMARY KEY NOT NULL,
        payer INTEGER NOT NULL REFERENCES magic_fixture_account(pattern_id),
        target INTEGER NOT NULL REFERENCES matter_pattern(pattern_id),
        controller TEXT NOT NULL REFERENCES embodiment_controllers(id),
        generation INTEGER NOT NULL, reduction INTEGER NOT NULL CHECK(reduction BETWEEN 1 AND 1000000),
        price INTEGER NOT NULL CHECK(price BETWEEN 1 AND 1000000000),
        issued INTEGER NOT NULL REFERENCES events(revision) DEFERRABLE INITIALLY DEFERRED,
        revoked INTEGER REFERENCES events(revision) DEFERRABLE INITIALLY DEFERRED)""")
    db.execute("""CREATE UNIQUE INDEX active_fraying_grant ON magic_fraying_grant(payer,target)
                  WHERE revoked IS NULL""")
    db.execute("""CREATE TABLE magic_reservation(
        grant_id TEXT NOT NULL REFERENCES magic_fraying_grant(id),
        request TEXT NOT NULL, base INTEGER NOT NULL REFERENCES events(revision),
        plan_digest TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0),
        cancelled INTEGER NOT NULL DEFAULT 0 CHECK(cancelled IN (0,1)),
        settled INTEGER UNIQUE REFERENCES matter_fraying(revision),
        CHECK(settled IS NULL OR (cancelled=0 AND settled=base+1)),
        PRIMARY KEY(grant_id,request))""")
    db.execute("""CREATE VIEW magic_available AS
        SELECT a.pattern_id, a.opening-coalesce(sum(r.amount),0) AS available
        FROM magic_fixture_account a LEFT JOIN magic_fraying_grant g ON g.payer=a.pattern_id
        LEFT JOIN magic_reservation r ON r.grant_id=g.id AND r.cancelled=0
          AND (r.settled IS NOT NULL OR (g.revoked IS NULL AND
               r.base=(SELECT revision FROM world_meta WHERE singleton=1)))
        GROUP BY a.pattern_id""")


def require(condition):
    if not condition:
        raise Invalid("unavailable")


def eligible(db, actor):
    # Genesis currently supports only Sleeper sheets. No inferred Awakening.
    require(not db.execute("SELECT 1 FROM character_sheets WHERE actor=?", (actor,)).fetchone())


def configure(world, op, revision):
    """Operator World.commit only. One synthetic account per actor."""
    db = world.db
    action = op["op"]
    actor = identifier(op.get("actor"))
    game = Gameplay(world)
    control = game.e.control(actor)
    subjects = [actor]
    if action == "magic.fixture_account":
        require(set(op) == {"op","actor","opening","policy"})
        eligible(db, actor)
        require(type(op["opening"]) is int and 0 < op["opening"] <= 10**9)
        payer = patterns.ensure(db, actor, "prime")
        require(db.execute("""INSERT INTO magic_fixture_account VALUES(?,?,?)
                              ON CONFLICT DO NOTHING""",
                           (payer, op["opening"], identifier(op["policy"]))).rowcount == 1)
    elif action == "magic.grant_fraying":
        require(set(op) == {"op","actor","id","target","price","reduction","generation"})
        eligible(db, actor)
        require(control["mode"] == "player" and type(op["generation"]) is int
                and control["generation"] == op["generation"])
        require(type(op["price"]) is int and 0 < op["price"] <= 10**9
                and type(op["reduction"]) is int and 0 < op["reduction"] <= fraying.SCALE)
        target = identifier(op["target"])
        subjects.append(target)
        require(db.execute("""INSERT INTO magic_fraying_grant
            SELECT ?, a.pattern_id, t.matter, ?, ?, ?, ?, ?, NULL
            FROM subjects u JOIN magic_fixture_account a ON a.pattern_id=u.prime
            JOIN subjects t ON t.subject_id=? JOIN entities e ON e.id=t.subject_id
            WHERE u.subject_id=? AND t.matter IS NOT NULL AND json_extract(e.body,'$.kind')='door'
            ON CONFLICT DO NOTHING""", (identifier(op["id"]), control["controller"],
            op["generation"], op["reduction"], op["price"], revision, target, actor)).rowcount == 1)
    else:
        require(action == "magic.revoke_fraying" and set(op) == {"op","actor","id"})
        require(db.execute("""UPDATE magic_fraying_grant SET revoked=? WHERE id=? AND revoked IS NULL
            AND payer=(SELECT prime FROM subjects WHERE subject_id=?)""",
            (revision, identifier(op["id"]), actor)).rowcount == 1)
    return {"op": action, "subjects": subjects, "before": None, "after": dict(op)}


def execute(world, actor, context, *, role, action, target, grant, request, revision):
    """Adapter supplies authenticated actor/context. Never forward operator output."""
    try:
        require(role == "adapter" and action in ("reserve", "confirm", "cancel"))
        for value in (actor, target, grant, request):
            identifier(value)
        require(type(revision) is int and 0 < revision < 2**63)
        with world.tx():
            return _execute(world, actor, context, action, target, grant, request, revision)
    except Invalid:
        return {"status": "unavailable"}


def _execute(w, actor, context, action, target, grant, request, base):
    db = w.db
    game = Gameplay(w)
    body = game._body(actor, context)
    require(context["principal"] is not None)
    eligible(db, actor)
    game._view_target(body, target)
    g = db.execute("""SELECT g.*, a.policy FROM subjects u
        JOIN magic_fixture_account a ON a.pattern_id=u.prime
        JOIN magic_fraying_grant g ON g.payer=a.pattern_id
        JOIN subjects t ON t.matter=g.target
        WHERE u.subject_id=? AND t.subject_id=? AND g.id=? AND g.revoked IS NULL
          AND g.controller=? AND g.generation=?""",
        (actor, target, grant, context["controller"], context["generation"])).fetchone()
    require(g is not None)
    if action != "cancel":
        require(db.execute("""SELECT 1 FROM property_capability
            WHERE arcanum='matter' AND practice='fraying' AND target_kind='door'
            AND property='integrity' AND capability='player_fraying'
            AND visibility='visible_grant'""").fetchone())
    key = (grant, request)
    hold = db.execute("SELECT * FROM magic_reservation WHERE grant_id=? AND request=?", key).fetchone()
    if hold:
        require(hold["base"] == base)
        if hold["settled"] is not None:
            require(action == "confirm")
            require(db.execute("""SELECT 1 FROM matter_fraying f JOIN events e ON e.revision=f.revision
                WHERE f.revision=? AND f.preview=? AND f.pattern_id=? AND e.actor=?
                  AND e.request_id='player.magic.'||f.preview""",
                (hold["settled"], hold["plan_digest"], g["target"], actor)).fetchone())
            return {"status":"committed", "revision":hold["settled"], "charged":hold["amount"]}
        if action == "cancel":
            db.execute("UPDATE magic_reservation SET cancelled=1 WHERE grant_id=? AND request=?", key)
            return {"status":"cancelled"}
        require(not hold["cancelled"])
    require(w.revision == base)
    baseline = db.execute("""SELECT integrity FROM matter_property
        WHERE pattern_id=? AND integrity_state='known'""", (g["target"],)).fetchone()
    require(baseline is not None and 0 <= baseline[0] <= 1)
    value = (round(baseline[0]*fraying.SCALE) - g["reduction"]) / fraying.SCALE
    imago = Imago("player.fraying", Classification("fraying", "matter"), target,
                  "directed_scalar", {"property":"integrity", "direction":"reduce", "value":value},
                  Factors(range="visible"), base)
    delta = fraying.plan(db, imago, player=True)
    require(delta["cost"] == g["reduction"])
    token = digest([actor, target, grant, request, base, dict(g), delta])
    if hold:
        require(hold["plan_digest"] == token and hold["amount"] == g["price"])
    else:
        require(action == "reserve")
        require(db.execute("""INSERT INTO magic_reservation(grant_id,request,base,plan_digest,amount)
            SELECT ?,?,?,?,? FROM magic_available WHERE pattern_id=? AND available>=?""",
            (*key, base, token, g["price"], g["payer"], g["price"])).rowcount == 1)
    if action == "reserve":
        return {"status":"reserved", "price":g["price"], "reduction":g["reduction"]}
    require(action == "confirm" and hold is not None)
    ops = [{"op":"set","id":target,"arcanum":"matter","property":"integrity",
            "value":property_value("known", value, "imago.proposal")}]
    expected = expected_state(snapshot(w), imago, {"operations":ops}, base+1)
    event = w._commit_locked("player.magic."+token, actor, base, ops, token)
    if event["duplicate"] or event["revision"] != base+1 or snapshot(w) != expected:
        raise Conflict("invalid cast frame")
    fraying.record(db, base+1, token, delta, g["reduction"])
    require(db.execute("""UPDATE magic_reservation SET settled=? WHERE grant_id=? AND request=?
                          AND settled IS NULL AND cancelled=0""", (base+1, *key)).rowcount == 1)
    return {"status":"committed", "revision":base+1, "charged":g["price"]}
