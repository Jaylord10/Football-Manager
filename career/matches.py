"""
career/matches.py
=================
Playing the league's matches with the real match engine.

  - YOUR MATCH is watched in the game window as normal (or played in the
    background if you choose to skip it).
  - THE OTHER MATCHES each run in their own background process, at the
    same time, on the computer's other cores - the full engine, every
    match, just without drawing it.  They start when you kick off, so
    they're usually done by the time you've watched yours.

Each match gets a small match_config file (in saves/configs/) pointing at the
two clubs' squad files, roles and tactics, exactly like match_config.json.
"""

import json
import multiprocessing as mp
import os
import sys
import time

from career import clubs as clubs_mod

CONFIG_DIR = os.path.join("saves", "configs")
SQUAD_DIR = os.path.join("saves", "squads")
HALF_SECONDS = float(os.environ.get("FM_CAREER_HALF", "2700"))   # 45-minute halves (tests can shorten it)


def write_config(career, home_id, away_id, tag, auto_subs=None, human=None, extra=None, friendly=False, on=None,
                 knockout=None):
    """A match_config file for this fixture; returns its path.
    auto_subs: {club id: False} for a club whose manager makes his own changes
    (you, watching) - everyone else's are made by the AI / your assistant.
    extra: {club id: club} for clubs not in your league (a friendly's opponents);
    friendly: lots of substitutes, no half-time team talk table (career/friendlies.py).
    knockout: this match decides a knockout tie - {"agg": [home, away]} from earlier legs; level at the end, the
    engine plays extra time and penalties (gameplay/shootout.py)."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    clubs = career["clubs"]
    extra = extra or {}

    from career import availability, league
    date = on or (career.get("date") if friendly else (league.match_date(career) or career.get("date")))

    def team(cid, side):
        c = extra[cid] if cid in extra else clubs[cid]
        c["_vs"] = away_id if cid == home_id else home_id         # (a loanee can't face his parent club)
        out = availability.unavailable_ids(c, date) if date else set()   # injured / suspended
        path = clubs_mod.write_squad_csv(c, SQUAD_DIR, out)
        t = {"id": side, "name": c["name"], "file": path.replace("\\", "/"),
             "primary_color": c["colour"], "roles": c["roles"], "tactics": c["tactics"],
             "instructions": c.get("instructions", {})}
        t["formation"] = clubs_mod.formation_of(c)     # its spots (config/slots.py)
        t.update(clubs_mod.match_squad(c, out))       # bench, ids (gameplay/substitutions.py)
        t["auto_subs"] = (auto_subs or {}).get(cid, True)
        t["human"] = cid == human                     # you, watching: the S panel
        t["friendly"] = bool(friendly)
        if cid == career.get("my_club") and not friendly:   # the half-time team talk (career/teamtalk.py)
            from career import teamtalk
            t["ht_talk"] = teamtalk.half_table(career, c, cid == home_id, t_opp(cid))
        return t

    def t_opp(cid):
        return away_id if cid == home_id else home_id

    name = lambda i: (extra[i] if i in extra else clubs[i])["name"]
    cfg = {"match_name": f"{name(home_id)} v {name(away_id)}",
           "home_team": team(home_id, 0), "away_team": team(away_id, 1)}
    if knockout:
        cfg["knockout"] = knockout
    path = os.path.join(CONFIG_DIR, f"{tag}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=1)
    return path


# ---------------------------------------------------------------------------
# Background matches
# ---------------------------------------------------------------------------
def _worker(config_path, half_seconds, queue, tag, workdir):
    """Runs in its own process: play one match headless, put the result on the queue."""
    try:
        os.chdir(workdir)
        if workdir not in sys.path:
            sys.path.insert(0, workdir)
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        os.environ["FM_MATCH_CONFIG"] = config_path
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            import gameplay.match_engine as me
            me.RL_ENABLED = False
            me.HALF_DURATION_REAL = half_seconds
            engine = me.MatchEngine(career=True)
        dt = 1.0 / 60.0
        limit = int((half_seconds * 2 + 600) / dt)
        sink = io.StringIO()
        with contextlib.redirect_stdout(sink):
            for i in range(limit):
                if engine.match_state == "full_time":
                    break
                engine.step(dt)
                if i % 3600 == 0:
                    queue.put(("progress", tag, engine.match_minute()))
                    sink.seek(0); sink.truncate(0)
        queue.put(("done", tag, engine.result()))
    except Exception as e:                                  # report it rather than hang the matchday
        import traceback
        queue.put(("error", tag, f"{e}\n{traceback.format_exc()}"))


class BackgroundMatches:
    """Plays a list of fixtures in background processes, a few at a time."""

    def __init__(self, career, fixtures, matchday):
        self.matchday = matchday
        self.ctx = mp.get_context("spawn")       # same on Windows and everywhere else
        self.queue = self.ctx.Queue()
        self.pending = []
        self.running = {}
        self.results = {}
        self.minutes = {}
        self.errors = {}
        cores = os.cpu_count() or 2
        self.max_parallel = max(1, min(len(fixtures), cores - 1 if cores > 2 else cores))
        for home, away in fixtures:
            tag = f"md{matchday}_{home}_{away}"
            cfg = write_config(career, home, away, tag)
            self.pending.append((tag, home, away, cfg))
        self.fixtures = {tag: (home, away) for tag, home, away, _ in self.pending}
        self.started = time.time()
        self._fill()

    def _fill(self):
        while self.pending and len(self.running) < self.max_parallel:
            tag, home, away, cfg = self.pending.pop(0)
            p = self.ctx.Process(target=_worker, args=(cfg, HALF_SECONDS, self.queue, tag, os.getcwd()),
                                 daemon=True)
            p.start()
            self.running[tag] = p
            self.minutes[tag] = 0

    def poll(self):
        """Call regularly: collects finished matches, starts waiting ones."""
        while True:
            try:
                kind, tag, data = self.queue.get_nowait()
            except Exception:
                break
            if kind == "progress":
                self.minutes[tag] = data
            elif kind == "done":
                self.results[tag] = data
                self.minutes[tag] = 90
            else:
                self.errors[tag] = data
        for tag, p in list(self.running.items()):
            if tag in self.results or tag in self.errors:
                p.join(timeout=0.1)
                del self.running[tag]
            elif not p.is_alive() and tag not in self.results:
                self.errors[tag] = "the match process stopped unexpectedly"
                del self.running[tag]
        self._fill()

    def done(self):
        return not self.pending and not self.running

    def progress(self):
        """(finished, total, list of (home, away, minute))"""
        total = len(self.fixtures)
        fin = len(self.results) + len(self.errors)
        live = [(self.fixtures[t][0], self.fixtures[t][1], self.minutes.get(t, 0)) for t in self.fixtures
                if t not in self.results and t not in self.errors]
        return fin, total, live

    def result_list(self):
        out = []
        for tag, (home, away) in self.fixtures.items():
            r = self.results.get(tag)
            if r is None:
                continue
            out.append(_summary(home, away, r))
        return out

    def stop(self):
        for p in self.running.values():
            if p.is_alive():
                p.terminate()


# ---------------------------------------------------------------------------
# Watching your match
# ---------------------------------------------------------------------------
def _view_env(career, home_id):
    """For the match window: 2D or 3D (as you last chose), and for the 3D picture the day, the kick-off time
    and the home club (the light and the weather: broadcast3d/live.py weather_flags)."""
    from career import calendar as cal
    os.environ["FM_MATCH_VIEW"] = career.get("match_view", "3d")
    os.environ["FM_HIGHLIGHTS"] = career.get("highlights", "full")   # (full / extended / key - H in a match)
    os.environ["FM_DECIDE"] = career.get("decide", "scoreboard")      # (the new decisions, or "old" - B in a match)
    os.environ["FM_COMMENTARY"] = "1" if career.get("commentary", True) else "0"   # (K in a match)
    os.environ["FM_CROWD"] = "1" if career.get("crowd", True) else "0"             # (A in a match)
    os.environ["FM_3D_RADAR"] = "1" if career.get("radar_3d", True) else "0"
    os.environ["FM_3D_NAMES"] = "1" if career.get("names_3d", False) else "0"
    os.environ["FM_3D_QUALITY"] = career.get("quality_3d", "auto")
    os.environ["FM_3D_CAMERA"] = str(career.get("camera_3d", 0))
    os.environ.setdefault("FM_3D_PLAYERS", "mixamo")   # (the Mixamo footballers; our own figures are parked - 24 Nov)
    date = career.get("date", "")
    try:
        ko = cal.kick_off(date)
    except Exception:
        ko = "15:00"
    os.environ["FM_3D_WHEN"] = f"{date}|{ko}|{home_id}"
    fill, att = 1.0, 0                               # (how full the ground is: career/crowds.py's demand)
    try:
        from career import crowds
        club = career["clubs"][home_id] if 0 <= home_id < len(career["clubs"]) else None
        if club is not None:
            cap = max(1, club["finance"]["capacity"])
            want = crowds.demand(career, club)
            fill = max(0.1, min(1.0, want / cap))
            att = int(min(cap, want))
    except Exception:
        pass
    os.environ["FM_3D_CROWD"] = f"{fill:.2f}"
    os.environ["FM_3D_ATTENDANCE"] = str(att)          # (the caption after the team sheets)
    os.environ.pop("FM_3D_GROUND", None)            # (the home club's own ground - watch_playoff: the final)


def _prematch_env(career, home, away, extra=None, venue=None):
    """The build-up before kick-off (3 Dec - career/prematch.py, gameplay/prematch.py): the welcome, the line-ups
    and the key men.  Without it (something missing) the match just starts as before."""
    from career import prematch
    path = prematch.write(career, home, away, os.path.join(CONFIG_DIR, "prematch"), extra=extra, venue=venue)
    if path:
        os.environ["FM_PREMATCH"] = path
    else:
        os.environ.pop("FM_PREMATCH", None)


def watch(career, home, away, matchday):
    """Play the match in the game window.  Returns (result, quit_requested)."""
    me_id = career["my_club"]
    cfg = write_config(career, home, away, f"md{matchday}_{home}_{away}_watch",
                       auto_subs={me_id: career.get("assistant_subs", True)}, human=me_id)
    os.environ["FM_MATCH_CONFIG"] = cfg
    import config.formations as formations
    from core.database import PlayerDatabase
    formations.db = PlayerDatabase(cfg)            # load these two squads
    import gameplay.match_engine as me
    me.RL_ENABLED = False
    me.HALF_DURATION_REAL = HALF_SECONDS
    _view_env(career, home)                 # (2D or 3D - V switches - and the light and weather)
    os.environ["FM_MATCH_KIND"] = "league"         # (the commentary: points only in the league)
    _prematch_env(career, home, away)
    engine = me.MatchEngine(career=True)
    engine.run()
    career["match_view"] = engine.view_wanted                        # (remembered for next time)
    career["highlights"] = engine.highlights.mode                    # (and how you watched it - 4 Dec)
    career["decide"] = engine.decide_wanted
    career["commentary"] = engine.commentary_wanted
    career["crowd"] = engine.crowd_wanted
    career["radar_3d"] = engine.radar3d
    career["names_3d"] = engine.names3d
    career["quality_3d"] = engine.quality3d
    career["camera_3d"] = getattr(engine, "camera3d", 0)
    if engine.my_team is not None:
        career["assistant_subs"] = engine.subs.auto[engine.my_team]   # remembered for next time
    if engine.match_state != "full_time":
        return None, engine.quit_requested         # left before the end
    r = engine.result()
    return _summary(home, away, r), engine.quit_requested


def watch_friendly(career, f):
    """Watch a friendly (career/friendlies.py).  Returns (result, quit_requested)."""
    from career import friendlies
    me_id = career["my_club"]
    home, away = friendlies.sides(career, f)
    extra = {c["id"]: c for c in (home, away) if c["id"] != me_id}
    cfg = write_config(career, home["id"], away["id"], f"friendly_{f['id']}_watch",
                       auto_subs={me_id: career.get("assistant_subs", True)}, human=me_id, extra=extra, friendly=True)
    os.environ["FM_MATCH_CONFIG"] = cfg
    import config.formations as formations
    from core.database import PlayerDatabase
    formations.db = PlayerDatabase(cfg)
    import gameplay.match_engine as me
    me.RL_ENABLED = False
    me.HALF_DURATION_REAL = HALF_SECONDS
    _view_env(career, home["id"])                 # (2D or 3D - V switches - and the light and weather)
    os.environ["FM_MATCH_KIND"] = "friendly"
    _prematch_env(career, home["id"], away["id"], extra=extra)
    engine = me.MatchEngine(career=True)
    engine.run()
    career["match_view"] = engine.view_wanted                        # (remembered for next time)
    career["highlights"] = engine.highlights.mode                    # (and how you watched it - 4 Dec)
    career["decide"] = engine.decide_wanted
    career["commentary"] = engine.commentary_wanted
    career["crowd"] = engine.crowd_wanted
    career["radar_3d"] = engine.radar3d
    career["names_3d"] = engine.names3d
    career["quality_3d"] = engine.quality3d
    career["camera_3d"] = getattr(engine, "camera3d", 0)
    if engine.my_team is not None:
        career["assistant_subs"] = engine.subs.auto[engine.my_team]
    if engine.match_state != "full_time":
        return None, engine.quit_requested
    return _summary(home["id"], away["id"], engine.result()), engine.quit_requested


def watch_playoff(career, m):
    """Watch a play-off match (career/playoffs.py): a competitive match - extra time and penalties in the engine
    if it decides a tie and it's level.  (result, quit)"""
    me_id = career["my_club"]
    from career import playoffs
    cfg = write_config(career, m["home"], m["away"], f"playoff_{m['id']}_watch",
                       auto_subs={me_id: career.get("assistant_subs", True)}, human=me_id, on=m["date"],
                       knockout=playoffs.knockout_info(career, m))
    os.environ["FM_MATCH_CONFIG"] = cfg
    import config.formations as formations
    from core.database import PlayerDatabase
    formations.db = PlayerDatabase(cfg)
    import gameplay.match_engine as me
    me.RL_ENABLED = False
    me.HALF_DURATION_REAL = HALF_SECONDS
    _view_env(career, m["home"])                 # (2D or 3D - V switches - and the light and weather)
    if m.get("round") == "final":                      # (the final: the national stadium, full)
        os.environ["FM_3D_GROUND"] = "national"
        os.environ["FM_3D_CROWD"] = "1"
        os.environ["FM_3D_ATTENDANCE"] = "85862"       # (the 2024 Championship play-off final crowd - Wikipedia)
    from career import cups
    os.environ["FM_MATCH_KIND"] = "cup"            # (the play-offs: no points either)
    _prematch_env(career, m["home"], m["away"], venue=cups.VENUE if m.get("round") == "final" else None)
    engine = me.MatchEngine(career=True)
    engine.run()
    career["match_view"] = engine.view_wanted                        # (remembered for next time)
    career["highlights"] = engine.highlights.mode                    # (and how you watched it - 4 Dec)
    career["decide"] = engine.decide_wanted
    career["commentary"] = engine.commentary_wanted
    career["crowd"] = engine.crowd_wanted
    career["radar_3d"] = engine.radar3d
    career["names_3d"] = engine.names3d
    career["quality_3d"] = engine.quality3d
    career["camera_3d"] = getattr(engine, "camera3d", 0)
    if engine.my_team is not None:
        career["assistant_subs"] = engine.subs.auto[engine.my_team]
    if engine.match_state != "full_time":
        return None, engine.quit_requested
    return _summary(m["home"], m["away"], engine.result()), engine.quit_requested


