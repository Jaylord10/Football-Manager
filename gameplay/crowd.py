"""
gameplay/crowd.py
=================
(2 Dec, Jay: "what about crowd noise? is that doable?")

The crowd: a hum all match and reactions to what happens, from sound files made once with ElevenLabs sound effects
(data/crowd/sounds.json says what each one is; dev/make_crowd.py makes them on Jay's PC into data/crowd/audio/).

  - THE HUM: three loops (a small, a medium and a big ground) mixed by the attendance - 45,000 sounds like a full
    house, 6,000 at a Division 1 ground sounds thin, with voices you can pick out.  Louder for a bigger crowd.
  - THE REACTIONS: a roar for a home goal, the away end celebrating (and the rest of the ground going quiet) for an
    away goal, "ooh" for a near miss or a big save, a groan for a sitter missed, applause, boos for a foul on a home
    player, a cheer for a crunching tackle, a rising noise when the home side attacks the box, a chant now and then
    in a quiet spell, the referee's whistle, and the end of the match (a cheer, applause, or boos).
  - HOME AND AWAY: the home fans make most of the noise.  The away end is the real allocation: at least 3,000 seats
    in a ground over 30,000, 10% in a smaller one (the Premier League's rule - ticket-compare.com); at the final
    (the national stadium) it's half and half.
  - It dips when the commentator speaks (like TV), and waits for the 3D picture (half a second behind the match),
    like the commentary.  At fast match speeds only the goals, the whistles and the end are heard.
  - It WATCHES the match and never changes it (its own random numbers), so the football is exactly the same with it
    on or off.  A sound with no file yet is skipped (the transcript still has it: dev/crowd_transcript.py).

MatchEngine: update(engine, dt) every step; tick(engine) every loop (plays the sounds); A turns it on / off;
stop() when the match window closes.
"""
import json
import math
import os
import random
import time

from config.constants import M_TO_PX, WIDTH, HEIGHT

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SOUNDS = os.path.join(ROOT, "data", "crowd", "sounds.json")
AUDIO = os.path.join(ROOT, "data", "crowd", "audio")

CHAN = {"beds": (8, 9, 10), "react": (11, 12), "whistle": 13}   # (the commentary has 6 and 7)
BEDS = (("bed_small", 5000), ("bed_mid", 20000), ("bed_big", 45000))   # (the hum: which ground size each one is)
LEVEL = (3000, 60000, 0.22, 0.60)   # the hum's loudness: from this crowd to this one, from this to this
AWAY = (3000, 0.10)                 # the away end: 3,000 seats, or 10% of a smaller crowd
NEUTRAL = 0.5                       # (the final: half each)
DUCK = (0.65, 0.80, 4.0)            # under the commentator: the hum, the reactions; how fast it eases (per s)
PAUSED = 0.35                       # the hum while the game's paused or a panel's up
HT_LEVEL, FT_FADE = 0.6, 8.0        # the hum at half-time; fading out over this long after the final whistle
DEFLATED = (0.55, 12.0)             # an away goal: the home crowd goes quiet - this much, for this long (s)
AFTER_GOAL = 8.0                    # s after a goal: nothing smaller (no applause for the save just before it)
STALE = 1.5                         # s: a reaction older than this (on the picture) is dropped...
STALE_BIG = 4.0                     # ...a goal or a whistle, this
FAST = 3                            # match speed above this: only goals, whistles and the end
# Reactions: (how loud, the shortest gap between two of the same, s)
REACT = {"goal_home": (1.0, 0.0), "goal_away": (0.9, 0.0), "ooh": (0.85, 4.0), "groan": (0.8, 6.0),
         "applause": (0.6, 8.0), "boo": (0.7, 8.0), "tackle": (0.65, 20.0), "swell": (0.55, 15.0),
         "chant": (0.6, 60.0), "ft_cheer": (0.9, 0.0)}
