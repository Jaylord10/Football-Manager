"""The build-up before kick-off (gameplay/prematch.py), without a screen or sound: what's said and when (speech timed
from its length, as the commentary transcript does), and a picture of each screen.

usage: python dev/prematch_check.py <save.json> <out folder> [home id] [away id] [venue]"""
import os, sys, io, contextlib, random
HERE = os.path.dirname(os.path.abspath(__file__))
W = os.path.dirname(HERE)
os.chdir(W); sys.path.insert(0, W)
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["FM_MATCH_VIEW"] = "2d"
save, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
import pygame
pygame.init()
pygame.display.set_mode((1280, 800))
from career import league, matches
league.save = lambda *a, **k: None
c = league.load(save)
home = int(sys.argv[3]) if len(sys.argv) > 3 else c["my_club"]
away = int(sys.argv[4]) if len(sys.argv) > 4 else next(cl["id"] for cl in c["clubs"] if cl["id"] != home and
                                                         cl.get("league") == c["clubs"][home].get("league"))
venue = sys.argv[5] if len(sys.argv) > 5 else None
cfg = matches.write_config(c, home, away, "proto", auto_subs={home: True}, human=None)
os.environ["FM_MATCH_CONFIG"] = cfg
import config.formations as formations
from core.database import PlayerDatabase
formations.db = PlayerDatabase(cfg)
matches._prematch_env(c, home, away, venue=venue)
random.seed(1)
with contextlib.redirect_stdout(io.StringIO()):
    import gameplay.match_engine as me
    me.RL_ENABLED = False
    e = me.MatchEngine(career=True)
import gameplay.commentary as commentary
cm = commentary.Commentary(e, audio=False, seed=1)
cm.audio = True                                   # (as if the sound files were there: speech timed by length)
e.commentary = cm
e.crowd = None
pm = e.prematch
print("build-up:", "yes" if pm else "NO", "| ground:", pm.data.get("ground") if pm else None)
length = lambda text: 0.35 + len(text) / 14.0     # (seconds to say it)
t, step, shots, last = 0.0, 1 / 30, [], None
while e._prematch_on() and t < 200:
    cm.tick(e, clock=t, length=length)
    pm.update(e, now=t)
    if pm.i != last and not pm.done:
        last = pm.i
        shots.append((pm.i, t))
    if pm.i >= 0 and (pm.i, "shot") not in shots and t - pm.t0 > 1.2:
        shots.append((pm.i, "shot"))
        e._render(flip=False)
        kind, team = pm.phases[pm.i]
        pygame.image.save(e.window, os.path.join(out, f"{pm.i + 1}_{kind}{'' if team is None else '_' + str(team)}.png"))
    t += step
print(f"done after {t:.1f} s (speech estimated)")
for i, when in [s for s in shots if s[1] != "shot"]:
    kind, team = pm.phases[i]
    print(f"  {when:5.1f} s  {kind}{'' if team is None else ' ' + ('home' if team == 0 else 'away')}")
print("said:")
for tt, m, voice, text in cm.log:
    print(f"  {tt:5.1f}  {voice:4s} {text}")
print("key men:", [(x["key"] or {}).get("name") for x in pm.data["teams"]],
      [(x["key"] or {}).get("kind") for x in pm.data["teams"]], [(x["key"] or {}).get("moment") for x in pm.data["teams"]])
print("faces:", [len(x["faces"]) for x in pm.data["teams"]])
