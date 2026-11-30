# Overnight 30 Nov -> 1 Dec: dodgy animations from watching a match

Jay (30 Nov): "watch a match and look for any dodgy animations - sliding, the box jostling, the GK movements,
anything at all" ... "let you fix all of those overnight".  Branch `overnight/2026-12-01-animations`, not on the PC.

Watched: a full recorded match (seed 41, Ashvale v Northwick), 3D view frame strips around every tackle, the corner,
the saves, keeper kicks, and anything the recording flagged (a player moving 1 m+ in a frame, spinning 120 deg+ in a
frame, team-mates on top of each other).  Then a second match (seed 43) to check the fixes elsewhere.

| What looked wrong | Why | Fix |
|---|---|---|
| Tackles: arms held out level and straight ("aeroplane") - tackler and the man tackled | our tackle / stumble poses, copied onto the Mixamo men | bent, lower balance arms (gait.py) |
| Slide: an arm flung straight up, ending face down pushing up like a press-up | the pack's slide clip | our own slide (on his hip, arm back, sat up, up again) - SLIDE_MOCAP off; shown to the end of the slide |
| Keeper stood upright as the ball went past, then lay down | the engine went from getting set straight to getting up (no flight) | viewer: he dives from getting set if he's getting up within 0.3 s - at full stretch as it arrives |
| Every hard strike / standing pass: the boot swung through ~5 frames after the ball had gone | the clips' contact frames were off | MOMENT_FIX: strike 12 -> 17, standing kick 5 -> 10 (checked frame by frame) |
| Keeper skipped a metre back after a goal kick | engine places him 1.3 m behind the ball as he kicks; the view caught up in 0.2 s | eases back at walking pace (TAIL_PACE) |
| Corner: camera on empty grass, the box squeezed in a corner | the corner camera checked for "corner", the engine says "corner_kick" - it never came on | fixed, and framed on the goal and six-yard box |
| Corner: men in the box stood still, 1-2.5 m off each other | zonal spots, still | markers drawn touch-tight on their man (CORNER_TIGHT), jostling pose |
| Two team-mates on top of each other | several team-mates went for the same loose ball; supporters ran through each other | engine: only the nearest goes for a loose ball; spots 3 m apart (ai/spacing.py); a team-mate within 1.5 m, he eases away (MATE_ROOM) - touching 12 s -> 4 s a half-length test |

Tested: 3D check, every screen, two seasons, a full match day, Jay's 38 positioning notes (all pass).  Both replay
fingerprints change (the team-mate spacing is in the engine).

Noticed, not changed: only one corner in two full matches (real Premier League: about 10 a match).