PRI = {"goal_home": 10, "goal_away": 10, "ft_cheer": 9, "ooh": 6, "groan": 5, "boo": 5, "applause": 4,
       "tackle": 3, "swell": 2, "chant": 1}
BIG = ("goal_home", "goal_away", "ft_cheer")
CLOSE_M = 1.8                       # m outside the post (or over the bar): "ooh"
BIG_SAVE = (12.0, 24.0)             # a save from inside 12 m, or a shot over 24 m/s: "ooh"
BIG_CHANCE_M = 12.0                 # a miss from inside 12 m with nobody close: a groan (the home side)
SWELL_M = 25.0                      # the home side on the ball this close to goal: the noise rises...
SWELL_CHANCE = 0.6                  # ...some of the time
TACKLE_CHANCE = 0.35                # a home player wins it with a tackle: a cheer, some of the time
CHANT = (30.0, 1 / 90.0)            # a chant: after this long with no reaction, about once in this many seconds
SAVE_CLAP = 0.4                     # an ordinary save by the home keeper: applause, some of the time


def have_audio():
    """Are there any crowd sound files yet?"""
    try:
        return any(f.endswith(".mp3") for f in os.listdir(AUDIO))
    except Exception:
        return False


def bed_mix(att):
    """{bed: volume} for a crowd of att: the two nearest ground sizes, by how far between them (on a log scale),
    times the overall loudness."""
    att = max(1000, att)
    lv0, lv1, v0, v1 = LEVEL
    x = (math.log(att) - math.log(lv0)) / (math.log(lv1) - math.log(lv0))
    level = v0 + (v1 - v0) * max(0.0, min(1.0, x))
    mix = {b: 0.0 for b, _ in BEDS}
    if att <= BEDS[0][1]:
        mix[BEDS[0][0]] = 1.0
    elif att >= BEDS[-1][1]:
        mix[BEDS[-1][0]] = 1.0
    else:
        for (b0, n0), (b1, n1) in zip(BEDS, BEDS[1:]):
            if n0 <= att <= n1:
                f = (math.log(att) - math.log(n0)) / (math.log(n1) - math.log(n0))
                mix[b0], mix[b1] = 1.0 - f, f
    return {b: level * w for b, w in mix.items()}, level


def away_share(att, neutral=False):
    if neutral:
        return NEUTRAL
    att = max(1, att)
    return min(AWAY[0], AWAY[1] * att) / att


