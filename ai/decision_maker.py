from core.utils import grid_cell_from_position
import ai.carrier as carrier_logic
import ai.movement as movement_logic
import ai.goalkeeper as gk_logic
import ai.run_planner as run_planner
import ai.combos as combos
import ai.pressing as pressing
import ai.urgency as urgency
import ai.intercepts as intercepts
from ai.rl_actions import execute_rl_action
import core.ends as _ends

# Restarts take as long as they do in real football - but the time is spent
# walking into position, not standing still waiting for a timer.  Each restart
# is taken once (a) at least its MINIMUM time has passed (fetching the ball,
# placing it), (b) the taker is on the ball and (c) his team is set - or when
# its MAXIMUM is reached, whoever isn't set.
# Tuned so the AVERAGE times match the Premier League (Opta, 2025-27):
# throw-in ~16 s, goal kick ~29 s, corner ~35 s, free kick ~33 s overall -
# a quick one in midfield ~25 s, one swung into the box ~40 s, a direct
# free kick in shooting range (wall, ceremony) over a minute.
_RESTART_TIMING = {        # (minimum, maximum) seconds from the ball going dead
    "throw_in":    (12.0, 30.0),
    "goal_kick":   (6.0, 50.0),       # (27 Nov, Jay: "a massive wait when everyone's in position - get rid of it":
                                      #  the time now goes on fetching the ball - gameplay/ball_back.py - and the
                                      #  keeper putting it down, GK_PLACE; then it's taken as soon as they're set)
    "corner_kick": (32.0, 55.0),
    "free_kick":   (20.0, 45.0),          # fallback - free kicks are timed by zone below
    "free_kick_long":     (20.0, 45.0),   # gameplay/set_pieces.py _fk_zone
    "free_kick_delivery": (33.0, 60.0),
    "free_kick_shoot":    (54.0, 90.0),
    "offside":     (12.0, 25.0),
    "penalty":     (45.0, 80.0),
    "kick_off":    (3.0, 90.0),     # after a goal: celebrate, walk back (see _kickoff_positions)
}
_DEFAULT_TIMING = (9.0, 25.0)
# ...but once the taker's on the ball and everyone's set, he cracks on after just a beat (1 Dec, Jay: "reduce the
# delay on set pieces - once players are ready / in position I'd like them to crack on").  The minimums above still
# hold back a team that's set before then only by this much; the time a restart takes is now mostly fetching the
# ball and getting everyone into place.
READY_BEAT = {"throw_in": 1.0, "corner_kick": 2.5, "free_kick_long": 1.5, "free_kick_delivery": 3.0,
              "free_kick_shoot": 5.0, "offside": 1.5, "penalty": 6.0}
GK_PLACE = 3.4             # s: a keeper putting the ball down for a goal kick and stepping back for his run-up
                           # (broadcast3d draws it: PLACE_GK 2.6 s + 0.8 s walking back)
_MIN_SPREAD     = 1.4      # the minimum is a random time between min and this x min
QUICK_THROW     = 0.20     # chance a throw-in is taken quickly, without waiting for the team...
QUICK_THROW_MIN = 4.0      # ...as soon as this many seconds
SET_DIST        = 3.0      # m: a player this close to his restart spot is "set"...
SET_SHARE       = 0.85     # ...and a team is set when this share of its outfielders are
WALK_UNTIL      = 8.0      # m: further than this from his spot he jogs instead of walking (was 25 - they strolled
                           # 20 m to a throw-in; 1 Dec, Jay: "once players are ready I'd like them to crack on")
SET_NEAR        = 30.0     # m: at a throw-in or a long free kick only the men this near the ball need to be set
GK_WALK_UNTIL   = 5.0      # ...at a goal kick, this (they get back into shape: Jay, 27 Nov)
CELEBRATE_JOIN  = 45.0     # m: teammates this close to the scorer run over to celebrate
KICKOFF_SET     = 2.5      # m: everyone this close to his kick-off spot before kick-off


