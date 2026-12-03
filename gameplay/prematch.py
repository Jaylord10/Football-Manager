"""
gameplay/prematch.py
====================
(3 Dec, Jay) The build-up before kick-off in a career match, in 2D and 3D, while the 3D view gets ready:

  1. THE WELCOME   - the two badges and names, the ground.  The commentator: "Hello everyone, and welcome to Kiln
                     Lane, where it's Ashvale against Bramhall."
  2. THE HOME XI   - their faces in their positions, numbers and names.  "Let's take a look at the home side."
  3. THE HOME KEY MAN - a big picture of him, his position, age, games and goals.  "The man to watch for Ashvale...
                     Varga."  Then the co-commentator on him (his form, or what kind of player he is).
  4. THE AWAY XI, 5. THE AWAY KEY MAN - the same.
  Then the kick-off - and not before the 3D's ready (the last picture stays up, "Getting the 3D view ready...").
  One team at a time (no flicking between them); not skippable (Jay: "always play it all").

Each picture stays up while it's being talked about (and at least a few seconds); without the commentary (off, or
no sound files yet) each has a fixed time.  What's said is written under the key man too.
career/prematch.py writes what it needs (FM_PREMATCH); it never changes the match.
"""
import json
import math
import os
import time

import pygame

SHOW = {"welcome": (5.0, 40.0), "xi": (7.0, 20.0), "key": (6.0, 30.0)}   # (at least, at most) seconds each
QUIET = {"welcome": 5.0, "xi": 8.0, "key": 9.0}       # each one's time when nothing's said
AFTER = 0.7                                           # s after the last word before the next picture
SHOW_WORDS = False                                    # the co-commentator's words under the man to watch (3 Dec,
                                                      #  Jay: "lets not have the words underneath")

_cache = {}


def _font(size, bold=False):
    key = (size, bold)
    if key not in _cache:
        _cache[key] = pygame.font.SysFont("Arial", size, bold=bold)
    return _cache[key]


def load(engine):
    """The build-up for this match, or None (not a career match, or nothing written)."""
    path = os.environ.get("FM_PREMATCH")
    if not path or not getattr(engine, "career", False) or not os.path.exists(path):
        return None
    try:
        return Prematch(json.load(open(path, encoding="utf-8")))
    except Exception as ex:
        print("[prematch] off:", ex)
        return None


