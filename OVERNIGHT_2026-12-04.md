# Overnight 4-5 Dec: highlights - Full match / Extended / Key moments

Nothing here is on Jay's PC. It's all on the branch `overnight/2026-12-04-highlights`, built on top of what's on the
PC now (main 5cd4fcd).

## What you get

Press **H** in a match to change how you watch it (it's kept for the next match, like 2D / 3D):

- **Full match** - every second, as now.
- **Extended highlights** - every shot, with the move before it, every goal, penalty and booking.
- **Key moments** - goals, big chances, penalties and red cards only.

In the two highlights modes:

- **Between the chances** you see the score and a big clock ticking over quickly (about 3 match minutes a second,
  or as fast as the computer can play the match).
- **When a chance is coming**, the picture cuts to it: from **when that side won the ball**, but no more than
  **12 seconds before the shot** (and never less than 4, so you always see it set up). Then the shot, and a few
  seconds after it - longer after a goal, to see the celebration (and in 3D the goal replay, as now).
- Each half's **kick-off** is shown.
- The chances are shown at **2x** - a 12-second move in 6 seconds (at 8x a move flashed by in a second and a
  half). The + / - keys still change it.
- "KEY MOMENTS" / "EXTENDED HIGHLIGHTS" in the corner while you're watching one.
- **The commentary and the crowd follow the picture**: the call for a shot is heard as you see the shot, the goal
  call with the goal, and nothing is said about what happens in the quiet spells (they're skipped).
- Works in **2D and 3D**.

## How it works (in plain words)

The game plays the match about **15 seconds ahead of what you're watching**, and keeps a picture of every moment.
So by the time the picture gets near a chance, the game already knows it's coming and can show it from the start
of the move. That's the "look-ahead" we picked.

**The football itself isn't changed at all** - the engine plays exactly the same match whichever way you watch
it. I checked: the same match watched as Full, Extended and Key ends with the same score, the same shots, the same
everything, and the replay fingerprint hasn't changed.

Real-world grounding: the 12 seconds comes from the real data we looked at when we planned this (StatsBomb's free
data, 120 Premier League matches of 2015/16): from winning the ball to the shot takes about **15 seconds** in the
middle case, and **half of all shots** come within 15 seconds of the ball being won.

## How long a match takes to watch

The same match (0-1, a goal in the 88th minute), on the test computer:

| | watching time |
|---|---|
| Full match at 8x | 2 min 52 s |
| Extended highlights | 1 min 21 s |
| Key moments | 59 s |

These include about 30 seconds of the clock ticking through the quiet spells. That part depends on how fast the
computer can play the match, so it'll probably be quicker on your PC. This match only had 6 shots, so a match
with more chances takes longer in Extended.

## Things to know

- **Subs and tactics** still happen straight away in the game, which is up to 15 seconds ahead of what you're
  watching. So a sub you make between chances might come on a moment "before" you see it in the picture.
- **Half-time and full-time** wait for the picture to catch up, so the half-time talk doesn't pop up before you've
  seen the end of the half.
- An injury where you pick the sub yourself also waits for the picture.
- Switching back to **Full** jumps the picture to where the game is (at most 15 seconds on).

## Checks

- The match replay fingerprint is unchanged: `95014d02207401719f040cb32d1d2a81`.
- The same match watched in all three modes: identical result and stats.
- Commentary test: in Key moments, 7 lines said, every one during a chance or a kick-off, none in the quiet spells.
  The shot and goal calls came at the exact moment the picture showed them.
- Every screen still draws (only the usual five that need setting up "fail").
- Two seasons run fine.
- A real match-day flow: fine.
- The 3D checks: all good. A full match in Key moments in 3D: works, chances cut to cleanly, goal replays as now.

## Pictures

- `highlights_2d_goal.jpg` - a goal in Key moments, in 2D: the clock ticking on, then the move from the start,
  the shot, it's in, and the celebration.
- `highlights_3d.jpg` - the same in 3D: the quiet clock, chances, the second-half kick-off, a goal's kick-off.

## Ideas for later (not done)

- Corners and free kicks near the box in Extended.
- A summary at full time of the moments you saw.
- Choosing the mode on the match preview screen, as well as with H.

Have a look and a try, and if you're happy I'll put it on the PC (backing up first, as always).