# Game management: set by the match engine each frame (gameplay/match_engine.py _tempo) - a team protecting a
# lead late on takes its time over its restarts, one chasing the game hurries them.
TEMPO = {0: 1.0, 1: 1.0}


def _restart_timing(ball):
    """(minimum, maximum, quick) for this restart - picked once per restart."""
    key = (ball.restart_type, ball.restart_time)
    if getattr(ball, "_timing_for", None) != key:
        import random
        kind = ball.restart_type
        if kind == "free_kick":
            kind = "free_kick_" + str(getattr(ball, "_fk_zone", "long"))
        lo, hi = _RESTART_TIMING.get(kind, _RESTART_TIMING.get(ball.restart_type, _DEFAULT_TIMING))
        tk = getattr(ball, "restart_taker", None)
        f = TEMPO.get(tk.team, 1.0) if tk is not None else 1.0      # (protecting a lead late on / chasing it)
        lo, hi = lo * f, hi * max(1.0, f)
        quick = ball.restart_type == "throw_in" and random.random() < QUICK_THROW
        ball._timing_for = key
        ball._timing = (QUICK_THROW_MIN if quick else random.uniform(lo, lo * _MIN_SPREAD), hi, quick)
    return ball._timing


def _walk_state(p, until=None):
    from config.constants import M_TO_PX
    return "walk" if (p.target - p.pos).length() < (WALK_UNTIL if until is None else until) * M_TO_PX else "idle"


