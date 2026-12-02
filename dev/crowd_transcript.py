"""What the crowd would do in a match, and when - to check before making (or after changing) the sounds.
Plays a career match without a screen (at normal speed) with gameplay/crowd.py and the commentary listening, and
writes every crowd sound with its minute and volume, next to the score and the commentary around it.

usage: python dev/crowd_transcript.py <save.json> <out.txt> [seed] [seconds per half] [attendance]"""
import os, sys, io, contextlib, random
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.dirname(HERE)
os.chdir(W); sys.path.insert(0, W)
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
save, out = sys.argv[1], sys.argv[2]
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 5
half = float(sys.argv[4]) if len(sys.argv) > 4 else 600.0
att = int(sys.argv[5]) if len(sys.argv) > 5 else 30000
from career import league, matches
league.save = lambda *a, **k: None
c = league.load(save)
home, away = c["my_club"], next(cl["id"] for cl in c["clubs"] if cl["id"] != c["my_club"] and
                                 cl.get("league") == c["clubs"][c["my_club"]].get("league"))
cfg = matches.write_config(c, home, away, "proto", auto_subs={home: True}, human=None)
os.environ["FM_MATCH_CONFIG"] = cfg
import config.formations as formations
from core.database import PlayerDatabase
formations.db = PlayerDatabase(cfg)
random.seed(seed)
with contextlib.redirect_stdout(io.StringIO()):
    import gameplay.match_engine as me
    me.RL_ENABLED = False; me.HALF_DURATION_REAL = half
    e = me.MatchEngine(career=True)
import gameplay.crowd as crowd
import gameplay.commentary as commentary
cr = crowd.Crowd(e, audio=False, seed=seed, attendance=att, neutral=False)
cm = commentary.Commentary(e, audio=False, seed=seed)
e.crowd = None; e.commentary = None             # (ours are driven here)
e.match_speed = 1
length = lambda text: 0.35 + len(text) / 14.0
n = 0
with contextlib.redirect_stdout(io.StringIO()):
    while e.match_state != "full_time" and n < 4 * half * 60 + 60 * 60 * 5:
        e.step(1 / 60); n += 1
        cr.update(e, 1 / 60); cm.update(e, 1 / 60)
        if n % 2 == 0:
            cr.tick(e, clock=e.time_elapsed); cm.tick(e, clock=e.time_elapsed, length=length)
    for _ in range(60 * 12):                     # (the end)
        e.time_elapsed += 1 / 60
        cr.tick(e, clock=e.time_elapsed); cm.tick(e, clock=e.time_elapsed, length=length)
mix = ", ".join(f"{b} {v:.2f}" for b, v in cr.mix.items() if v > 0)
rows = [(t, m, "CROWD", f"{sid:14s} vol {v:.2f}") for t, m, sid, v in cr.log] + \
       [(t, m, "comm", text) for t, m, voice, text in cm.log if voice == "comm" and len(text) > 14]
rows.sort(key=lambda r: r[0])
lines = [f"{e._team_name(0)} {e.score[0]}-{e.score[1]} {e._team_name(1)}   (crowd {att:,}: away end "
         f"{cr.away:.0%}; the hum: {mix})", ""]
for t, m, who, text in rows:
    lines.append(f"{m:>3}'  {who:6s} {text}")
from collections import Counter
cnt = Counter(sid.rsplit("_", 1)[0] if sid.rsplit("_", 1)[-1].isdigit() else sid for _, _, sid, _ in cr.log)
lines += ["", "Totals: " + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items(), key=lambda x: -x[1]))]
open(out, "w").write("\n".join(lines) + "\n")
print(f"{len(cr.log)} crowd sounds -> {out}")
