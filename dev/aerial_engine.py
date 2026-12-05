"""(5 Dec) usage: python dev/aerial_engine.py <game folder> <seed> <out.json>.  One full match (benchmark teams), seeded: the match stats, and every ball that reached a man (by how high the
pass went - StatsBomb's ground / low / high - and how high it was as it reached him) and what became of it."""
import os, sys, io, contextlib, random, json
eng, seed, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
os.chdir(eng); sys.path.insert(0, eng)
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["FM_MATCH_CONFIG"] = "match_config_benchmark.json"
random.seed(seed)
with contextlib.redirect_stdout(io.StringIO()):
    import gameplay.match_engine as me
    me.RL_ENABLED = False
    e = me.MatchEngine(career=True)
import core.game_objects as go
from config.constants import M_TO_PX
orig_up = go.Ball.update
def up(self, dt, now):
    orig_up(self, dt, now)
    if self.owner is None:
        k = getattr(self, "last_kick_time", None)
        if getattr(self, "_pk_key", None) != k:
            self._pk_key, self._peak = k, self.z
        else:
            self._peak = max(self._peak, self.z)
go.Ball.update = up
rx = []
m = e.mechanics
orig_ft = m.apply_first_touch
def ft(player, ball, opponents, teammates, now, prepared=None):
    z = ball.z / M_TO_PX; pk = getattr(ball, "_peak", 0.0) / M_TO_PX
    meant = ball.intended_target is player
    hd0 = getattr(ball, "last_header", None)
    r = orig_ft(player, ball, opponents, teammates, now, prepared)
    mis = getattr(ball, "_miscontrol", None)
    hd = getattr(ball, "last_header", None)
    if mis is not None and mis["time"] == now and mis["player"] is player: res = "mis"
    elif hd is not None and hd is not hd0 and hd["time"] == now and hd["player"] is player: res = "headed_on"
    elif r: res = "first_time"
    else: res = "kept"
    rx.append({"z": round(z, 2), "peak": round(pk, 2), "meant": meant, "res": res, "t": round(now, 2),
               "pl": (e.team0 + e.team1).index(player)})
    return r
m.apply_first_touch = ft
import gameplay.aerial as aerial
heads = []
for name in ("_header", "header_shot", "_keeper"):
    f0 = getattr(aerial, name)
    def wrap(p, ball, now, *a, _f=f0, _n=name, **k):
        key = getattr(ball, "last_kick_time", None)
        if not heads or heads[-1]["key"] != key or heads[-1]["pl"] != (e.team0 + e.team1).index(p):
            heads.append({"key": key, "pl": (e.team0 + e.team1).index(p), "meant": ball.intended_target is p,
                          "fn": _n, "peak": round(getattr(ball, "_peak", 0.0) / M_TO_PX, 2), "t": round(now, 2)})
        return _f(p, ball, now, *a, **k)
    setattr(aerial, name, wrap)
random.seed(seed); sink = io.StringIO(); n = 0
with contextlib.redirect_stdout(sink):
    while e.match_state != "full_time" and n < 400000:
        e.step(1/60); n += 1
        if n % 600 == 0: sink.seek(0); sink.truncate(0)
r = e.result()
try:
    import gameplay.ball_control as bc; air = dict(getattr(bc, "AIR", {}))
except Exception: air = {}
json.dump({"score": list(e.score), "rows": r["stats"]["rows"], "rx": rx, "heads": heads, "air": air}, open(out, "w"))
print("ok", seed, e.score, len(rx), air)