class Prematch:
    def __init__(self, data):
        self.data = data
        self.phases = [("welcome", None), ("xi", 0), ("key", 0), ("xi", 1), ("key", 1)]
        self.i = -1
        self.t0 = 0.0
        self.quiet_from = None
        self.talked = False
        self.caption = None
        self.done = False
        self.log = []                                   # [(phase, team, what's said)] - for the tests

    # ------------------------------------------------------------------------------------------------------
    def update(self, e, now=None):
        """Every loop of the match window before the kick-off: say what goes with each picture, and move on when
        it's been said."""
        if self.done:
            return
        now = time.perf_counter() if now is None else now
        if self.i < 0:
            self._start(e, 0, now)
            return
        kind = self.phases[self.i][0]
        lo, hi = SHOW[kind]
        el = now - self.t0
        c = e.commentary
        speaking = self.talked and c is not None and c.on and (c.cur is not None or c.queue)
        if not self.talked:
            ready = el >= QUIET[kind]
        elif speaking:
            self.quiet_from = None
            ready = False
        else:
            if self.quiet_from is None:
                self.quiet_from = now
            ready = el >= lo and now - self.quiet_from >= AFTER
        if ready or el >= hi:
            if self.i + 1 < len(self.phases):
                self._start(e, self.i + 1, now)
            else:
                self.done = True

    def _start(self, e, i, now):
        self.i, self.t0, self.quiet_from, self.caption = i, now, None, None
        kind, team = self.phases[i]
        c = e.commentary
        talk = c is not None and c.on and c.audio
        from gameplay import commentary as cm
        said = []
        if kind == "welcome":
            g = self.data.get("ground")
            parts = []
            if c is not None:
                parts = c._line("welcome") + ([("comm", "ground_" + cm.slug(g), g + ",")] if g else []) + \
                    c._line("welcome_where") + [("comm",) + c.clubs[0]] + c._line("welcome_v") + \
                    [("comm",) + c.clubs[1]]
            said.append(parts)
            if c is not None:                    # (3 Dec, Jay: the commentators introduce themselves - John
                said.append(c._line("intro_me")) #  Ashcroft and Terry Fairweather)
                said.append(c._line("intro_co"))
        elif kind == "xi":
            if c is not None:
                neutral = self.data.get("neutral")
                said.append(c._line(("lineup_first" if neutral else "lineup_home") if team == 0 else
                                    ("lineup_second" if neutral else "lineup_away")))
        else:
            key = self.data["teams"][team].get("key")
            if key and c is not None:
                p = self._player(e, team, key)
                said.append(c._line("key_intro") + [("comm",) + c.clubs[team]] + (c._name(p) if p else []))
                co = c._line(key["moment"])
                said.append(co)
                if co:
                    self.caption = co[0][2]
        self.talked = talk and any(said)
        for k, parts in enumerate(said):
            if parts:
                self.log.append((kind, team, " ".join(p[2] for p in parts)))
                if talk:
                    c._say(e, c_pri(k, parts), parts, t=e.time_elapsed)

    def _player(self, e, team, key):
        players = e.team0 if team == 0 else e.team1
        for p in players:
            if getattr(p, "slot", None) == key.get("slot") and getattr(p, "name", None) == key.get("name"):
                return p
        return next((p for p in players if getattr(p, "name", None) == key.get("name")), None)

    # ------------------------------------------------------------------------------------------------------
    def draw(self, screen, e, note=None):
        """The picture for now (the pitch area); note: along the bottom ("Getting the 3D view ready...")."""
        W, H = screen.get_size()
        screen.fill((12, 15, 20))
        i = max(0, self.i)
        kind, team = self.phases[i]
        if kind == "welcome":
            self._welcome(screen, e)
        elif kind == "xi":
            self._xi(screen, e, team)
        else:
            self._key(screen, e, team)
        if note:
            dots = "." * (1 + int(pygame.time.get_ticks() / 400) % 3)
            t = _font(20, True).render(note.rstrip(".") + dots, True, (210, 215, 225))
            screen.blit(t, (W // 2 - t.get_width() // 2, H - 30))

    def _kits(self, e):
        """The two kits and badges - the 3D view's choice (broadcast3d/kits.py), in 2D too."""
        import sys
        here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "broadcast3d")
        if here not in sys.path:
            sys.path.insert(0, here)
        from rendering import teamsheet
        return teamsheet._kits(e._team_name(0), e._team_name(1))

    def _welcome(self, screen, e):
        from rendering import teamsheet
        W, H = screen.get_size()
        s0, s1, c0, c1 = self._kits(e)
        g = self.data.get("ground") or ""
        top = _font(max(18, H // 28)).render("WELCOME TO", True, (170, 178, 190))
        screen.blit(top, (W // 2 - top.get_width() // 2, int(H * 0.08)))
        gt = _font(max(30, H // 12), True).render(g.upper(), True, (245, 245, 245))
        screen.blit(gt, (W // 2 - gt.get_width() // 2, int(H * 0.08) + top.get_height() + 6))
        size = int(min(W * 0.26, H * 0.42))
        cy = int(H * 0.56)
        for t, (shirt, crest) in enumerate(((s0, c0), (s1, c1))):
            cx = int(W * (0.27 if t == 0 else 0.73))
            pygame.draw.circle(screen, shirt, (cx, cy), int(size * 0.62))
            pygame.draw.circle(screen, (235, 235, 235), (cx, cy), int(size * 0.62), 3)
            cr = teamsheet._crest(crest, size)
            if cr is not None:
                screen.blit(cr, (cx - cr.get_width() // 2, cy - cr.get_height() // 2))
            else:                                                    # (no badge yet: the club's initials)
                ini = _initials(e._team_name(t))
                it = _font(int(size * (0.42 if len(ini) < 3 else 0.32)), True).render(ini, True,
                                                                                         teamsheet._text_on(shirt))
                screen.blit(it, (cx - it.get_width() // 2, cy - it.get_height() // 2))
            nm = _font(max(22, H // 20), True).render(e._team_name(t).upper(), True, (245, 245, 245))
            screen.blit(nm, (cx - nm.get_width() // 2, cy + int(size * 0.62) + 14))
        v = _font(max(30, H // 10), True).render("v", True, (210, 215, 225))
        screen.blit(v, (W // 2 - v.get_width() // 2, cy - v.get_height() // 2))

    def _band(self, screen, e, team, right):
        """The band along the top: badge, name, and what this is (the formation / "MAN TO WATCH")."""
        from rendering import teamsheet
        W, H = screen.get_size()
        s0, s1, c0, c1 = self._kits(e)
        shirt, crest = (s0, c0) if team == 0 else (s1, c1)
        hb = max(56, H // 9)
        pygame.draw.rect(screen, shirt, (0, 0, W, hb))
        fg = teamsheet._text_on(shirt)
        tx = 18
        cr = teamsheet._crest(crest, hb - 12)
        if cr is not None:
            screen.blit(cr, (14, (hb - cr.get_height()) // 2))
            tx = 28 + cr.get_width()
        t = _font(max(22, hb // 2), True).render(e._team_name(team).upper(), True, fg)
        screen.blit(t, (tx, (hb - t.get_height()) // 2))
        lab = _font(max(16, hb * 2 // 7), True).render(right, True, fg)
        screen.blit(lab, (W - lab.get_width() - 18, (hb - lab.get_height()) // 2))
        return hb, shirt

    def _face(self, team, pid, size):
        path = (self.data["teams"][team].get("faces") or {}).get(str(pid))
        key = ("face", path, size)
        if key not in _cache:
            img = None
            if path and os.path.exists(path):
                try:
                    img = pygame.transform.smoothscale(pygame.image.load(path).convert_alpha(), (size, size))
                except Exception:
                    img = None
            _cache[key] = img
        return _cache[key]

    def _pid(self, team, p):
        lu = self.data["teams"][team].get("lineup") or {}
        x = lu.get(getattr(p, "slot", None) or "")
        if x and x.get("name") == getattr(p, "name", None):
            return x["id"]
        return next((v["id"] for v in lu.values() if v.get("name") == getattr(p, "name", None)), None)

    def _xi(self, screen, e, team):
        from rendering import teamsheet
        W, H = screen.get_size()
        players = (e.team0 if team == 0 else e.team1)[:11]
        form = teamsheet._formation(team)
        hb, shirt = self._band(screen, e, team, ("HOME" if team == 0 and not self.data.get("neutral") else
                                                 "AWAY" if not self.data.get("neutral") else "") +
                               ("   " + form if form else ""))
        # the pitch across the screen: his goal on the left, attacking to the right - a column for each line of
        # the team (keeper, defence, midfield, attack), his left at the top
        pad = 16
        x, y, w, h = pad, hb + pad, W - 2 * pad, H - hb - 2 * pad - 8
        pygame.draw.rect(screen, (30, 86, 42), (x, y, w, h), border_radius=10)
        for k in range(8):                                                    # (mown stripes)
            if k % 2:
                pygame.draw.rect(screen, (34, 94, 46), (x + k * w / 8, y, w / 8, h))
        line = (190, 220, 198)
        pygame.draw.rect(screen, line, (x, y, w, h), 2, border_radius=10)
        bd, bw = w * 0.13, h * 0.6
        pygame.draw.rect(screen, line, (x, y + (h - bw) / 2, bd, bw), 2)              # (his box)
        pygame.draw.arc(screen, line, (x + w - h * 0.18, y + h / 2 - h * 0.18, h * 0.36, h * 0.36),
                        math.pi / 2, 3 * math.pi / 2, 2)                              # (the centre circle's half)
        r = int(min(w / 13, 54))
        while r > 16 and 0.25 * (h - 2.3 * r - 26) < 2 * r + 36:  # (two men in neighbouring lanes never touch:
            r -= 1                                                 #  the face, his name under it, a gap)
        f_num = _font(max(12, int(r * 0.55)), True)
        f_nm = _font(max(12, int(r * 0.42)), True)
        for j, p in enumerate(players):
            depth, lat = teamsheet._shape_spot(p, team)
            d = max(0.0, min(1.0, (depth - 0.04) / 0.86))
            cx = int(x + r * 1.5 + d * (w - 3.4 * r))
            cy = int(y + r * 1.15 + (lat - 0.1) / 0.8 * (h - 2.3 * r - 26))
            pygame.draw.circle(screen, shirt, (cx, cy), r + 3)
            face = self._face(team, self._pid(team, p), 2 * r)
            if face is not None:
                mask = pygame.Surface((2 * r, 2 * r), pygame.SRCALPHA)
                pygame.draw.circle(mask, (255, 255, 255, 255), (r, r), r)
                pic = face.copy()
                pic.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
                screen.blit(pic, (cx - r, cy - r))
            else:
                pygame.draw.circle(screen, (60, 66, 76), (cx, cy), r)
            pygame.draw.circle(screen, (240, 240, 240), (cx, cy), r + 3, 2)
            num = getattr(p, "number", None) or (j + 1)
            nb = f_num.render(str(num), True, teamsheet._text_on(shirt))
            bx, by = cx + int(r * 0.95), cy - int(r * 0.5)              # (his number, beside the face)
            pygame.draw.circle(screen, shirt, (bx, by), int(r * 0.42))
            pygame.draw.circle(screen, (240, 240, 240), (bx, by), int(r * 0.42), 2)
            screen.blit(nb, (bx - nb.get_width() // 2, by - nb.get_height() // 2))
            sur = str(getattr(p, "name", "")).split()[-1] if getattr(p, "name", "") else ""
            t = f_nm.render(sur.upper(), True, (250, 250, 250))
            plate = pygame.Surface((t.get_width() + 12, t.get_height() + 4), pygame.SRCALPHA)
            plate.fill((0, 0, 0, 170))
            plate.blit(t, (6, 2))
            screen.blit(plate, (cx - plate.get_width() // 2, cy + r + 5))

    def _key(self, screen, e, team):
        from rendering import teamsheet
        W, H = screen.get_size()
        key = self.data["teams"][team].get("key") or {}
        hb, shirt = self._band(screen, e, team, "MAN TO WATCH")
        size = int(min(W * 0.32, (H - hb) * 0.62))
        fx, fy = int(W * 0.06), hb + int((H - hb) * 0.1)
        pygame.draw.rect(screen, shirt, (fx - 6, fy - 6, size + 12, size + 12), border_radius=14)
        face = self._face(team, key.get("id"), size)
        if face is not None:
            screen.blit(face, (fx, fy))
        else:
            pygame.draw.rect(screen, (60, 66, 76), (fx, fy, size, size), border_radius=10)
        tx = fx + size + int(W * 0.05)
        ty = fy + 4
        name = key.get("name", "")
        first, last = (name.rsplit(" ", 1) + [""])[:2] if " " in name else ("", name)
        if first:
            t = _font(max(20, H // 22)).render(first.upper(), True, (190, 196, 206))
            screen.blit(t, (tx, ty))
            ty += t.get_height()
        t = _font(max(34, H // 9), True).render(last.upper(), True, (250, 250, 250))
        screen.blit(t, (tx, ty))
        ty += t.get_height() + 10
        num = next((getattr(p, "number", None) or (j + 1) for j, p in enumerate((e.team0 if team == 0 else e.team1)[:11])
                    if getattr(p, "name", None) == name), None)
        bits = [b for b in (f"No. {num}" if num else None, key.get("label"), f"Age {key['age']}" if key.get("age") else None) if b]
        t = _font(max(18, H // 26), True).render("   ·   ".join(bits), True, (250, 215, 80))
        screen.blit(t, (tx, ty))
        ty += t.get_height() + 18
        lines = []
        if key.get("apps"):
            g = key.get("goals", 0)
            lines.append(f"This season: {key['apps']} game{'s' if key['apps'] != 1 else ''}" +
                         (f", {g} goal{'s' if g != 1 else ''}" if g else ""))
        if key.get("goals5", 0) >= 2:
            lines.append(f"{key['goals5']} goals in his last five games")
        if key.get("kind") == "form":
            lines.append("In great form")
        for s in lines:
            t = _font(max(18, H // 28)).render(s, True, (225, 228, 235))
            screen.blit(t, (tx, ty))
            ty += t.get_height() + 8
        if self.caption and SHOW_WORDS:                               # (what the co-commentator says)
            self._caption(screen, self.caption, fy + size + 18)

    def _caption(self, screen, text, y):
        W, H = screen.get_size()
        f = _font(max(17, H // 30))
        words, rows, cur = text.split(), [], ""
        for w_ in words:
            nxt = (cur + " " + w_).strip()
            if f.size("“" + nxt + "”")[0] > W * 0.84 and cur:
                rows.append(cur)
                cur = w_
            else:
                cur = nxt
        rows.append(cur)
        rows[0] = "“" + rows[0]
        rows[-1] = rows[-1] + "”"
        lh = f.get_height() + 4
        y = min(y, H - 40 - lh * len(rows))
        box = pygame.Surface((int(W * 0.88), lh * len(rows) + 16), pygame.SRCALPHA)
        box.fill((0, 0, 0, 150))
        screen.blit(box, (int(W * 0.06), y))
        for k, row in enumerate(rows):
            t = f.render(row, True, (235, 238, 242))
            screen.blit(t, (W // 2 - t.get_width() // 2, y + 8 + k * lh))


def _initials(name):
    """'Westmoor County' -> 'WC', 'Northwick FC' -> 'NFC', 'Real Castellar' -> 'RC'."""
    words = [w for w in name.replace(".", " ").split() if w]
    return "".join(w[0].upper() for w in words[:3]) or "?"


def c_pri(k, parts):
    """The commentator's lines first (the welcome, the line-ups, "the man to watch"), then the co-commentator."""
    from gameplay.commentary import PRI
    return PRI["co"] if parts and parts[0][0] == "co" else PRI["whistle"]
