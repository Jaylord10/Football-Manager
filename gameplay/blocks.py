"""
gameplay/blocks.py
==================
(28 Nov, Jay: "we need to look at blocking crosses" / "if they can cut it out we need ricochets and deflections")

A cross or pass struck with a defender right on the man: does it hit him?

Real figures (StatsBomb 360 open data - Euro 2020, World Cup 2022, Euro 2024: 166 matches, where every player was
at the moment of the kick; dev notes in the 28 Nov report):

  nearest defender to the crosser    0-1 m   1-2 m   2-3 m   3-4 m   4-5 m   5-7 m   7-10 m
  cross blocked                       55%     41%     28%     20%     13%      8%      2%      (overall 23%)
  pass blocked (ground passes)        5.7%    3.6%    1.5%    0.5%    0.2%    0.1%     0%      (overall 1.2%)

A pass is almost never blocked - players just pass round a man - but a cross with a man stood on the crosser often is.

Before this a cross was only blocked if the man happened to be within half a metre of its path in the first 4 m, so
hardly ever (and a pass never).  Now, as it's struck, we roll the real odds for the nearest defender in front of him
(not behind him - he can't block what he can't get in front of) - and that's his only chance at it.  If it's blocked the ball is struck into him and
comes off him (gameplay/ricochet.py: glances on, comes back, loops up, goes out for a corner or a throw).

All tuning numbers are in the TUNING block.
"""
import math
import random
from pygame.math import Vector2
from config.constants import M_TO_PX, GRAVITY

# ---------------------------------------------------------------------------
# TUNING  (metres)
# ---------------------------------------------------------------------------
CROSS_CURVE = ((0.0, 0.58), (1.0, 0.48), (2.0, 0.34), (3.0, 0.24), (4.0, 0.17), (5.0, 0.11), (7.0, 0.05),
               (10.0, 0.0))     # chance by distance (m) - joined up from the real buckets above
PASS_CURVE = ((0.0, 0.08), (1.0, 0.06), (2.0, 0.03), (3.0, 0.012), (4.0, 0.005), (5.0, 0.001), (7.0, 0.0))
IN_FRONT = 110.0                # degrees either side of where he's kicking it: a man further round is behind him
HIT_Z = (0.3, 1.2)              # m: where on the man it hits him (shin ... chest)
SPREAD = 0.35                   # m: how far off his middle it hits him

STATS = {"cross_tries": 0, "cross_blocked": 0, "pass_tries": 0, "pass_blocked": 0}


def _curve(curve, d):
    if d <= curve[0][0]:
        return curve[0][1]
    for (d0, p0), (d1, p1) in zip(curve, curve[1:]):
        if d < d1:
            return p0 + (p1 - p0) * (d - d0) / (d1 - d0)
    return curve[-1][1]


def chance(kind, d):
    """The real chance a cross ("cross") or pass ("pass") is blocked by a man d metres from the kicker."""
    return _curve(CROSS_CURVE if kind == "cross" else PASS_CURVE, d)


def blocker(kicker, direction, opponents):
    """(the nearest defender in front of him, m away) - or (None, 99)."""
    best, bd = None, 99.0
    if direction.length_squared() < 1e-9:
        return None, 99.0
    for o in opponents or []:
        if o.role == "GK" or not getattr(o, "is_active", True):
            continue
        rel = o.pos - kicker.pos
        d = rel.length() / M_TO_PX
        if d >= bd or d < 1e-6:
            continue
        if abs((direction.angle_to(rel) + 180.0) % 360.0 - 180.0) > IN_FRONT:
            continue
        best, bd = o, d
    return best, bd


def roll(kicker, ball, opponents, now, kind):
    """Just after the kick: is it blocked?  If so the ball is now going into the man (ball.block_by), and
    gameplay/ricochet.py takes it off him when it gets there.  Returns the man, or None."""
    if ball.vel.length_squared() < 1e-9:
        return None
    man, d = blocker(kicker, ball.vel, opponents)
    if man is None:
        return None
    STATS[kind + "_tries"] += 1
    ball.block_rolled = (man, now)                     # (he's had his chance at this one: gameplay/ricochet.py)
    if random.random() >= chance(kind, d):
        return None
    STATS[kind + "_blocked"] += 1
    # Struck into him: the same pace, at a point on his body (he's stepped across it / thrown a leg out)
    side = (man.pos - kicker.pos)
    perp = Vector2(-side.y, side.x).normalize() if side.length_squared() > 1e-9 else Vector2(0, 1)
    aim = man.pos + perp * random.uniform(-SPREAD, SPREAD) * M_TO_PX
    to = aim - kicker.pos
    if to.length_squared() > 1e-9:
        ball.vel = to.normalize() * ball.vel.length()
    # ...at shin-to-chest height when it gets to him
    speed = ball.vel.length() / M_TO_PX
    t = max(0.03, (to.length() / M_TO_PX) / max(speed, 1.0))
    z_hit = random.uniform(*HIT_Z) * M_TO_PX
    ball.vz = ((z_hit - ball.z) + 0.5 * GRAVITY * t * t) / t
    ball.block_by = (man, now)
    return man


def rolled(player, ball):
    """Did we already roll this man's chance of blocking this ball (and it got past him)?"""
    b = getattr(ball, "block_rolled", None)
    return b is not None and b[0] is player and b[1] == getattr(ball, "last_kick_time", None)


def forced(player, ball, now):
    """Is this ball being struck into him (a block we've already rolled)?"""
    b = getattr(ball, "block_by", None)
    return b is not None and b[0] is player and b[1] == getattr(ball, "last_kick_time", None) and now - b[1] < 1.5
