"""
ai/spacing.py
=============
(1 Dec, Jay: "two team-mates on top of each other")  The last word on where the team's off-the-ball men go, each
tick: two team-mates heading for spots closer together than APART - both just taking up their place (support /
defend) - are spread apart along the line between them, half each.  In a match, team-mates were stood within
0.8 m of each other for about 48 s - bodies touching - mostly two supporters picking the same spot.  A man
chasing the ball, pressing, marking or making a run isn't moved.
"""
from pygame.math import Vector2
from config.constants import M_TO_PX

APART = 3.0                 # m: team-mates' spots at least this far apart
MOVABLE = ("support", "defend")


def update(team, ball):
    men = [p for p in team if p.role != "GK" and getattr(p, "is_active", True) and p is not ball.owner
           and p.state in MOVABLE and getattr(p, "target", None) is not None]
    gap = APART * M_TO_PX
    for n, a in enumerate(men):
        for b in men[n + 1:]:
            d = a.target - b.target
            L = d.length()
            if L >= gap:
                continue
            if L < 1e-6:                                   # (the very same spot: apart sideways to where they are)
                d = a.pos - b.pos
                L = d.length()
                if L < 1e-6:
                    d, L = Vector2(0, 1), 1.0
                push = d / L * (gap / 2.0)
                mid = Vector2(a.target)
            else:
                push = d / L * ((gap - L) / 2.0)
                mid = None
            if mid is not None:
                a.target = mid + push
                b.target = mid - push
            else:
                a.target = a.target + push
                b.target = b.target - push