def watch_cup(career, m):
    """Watch a cup tie (career/cups.py, career/europe.py): a competitive match - extra time and penalties in the
    engine if it decides the tie and it's level.  (result, quit)
    The other side may be from anywhere (Spain, a lower-league side, the continent)."""
    from career import cups
    me_id = career["my_club"]
    extra = {}
    for cid in (m["home"], m["away"]):
        if not (0 <= cid < len(career["clubs"])):
            extra[cid] = cups.club(career, cid)
    cfg = write_config(career, m["home"], m["away"], f"cup_{m['id'].replace(':', '_')}_watch",
                       auto_subs={me_id: career.get("assistant_subs", True)}, human=me_id, extra=extra, on=m["date"],
                       knockout=cups.knockout_info(career, m))
    os.environ["FM_MATCH_CONFIG"] = cfg
    import config.formations as formations
    from core.database import PlayerDatabase
    formations.db = PlayerDatabase(cfg)
    import gameplay.match_engine as me
    me.RL_ENABLED = False
    me.HALF_DURATION_REAL = HALF_SECONDS
    _view_env(career, m["home"])                 # (2D or 3D - V switches - and the light and weather)
    venue = None
    if m.get("neutral"):                         # (a final: the national stadium - or a European final's city)
        v = cups.venue(career, cups.comp_of(career, m))
        venue = v[len("The final in "):] if v.startswith("The final in ") else cups.VENUE
    os.environ["FM_MATCH_KIND"] = "cup"
    _prematch_env(career, m["home"], m["away"], extra=extra, venue=venue)
    engine = me.MatchEngine(career=True)
    engine.run()
    career["match_view"] = engine.view_wanted                        # (remembered for next time)
    career["highlights"] = engine.highlights.mode                    # (and how you watched it - 4 Dec)
    career["decide"] = engine.decide_wanted
    career["commentary"] = engine.commentary_wanted
    career["crowd"] = engine.crowd_wanted
    career["radar_3d"] = engine.radar3d
    career["names_3d"] = engine.names3d
    career["quality_3d"] = engine.quality3d
    career["camera_3d"] = getattr(engine, "camera3d", 0)
    if engine.my_team is not None:
        career["assistant_subs"] = engine.subs.auto[engine.my_team]
    if engine.match_state != "full_time":
        return None, engine.quit_requested
    return _summary(m["home"], m["away"], engine.result()), engine.quit_requested


def _summary(home, away, r):
    """What the career keeps from a match."""
    out = {"home": home, "away": away, "hg": r["hg"], "ag": r["ag"], "goals": r["goals"],
           "possession": r["possession"], "subs": r.get("subs", []), "players": r.get("players", []),
           "ht_talk": r.get("ht_talk")}
    for k in ("et", "pens", "pen_kicks"):                 # (extra time / penalties, played in the engine)
        if r.get(k) is not None:
            out[k] = r[k]
    return out
