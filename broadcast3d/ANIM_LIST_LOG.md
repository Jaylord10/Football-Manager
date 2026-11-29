# The 30-animation list (29-30 Nov) - branch overnight/2026-11-29-animations

Jay's list: Claude Doc "3D animations to work on" (https://claude.ai/artifact/Eb4X7kiTE36u31dzocyZdC).
3D picture only: the match engine's play must not change (dev/replay.py . 1 60 -> 40afd438...; FM_DECIDE=old ->
7a545800...); broadcast3d/check.py all good.  Each item checked with a close-up strip from a recorded match.

## Done
- 1-5 Blocks and deflections.  The recorder marks the frame a ball comes off a man (fr["rc"] = [kind, player]:
  the engine's ball.last_ricochet - block / glance - and a new ball._poke marker from mechanics._knock_loose, which
  doesn't change play).  find_events turns it into "legblock" (a leg slid across into its path, below 0.9 m),
  "bodyblock" (side-on, arms pinned in, chin down - higher), or "poke" (a lunge, the toe just getting there); the
  man who struck it flinches if it hit someone within 7 m of him.  The old "loose ball changes course" kick isn't
  drawn for those any more.  (A ball looping up off the shin is the engine's own: CUT_LOOP.)  Checked: strips of
  a leg block and a toe-poke from a recorded match (15 min: 12 pokes, 2 blocks, 2 glances); pose sheets.
- 6 Ball boy: the recorder notes the goal-kick ball's phase (fr["bb"]); the ball boy behind that goal jogs to
  where the throw comes from (5 s ahead), throws it in with both hands over his head, and walks back.  Checked:
  a strip following him.
- 7-10, 12 Receiving.  The first touch is picked by how the ball arrives (viewer._touch_kind): played forward to
  a man out wide (over 22 m from the middle) - "opentouch", on the half-turn, hips open, taken across him with the
  back foot; played forward to a central man - "backtouch", low, arms out holding the man off, a look over the
  shoulder; otherwise the plain "touch", now cushioned (the inside of the foot gives as it arrives).  A heavy touch
  (the engine's own _touch_clean - recorded as fr["ht"] - and the ball really getting 1.6 m+ away): "heavytouch",
  a lurch after it.  A soft first-time ball straight back where it came from (within 40 deg, under 15 m/s):
  "layoff", a stab with the inside of the foot.  In 15 minutes: 146 touches, 36 on the half-turn, 48 back to
  goal, 10 heavy, 4 lay-offs.  Checked: strips of each.
- 11 Shielding with an arm out: was already there (27 Nov: the arm out on the man's side) - nothing to do.
- 19-22 Keepers.  The recorder notes each save (the engine's ball.last_save: fr["sv"] = [how, keeper]).  A save
  he made on his feet (no dive in the second before) is drawn as what it was: "parry" (both hands out firm,
  pushing it away), "tipover" (up off one foot, knee driven up, fingertips over the bar), "punch" (a parry of a
  ball above 1.6 m that came in from 18 m+ out wide: both fists up and out, knee up), "claim" (a catch above
  1.8 m with someone within 3 m: up off one foot, knee up, hands up behind it, into his chest).  Dives are still
  the dive.  Checked: strips of a parry and a claim from a full recorded match (7 saves: 1 parry, 1 claim);
  pose sheet of all four (no tip-over or punch came up in the match).
- 23 Rushing out at a one-on-one: was already there (the starfish "spread" when he's close, and going down at a
  man's feet, "smother").

## In progress

## Left
13-18 off the ball, 24-30 nice to have.
