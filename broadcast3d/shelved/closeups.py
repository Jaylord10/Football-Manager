"""SHELVED (2 Dec 2026, Jay: "the models just dont look quite good enough yet so lets shelve them in a separate
folder until we do something else").

The TV camera's two close-ups on a player.  Nothing imports this file - it's just kept safe here.

To put them back, paste the two pieces into `_viewer_cam_tv` in broadcast3d/viewer.py:

  1. the dead-ball look - after `cel = fr.get("c")` / `r = fr.get("r")`, where `self.r_t` is worked out,
     put `DEAD_BALL_LOOK` (and `DEAD_BALL_TIMER` for the timer itself);
  2. the goal look - straight after it, put `GOAL_LOOK` (and take out the "stay with the scorer" lines viewer.py has
     now, which do the same job at the normal zoom);
  3. in the line that clamps `tx`, put the wide clamp back (`WIDE_CLAMP`) so a scorer by the corner flag is
     reachable;
  4. in the line that eases the field of view, the faster ease is `FASTER_EASE`.

(`cam_tilt` - the camera dropping in on a man, a hand-held drift, the near stand left out of the picture - still
works in viewer.py: it just stays at 0 now.)
"""

# 1. A dead ball: a close look at the taker as he sets it up (from half a second to three), then back out
DEAD_BALL_TIMER = '''
    if r and r[0] != "offside" and 0 <= r[1] < len(fr["p"]) and not cel:
        self.r_t = getattr(self, "r_t", 0.0) + dt
    else:
        self.r_t = 0.0
'''
DEAD_BALL_LOOK = '''
    if 0.5 < self.r_t < 3.0 and to_world(fr["p"][r[1]][0], fr["p"][r[1]][1])[1] > -HY + 10:
        tx, ty = to_world(fr["p"][r[1]][0], fr["p"][r[1]][1])          # (not right under the gantry: the
        fov, tilt = 21.0, 1.0                                           #  dugout roofs are in the way)
'''

# 2. A goal: on to the scorer, closer
GOAL_LOOK = '''
    if cel and 0 <= cel[1] < len(fr["p"]):
        sx_, sy_ = to_world(fr["p"][cel[1]][0], fr["p"][cel[1]][1])
        tx, ty, fov, tilt = sx_, sy_, 17.0, 1.0
'''

# 3. The clamp that let the camera reach a scorer by the corner flag
WIDE_CLAMP = '''
    tx = max(-TV_REACH, min(TV_REACH, tx)) if not cel else max(-(HX - 2.0), min(HX - 2.0, tx))
'''

# 4. The field of view eased in faster for these two looks
FASTER_EASE = '''
    self.cam_fov += (fov - self.cam_fov) * min(1.0, dt * (1.3 if cel or 0.5 < self.r_t < 3.0 else 0.9))
'''
