"""Jay's positioning moments as tests (29 Nov): rebuild each moment he judged (data/decide/jay_positions.json - the
full state: everyone's spot, speed, the ball and who has it), let the team on the ball work out where everyone goes
(ai/movement.py's possession movement -> ai/team_shape.py, then ai/attack_box.py), and check each of Jay's notes.

Each note is a rule on one player's target, in the attacking team's frame (a = m up the pitch from our goal,
l = across, our left negative):
  {"who": "LCM", "a": [lo, hi]}        his target's a between lo and hi (either can be null)
  {"who": "LCM", "l": [lo, hi]}        ...its l
  {"who": "LCM", "abs_l": [lo, hi]}    ...how far from the middle
  {"who": "RCM", "apart_from": "LCM", "min": 8}       their targets at least this far apart
  {"who": "RCM", "move": [lo, hi]}     how far he goes from where he is (hold = a small number)
  {"who": "RM", "forward_more_than_wide": true}       he heads more up the pitch than out to the touchline
  {"who": "ST2", "no_cross_ahead": true}              doesn't cut across in front of the man on the ball
  {"who": "ST2", "straight": 5}                       goes forward, no more than this across
usage: python dev/position_tests.py <engine_dir> [out.json] [moment ...]
"""
import os, sys, io, contextlib, json, math, random

eng = sys.argv[1]
out_path = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2].endswith(".json") else None
only = [x for x in sys.argv[2:] if not x.endswith(".json")]
os.chdir(eng); sys.path.insert(0, eng)
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ.setdefault("FM_MATCH_CONFIG", "match_config_benchmark.json")
from pygame.math import Vector2
with contextlib.redirect_stdout(io.StringIO()):
    import gameplay.match_engine as me
    import ai.team_shape as team_shape
    import ai.movement as movement
    import ai.attack_box as attack_box
    from ai.team_shape import to_frame
    from config.constants import M_TO_PX
    me.RL_ENABLED = False
    random.seed(1)
    e = me.MatchEngine(career=True)
import core.ends as ends
from config.constants import WIDTH, HEIGHT
MIRROR = os.environ.get("FM_MIRROR") == "1"     # (3 Dec: every moment turned round, the teams at the other ends)
ends.set_swapped(MIRROR)


def _m(x, y, vec=False):
    """A spot (or a speed / facing, vec=True) as it'd be with the teams at the other ends (turned 180 degrees)."""
    if not MIRROR:
        return Vector2(x, y)
    return Vector2(-x, -y) if vec else Vector2(WIDTH - x, HEIGHT - y)


def label(p):
    return getattr(p, "slot", None) or p.role


def rebuild(w):
    """Put the fresh match into this moment's state."""
    by = {(p.team, label(p)): p for p in e.team0 + e.team1}
    for q in w["players"]:
        p = by.get((q["team"], q["slot"]))
        if p is None:
            continue
        p.pos = _m(q["x"], q["y"]); p.vel = _m(q["vx"], q["vy"], True)
        if q.get("fx") is not None:
            p.facing = _m(q["fx"], q["fy"], True)
        p.has_ball = False
        p._planned_run = None
        p._next_pos_update = 0.0
        p.target = Vector2(p.pos)
        p.is_active = True
    b = e.ball
    b.pos = _m(w["ball"]["x"], w["ball"]["y"]); b.vel = _m(w["ball"]["vx"], w["ball"]["vy"], True)
    b.z, b.vz, b.is_dead, b.restart_type = 0.0, 0.0, False, None
    car = by[(w["carrier"]["team"], w["carrier"]["slot"])]
    b.owner = car; car.has_ball = True
    team_shape._cache.clear()
    return car


