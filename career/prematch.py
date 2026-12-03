"""
career/prematch.py
==================
(3 Dec, Jay: "comm introduces it as we see the club names and badges. then we see the lineups of each team... the
home side first (players faces in the positions with names and numbers). after the home side it shows a home side
key player and the co comm talks about him... then we cut to the away side lineup. then the key player for them
too.")

Before a career match is watched: what the pre-match build-up needs - where it's played, each side's eleven (their
faces drawn to little pictures), and each side's key man, with what the co-commentator will say about him - in a
file the match window reads (FM_PREMATCH).  The match window's side: gameplay/prematch.py.

THE KEY MAN: the man in form - if anyone's flying (the same measure the players' chats use, career/dialogue.py: his
team's results, his goals lately) - or else the best player in the side.
"""
import json
import os
import random

from career import clubs as clubs_mod

FLYING = 0.8            # form above this: he's "in form" (career/dialogue.py: "I'm flying" from 1.0, happy from 0.5)
GOALS_RUN = 2           # in form with this many goals in his last five: the scoring lines
YOUNG, VETERAN = 21, 32 # ages for the young / old-head lines (some of the time - the position's lines otherwise)
DEFENDERS = ("CB", "LCB", "RCB", "LB", "RB", "LWB", "RWB", "SW")
FACE = 128              # px: the faces' pictures


def _form(career, club, p):
    """How he's going: his team's results and his goals (career/morale.py remembers them), and his goals in the
    last five match days.  -> (form, goals in the last five)"""
    from career import dialogue
    why = p.get("morale_why") or {}
    try:
        g5 = dialogue._recent_goals(career, club, p)
    except Exception:
        g5 = 0
    return why.get("results", 0.0) + 1.5 * why.get("goals", 0.0) + 0.6 * g5, g5


def _season(career, club, p):
    """(appearances, goals) this season in the league - the match days played so far."""
    apps = goals = 0
    for day in (career.get("results") or {}).values():
        for m in day:
            side = 0 if m.get("home") == club["id"] else 1 if m.get("away") == club["id"] else None
            if side is None:
                continue
            if any(x.get("id") == p["id"] and x.get("team") == side for x in m.get("players", [])):
                apps += 1
            goals += sum(1 for g in m.get("goals", []) if g.get("name") == p["Name"] and g.get("team") == side
                         and not g.get("own_goal"))
    return apps, goals


def key_man(career, club, rng):
    """{id, name, slot, label, age, apps, goals, goals5, kind ('form' / 'best'), moment (the co-commentator's
    lines)} - the side's man to watch."""
    from config import slots
    xi = [(slot, clubs_mod.player_by_id(club, pid)) for slot, pid in club["lineup"].items()
          if slot in clubs_mod.xi_slots(club)]
    xi = [(s, p) for s, p in xi if p]
    if not xi:
        return None
    form = {p["id"]: _form(career, club, p) for _s, p in xi}
    slot, p = max(xi, key=lambda sp: form[sp[1]["id"]][0])
    kind = "form"
    if form[p["id"]][0] <= FLYING:
        slot, p = max(xi, key=lambda sp: clubs_mod.overall(sp[1], sp[0]))
        kind = "best"
    label = slots.LABEL.get(slot, slot)
    age = int(p.get("Age", 25))
    if kind == "form":
        moment = "co_key_goals" if form[p["id"]][1] >= GOALS_RUN else "co_key_form"
    elif age <= YOUNG and rng.random() < 0.5:
        moment = "co_key_young"
    elif age >= VETERAN and rng.random() < 0.5:
        moment = "co_key_veteran"
    elif slot == "GK":
        moment = "co_key_best_gk"
    elif slot in DEFENDERS or label in DEFENDERS:
        moment = "co_key_best_def"
    else:
        moment = "co_key_best_att"
    apps, goals = _season(career, club, p)
    return {"id": p["id"], "name": p["Name"], "slot": slot, "label": label, "age": age, "apps": apps,
            "goals": goals, "goals5": form[p["id"]][1], "kind": kind, "moment": moment}


def _faces(club, out_dir):
    """{player id: picture file} for the eleven (career/faces.py - the same faces as everywhere else)."""
    import pygame
    from career import faces
    got = {}
    for slot in clubs_mod.xi_slots(club):
        p = clubs_mod.player_by_id(club, club["lineup"].get(slot))
        if not p:
            continue
        path = os.path.join(out_dir, f"{club['id']}_{p['id']}.png")
        try:
            pygame.image.save(faces.face_surface(p, FACE, club=club), path)
            got[str(p["id"])] = path.replace("\\", "/")
        except Exception:
            pass
    return got


def write(career, home_id, away_id, out_dir, extra=None, venue=None):
    """The build-up's file for this match; returns its path (or None if something's missing - then the match just
    starts as before).  venue: where it's played if it isn't the home side's ground ("the National Bowl", or a
    city for a European final: "Lisbon")."""
    from career import clubinfo
    extra = extra or {}
    try:
        clubs = {cid: (extra[cid] if cid in extra else career["clubs"][cid]) for cid in (home_id, away_id)}
        rng = random.Random(f"{career.get('date')}:{home_id}:{away_id}")
        os.makedirs(out_dir, exist_ok=True)
        ground = venue or clubinfo.ground_name(clubs[home_id])
        teams = []
        for cid in (home_id, away_id):
            c = clubs[cid]
            lineup = {}
            for slot in clubs_mod.xi_slots(c):
                p = clubs_mod.player_by_id(c, c["lineup"].get(slot))
                if p:
                    lineup[slot] = {"id": p["id"], "name": p["Name"]}
            teams.append({"name": c["name"], "lineup": lineup, "faces": _faces(c, out_dir),
                          "key": key_man(career, c, rng)})
        data = {"ground": ground, "neutral": venue is not None, "teams": teams}
        path = os.path.join(out_dir, "prematch.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
        return path
    except Exception as ex:
        print("[prematch] none:", ex)
        return None
