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

## In progress

## Left
7-12 receiving, 19-23 keepers, 13-18 off the ball, 24-30 nice to have.