def targets(w):
    car = rebuild(w)
    tid = car.team
    team = e.team0 if tid == 0 else e.team1
    opps = e.team1 if tid == 0 else e.team0
    now = w["t"]
    random.seed(7)
    with contextlib.redirect_stdout(io.StringIO()):
        movement.handle_possession_movement(team, opps, e.ball, car, now)
        attack_box.update({}, team, opps, e.ball)
    res = {}
    for p in team:
        if p is car or p.role == "GK":
            continue
        a, l = to_frame(tid, p.pos); ta, tl = to_frame(tid, p.target)
        res[label(p)] = dict(a=a, l=l, ta=ta, tl=tl, why=getattr(p, "pos_reason", ""),
                             fb_height=team_shape.settings(p).get("fb_height", 0))
    ca, cl = to_frame(tid, car.pos)
    # (the same moment for dev/position_pic.py, with where everyone's heading now)
    import ai.scoreboard as sb
    import ai.spot_value as spot_value
    opp_xy = [to_frame(tid, o.pos) for o in opps if o.role != "GK"]
    near_c = min((math.hypot(a - ca, l - cl) for a, l in opp_xy), default=99)
    pressed = near_c < sb.PRESSED_M
    mates = []
    for k, v in res.items():
        near = min((math.hypot(oa - v["a"], ol - v["l"]) for oa, ol in opp_xy), default=99)
        L = math.hypot(v["a"] - ca, v["l"] - cl)
        lane, t = spot_value.lane_and_time(v["a"], v["l"], ca, cl, opp_xy, L)
        mates.append(dict(role=k, a=v["a"], l=v["l"], ta=v["ta"], tl=v["tl"], state="support", gk=False,
                          why=v["why"], marker=near, dist=L, p=sb.pass_odds(L, lane, t, pressed), ahead=v["a"] - ca))
    gk = next(p for p in team if p.role == "GK")
    ga, gl = to_frame(tid, gk.pos)
    mates.append(dict(role="GK", a=ga, l=gl, ta=ga, tl=gl, state="guard", gk=True, why="keeper", marker=99, dist=99,
                      p=0, ahead=-99))
    theirs = []
    for o in opps:
        oa, ol = to_frame(tid, o.pos)
        theirs.append(dict(role=label(o), a=oa, l=ol, ta=oa, tl=ol, state="", gk=o.role == "GK"))
    res["_pic"] = dict(t=now, team=tid, carrier=label(car), a=ca, l=cl, pressed=pressed, near_carrier=near_c,
                       mates=mates, opps=theirs)
    return res, (ca, cl)


def check(rule, res, car):
    who = res.get(rule["who"]) if rule["who"] != "_pic" else None
    if who is None:
        return None, "not on the pitch"
    ta, tl = who["ta"], who["tl"]
    if rule.get("unless_attacking_fb") and who.get("fb_height", 0) >= 14:
        return True, f"attacking full-back (fb_height {who['fb_height']:.0f}) - stays wide"
    def rng(v, lohi):
        lo, hi = lohi
        return (lo is None or v >= lo) and (hi is None or v <= hi)
    if "a" in rule:
        return rng(ta, rule["a"]), f"a {ta:.1f}"
    if "l" in rule:
        return rng(tl, rule["l"]), f"l {tl:.1f}"
    if "abs_l" in rule:
        return rng(abs(tl), rule["abs_l"]), f"|l| {abs(tl):.1f}"
    if "apart_from" in rule:
        o = res[rule["apart_from"]]
        d = math.hypot(ta - o["ta"], tl - o["tl"])
        return d >= rule["min"], f"{d:.1f} m apart"
    if "move" in rule:
        d = math.hypot(ta - who["a"], tl - who["l"])
        return rng(d, rule["move"]), f"moves {d:.1f} m"
    if rule.get("forward_more_than_wide"):
        da, dl = ta - who["a"], abs(tl) - abs(who["l"])
        return da > dl, f"forward {da:.1f} m, wider {dl:.1f} m"
    if "straight" in rule:
        dl = abs(tl - who["l"])
        return dl <= rule["straight"] and ta > who["a"], f"forward {ta - who['a']:.1f} m, across {dl:.1f} m"
    if "why_has" in rule:
        return rule["why_has"] in (who["why"] or ""), who["why"]
    if "not_ahead_of" in rule:
        o = res[rule["not_ahead_of"]]
        return ta <= o["ta"] + rule["by"], f"a {ta:.1f} vs {rule['not_ahead_of']} {o['ta']:.1f}"
    if rule.get("no_cross_ahead"):
        # he mustn't go from one side of the man on the ball to the other, in front of him
        ca, cl = car
        crosses = (who["l"] - cl) * (tl - cl) < 0 and ta > ca - 2
        return not crosses, f"from l {who['l']:.1f} to {tl:.1f} (ball at {cl:.1f})"
    return None, "unknown rule"


data = json.load(open(os.path.join(eng, "data", "decide", "jay_positions.json")))
passed = total = 0
log = []
for m in data["moments"]:
    if only and m["id"] not in only:
        continue
    res, car = targets(m["world"])
    print(f"\nmoment {m['id']}:")
    for r in m["rules"]:
        ok, what = check(r, res, car)
        total += 1; passed += bool(ok)
        print(f"   {'ok ' if ok else 'XX '} {r['who']:5s} {r.get('note', '')[:70]:70s} [{what}]  ({res.get(r['who'], {}).get('why', '')})")
    pic = res.pop("_pic")
    log.append(dict(id=m["id"], targets=res, pic=pic))
print(f"\n{passed} of {total} of Jay's positioning notes pass")
if out_path:
    json.dump(log, open(out_path, "w"))
