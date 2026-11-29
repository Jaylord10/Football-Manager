"""Cross lab (29 Nov): a winger by their byline with one man 0-9 m in front of him crosses, again and again (kind
"pass": a midfielder passes instead).  How often is it blocked, and where does the ball end up?  Compare with the real
figures in gameplay/blocks.py (blocked by distance) and gameplay/ricochet.py (after a block: out 49%, theirs 30%,
ours 20%).  LAB_TRACE=1 also records the ball's path.
usage: python dev/cross_lab.py <engine_dir> <seed> <trials> <out.json> [cross|pass]"""
import os, sys, io, contextlib, random, json, math
eng, seed, trials, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
kind = sys.argv[5] if len(sys.argv) > 5 else "cross"
os.chdir(eng); sys.path.insert(0, eng)
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ.setdefault("FM_MATCH_CONFIG", "match_config_benchmark.json")
with contextlib.redirect_stdout(io.StringIO()):
    import gameplay.match_engine as me
    from config.constants import M_TO_PX
    from ai.team_shape import to_world
from pygame.math import Vector2
random.seed(seed)
with contextlib.redirect_stdout(io.StringIO()):
    me.RL_ENABLED = False; me.HALF_DURATION_REAL = 99999
    e = me.MatchEngine(career=True)
sink = io.StringIO()
def step(n=1):
    with contextlib.redirect_stdout(sink):
        for _ in range(n): e.step(1 / 60)
    sink.seek(0); sink.truncate(0)
while e.match_state not in ("first_half", "second_half"): step(30)
step(600)
res = []
for k in range(trials):
    b = e.ball
    b.is_dead = False; b.restart_type = None; b.restart_taker = None
    att = [p for p in e.team0 if p.role != "GK" and getattr(p, "is_active", True)]
    dfn = [p for p in e.team1 if p.role != "GK" and getattr(p, "is_active", True)]
    side = random.choice((-1.0, 1.0))
    ca, cl = random.uniform(92, 104), side * random.uniform(24, 31)
    if kind == "pass":
        ca, cl = random.uniform(35, 75), random.uniform(-25, 25)
    carrier = att[k % len(att)]
    for p in e.team0 + e.team1:
        if p.has_ball: p.has_ball = False
    # the box: 3 of ours, 4 of theirs; the man on him
    d = random.uniform(0.3, 9.0)
    rest_a = [p for p in att if p is not carrier]; random.shuffle(rest_a)
    man = dfn[k % len(dfn)]; rest_d = [p for p in dfn if p is not man]; random.shuffle(rest_d)
    if kind == "cross":
        spots_a = [(99, 3), (101, -4), (94, 0), (85, side * 10)]
        spots_d = [(102, 2), (103, -3), (100, -7), (99, 7), (90, 0)]
    else:
        spots_a = [(ca + 12, cl + 8), (ca + 10, cl - 10), (ca - 8, cl + 12), (ca + 20, cl)]
        spots_d = [(ca + 15, cl + 5), (ca + 18, cl - 6), (ca + 5, cl + 15), (ca + 6, cl - 14), (ca + 25, cl)]
    for p, (a, l) in zip(rest_a, spots_a): p.pos = Vector2(to_world(0, a, l)); p.vel = Vector2(0, 0)
    for p, (a, l) in zip(rest_d, spots_d): p.pos = Vector2(to_world(0, a, l)); p.vel = Vector2(0, 0)
    carrier.pos = Vector2(to_world(0, ca, cl)); carrier.vel = Vector2(0, 0)
    tgt = rest_a[0]
    # the man in front of him: towards where he's crossing / passing (within 60 deg)
    to_t = (tgt.pos - carrier.pos).normalize()
    man.pos = carrier.pos + to_t.rotate(random.uniform(-60, 60)) * d * M_TO_PX; man.vel = Vector2(0, 0)
    b.pos = Vector2(carrier.pos); b.vel = Vector2(0, 0); b.z = 0; b.vz = 0
    b.owner = carrier; carrier.has_ball = True; b.last_toucher = carrier; b.last_toucher_team = 0
    t0 = e.time_elapsed
    with contextlib.redirect_stdout(sink):
        if kind == "cross":
            e.mechanics.execute_cross(carrier, tgt, b, t0, e.team1) if hasattr(e, "mechanics") else None
        else:
            e.mechanics.execute_pass(carrier, tgt, b, t0)
    r = dict(d=math.dist(carrier.pos, man.pos) / M_TO_PX, blocked=False, by=None, after=None)
    if os.environ.get("LAB_TRACE"):
        from ai.team_shape import to_frame
        fr = lambda v: list(to_frame(0, v))
        r["pos"] = {"crosser": fr(carrier.pos), "man": fr(man.pos), "ours": [fr(p.pos) for p in rest_a], "theirs": [fr(p.pos) for p in rest_d]}
        r["trace"] = []
    T = 0
    while T < 8 * 60:
        step(); T += 1
        if "trace" in r and T % 2 == 0: r["trace"].append(list(to_frame(0, b.pos)) + [b.z / M_TO_PX])
        rc = getattr(b, "last_ricochet", None)
        if not r["blocked"] and rc and rc["time"] > t0 and rc["player"].team == 1:
            r["blocked"] = True; r["by"] = rc["kind"]; tb = e.time_elapsed
            continue
        if not r["blocked"] and (b.owner is not None or b.is_dead or e.time_elapsed - t0 > 2.5):
            break
        if r["blocked"]:
            if b.owner is not None:
                r["after"] = "ours" if b.owner.team == 0 else "theirs"; break
            if b.is_dead and b.restart_taker is not None:
                r["after"] = f"out-{b.restart_type}-" + ("ours" if b.restart_taker.team == 0 else "theirs"); break
            if e.time_elapsed - tb > 6: r["after"] = "?"; break
    res.append(r)
    b.is_dead = False; b.restart_type = None; b.restart_taker = None
    step(20)
json.dump(res, open(out, "w"))
print("done", len(res))
