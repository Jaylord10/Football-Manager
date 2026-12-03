# Overnight 3-4 Dec: the teams change ends at half time

Nothing here is on Jay's PC. It's all on the branch `overnight/2026-12-03-swap-ends`, built on top of what's on the
PC now (main 15fa981).

## What changes when you watch

- The home side attacks **right** in the first half (as always) and **left** in the second half. The away side the
  other way round.
- The second half kicks off with everyone lined up in their own half at the new end, the other team kicking off.
- Extra time: the first period at the ends the match started at, then they change again for the second period.
  (In real football the ends for extra time are decided again before it starts - we keep it simple.)
- A penalty shoot-out stays at one end (the right-hand goal), as it did before.
- Both the 2D and the 3D picture follow it. The dugouts and the managers stay where they are (as in real football).

## How it's done (in plain words)

Before tonight, about 300 spots in the game had "the home side attacks to the right" written into them - where
the goal is, which way is forward, where a corner is taken from, who's offside, which goal a shot is aimed at, and
so on. Now there's one small file (`core/ends.py`) that answers "which way is this team attacking right now?", and
every one of those spots asks it instead. At half time the engine flips the answer.

This is how the real Laws of the Game have it ([Law 8, the FA](https://www.thefa.com/football-rules-governance/lawsandrules/laws/football-11-11/law-8---the-start-and-restart-of-play)):
"for the second half, the teams change ends and attack the opposite goals", and the side that didn't kick off the
first half kicks off the second (the game already did that).

Three small fixes came out of it:
- **Kick-off line-up**: the kicking team's second striker always stood on the same side of the pitch, whichever team
  it was (the defending team's didn't). Now it's his own side for both teams, so the line-up is a true mirror image.
- **After the teams change ends** the engine forgets the shapes it had worked out a moment before (they'd be for
  the wrong end for a fifth of a second).
- **A bug that was already there**: if the half-time whistle went while a ball boy was getting the ball back for a
  goal kick, the "fetched" ball stayed on screen for the whole of the next half, carried about by the keeper, in
  both 2D and 3D (the real ball was fine - you just couldn't see it). The test pictures caught it. Now any kick-off
  clears it.

## How it was tested

1. **The first half hasn't changed.** I played the same match on the old and the new game side by side: every
   player and the ball are in exactly the same place, every frame, right up to the second-half kick-off. (The one
   exception: when the away side kicks off, their second striker now stands on his own side of the ball - see above.)
2. **The mirror test.** If the change is right, a team should make exactly the same choices whichever way it's
   attacking. Jay's 110 decision moments and 38 positioning moments were run normally and then turned round
   (everyone put at the opposite end, attacking the other way):
   - decisions: **108 of 110** both ways (same as before), and every option's score is **identical**, to nine
     decimal places, in all 110 moments;
   - positioning: **38 of 38** both ways, every target the same.
   A whole match turned round also plays out the same, to the millimetre, for the first few seconds - after that
   rounding in the sums makes the two matches drift apart, as any two matches would.
3. **36 full matches** (12 on the old game, 12 on the new, 12 on the new with the teams starting at the opposite
   ends). Per team, per half, averaged:

   | | goals | shots | on target | big chances | passes completed | corners | fouls |
   |---|---|---|---|---|---|---|---|
   | old game (everyone always the same way) | 0.40 | 3.0 | 1.5 | 0.56 | 63 | 1.2 | 0.7 |
   | new game, attacking right | 0.33 | 3.2 | 1.3 | 0.52 | 66 | 1.0 | 0.9 |
   | new game, attacking left | 0.40 | 3.4 | 1.7 | 0.58 | 70 | 1.2 | 0.8 |

   Nobody plays worse attacking left than right - the small differences are the normal ups and downs of 12
   matches. One nice side effect: on the old game the home side had 53-55% of the ball in these test matches (two evenly
   matched average sides), on the new game it's 50-50. Something in the old game slightly favoured the side attacking
   right; now both sides get that end for a half each.
4. **Extra time and penalties**: a cup tie kept level all the way - home attacks right, then left, then right in
   the first period of extra time, left in the second, and the shoot-out runs at one end as before. No problems.

## Checks

- Replay fingerprint: changed, as it should (the second half is now played the other way). New ones written into
  CLAUDE.md: `95014d02207401719f040cb32d1d2a81` (old checklist: `e4bf0ad3a4bdda9796a7aec0ca7c61dd`).
- Every screen draws (only the five that need setting up "fail", as always).
- Two seasons run fine (tables and money sensible).
- A real match-day flow (two match days, both divisions): fine.
- The 3D checks (`broadcast3d/check.py`): all good.

## Pictures

- `swap_ends_2d.jpg` - the 2D view: first-half kick-off and play (home, blue, attacking right), second-half kick-off
  and play (home now attacking left).
- `swap_ends_3d.jpg` - the 3D view, the same four moments (a short test match, so the clock reads oddly).

## What's next

Have a look at the pictures; if you're happy, I'll put it on the PC (backing up first, as always).
