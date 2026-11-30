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
- 14 A runner on their last line (within 3 m, onside, at speed, his side on the ball) glances along it - his head
  turned to the ball's side - about one second in four (viewer._line_look, through the same head turn as the
  scan).  Fixed on the way: the scan before a first touch only knew the plain "touch" - now any first touch.
- 16 A defender's drop step: his facing swings round 110 deg+ in 0.4 s at 2.5 m/s+ while the other side has it -
  hips open, a big step back and across, shoulders following, and he's off (about 4 a minute in a full match).
- 18 Free and fed up: a pass lost to the other side within 2 s, and the freest team-mate ahead of the ball (nobody
  within 8 m) throws his arms out, palms up, then swipes one down - about half the time.
- 13 Checking run, 15 the flat-out sprint, 17 pointing to organise: were already there (the "cut" when a man at
  speed changes direction 40 deg+; the sprint run cycle with the arms pumping; the centre-back pointing the line up).
  Checked: strips of a drop step and a frustrated free man from a full recorded match.
- 24 Dropping the shoulder: the half of the trickier players who didn't do step-overs now drop a shoulder instead
  (a dip and lean one way, then the weight over the other way).  Checked: pose sheet.
- 28 Helping a fouled team-mate up: the nearest team-mate within 4 m as he's getting up bends over him, a hand
  reaching down, then pulls up.  Checked: a strip from a recorded match.

- 25 A sliced clearance, and 26 a defensive header (30 Nov).  The recorder notes each clearance as the engine made it
  (its own ball.last_clearance - kicked or headed, sliced or clean: fr["cl"] = [sliced, headed, player]; read only).
  A sliced kicked one is "slice": a short hurried backswing, the foot coming across the ball late off the outside of
  the boot, the leg carrying on across him, leaning back and falling away, an arm flung out.  A headed clearance is
  "clearheader": a deeper crouch, a bigger arch and a higher leap (0.46 m, not 0.40), driving up through the ball
  rather than nodding it down; the motion-capture men always use their full jumping header for it (never the
  standing one).  In a full recorded match: 3 clearances - 1 sliced, 2 headed (the engine's own rate; real teams
  make far more - worth a look another day, but that's the match, not the picture).  Checked: strips of the slice
  and a headed clearance at a corner from the recorded match; a pose sheet against the ordinary header and kick.

- 30 Before a kick-off (30 Nov): in the ~3 s wait, standing in his place, the captain and about one in four of each
  side clap their hands together at chest height ("come on, lads" - a new "geeup" loop, two claps a second, a nod
  with each; the old applause clap is left alone).  After a goal, only the side that let it in (they kick off): the
  captain and one in three, to rally.  Not the man taking it.  A real huddle or high-fives can't be done inside the
  engine's kick-off wait (the two men on the ball stand 6.5 m apart and the 3D view mustn't move anyone): it would
  need a little pre-match scene before the first whistle - Jay to decide.  Checked: a strip of the home captain at
  the second-half kick-off (both bodies), hands meeting in the close-ups.

## In progress

## Left (harder, or the match engine doesn't do them yet)
- 27 A diving header: the match engine never heads a ball below 1.3 m, so it would never show.
- 29 A physio running on: a new figure walking on and off; the engine's injuries don't stop play for treatment.
- 30 (the rest) A proper team huddle before the first whistle: a new little scene before kick-off - ask Jay.
