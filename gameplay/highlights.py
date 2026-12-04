"""
gameplay/highlights.py
======================
(4 Dec, Jay: "we could do with a faster way of watching the games... the timer minutes just tick by but sort of
goes back to normal speed to show you extended highlights when a chance occurs")

Three ways to watch a match (H in the match changes it, and it's kept for the next one):

  Full match            every second of it, as always
  Extended highlights   every shot (and the move before it), every goal, penalty and booking
  Key moments           goals, big chances, penalties and red cards only

HOW IT WORKS - the match is played a little ahead of what you see.  The engine plays the football exactly as it
always does (nothing here changes a kick of it); it just plays up to AHEAD seconds of it before you're shown it,
and keeps a picture of every moment.  So by the time the picture gets near a chance, the game already knows the
chance is coming - and shows it from the start of the move: from when that side won the ball, but no more than
LEAD_MAX seconds before the shot (the median move in the Premier League is about 15 s from winning the ball to
the shot, half of all shots come within 15 s of it - StatsBomb's open data, 120 Premier League matches of 2015/16,
the numbers worked out when we planned this).  Between the chances - a quiet spell - you see the clock ticking
over quickly and the score.

The commentary and the crowd follow the picture, not the engine: they were already timed to the moment shown
(MatchEngine._shown_t, for the 3D view's half-second lag), so a call about a chance is heard when you see the
chance, and the ones in the quiet spells are skipped.

Things you do (subs, tactics) still happen straight away in the engine - up to AHEAD seconds after the moment
you're looking at.  Half-time and full-time wait for the picture to catch up.
"""
import time
from collections import deque

MODES = ("full", "extended", "key")
LABEL = {"full": "Full match", "extended": "Extended highlights", "key": "Key moments"}

AHEAD = 15.0            # s of football the engine plays ahead of the picture
LEAD_MAX = 12.0         # a chance is shown from the start of its move - but no more than this before the shot...
LEAD_MIN = 4.0          # ...and no less (a corner, a quick break: you see it set up)
TAIL = {"shot": 3.5, "goal": 8.0, "card": 3.5, "penalty": 3.0}   # s shown after it
LEAD = {"card": 5.0, "penalty": 5.0}                             # (the foul: a few seconds before it)
KICKOFF = 4.0           # s of each half's kick-off shown
CHANCE_SPEED = 2        # the speed a chance is shown at (x real time; +/- change it)
QUIET_RATE = 45.0       # s of football per s of watching in a quiet spell (about 3 match minutes a second)
SLACK = 3.0             # (the engine plays this much further still, so the picture's never held up by it)
MAX_AHEAD = 60.0        # the most the engine gets ahead (a window waiting to be shown)
BUDGET = 0.030          # s of real time per drawn frame the engine may spend playing ahead (the quiet spells
                        #  go as fast as the computer can play the match: about 30-60 s of football a second)
PLAYING = ("first_half", "second_half", "et_first", "et_second")


def mode_from(text):
    return text if text in MODES else "full"


class _Ghost:
    """A player as he was at a moment the picture's showing: where he was, which way he faced, whether he had the
    ball - everything else is the man himself (his name, number, team, stamina now)."""
    __slots__ = ("_p", "pos", "facing", "has_ball", "is_active")

    def __init__(self, p, pos, facing, has_ball, is_active):
        self._p, self.pos, self.facing, self.has_ball, self.is_active = p, pos, facing, has_ball, is_active

    def __getattr__(self, name):
        return getattr(self._p, name)


class _GhostBall:
    __slots__ = ("pos", "z", "_b")

    def __init__(self, b, pos, z):
        self._b, self.pos, self.z = b, pos, z

    def __getattr__(self, name):
        return getattr(self._b, name)


def _minute(e):
    """The clock as the score bar shows it: 63, or 45+2 in added time (MatchEngine._build_match_info)."""
    import gameplay.match_engine as me
    if e.match_state in ("first_half", "second_half"):
        over = e.half_elapsed - me.HALF_DURATION_REAL
        if over >= 0:
            return f"{45 if e.match_state == 'first_half' else 90}+{int(over * 45.0 / me.HALF_DURATION_REAL) + 1}"
    return e.match_minute()


HALF_LABEL = {"first_half": "1ST", "second_half": "2ND", "et_first": "ET1", "et_second": "ET2"}


class Snap:
    """The match at one moment (every 1/60 s of football played ahead): enough to draw it."""
    __slots__ = ("t", "score", "state", "minute", "players", "ball", "frame3d")

    def __init__(self, e, frame3d=None):
        from pygame.math import Vector2
        self.t = e.time_elapsed
        self.score = list(e.score)
        self.state = e.match_state
        self.minute = _minute(e)
        b = e.ball
        self.players = [(p, Vector2(p.pos), Vector2(p.facing), b.owner is p, getattr(p, "is_active", True))
                        for p in e.team0 + e.team1]
        self.ball = (Vector2(b.pos), getattr(b, "z", 0.0))
        self.frame3d = frame3d

    def view(self, e):
        """(players, ball) to draw."""
        ps = [_Ghost(p, pos, fac, hb, act) for p, pos, fac, hb, act in self.players]
        return ps, _GhostBall(e.ball, self.ball[0], self.ball[1])


