"""
core/ends.py
============
Which end each team is attacking (3 Dec, Jay: "we need the teams to swap sides at half time").

Until now the whole engine assumed the home side (team 0) always attacks to the right (towards x = WIDTH) and the
away side to the left.  Now every part of the game asks here instead, and the answer flips when the teams change
ends: at the second half's kick-off, and again in extra time (extra time starts at the ends the match started at -
the referee tosses again; we keep it simple - and they change at its half time).  A penalty shoot-out stays at one
end.

  attacks_right(team)  True if the team is attacking towards x = WIDTH right now
  sign(team)           +1.0 attacking right, -1.0 attacking left (the x direction of "forwards")
  goal_x(team)         x (px) of the goal the team is ATTACKING
  own_goal_x(team)     x (px) of the goal the team is DEFENDING
  set_swapped(v)       the match engine flips it (False: as at kick-off; True: changed ends)

The frame the AI thinks in (ai/team_shape.to_frame: metres from his own goal, left of him negative) turns with it -
a 180-degree turn, so a left-back is still on his own left.
"""
from config.constants import WIDTH

_swapped = False


def set_swapped(v):
    global _swapped
    _swapped = bool(v)


def swapped():
    return _swapped


def attacks_right(team):
    """Is this team attacking towards x = WIDTH right now? (Home: yes in the first half, no after changing ends.)"""
    return (team == 0) != _swapped


def sign(team):
    return 1.0 if (team == 0) != _swapped else -1.0


def goal_x(team):
    """x (px) of the goal this team is attacking."""
    return float(WIDTH) if (team == 0) != _swapped else 0.0


def own_goal_x(team):
    """x (px) of the goal this team is defending."""
    return 0.0 if (team == 0) != _swapped else float(WIDTH)
