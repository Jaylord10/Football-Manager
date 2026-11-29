"""Off-the-ball moments (29 Nov, Jay: "we need to work on the off the ball positioning - can we do the snapshots like
the decisions, for positioning?").

Plays a real-engine match and, every few seconds of settled open play, notes where everybody is, where each man is
heading (his target) and what he's doing (his state: support / run / hold / defend / press / mark ...), plus for each
of the passer's team-mates how far his nearest marker is and the chance a pass to him gets there right now
(ai/scoreboard.pass_odds, the same sums the man on the ball uses).

usage: python dev/positions.py <game dir> <seed> <out.json> [seconds per half=600] [gap s=6]
then:  python dev/position_pic.py <out.json> <out dir> [how many=8]
"""
import os, sys, io, contextlib, random, json, math

eng, seed, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
half = float(sys.argv[4]) if len(sys.argv) > 4 else 600.0
gap = float(sys.argv[5]) if len(sys.argv) > 5 else 6.0
os.chdir(eng); sys.path.insert(0, eng)
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ.setdefault("FM_MATCH_CONFIG", "match_config_benchmark.json")
with contextlib.redirect_stdout(io.StringIO()):
    import gameplay.match_engine as me
    from config.constants import M_TO_PX
    from ai.team_shape import to_frame
    import ai.scoreboard as sb
    import ai.spot_value as spot_value

random.seed(seed)
with contextlib.redirect_stdout(io.StringIO()):
    me.RL_ENABLED = False; me.HALF_DURATION_REAL = half
    e = me.MatchEngine(career=True)
random.seed(seed)


def label(p):
    return getattr(p, "slot", None) or p.role


def snap():
    b = e.ball; car = b.owner; tid = car.team
    mates = e.team0 if tid == 0 else e.team1
    opps = e.team1 if tid == 0 else e.team0
    ca, cl = to_frame(tid, car.pos)
    of = [o for o in opps if getattr(o, "is_active", True)]
    opp_xy = [to_frame(tid, o.pos) for o in of if o.role != "GK"]
    near_c = min((math.hypot(a - ca, l - cl) for a, l in opp_xy), default=99)
    pressed = near_c < sb.PRESSED_M
    runs = {}
    for st in getattr(e, "team_states", {}).values() if isinstance(getattr(e, "team_states", None), dict) else []:
        runs.update(st.get("runs", {}))

    def who(p, ours):
        a, l = to_frame(tid, p.pos)
        tg = getattr(p, "target", None)
        ta, tl = to_frame(tid, tg) if tg is not None else (a, l)
        d = dict(role=label(p), a=round(a, 1), l=round(l, 1), ta=round(ta, 1), tl=round(tl, 1),
                 state=getattr(p, "state", "?"), gk=p.role == "GK", why=getattr(p, "pos_reason", None))
        run = getattr(p, "_planned_run", None)
        if run is not None and not run.get("received") and e.time_elapsed - run.get("start", -99) < 6:
            d["run"] = run["kind"]
        if ours and p is not car:
            near = min((math.hypot(oa - a, ol - l) for oa, ol in opp_xy), default=99)
            L = math.hypot(a - ca, l - cl)
            lane, t = spot_value.lane_and_time(a, l, ca, cl, opp_xy, L)
            d.update(marker=round(near, 1), dist=round(L, 1), p=round(sb.pass_odds(L, lane, t, pressed), 2),
                     ahead=round(a - ca, 1))
        return d

    def raw(p):
        run = getattr(p, "_planned_run", None)
        return dict(team=p.team, slot=label(p), x=p.pos.x, y=p.pos.y, vx=p.vel.x, vy=p.vel.y,
                    fx=getattr(p, "facing", None).x if getattr(p, "facing", None) is not None else None,
                    fy=getattr(p, "facing", None).y if getattr(p, "facing", None) is not None else None,
                    state=getattr(p, "state", None),
                    run=None if run is None else dict(kind=run["kind"], tx=run["target"].x, ty=run["target"].y,
                                                      start=run.get("start"), received=run.get("received")))
    world = dict(t=e.time_elapsed, ball=dict(x=b.pos.x, y=b.pos.y, vx=b.vel.x, vy=b.vel.y),
                 carrier=dict(team=car.team, slot=label(car)),
                 players=[raw(p) for p in e.team0 + e.team1 if getattr(p, "is_active", True)])
    return dict(world=world, t=round(e.time_elapsed, 1), team=tid, carrier=label(car), a=round(ca, 1), l=round(cl, 1),
                pressed=pressed, near_carrier=round(near_c, 1),
                score=list(getattr(e, "score", [0, 0])) if hasattr(e, "score") else None,
                mates=[who(p, True) for p in mates if getattr(p, "is_active", True) and p is not car],
                opps=[who(p, False) for p in of])


shots, last, n = [], -99.0, 0
held_since, held_by = None, None
sink = io.StringIO()
with contextlib.redirect_stdout(sink):
    while e.match_state != "full_time" and n < 2_000_000:
        e.step(1 / 60); n += 1
        if n % 600 == 0:
            sink.seek(0); sink.truncate(0)
        b = e.ball; t = e.time_elapsed
        if e.match_state not in ("first_half", "second_half") or b.is_dead or b.owner is None or b.owner.role == "GK":
            held_by = None
            continue
        if b.owner is not held_by:
            held_by, held_since = b.owner, t
        # settled: he's had it a moment, and it's a while since the last one
        if t - held_since >= 0.4 and t - last >= gap and t - getattr(e, "_last_restart_t", -99) > 3:
            shots.append(snap()); last = t
json.dump(shots, open(out, "w"))
print("moments", len(shots))