class Crowd:
    def __init__(self, engine, audio=True, seed=None, attendance=None, neutral=None):
        self.rng = random.Random(seed)          # (its own: the match's random numbers are never touched)
        cfg = json.load(open(SOUNDS))["sounds"]
        self.groups = {}
        for sid in cfg:
            g = sid.rsplit("_", 1)[0] if sid.rsplit("_", 1)[-1].isdigit() else sid
            self.groups.setdefault(g, []).append(sid)
        if attendance is None:
            try:
                attendance = int(os.environ.get("FM_3D_ATTENDANCE", "0") or 0)
            except ValueError:
                attendance = 0
        self.att = attendance if attendance > 0 else 20000
        self.neutral = (os.environ.get("FM_3D_GROUND") == "national") if neutral is None else neutral
        self.away = away_share(self.att, self.neutral)
        self.mix, self.level = bed_mix(self.att)
        self.on = True
        self.audio = audio and self._mixer()
        self.sounds = {}
        self.log = []                           # [(game time, minute, sound, volume)] - everything heard
        self.queue = []                         # {"t", "group", "vol", "pri"}
        self.last = {}                          # group -> game time it was last heard
        self.last_any = 0.0
        self.last_pick = {}
        self.cur = {}                           # reaction channel -> (pri, ends at)
        self.beds_on = False
        self.bed_vol = 0.0                      # (eased)
        self.duck = 1.0
        self.deflated_until = -99.0
        self.goal_until = -99.0
        self.ft_at = None
        self._seen = {"state": None, "score": [0, 0], "shot": None, "save": None, "foul": None, "card": None,
                      "restart": None, "subs": 0, "ko": None}
        self._shot = None
        self._last_live = None
        self._owner = None
        self._swell_owner = None

    # ------------------------------------------------------------------------------------------------------
    def _mixer(self):
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100)
            pygame.mixer.set_num_channels(max(14, pygame.mixer.get_num_channels()))
            self.ch_beds = [pygame.mixer.Channel(i) for i in CHAN["beds"]]
            self.ch_react = [pygame.mixer.Channel(i) for i in CHAN["react"]]
            self.ch_whistle = pygame.mixer.Channel(CHAN["whistle"])
            return True
        except Exception:
            return False

    def _side_vol(self, team):
        """How loud a reaction from this side's fans is: the home end is most of the ground."""
        share = (1.0 - self.away) if team == 0 else self.away
        return 0.35 + 0.65 * math.sqrt(share)

    def _size_vol(self):
        """A smaller crowd reacts more quietly."""
        return 0.6 + 0.4 * (self.level - LEVEL[2]) / (LEVEL[3] - LEVEL[2])

    def _react(self, e, group, team=0, vol=1.0, t=None):
        base, gap = REACT[group]
        now = e.time_elapsed if t is None else t
        if group not in BIG and now < self.goal_until:
            return
        if now - self.last.get(group, -99.0) < gap:
            return
        self.last[group] = now
        self.last_any = now
        v = base * vol * self._size_vol() * (self._side_vol(team) if team is not None else 1.0)
        self.queue.append({"t": now, "group": group, "vol": min(1.0, v), "pri": PRI[group],
                           "min": 90 if e.match_state == "full_time" else e.match_minute()})

    def _whistle(self, e, kind, t=None):
        self.queue.append({"t": e.time_elapsed if t is None else t, "group": "whistle_" + kind, "vol": 0.9,
                           "pri": 11, "min": 90 if e.match_state == "full_time" else e.match_minute()})

    # ------------------------------------------------------------------------------------------------------
    def update(self, e, dt):
        """Every step of the match: anything for the crowd to react to?"""
        b = e.ball
        S = self._seen
        st = e.match_state
        if not b.is_dead:
            self._last_live = (b.pos.y, getattr(b, "z", 0.0))
        home = None if self.neutral else 0           # (the "home" side for the one-sided reactions)

        # The whistles, and the end
        if st != S["state"]:
            S["state"] = st
            if st in ("first_half", "second_half", "et_first", "et_second"):
                S["ko"] = True                                  # (blown as the kick-off's taken)
            elif st in ("halftime", "et_break", "et_halftime"):
                self._whistle(e, "ht")
                self._react(e, "applause", team=None, vol=0.8, t=e.time_elapsed + 1.2)
            elif st == "full_time":
                self._whistle(e, "ft")
                self.ft_at = e.time_elapsed
                self.goal_until = -99.0                         # (a late goal: they still react to the end)
                s0, s1 = e.score
                if self.neutral or s0 > s1:
                    self._react(e, "ft_cheer", team=None if self.neutral else 0, t=e.time_elapsed + 1.5)
                elif s0 < s1:
                    self._react(e, "boo", team=0, vol=1.2, t=e.time_elapsed + 1.5)
                    self._react(e, "ft_cheer", team=1, vol=0.7, t=e.time_elapsed + 1.6)
                else:
                    self._react(e, "applause", team=0, t=e.time_elapsed + 1.5)
        if S["ko"] and not b.is_dead and st in ("first_half", "second_half", "et_first", "et_second"):
            self._whistle(e, "short")
            S["ko"] = None
        live = st in ("first_half", "second_half", "et_first", "et_second")

        # Goals
        if list(e.score) != S["score"]:
            team = 0 if e.score[0] > S["score"][0] else 1
            S["score"] = list(e.score)
            self.goal_until = e.time_elapsed + AFTER_GOAL
            self.queue = [q for q in self.queue if q["pri"] >= 9]      # (the goal's what they react to)
            if self.neutral or team == 0:
                self._react(e, "goal_home", team=None if self.neutral else 0, vol=0.85 if self.neutral else 1.0)
            else:
                self._react(e, "goal_away", team=None)
                self.deflated_until = e.time_elapsed + DEFLATED[1]
            self._shot = None
        if not live:
            return

        # Shots, and how they went
        si = getattr(b, "shot_info", None)
        if si and si.get("shooter") is not None and si.get("time") != S["shot"]:
            S["shot"] = si["time"]
            sh = si["shooter"]
            gx = float(WIDTH) if sh.team == 0 else 0.0
            d = ((sh.pos.x - gx) ** 2 + (sh.pos.y - HEIGHT / 2) ** 2) ** 0.5 / M_TO_PX
            opp = e.team1 if sh.team == 0 else e.team0
            free = all((o.pos - sh.pos).length() > 2.0 * M_TO_PX for o in opp
                       if o.role != "GK" and getattr(o, "is_active", True))
            self._shot = {"t": si["time"], "team": sh.team, "dist": d, "speed": si.get("speed_ms", 0.0) or 0.0,
                          "big": d < BIG_CHANCE_M and free, "done": False, "type": si.get("type")}
        self._shot_outcome(e)
        sv = getattr(b, "last_save", None)
        if sv and sv.get("time") != S["save"]:
            S["save"] = sv["time"]
            s = self._shot
            if s is not None and not s["done"] and sv.get("time", 0) >= s["t"]:
                s["done"] = True
                big = s["dist"] < BIG_SAVE[0] or s["speed"] > BIG_SAVE[1] or sv.get("type") == "tip"
                if big or s.get("type") == "penalty":
                    self._react(e, "ooh", team=None)
                elif s["team"] == 1 and home == 0 and self.rng.random() < SAVE_CLAP:
                    self._react(e, "applause", team=0, vol=0.7)        # (our keeper: a good, safe stop)

        # Fouls (a home player fouled: boos), cards
        fa = getattr(e, "_foul_display_at", None)
        if fa is not None and fa != S["foul"]:
            S["foul"] = fa
            self._whistle(e, "short")
            fouled = getattr(e, "_fouled_man", None)
            if home == 0 and fouled is not None and getattr(fouled, "team", None) == 0:
                self._react(e, "boo", team=0, t=e.time_elapsed + 0.4)
        cd = getattr(e, "_card_display", None)
        if cd and cd.get("at") != S["card"]:
            S["card"] = cd.get("at")
            who = next((p for p in e.team0 + e.team1 if getattr(p, "name", None) == cd.get("name")), None)
            if home == 0 and who is not None and who.team == 0:
                self._react(e, "boo", team=0, vol=1.1, t=e.time_elapsed + 0.8)   # (at the referee)
            elif home == 0 and who is not None and cd.get("type") in ("red", "second_yellow"):
                self._react(e, "ooh", team=0, t=e.time_elapsed + 0.8)

        # Restarts: whistles, a penalty
        if b.is_dead and getattr(b, "restart_type", None):
            key = (b.restart_type, round(getattr(b, "restart_time", 0.0) or 0.0, 2))
            if key != S["restart"]:
                S["restart"] = key
                if b.restart_type == "offside":
                    self._whistle(e, "short")
                elif b.restart_type == "penalty":
                    taker_team = getattr(b, "restart_team", None)
                    if taker_team is None:
                        fouled = getattr(e, "_fouled_man", None)
                        taker_team = getattr(fouled, "team", None)
                    if home == 0 and taker_team == 0:
                        self._react(e, "swell", team=0, vol=1.4)
                    elif home == 0 and taker_team == 1:
                        self._react(e, "boo", team=0, vol=1.2)

        # Who's got it: a tackle won, the home side attacking the box
        o = b.owner
        if o is not None and o is not self._owner and not b.is_dead:
            prev = self._owner
            if prev is not None and prev.team != o.team and o.role != "GK" and \
                    (o.pos - prev.pos).length() < 2.5 * M_TO_PX and (home is None or o.team == home) and \
                    self.rng.random() < TACKLE_CHANCE:
                self._react(e, "tackle", team=o.team)
        if o is not None:
            self._owner = o
            gx = float(WIDTH) if o.team == 0 else 0.0
            near = ((o.pos.x - gx) ** 2 + (o.pos.y - HEIGHT / 2) ** 2) ** 0.5 / M_TO_PX < SWELL_M
            if near and o is not self._swell_owner and (home is None or o.team == home) and not b.is_dead:
                self._swell_owner = o
                if self.rng.random() < SWELL_CHANCE:
                    self._react(e, "swell", team=o.team, vol=0.8 if home is None else 1.0)
            elif not near:
                self._swell_owner = None

        # Substitutions: applause for a home player going off
        log = getattr(getattr(e, "subs", None), "log", None) or []
        if len(log) > S["subs"]:
            for s in log[S["subs"]:]:
                if home is None or s.get("team") == home:
                    self._react(e, "applause", team=s.get("team", 0), vol=0.8)
            S["subs"] = len(log)

        # A chant in a quiet spell (each step: about one in CHANT[1] seconds)
        if e.time_elapsed - self.last_any > CHANT[0] and self.rng.random() < CHANT[1] * dt:
            self._react(e, "chant", team=0 if home == 0 else None, vol=1.0)

    def _shot_outcome(self, e):
        s = self._shot
        if s is None or s["done"]:
            return
        b = e.ball
        if e.time_elapsed - s["t"] > 4.0:
            s["done"] = True
            return
        if b.is_dead and getattr(b, "restart_type", None) in ("goal_kick", "corner_kick") and \
                getattr(b, "restart_time", 0.0) >= s["t"]:
            s["done"] = True
            y, z = self._last_live if self._last_live is not None else (None, None)
            close = y is not None and abs(y - HEIGHT / 2) < (3.66 + CLOSE_M) * M_TO_PX and \
                (z is None or z < (2.44 + CLOSE_M) * M_TO_PX)
            home_shot = not self.neutral and s["team"] == 0
            if close:
                self._react(e, "ooh", team=None)
            elif s["big"] and home_shot:
                self._react(e, "groan", team=0)
            elif s["big"]:
                self._react(e, "ooh", team=None, vol=0.8)              # (relief: they should have scored)

    # ------------------------------------------------------------------------------------------------------
    def tick(self, e, clock=None):
        """Every loop of the match window: play what's due, set the hum's level.  clock: for the transcript (the
        game time instead of the real clock)."""
        now = time.perf_counter() if clock is None else clock
        shown = getattr(e, "_shown_t", e.time_elapsed) if clock is None else e.time_elapsed
        dt = min(0.2, max(0.0, now - getattr(self, "_last_tick", now)))
        self._last_tick = now
        speed = getattr(e, "match_speed", 1) or 1
        fast = speed > FAST
        self.queue = [q for q in self.queue
                      if shown - q["t"] <= (STALE_BIG if q["pri"] >= 9 else STALE)
                      and not (fast and q["pri"] < 9)]
        ready = sorted([q for q in self.queue if q["t"] <= shown + 0.02], key=lambda q: -q["pri"])
        for q in ready:
            self.queue.remove(q)
            if self.on:
                self._play(q, now)
        self._hum(e, now, dt, shown)

    def _pick(self, group):
        ids = self.groups.get(group, [])
        if not ids:
            return None
        if len(ids) > 1:
            last = self.last_pick.get(group)
            ids = [i for i in ids if i != last] or ids
        sid = self.rng.choice(ids)
        self.last_pick[group] = sid
        return sid

    def _play(self, q, now):
        sid = self._pick(q["group"])
        if sid is None:
            return
        vol = q["vol"]
        self.log.append((round(q["t"], 1), q["min"], sid, round(vol, 2)))
        if not self.audio:
            return
        snd = self._sound(sid)
        if snd is None:
            return
        if q["group"].startswith("whistle"):
            self.ch_whistle.set_volume(vol)
            self.ch_whistle.play(snd)
            return
        # a free reaction channel - or take over the one playing the least important
        ch = next((c for c in self.ch_react if not c.get_busy()), None)
        if ch is None:
            ch = min(self.ch_react, key=lambda c: self.cur.get(id(c), (0, 0, 0))[0])
            if self.cur.get(id(ch), (0, 0, 0))[0] > q["pri"]:
                return
            ch.fadeout(250)
        ch.set_volume(vol * self._react_duck())
        ch.play(snd, fade_ms=120)
        self.cur[id(ch)] = (q["pri"], now + snd.get_length(), vol)

    def _hum(self, e, now, dt, shown):
        """The hum: its loudness for the moment (half-time, paused, after an away goal, under the commentator)."""
        st = e.match_state
        target = 1.0
        if st in ("halftime", "et_break", "et_halftime"):
            target = HT_LEVEL
        if e.paused or getattr(e, "sub_panel", None) is not None or getattr(e, "ht_panel", None) is not None:
            target = min(target, PAUSED)
        if shown < self.deflated_until:
            target *= DEFLATED[0]
        if st == "full_time" and self.ft_at is not None:
            target *= max(0.0, 1.0 - (shown - self.ft_at) / FT_FADE)
        if not self.on:
            target = 0.0
        talking = getattr(getattr(e, "commentary", None), "cur", None) is not None
        want_duck = DUCK[0] if talking else 1.0
        self.duck += (want_duck - self.duck) * min(1.0, dt * DUCK[2])
        self.bed_vol += (target - self.bed_vol) * min(1.0, dt * 1.5)
        if not self.audio:
            return
        if not self.beds_on and self.on and st not in ("pre_match",):
            for ch, (bed, _) in zip(self.ch_beds, BEDS):
                snd = self._sound(bed)
                if snd is not None and self.mix[bed] > 0.01:
                    ch.set_volume(0.0)
                    ch.play(snd, loops=-1)
            self.beds_on = True
        for ch, (bed, _) in zip(self.ch_beds, BEDS):
            ch.set_volume(self.mix[bed] * self.bed_vol * self.duck)
        for ch in self.ch_react:
            c = self.cur.get(id(ch))
            if c is not None and ch.get_busy():
                ch.set_volume((c[2] if self.on else 0.0) * self._react_duck())

    def _react_duck(self):
        """The reactions dip less than the hum under the commentator (DUCK[1] when he's talking, 1 when not)."""
        f = (1.0 - self.duck) / (1.0 - DUCK[0])
        return 1.0 - f * (1.0 - DUCK[1])

    def _sound(self, sid):
        if sid not in self.sounds:
            snd = None
            for ext in (".mp3", ".ogg", ".wav"):
                path = os.path.join(AUDIO, sid + ext)
                if os.path.exists(path):
                    try:
                        import pygame
                        snd = pygame.mixer.Sound(path)
                    except Exception:
                        snd = None
                    break
            self.sounds[sid] = snd
        return self.sounds[sid]

    def toggle(self):
        self.on = not self.on
        if not self.on and self.audio:
            for ch in self.ch_react + [self.ch_whistle]:
                ch.fadeout(300)
            self.queue = []
        return self.on

    def stop(self):
        """The match window's closing: everything off (the hum loops for ever otherwise)."""
        if self.audio:
            for ch in self.ch_beds + self.ch_react + [self.ch_whistle]:
                ch.stop()
        self.beds_on = False