class AIDecisionMaker:
    def __init__(self):
        self.last_possession_team = None
        self.run_state = {0: {}, 1: {}}     # off-the-ball runs per team (ai/run_planner.py)
        self.press_state = {0: {}, 1: {}}   # who is closing down the ball (ai/pressing.py)
        self.poss_since = {0: 0.0, 1: 0.0}  # when each team last won / lost the ball
        self._had_poss = {0: None, 1: None}

    def make_team_decisions(self, team, opponents, ball, current_time, mechanics):
        # Filter out red-carded / inactive players before any decisions
        team      = [p for p in team      if getattr(p, 'is_active', True)]
        opponents = [p for p in opponents if getattr(p, 'is_active', True)]
        if not team:
            return

        ball_cell = grid_cell_from_position(ball.pos)
        team_id = team[0].team

        # ── DEAD BALL RESTART ───────────────────────────────────────────────
        # If a restart is pending AND it belongs to this team, wait briefly
        # then hand possession to the restart taker so carrier logic kicks in.
        if ball.is_dead and ball.restart_taker is not None:
            if ball.restart_taker.team == team_id:
                elapsed = current_time - ball.restart_time
                min_t, max_t, quick = _restart_timing(ball)
                from config.constants import M_TO_PX
                taker_dist = (ball.restart_taker.pos - ball.pos).length() / M_TO_PX
                if ball.restart_type == "kick_off":
                    ready = elapsed >= min_t and taker_dist <= 0.4 and \
                        self._kickoff_ready(team + opponents, ball, current_time, elapsed >= max_t)
                else:
                    on_ball = taker_dist <= 0.4
                    if ball.restart_type == "goal_kick":
                        # (he has to have fetched it, put it down and stepped back for his run-up)
                        if getattr(ball, "_back", None) is not None or not on_ball:
                            ball._gk_on_since = None
                        elif getattr(ball, "_gk_on_since", None) is None:
                            ball._gk_on_since = current_time
                        on_ball = on_ball and getattr(ball, "_gk_on_since", None) is not None and \
                            current_time - ball._gk_on_since >= GK_PLACE
                    set_ = quick or self._team_set(team, ball) and \
                        (ball.restart_type not in ("free_kick", "corner_kick") or self._team_set(opponents, ball))
                    # (everyone set: he goes after a beat - READY_BEAT)
                    if on_ball and set_:
                        if getattr(ball, "_set_since", None) is None or ball._set_for != (ball.restart_type, ball.restart_time):
                            ball._set_since, ball._set_for = current_time, (ball.restart_type, ball.restart_time)
                    else:
                        ball._set_since = None
                    kind = ball.restart_type
                    if kind == "free_kick":
                        kind = "free_kick_" + str(getattr(ball, "_fk_zone", "long"))
                    beat = READY_BEAT.get(kind, 2.0)
                    set_long = getattr(ball, "_set_since", None) is not None and current_time - ball._set_since >= beat
                    ready = (on_ball and set_ and (elapsed >= min_t or set_long)) or elapsed >= max_t
                if ready and current_time < getattr(ball, "sub_hold_until", 0.0):
                    ready = False          # a substitution is being made (gameplay/substitutions.py)
                if ready:
                    from pygame.math import Vector2
                    taker = ball.restart_taker
                    # Capture restart type BEFORE clearing — carrier.py needs
                    # it to decide whether to cross (corner) or recycle (other).
                    restart_type_captured = ball.restart_type
                    # Snap taker to the exact ball position so the kick always
                    # originates from the correct spot (corner flag, GK box, etc.)
                    taker.pos    = Vector2(ball.pos)
                    taker.target = Vector2(ball.pos)
                    if restart_type_captured == "goal_kick":
                        # (a goal kick is kicked off the grass, at once: not picked up, held and kicked out of his
                        #  hands - Jay, 27 Nov.  Stood behind it, so it doesn't jump to his feet first)
                        from config.constants import WIDTH as _W, PLAYER_RADIUS, BALL_RADIUS
                        inward = Vector2(1, 0) if ball.pos.x < _W / 2 else Vector2(-1, 0)
                        taker.facing = Vector2(inward)
                        taker.pos = Vector2(ball.pos) - inward * (PLAYER_RADIUS + BALL_RADIUS + 2)
                        taker.target = Vector2(taker.pos)
                        taker._feet = True
                        taker._kick_now = True
                        ball._gk_on_since = None
                    taker.vel    = Vector2(0, 0)
                    # Face INTO the pitch: the ball is held just in front of
                    # the player, so facing outwards (he usually arrives
                    # running towards the line) put it straight back out of
                    # play - throw-ins could ping-pong between the teams.
                    from config.constants import WIDTH, HEIGHT
                    inward = Vector2(WIDTH / 2, HEIGHT / 2) - taker.pos
                    if inward.length_squared() > 0:
                        taker.facing = inward.normalize()
                    ball.is_dead = False
                    ball.restart_type = None
                    ball.restart_taker = None
                    import core.kick_angle as _ka
                    taker._set_piece_until = current_time + _ka.SET_PIECE_TIME   # (lined up: no turning)
                    ball.owner = taker
                    taker.has_ball = True
                    self.last_possession_team = team_id
                    # Corner kicks → cross into the danger area.
                    # Free kicks → shoot or cross depending on distance.
                    # Penalties → always shoot.
                    # All other set pieces → pass via recycle layer.
                    if restart_type_captured == "corner_kick":
                        taker.must_cross_corner = True
                    elif restart_type_captured == "free_kick":
                        # gameplay/set_pieces.py: shoot / deliver it into the box / play it
                        zone = getattr(ball, "_fk_zone", "shoot")
                        if zone == "shoot":
                            taker.must_take_freekick = True
                        elif zone == "delivery":
                            taker.must_cross_corner = True
                        else:
                            taker.must_pass_restart = True
                    elif restart_type_captured == "penalty":
                        taker.must_take_penalty = True
                    else:
                        taker.must_pass_restart = True
                    taker._restart_kind = restart_type_captured
                else:
                    # Still waiting — taker goes to the ball (walks to a goal
                    # kick or kick-off, jogs to fetch a throw-in)
                    from pygame.math import Vector2
                    ball.restart_taker.target = Vector2(ball.pos)
                    ball.restart_taker.state = "walk" if ball.restart_type in ("goal_kick", "kick_off") \
                        else "idle"
                    ball.restart_taker.pos_reason = "take restart"
                    if getattr(ball, "_back", None) is not None and ball._back.get("keeper") is ball.restart_taker:
                        import gameplay.ball_back as ball_back      # (fetching the ball, then walking it to the spot)
                        ball.restart_taker.target = ball_back.keeper_target(ball)
                        ball.restart_taker.state = "walk" if ball._back["phase"] == "carry" else "idle"
                        ball.restart_taker.pos_reason = "fetch the ball"
            # Everyone else takes up position for the restart (they used to
            # keep their old orders - so whoever had chased the ball out ran
            # over and stood on it until the other team's taker arrived)
            if ball.is_dead and ball.restart_taker is not None:
                self._restart_positions(team, opponents, ball, current_time)
            # Either waiting or just activated — skip normal decisions this tick
            return
        # ────────────────────────────────────────────────────────────────────

        team_has_possession = self._determine_possession_state(ball.owner, team_id)
        if team_has_possession != self._had_poss[team_id]:
            self._had_poss[team_id] = team_has_possession
            self.poss_since[team_id] = current_time

        # ── Find ALL RL-agent players on this team ───────────────────────────
        # Must collect ALL of them — using next() only found the first one,
        # which meant only Neo ever got _run_rl_agent() called; Messi's
        # trajectory stayed empty and his Q-table never updated.
        rl_players = [p for p in team if p.rl_agent is not None]

        # 1. Update GK
        keeper = next((p for p in team if p.role == "GK"), None)
        if keeper:
            gk_logic.update_goalkeeper(
                keeper, ball, current_time, team_has_possession,
                ball_cell, opponents, team, mechanics
            )

        # 2. Possession Logic
        if team_has_possession:
            ball_owner = ball.owner

            # A. Carrier Decision
            if ball_owner and ball_owner.team == team_id:
                if ball_owner in rl_players:
                    # RL agent handles its own ball-carrying decision
                    _run_rl_agent(ball_owner, ball, team, opponents,
                                  ball_cell, current_time, mechanics)
                    self.last_possession_team = team_id
                else:
                    result = carrier_logic.make_ball_carrier_decision(
                        ball_owner, team, opponents, ball, current_time, mechanics
                    )
                    if result is not None:
                        self.last_possession_team = result

            # B. Off-Ball Movement
            movement_logic.handle_possession_movement(
                team, opponents, ball, ball_owner, current_time
            )
            # D. Run planner — runs in behind / into the box (both teams).
            #    Last, so a planned run overrides normal positioning.
            run_planner.update(self.run_state[team_id], team, opponents, ball, current_time)
            # Combination runs: overlaps, runs beyond the striker, third man (ai/combos.py)
            combos.update(self.run_state[team_id], team, opponents, ball, current_time)
            # Ball out wide in the final third: get bodies in the box (ai/attack_box.py)
            import ai.attack_box as attack_box
            attack_box.update(self.run_state[team_id], team, opponents, ball)
            self.press_state[team_id]["presser"] = None

            # RL agent off-ball override for every RL player not carrying
            for rl_p in rl_players:
                if rl_p is not ball_owner:
                    _run_rl_agent(rl_p, ball, team, opponents,
                                  ball_cell, current_time, mechanics)

        else:
            # 3. Defensive Logic
            # Possession lost: any runs this team was making are over
            runs = self.run_state[team_id].get("runs")
            if runs:
                for key in list(runs):
                    run_planner._end(runs, key, runs[key]["player"], current_time)
            ball_owner = ball.owner
            movement_logic.handle_defensive_movement(
                team, opponents, ball, ball_owner, team_has_possession, current_time
            )
            # Closing down the man on the ball (overrides one player's role target)
            pressing.update(self.press_state[team_id], team, opponents, ball, current_time,
                            current_time - self.poss_since[team_id])
            # A cross is on: pick up the runners in our box (ai/box_marking.py)
            import ai.box_marking as box_marking
            box_marking.update(team, opponents, ball, self.press_state[team_id].get("presser"))
            # Reading a pass and going to cut it out (ai/intercepts.py)
            intercepts.update(team, opponents, ball, current_time)
            # RL agent defensive override for every RL player
            for rl_p in rl_players:
                _run_rl_agent(rl_p, ball, team, opponents,
                              ball_cell, current_time, mechanics)

        # Two team-mates heading for the same bit of grass: spread them out (ai/spacing.py)
        if not ball.is_dead:
            import ai.spacing as spacing
            spacing.update(team, ball)

        # 4. How urgently everyone moves to their spot (walk / jog / run / sprint)
        urgency.update_team(team, ball, team_has_possession,
                            current_time - self.poss_since[team_id], current_time)

    # Restarts where the set-piece code doesn't place the players itself
    _SHAPE_RESTARTS = {"throw_in": 2.0, "goal_kick": 9.15, "offside": 9.15}   # opponents' minimum distance (m)

    def _team_set(self, team, ball):
        """Are (most of) this team's outfielders on their restart spots?  At a throw-in or a long free kick, only
        the men near the ball matter - he takes it when the men showing for it are there (1 Dec, Jay)."""
        from config.constants import M_TO_PX
        ps = [p for p in team if p.role != "GK" and p is not ball.restart_taker
              and getattr(p, "is_active", True)]
        if ball.restart_type in ("throw_in", "offside") or \
                (ball.restart_type == "free_kick" and getattr(ball, "_fk_zone", None) == "long"):
            ps = [p for p in ps if (p.target - ball.pos).length() <= SET_NEAR * M_TO_PX]
        if not ps:
            return True
        set_n = sum(1 for p in ps if (p.target - p.pos).length() <= SET_DIST * M_TO_PX)
        return set_n >= SET_SHARE * len(ps)

    def _kickoff_ready(self, players, ball, now, overdue):
        """Kick-off: celebrations over and everyone on his kick-off spot."""
        from config.constants import M_TO_PX
        from pygame.math import Vector2
        import gameplay.set_pieces as set_pieces
        cel = getattr(ball, "_celebration", None)
        if cel is not None and now < cel["until"] and not overdue:
            return False
        taker = ball.restart_taker
        spots = {t: set_pieces.kickoff_spots(t, t == taker.team, taker.slot) for t in (0, 1)}
        bad = [p for p in players if p is not taker and getattr(p, "is_active", True)
               and p.slot in spots[p.team]
               and (p.pos - spots[p.team][p.slot]).length() > KICKOFF_SET * M_TO_PX]
        if not bad:
            return True
        if not overdue:
            return False
        for p in bad:                     # safety net: a stuck player is put on his spot
            p.pos = Vector2(spots[p.team][p.slot])
            p.vel = Vector2(0, 0)
        return True

    def _kickoff_positions(self, team, ball, now):
        """
        After a goal: the scorer wheels away to celebrate and the teammates
        near him run over to join in, while everyone else walks back; then
        both teams walk to their kick-off spots.
        """
        from config.constants import M_TO_PX
        from pygame.math import Vector2
        import math
        import gameplay.set_pieces as set_pieces
        taker = ball.restart_taker
        tid = team[0].team
        spots = set_pieces.kickoff_spots(tid, taker.team == tid, taker.slot)
        cel = getattr(ball, "_celebration", None)
        celebrating = cel is not None and now < cel["until"] and cel["team"] == tid
        scorer = cel["scorer"] if celebrating else None
        for i, p in enumerate(team):
            if p is taker or not getattr(p, "is_active", True):
                continue
            spot = spots.get(p.slot)
            if spot is None:
                continue
            if celebrating and p.role != "GK" and \
                    (p is scorer or (p.pos - scorer.pos).length() < CELEBRATE_JOIN * M_TO_PX):
                if p is scorer:
                    p.target = Vector2(cel["spot"])
                    p.pos_reason = "celebrate!"
                else:
                    ang = 2.0 * math.pi * i / max(1, len(team))
                    p.target = scorer.pos + Vector2(math.cos(ang), math.sin(ang)) * (1.2 * M_TO_PX)
                    p.pos_reason = "celebrate with " + getattr(scorer, "name", "the scorer")
                p.state = "celebrate"
                continue
            p.target = Vector2(spot)
            p.state = _walk_state(p)
            p.pos_reason = "back for the kick-off"

    def _restart_positions(self, team, opponents, ball, current_time):
        from config.constants import M_TO_PX
        from pygame.math import Vector2
        import ai.team_shape as team_shape
        if ball.restart_type == "kick_off":
            self._kickoff_positions(team, ball, current_time)
            return
        gap = self._SHAPE_RESTARTS.get(ball.restart_type)
        if ball.restart_type == "free_kick" and getattr(ball, "_fk_zone", None) == "long":
            gap = 9.15                           # long free kick: both teams just take up their shape
        if gap is None:
            # Corners, free kicks, penalties: set_pieces.py gave everyone his
            # spot - they walk there (the keeper too)
            for p in team:
                if p is not ball.restart_taker and getattr(p, "is_active", True):
                    p.state = _walk_state(p)
            if ball.restart_type == "corner_kick":
                self._corner_milling(team, opponents, ball, current_time)
            return
        taker = ball.restart_taker
        ours = taker.team == team[0].team
        shape = team_shape.compute(team, opponents, ball, ours, current_time, restart=ball.restart_type)
        for p in team:
            if p is taker or p.role == "GK":
                continue
            spot, why = shape.get(id(p), (Vector2(p.pos), "hold"))
            spot = Vector2(spot)
            if not ours:
                # Give the taker room (laws of the game: 2 m at a throw-in)
                away = spot - ball.pos
                d = away.length()
                need = (gap + 0.5) * M_TO_PX
                if d < need:
                    spot = ball.pos + (away.normalize() if d > 1e-6 else Vector2(0, 1)) * need
            p.target = spot
            # walk (jog if he's a long way out) - at a goal kick they jog into their shape unless they're nearly
            # there (27 Nov, Jay: "a massive wait" - they strolled 20 m+ at walking pace)
            p.state = _walk_state(p, GK_WALK_UNTIL if ball.restart_type == "goal_kick" else None)
            p.pos_reason = f"restart: {why}"
        if ball.restart_type == "throw_in":
            self._throw_in_options(team, opponents, ball, ours, current_time)
        # The keepers go back to their goal (the taking keeper is the restart taker)
        keeper = next((p for p in team if p.role == "GK"), None)
        if keeper is not None and keeper is not taker:
            from config.constants import WIDTH, HEIGHT
            keeper.target = Vector2(3.0 * M_TO_PX if _ends.attacks_right(keeper.team) else WIDTH - 3.0 * M_TO_PX, HEIGHT / 2)
            keeper.state = "walk"

    # A corner: the men in the box don't stand still - the attackers walk and jog about their spots (a step away,
    # back, across), and a defender stood on one follows him (1 Dec, Jay: "players walk or jog around their positions").
    MILL_BOX = 20.0                          # m from the goal line: in the box (or near it)
    MILL_STEP = 2.2                          # m: how far from his spot he wanders - inside SET_DIST, so he's still set
    MILL_EVERY = (1.6, 3.0)                  # s: he picks a new place this often
    MILL_MARK = 3.0                          # m: a defender this close to an attacker is marking him...
    MILL_GOALSIDE = 0.8                      # ...and keeps this far goal-side of him as he moves

    def _corner_milling(self, team, opponents, ball, now):
        import math, random, zlib
        from config.constants import M_TO_PX
        from pygame.math import Vector2
        import ai.team_shape as ts
        taker = ball.restart_taker
        att = taker.team == team[0].team
        tid = taker.team
        key = (ball.restart_type, ball.restart_time)
        for p in team:
            if p is taker or p.role == "GK" or not getattr(p, "is_active", True):
                continue
            if getattr(p, "_mill_for", None) != key:           # (his spot from set_pieces.py, once)
                p._mill_for, p._mill_base, p._mill_next, p._mill_off = key, Vector2(p.target), 0.0, Vector2(0, 0)
            base = p._mill_base
            a, _ = ts.to_frame(tid, base)
            if a < ts.PITCH_L - self.MILL_BOX or (p.pos - base).length() > 4.0 * M_TO_PX:
                continue                                       # (not in the box, or not there yet)
            if att:
                if now >= p._mill_next:
                    rnd = random.Random(zlib.crc32(f"{p.team}-{p.slot}-{int(now * 10)}".encode()))
                    ang = rnd.uniform(0, 2 * math.pi)
                    r = rnd.uniform(0.6, 1.0) * self.MILL_STEP
                    p._mill_off = Vector2(math.cos(ang), math.sin(ang)) * r * M_TO_PX
                    p._mill_next = now + rnd.uniform(*self.MILL_EVERY)
                    p._mill_jog = rnd.random() < 0.35
                p.target = base + p._mill_off
                p.state = "jog" if getattr(p, "_mill_jog", False) else "walk"
                p.pos_reason = "restart: moving about in the box"
            else:
                man = min((o for o in opponents if o is not taker and o.role != "GK" and getattr(o, "is_active", True)),
                          key=lambda o: (o.pos - base).length(), default=None)
                if man is None or (man.pos - base).length() > self.MILL_MARK * M_TO_PX:
                    continue                                   # (zonal: he holds his spot)
                goal = Vector2(ts.to_world(tid, ts.PITCH_L, 0.0))
                to_goal = goal - man.pos
                if to_goal.length_squared() > 1e-6:
                    p.target = man.pos + to_goal.normalize() * self.MILL_GOALSIDE * M_TO_PX
                    p.state = "walk"
                    p.pos_reason = "restart: staying with his man"

    # A throw-in: three team-mates show for it - one short to feet, one down the line, one infield - and the
    # other side's nearest men mark them (on TV every throw-in has this little dance; it used to be both teams
    # just standing in their shape).  (a, l: m up the pitch from our goal, m across from the middle)
    THROW_OPTIONS = ((-2.0, 6.0, "show short for the throw"), (11.0, 3.0, "down the line for the throw"),
                     (3.0, 13.0, "show infield for the throw"))
    THROW_MARK = 1.5                         # m goal-side of the man he's marking

    THROW_MOVE = 3.0                         # m: a man showing for a throw moves off his spot and back - away from the
    THROW_EVERY = (1.2, 2.4)                 # ball, then towards it - to make space (1 Dec, Jay: "on throw-ins players
                                             # need to move to create space"); a new move this often (s)

    def _throw_move(self, p, spot, ball, now):
        import random, zlib
        from config.constants import M_TO_PX
        from pygame.math import Vector2
        key = (ball.restart_type, ball.restart_time)
        if getattr(p, "_tm_for", None) != key:
            p._tm_for, p._tm_away, p._tm_t = key, False, None
        if p._tm_t is None or now >= p._tm_t:
            rnd = random.Random(zlib.crc32(f"{p.team}-{p.slot}-{key}-{int(now * 10)}".encode()))
            p._tm_away = not p._tm_away
            p._tm_t = now + rnd.uniform(*self.THROW_EVERY)
        if not p._tm_away or (p.pos - spot).length() > 5.0 * M_TO_PX:
            return Vector2(0, 0)
        away = spot - ball.pos
        if away.length_squared() < 1e-6:
            return Vector2(0, 0)
        return away.normalize() * self.THROW_MOVE * M_TO_PX

    def _throw_in_options(self, team, opponents, ball, ours, now=0.0):
        from config.constants import M_TO_PX
        from pygame.math import Vector2
        import ai.team_shape as ts
        taker = ball.restart_taker
        tid = taker.team
        ba, bl = ts.to_frame(tid, ball.pos)
        side = 1.0 if bl > 0 else -1.0
        spots = []
        for da, dl, why in self.THROW_OPTIONS:
            a = max(3.0, min(ts.PITCH_L - 3.0, ba + da))
            spots.append((ts.to_world(tid, a, bl - side * dl), why))
        if ours:
            free = [p for p in team if p is not taker and p.role != "GK" and getattr(p, "is_active", True)]
            for spot, why in spots:
                if not free:
                    break
                p = min(free, key=lambda q: (q.pos - spot).length())
                free.remove(p)
                p.target = Vector2(spot) + self._throw_move(p, spot, ball, now)
                p.pos_reason = "restart: " + why
                p._throw_option = True
        else:
            free = [p for p in team if p.role != "GK" and getattr(p, "is_active", True)]
            mid = team[0].team
            for spot, why in spots:
                if not free:
                    break
                p = min(free, key=lambda q: (q.pos - spot).length())
                free.remove(p)
                man = min((o for o in opponents if getattr(o, "_throw_option", False) and o is not taker),
                          key=lambda o: (o.pos - spot).length(), default=None)
                if man is not None and (man.pos - spot).length() < 6.0 * M_TO_PX:
                    spot = Vector2(man.pos)                    # (he stays with the man as he moves - 1 Dec)
                ma, ml = ts.to_frame(mid, spot)
                mark = Vector2(ts.to_world(mid, ma - self.THROW_MARK, ml))
                if (mark - ball.pos).length() < 2.5 * M_TO_PX:           # (2 m from the thrower - the law)
                    mark = ball.pos + (mark - ball.pos).normalize() * 2.5 * M_TO_PX
                p.target = mark
                p.pos_reason = "restart: mark the man showing for the throw"

    def _determine_possession_state(self, ball_owner, team_id):
        if ball_owner: 
            return ball_owner.team == team_id
        else: 
            return self.last_possession_team == team_id