class Highlights:
    def __init__(self, mode="full"):
        self.mode = mode_from(mode)
        self.buf = deque()              # Snaps played but not shown yet
        self.windows = []               # [start, end] of football time to show (merged, in order)
        self.show_t = None              # the moment the picture shows
        self.snap = None                # ...and the Snap for it
        self.quiet = False              # in a quiet spell (just the clock and score)
        self.cut = False                # the next frame for the 3D view starts a new piece (a cut)
        self.note_until = 0.0           # (the "H: ..." banner, real time)
        self._last = None               # what the engine had last step: shots, big chances, score, card
        self._move = {0: 0.0, 1: 0.0}   # when each side last won the ball (the start of its move)
        self._owner_team = None
        self._step = 0
        self.log = []                   # (t, what, team) - the moments it's picked (for the report / tests)

    # ── the choice ──
    def cycle(self, e):
        was = self.mode
        i = MODES.index(self.mode)
        self.mode = MODES[(i + 1) % len(MODES)]
        self.note_until = time.time() + 2.5
        self.set_speed(e, was)
        if self.mode == "full":
            self._drop_ahead(e)

    def set_speed(self, e, was="full"):
        """The chances are shown at CHANCE_SPEED (a 12 s move in 6 s - like TV highlights, nearly as it happened);
        back to the full match, the speed you watch that at.  (+ / - still change it either way.)"""
        if was == "full" and self.mode != "full":
            self.full_speed = getattr(e, "match_speed", 8)
            e.match_speed = CHANCE_SPEED
        elif was != "full" and self.mode == "full":
            e.match_speed = getattr(self, "full_speed", e.match_speed)

    def label(self):
        return LABEL[self.mode]

    # ── is it on? ──
    def engaged(self, e):
        """True while the picture runs behind the engine: a highlights mode and the match being played - or
        the picture still catching up with it (the half-time whistle's been, it hasn't been shown yet)."""
        if self.mode == "full":
            return bool(self.buf)
        return e.match_state in PLAYING or bool(self.buf)

    def behind(self):
        return bool(self.buf)

    # ── each drawn frame ──
    def frame(self, e, real_dt):
        """Play the match on ahead (as far as AHEAD, within BUDGET of real time), move the picture on, and set
        e._view (what _render draws) and e._shown_t (what the commentary and crowd follow)."""
        if self.show_t is None:
            self.show_t = e.time_elapsed
            self.snap = Snap(e)
        if e.match_state in PLAYING and e.match_state != getattr(self, "_half", None):
            self._half = e.match_state                  # (each half's kick-off is shown - the 3D view starts
            t = max(self.show_t, e.time_elapsed)        #  its picture of each half there too)
            self.windows.append([t, t + KICKOFF])
            self.windows.sort()
        holding = e._3d_on() and e.live3d.holding()     # (the 3D view's showing a goal again: wait for it)
        self._play_ahead(e)
        if not holding:
            self._move_on(e, real_dt)
        e._view = self.snap
        e._shown_t = self.show_t if not e._3d_on() else getattr(e, "_shown_t", self.show_t)
        if self.quiet:
            self._skip_calls(e)

    def _play_ahead(self, e):
        t0 = time.perf_counter()
        while (e.match_state in PLAYING and self.mode != "full"
               and e.time_elapsed - self.show_t < max(AHEAD + SLACK, self._want_ahead())
               and e.time_elapsed - self.show_t < MAX_AHEAD
               and time.perf_counter() - t0 < BUDGET):
            e.step(1.0 / 60.0)
            self._step += 1
            fr = None
            if e._3d_on() and self._step % 2 == 0:
                import broadcast3d.live as live
                fr = live.frame_from_engine(e)
            self.buf.append(Snap(e, fr))
            self._spot(e)
            if e.match_state not in PLAYING:
                break

    def _want_ahead(self):
        """How far ahead the engine should be: AHEAD - or to the end of a window that's being shown (so a
        window's never cut short)."""
        for a, b in self.windows:
            if a <= self.show_t <= b:
                return b - self.show_t + 1.0
        return 0.0

    def _in_window(self, t):
        return any(a <= t <= b for a, b in self.windows)

    def _next_window(self, t):
        nxt = [a for a, b in self.windows if a > t]
        return min(nxt) if nxt else None

    def _move_on(self, e, real_dt):
        if not self.buf:
            self.quiet = False
            return
        last_t = self.buf[-1].t
        engine_done = e.match_state not in PLAYING or self.mode == "full"
        if self.mode == "full" or self._in_window(self.show_t):
            # (a chance: the football at the watching speed, like the full match - the 3D view gets every frame)
            steps = max(1, int(getattr(e, "match_speed", 8)))
            target = min(last_t, self.show_t + steps / 60.0)
            if not engine_done and self.mode != "full":
                nxt_end = max((b for a, b in self.windows if a <= self.show_t <= b), default=self.show_t)
                target = min(target, max(self.show_t, min(nxt_end + 1e-6, last_t)))
            self.quiet = False
            self._advance(e, target, push3d=True)
            if not self._in_window(self.show_t) and self.mode != "full":
                self.quiet = True                       # (it's over: the clock again)
        else:
            # (a quiet spell: the clock ticks over to the next chance - never closer to the engine than AHEAD,
            #  so a chance coming is always known before the picture gets there)
            nxt = self._next_window(self.show_t)
            limit = last_t if engine_done else max(self.show_t, e.time_elapsed - AHEAD)
            target = min(self.show_t + QUIET_RATE * max(real_dt, 1.0 / 60.0), limit)
            if nxt is not None:
                target = min(target, nxt)
            self.quiet = not (nxt is not None and target >= nxt)
            self._advance(e, target, push3d=False)
            if not self.quiet:
                self.cut = True

    def _advance(self, e, target, push3d):
        while self.buf and self.buf[0].t <= target + 1e-9:
            s = self.buf.popleft()
            self.snap = s
            if push3d and s.frame3d is not None and e._3d_on():
                if self.cut:
                    s.frame3d["cut"] = 1
                    self.cut = False
                e.live3d.push_frame(s.frame3d, e)
        self.show_t = max(self.show_t, target) if self.buf else (self.snap.t if self.snap else target)

    def _skip_calls(self, e):
        """A quiet spell: the commentary and the crowd's reactions for it aren't heard (they're for what you don't
        see) - anything queued for before the picture's moment goes."""
        for who in (getattr(e, "commentary", None), getattr(e, "crowd", None)):
            if who is not None and getattr(who, "queue", None):
                who.queue = [q for q in who.queue if q["t"] > self.show_t + 1.0]   # (and the next moment's: the
                #  picture jumps on before they'd be heard)

    def _drop_ahead(self, e):
        """Back to the full match: the picture jumps to where the engine is (what's been played ahead is shown
        no more - a few seconds at most)."""
        self.buf.clear()
        self.windows = []
        self.show_t = None                  # (picked up afresh if a highlights mode's chosen again)
        self._last = None
        self.snap = None
        self.quiet = False
        e._view = None

    # ── picking the moments ──
    def _spot(self, e):
        """After each step played ahead: has something worth showing happened?  (A shot - and whether it was a
        big chance - a goal, a penalty given, a card.)"""
        st = e.stats
        cd = e._card_display
        now = (list(st.shots), list(st.big), list(e.score),
               (cd.get("type"), cd.get("name"), cd.get("at")) if cd else None,
               getattr(e.ball, "restart_type", None) if getattr(e.ball, "is_dead", False) else None)
        o = e.ball.owner
        if o is not None and o.team != self._owner_team:
            self._owner_team = o.team
            self._move[o.team] = e.time_elapsed          # (won the ball: the start of a move)
        if self._last is None:
            self._last = now
            return
        shots0, big0, score0, card0, restart0 = self._last
        shots1, big1, score1, card1, restart1 = now
        t = e.time_elapsed
        for team in (0, 1):
            if score1[team] > score0[team]:
                self._add(t, "goal", team)
            elif shots1[team] > shots0[team]:
                big = big1[team] > big0[team]
                if self.mode == "extended" or big:
                    self._add(t, "shot", team, big=big)
        if card1 is not None and card1 != card0:
            kind = (e._card_display or {}).get("type", "yellow")
            if kind == "red" or self.mode == "extended":
                self._add(t, "card", None, kind=kind)
        if restart1 == "penalty" and restart0 != "penalty":
            self._add(t, "penalty", None)
        self._last = now

    def _add(self, t, what, team, **kw):
        if what in ("shot", "goal") and team is not None:
            lead = min(LEAD_MAX, max(LEAD_MIN, t - self._move.get(team, t)))
        else:
            lead = LEAD.get(what, LEAD_MIN)
        a, b = t - lead, t + TAIL.get(what, 3.0)
        self.log.append((round(t, 1), what, team, kw))
        self.windows.append([a, b])
        self.windows.sort()
        merged = []
        for w in self.windows:                              # (overlapping or close ones: one piece)
            if merged and w[0] <= merged[-1][1] + 2.0:
                merged[-1][1] = max(merged[-1][1], w[1])
            else:
                merged.append(list(w))
        self.windows = [w for w in merged if w[1] >= (self.show_t or 0.0) - 30.0]