def _run_rl_agent(player, ball, team, opponents, ball_cell, current_time, mechanics):
    """
    Execute one RL step for `player`.

    The agent only makes a NEW decision every RL_DECISION_INTERVAL seconds, or
    immediately when the player gains/loses the ball.  In between, the last
    chosen action keeps being executed so movement targets stay fresh.
    (Deciding every frame meant 25-80% random actions 60 times a second.)

    Uses agent.execute_fn if set (e.g. Messi's attacker actions),
    otherwise falls back to the default CB action executor.
    """
    from config.constants import RL_DECISION_INTERVAL
    agent    = player.rl_agent
    has_ball = (ball.owner is player)

    decision_due = (
        getattr(player, '_rl_action', None) is None
        or current_time >= getattr(player, '_rl_next_decision', 0.0)
        or has_ball != getattr(player, '_rl_had_ball', None)
    )
    if decision_due:
        state  = agent.get_state(player, ball, team, opponents)
        action = agent.choose_action(state, has_ball)
        agent.record(state, action, has_ball)
        player._rl_action        = action
        player._rl_had_ball      = has_ball
        player._rl_next_decision = current_time + RL_DECISION_INTERVAL
    action = player._rl_action

    # Agent-specific executor (set at init) or default CB executor
    exec_fn  = getattr(agent, 'execute_fn', None) or execute_rl_action
    exec_fn(action, player, ball, team, opponents,
            mechanics, current_time, ball_cell)
