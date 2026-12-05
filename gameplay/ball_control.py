"""
Ball Control System - Intelligent First Touch + Realistic Physics
Now supports: Pre-calculated context from preparation phase
"""

import random
import math
from pygame.math import Vector2
from core.utils import distance, clamp, opponent_will_intercept
from config.constants import *
import core.ends as _ends


# =============================================================================
# A BALL TAKEN IN THE AIR  (5 Dec, Jay: "When players control a pass from the air with their chest do you think
# it's controlled too instantly?")
# =============================================================================
# It was: whatever height it came to him at (up to 2.5 m), the ball was put on the grass at his feet that instant,
# and he could play it as soon as a pass along the ground.  Now:
#  - off his thigh / chest / head it drops to his feet (core/game_objects.py lets an owned ball fall), and he can't
#    play it until it's down (ai/carrier.py) - from chest height (~1.3 m) that's half a second (s = 1/2 g t^2);
#  - a ball in the air is harder to control: real Premier League receivers lose a completed high ball straight
#    away (a "miscontrol") 10-13% of the time, a low (off-the-ground) one 3-6%, a ball along the ground under 2%
#    (StatsBomb open data, 120 matches of 2015/16: dev/aerial_real.py);
#  - above HEAD_FROM he heads it - down to his own feet, or (with a man on him) on to a mate / clear / at goal
#    (gameplay/aerial.py) - he used to "chest" anything up to 2.5 m.  The same matches: 12-16% of completed high
#    balls, the man it reached headed it on.
KNEE_Z     = 0.5            # m: above this he's taken it on his thigh / chest / head and it drops to his feet
VOLLEY_MAX = 1.0            # m: above this he can't play it on first time with his foot
HEAD_FROM  = 1.7            # m: above this he heads it (gameplay/aerial.py CHEST_MAX)
POP_VZ     = {"thigh": (0.3, 0.8), "chest": (0.2, 0.9), "head": (-1.2, -0.4)}   # m/s up off him as he takes it
                            #  (a cushioned chest lifts it a touch; a header is nodded down)
MIS_AIR    = (0.20, 0.04)   # chance it comes off him (worst, best Control - a header: Control and Heading)...
MIS_EASY   = 14.0           # ...more for a ball arriving faster than this (m/s, relative to him, up/down too)...
MIS_FAST   = 0.008          # ...by this per m/s.  (Control 5: ~17%, 12: ~11%, 18: ~6%; over our test matches 13%
                            #  of the balls taken in the air, about 11% of all high balls that reached their man -
                            #  real: 10-13%)
MIS_PRESS  = 1.3            # ...x this with a man on him (within MIS_NEAR m)
MIS_NEAR   = 2.5
MIS_OFF    = (2.5, 6.0)     # m/s: it comes off him at this speed...
MIS_LIFT   = (0.5, 2.5)     # ...popping up this much (m/s)
MIS_BACK   = 0.5            # ...back off his body the way it came (+/- 60 deg) - otherwise knocked on too far
                            #  (+/- 45 deg)
MIS_AT     = 0.3            # m from him: where it comes off his body
HEAD_PRESS = 2.0            # m: a man this close as it comes: he heads it on / clear instead of down to his feet

from collections import Counter
AIR = Counter()             # (counts, for dev/aerial_engine.py)
AIR_LOG = []                # (each ball taken in the air: kind, his Control, how fast it came, a man on him?)


def _air_kind(z_m):
    return "head" if z_m > HEAD_FROM else "chest" if z_m > VOLLEY_MAX else "thigh"


def _miscontrol(receiver, ball, opponents, now, kind):
    """A ball he's taking in the air: does it come off him?  If so it's loose (popped up off him), and True."""
    from core.stats import stat20
    ctrl = stat20(receiver, "Control")
    if kind == "head":
        ctrl = 0.5 * (ctrl + stat20(receiver, "Heading"))
    lo, hi = MIS_AIR
    p = lo + (hi - lo) * (ctrl - 1.0) / 19.0
    rel = Vector2(ball.vel - receiver.vel).length() / M_TO_PX
    rel = math.hypot(rel, ball.vz / M_TO_PX)
    p += MIS_FAST * max(0.0, rel - MIS_EASY)
    pressed = any(o.role != "GK" and getattr(o, "is_active", True) and distance(o.pos, receiver.pos) < MIS_NEAR * M_TO_PX
                  for o in opponents)
    if pressed:
        p *= MIS_PRESS
    if len(AIR_LOG) < 5000:
        AIR_LOG.append((kind, round(ctrl, 1), round(rel, 1), pressed, ball.intended_target is receiver))
    if random.random() >= p:
        return False
    came = Vector2(ball.vel) if ball.vel.length_squared() > 1.0 else Vector2(receiver.facing or Vector2(1, 0))
    came = came.normalize()
    if random.random() < MIS_BACK:
        d = (-came).rotate(random.uniform(-60.0, 60.0))
    else:
        d = came.rotate(random.uniform(-45.0, 45.0))
    ball.owner = None
    off = ball.pos - receiver.pos                               # (it comes off him where it meets him - his
    if off.length() > MIS_AT * M_TO_PX:                         #  chest / head - not where we first let him
        ball.pos = receiver.pos + off.normalize() * MIS_AT * M_TO_PX   # have it, up to a metre out: the ball's
                                                                #  next frame or so of flight)
    ball.vel = d * random.uniform(*MIS_OFF) * M_TO_PX
    ball.vz = random.uniform(*MIS_LIFT) * M_TO_PX
    ball.intended_target = None
    ball.last_toucher = receiver
    ball.last_toucher_team = receiver.team
    ball.last_kick_time = now                                   # (a new ball: off him...)
    ball._aerial_done = now                                     # (...not one to go up for)
    ball._miscontrol = {"player": receiver, "time": now, "kind": kind}   # (for the 3D view)
    receiver.has_ball = False
    receiver._no_touch_until = now + 0.35
    receiver._next_run_touch = now + 0.35
    AIR["mis_" + kind] += 1
    return True


def settle_in_air(player, ball):
    """He's taken it (in his stride, or a loose ball) above his knee: it drops to his feet."""
    if ball.z > KNEE_Z * M_TO_PX:
        ball.vz = random.uniform(*POP_VZ[_air_kind(ball.z / M_TO_PX)]) * M_TO_PX
        ball._drop_for = player


def _take_in_air(receiver, ball, opponents, teammates, now, mechanics, context):
    """The ball's reached him above his knee.  Returns True (it's gone - off him, or headed on) / False (he's
    got it, dropping to his feet) / None (it's not in the air: the normal first touch)."""
    z = ball.z / M_TO_PX
    if z <= KNEE_Z:
        return None
    kind = _air_kind(z)
    AIR["in_air"] += 1
    AIR[kind] += 1
    if kind == "head":
        near = min((distance(o.pos, receiver.pos) for o in opponents
                    if o.role != "GK" and getattr(o, "is_active", True)), default=9e9)
        if near < HEAD_PRESS * M_TO_PX:
            # A man on him: no time to bring it down - he heads it on, clear, or at goal
            import gameplay.aerial as aerial
            ball._aerial_done = getattr(ball, "last_kick_time", None)
            aerial._header(receiver, ball, now, teammates, opponents, True, True)
            AIR["headed_on"] += 1
            return True
    if _miscontrol(receiver, ball, opponents, now, kind):
        return True
    return False


# =============================================================================
# MAIN ENTRY POINT: First Touch Handler
# =============================================================================

def apply_first_touch(receiver, ball, opponents, teammates, current_time, mechanics, prepared_context=None):
    """
    Called when ball arrives at receiver.
    Can use pre-calculated context from preparation phase.

    Returns: True if first-time pass executed (or the ball's gone - off him, headed on), False if controlled
    """

    # Use prepared context if available, otherwise analyze now
    if prepared_context:
        context = prepared_context
    else:
        context = analyze_receiving_context(receiver, ball, opponents, teammates)

    # In the air: a header, or a ball that can come off him - and no first-time pass with his foot above VOLLEY_MAX
    air = _take_in_air(receiver, ball, opponents, teammates, current_time, mechanics, context)
    if air:
        return True
    if air is False and ball.z > VOLLEY_MAX * M_TO_PX:
        touch_intent, touch_direction = choose_first_touch_intent(receiver, context, opponents)
        execute_first_touch_with_physics(receiver, ball, touch_intent, touch_direction, current_time)
        return False

    # Check if we have a planned action
    if 'planned_action' in context:

        # FIRST-TIME PASS
        if context['planned_action'] == 'first_time_pass':
            outlet = context.get('planned_target')
            # He planned it as the ball came (wants_first_time): he plays it unless the pass has been shut off
            # in the meantime - then he takes a touch instead
            # (...and it's still in front of him as he plays it - he's turned to face the ball as it came, and a
            #  ball behind his back can't be played first time: 28 Nov)
            if outlet and not _in_front(receiver, outlet):
                outlet = None if context.get('ft_mode') == "layback" else \
                    find_first_time_outlet(receiver, teammates, opponents, context, mode="pressed", ball=ball)
            if outlet and _in_front(receiver, outlet) and \
                    not opponent_will_intercept(receiver.pos, outlet.pos, opponents, PASS_SPEED):
                execute_first_time_pass(receiver, outlet, ball, current_time, mechanics, opponents)
                return True
            touch_intent, touch_direction = choose_first_touch_intent(receiver, context, opponents)
            execute_first_touch_with_physics(receiver, ball, touch_intent, touch_direction, current_time)
            return False

        # TOUCH (PUSH/SET/KILL)
        else:
            touch_intent = context['planned_action']
            touch_direction = context['planned_direction']
            execute_first_touch_with_physics(receiver, ball, touch_intent, touch_direction, current_time)
            return False

    # No plan - emergency decision

    # Quick first-time check
    import ai.decision_timing as timing
    if context['pressure_urgency'] in ["Immediate", "Crowded"] and timing.has_picture(receiver, ball):
        outlet = find_first_time_outlet(receiver, teammates, opponents, context, mode="pressed", ball=ball)
        if outlet:
            execute_first_time_pass(receiver, outlet, ball, current_time, mechanics, opponents)
            return True

    # Emergency touch
    touch_intent, touch_direction = choose_first_touch_intent(receiver, context, opponents)
    execute_first_touch_with_physics(receiver, ball, touch_intent, touch_direction, current_time)
    return False


# =============================================================================
# FIRST TIME OR A TOUCH?  (24 Nov)
# =============================================================================
# Tracked real matches (Metrica, dev/onball_real.py): about a quarter of passes a player receives he plays on first
# time - 70% when a man is within 3 m as it arrives, ~20% when he's free (a lay-off, a quick ball back, moving it
# on) - and 41% of passes back.  Ours were first time only with a man right on him (1.5 m) or three around him.
FT_PRESS_M      = 3.0     # m: a man this close as it arrives = he's pressed...
FT_CLOSING_TIME = 0.4     # ...or one who'll be that close within this many seconds
FT_LAYBACK      = 0.3     # pressed but hadn't looked around first: chance he lays it back first time to the man who
                          #  gave it him (the one man he knows is there) - otherwise he takes a touch (Jay, 28 Nov)


def wants_first_time(receiver, ball, context):
    """As the ball comes to him: does he mean to play it first time?  "pressed", "free" or None."""
    import ai.decision_timing as timing
    picture = timing.has_picture(receiver, ball)
    near = context.get('nearest_distance', 9999)
    opp = context.get('nearest_opponent')
    pressed = context['pressure_urgency'] == "Crowded" or near < FT_PRESS_M * M_TO_PX
    if not pressed and opp is not None and near < 10.0 * M_TO_PX:
        rel = receiver.pos - opp.pos
        d = rel.length()
        if d > 0:
            closing = opp.vel.dot(rel / d)
            pressed = closing > 0 and (d - FT_PRESS_M * M_TO_PX) / closing < FT_CLOSING_TIME
    # (28 Nov, Jay) Free: never - he takes a touch and decides ("so many stupid one-touch passes when there's no
    # pressure").  Pressed and he'd looked: a short ball to a man he knows is free, if there's a good one.  Pressed
    # and he hadn't: mostly a touch (and he deals with the challenge), sometimes back to the man who gave it him.
    if not pressed:
        return None
    if picture:
        return "pressed"
    return "layback" if random.random() < FT_LAYBACK else None


# =============================================================================
# CONTEXT ANALYSIS (Called during preparation phase)
# =============================================================================

def analyze_receiving_context(receiver, ball, opponents, teammates):
    """
    Analyzes the situation BEFORE the touch.
    
    Returns dict with:
    - pressure_direction: "front", "back", "inside", "outside", "multiple"
    - pressure_urgency: "Calm", "Pressured", "Immediate", "Crowded"
    - exit_lanes: dict with available exit options
    """
    
    # Find nearest opponent
    nearest_opp = None
    nearest_dist = 9999
    
    if opponents:
        nearest_opp = min(opponents, key=lambda o: distance(receiver.pos, o.pos))
        nearest_dist = distance(receiver.pos, nearest_opp.pos)
    
    # --- A) PRESSURE DIRECTION ---
    pressure_direction = calculate_pressure_direction(receiver, nearest_opp, opponents)
    
    # --- B) PRESSURE URGENCY ---
    pressure_urgency = calculate_pressure_urgency(receiver, opponents)
    
    # --- C) EXIT LANES ---
    exit_lanes = identify_exit_lanes(receiver, opponents, teammates)
    
    return {
        'pressure_direction': pressure_direction,
        'pressure_urgency': pressure_urgency,
        'exit_lanes': exit_lanes,
        'nearest_opponent': nearest_opp,
        'nearest_distance': nearest_dist
    }


def calculate_pressure_direction(receiver, nearest_opp, opponents):
    """
    Determines WHERE the pressure is coming from.
    Returns: "front", "back", "inside", "outside", "multiple", or "none"
    """
    
    if not nearest_opp:
        return "none"
    
    # Check if multiple defenders close
    close_defenders = [o for o in opponents if distance(receiver.pos, o.pos) < 4.0 * M_TO_PX]
    
    if len(close_defenders) >= 3:
        return "multiple"
    
    # Vector from receiver to opponent
    to_opp = nearest_opp.pos - receiver.pos
    
    if to_opp.length_squared() == 0:
        return "multiple"
    
    to_opp_norm = to_opp.normalize()
    
    # --- FRONT vs BACK ---
    facing_dot = receiver.facing.dot(to_opp_norm)
    
    if facing_dot > 0.5:
        direction = "front"
    elif facing_dot < -0.5:
        direction = "back"
    else:
        # --- INSIDE vs OUTSIDE ---
        pitch_center_y = HEIGHT / 2
        receiver_side = "left" if receiver.pos.y < pitch_center_y else "right"
        
        if receiver_side == "left":
            if nearest_opp.pos.y > receiver.pos.y + (2 * M_TO_PX):
                direction = "inside"
            elif nearest_opp.pos.y < receiver.pos.y - (2 * M_TO_PX):
                direction = "outside"
            else:
                direction = "front"
        else:
            if nearest_opp.pos.y < receiver.pos.y - (2 * M_TO_PX):
                direction = "inside"
            elif nearest_opp.pos.y > receiver.pos.y + (2 * M_TO_PX):
                direction = "outside"
            else:
                direction = "front"
    
    return direction


def calculate_pressure_urgency(receiver, opponents):
    """
    How urgent is the pressure?
    Returns: "Calm", "Pressured", "Immediate", "Crowded"
    """
    
    if not opponents:
        return "Calm"
    
    nearest_dist = min([distance(receiver.pos, o.pos) for o in opponents])
    nearby_count = len([o for o in opponents if distance(receiver.pos, o.pos) < 5.0 * M_TO_PX])
    
    if nearby_count >= 3:
        return "Crowded"
    
    if nearest_dist < 1.5 * M_TO_PX:
        return "Immediate"
    elif nearest_dist < 3.0 * M_TO_PX:
        return "Pressured"
    elif nearest_dist < 5.0 * M_TO_PX:
        return "Pressured"
    else:
        return "Calm"


def identify_exit_lanes(receiver, opponents, teammates):
    """
    Identifies available exit options (360 degree scan).
    """
    
    exit_lanes = {
        'safe_pass_lanes': [],
        'safe_touch_lanes': [],
        'shield_lanes': []
    }
    
    # --- CHECK PASS LANES ---
    for mate in teammates:
        mate_dist = distance(receiver.pos, mate.pos)
        
        if mate_dist < 5.0 * M_TO_PX:
            continue
        
        nearest_def_to_mate = 999
        if opponents:
            nearest_def_to_mate = min([distance(mate.pos, o.pos) for o in opponents])
        
        if nearest_def_to_mate > 3.0 * M_TO_PX:
            exit_lanes['safe_pass_lanes'].append(mate)
    
    # --- CHECK TOUCH LANES (8 directions) ---
    directions = [
        Vector2(0, -1), Vector2(1, -1).normalize(), Vector2(1, 0), Vector2(1, 1).normalize(),
        Vector2(0, 1), Vector2(-1, 1).normalize(), Vector2(-1, 0), Vector2(-1, -1).normalize()
    ]
    
    for direction in directions:
        check_point = receiver.pos + direction * (4.0 * M_TO_PX)
        
        if not (0 < check_point.x < WIDTH and 0 < check_point.y < HEIGHT):
            continue
        
        lane_clear = True
        for opp in opponents:
            if distance(opp.pos, check_point) < 3.0 * M_TO_PX:
                lane_clear = False
                break
        
        if lane_clear:
            exit_lanes['safe_touch_lanes'].append(direction)
    
    # --- SHIELD LANES ---
    if opponents:
        nearest_opp = min(opponents, key=lambda o: distance(receiver.pos, o.pos))
        shield_dir = (receiver.pos - nearest_opp.pos)
        
        if shield_dir.length_squared() > 0:
            exit_lanes['shield_lanes'].append(shield_dir.normalize())
    
    return exit_lanes


# =============================================================================
# FIRST-TIME PASS
# =============================================================================

FT_ARC = 110.0   # deg either side of the way his body faces: a first-time ball can go this far round (the inside of
                 # the foot across his body) - not behind his back.  (28 Nov, Jay: "so many passes backwards... the
                 # animated player is the wrong way to the match engine": 38% of first-time balls went more than
                 # 120 deg from the way he faced - played behind his back, which the 3D drew as a kick forwards.
                 # Passes from his feet were already turned for - core/kick_angle.py.)


def _in_front(receiver, mate):
    import math
    to = mate.pos - receiver.pos
    f = receiver.facing
    if to.length_squared() == 0 or f.length_squared() == 0:
        return True
    return f.normalize().dot(to.normalize()) >= math.cos(math.radians(FT_ARC))


def find_first_time_outlet(receiver, teammates, opponents, context, fallback=True, mode="pressed", ball=None):
    """(28 Nov) The first-time ball: ai/scoreboard.py first_time_pick - short, in front of him, valued like any
    pass; mode "layback": only back to the man who gave it him.  None: he takes a touch."""
    import ai.scoreboard as scoreboard
    only = None
    if mode == "layback":
        giver = getattr(ball, "last_toucher", None) if ball is not None else None
        if giver is None or giver.team != receiver.team or giver is receiver:
            return None
        only = [giver]
    return scoreboard.first_time_pick(receiver, teammates, opponents, only=only)


def _old_find_first_time_outlet(receiver, teammates, opponents, context, fallback=True):
    """Finds the best outlet for a first-time pass.  fallback: with nobody open, the nearest centre-back / keeper
    (under pressure - get it away); a free man with nobody open just takes a touch instead."""
    
    if not teammates:
        return None
    
    pressure_dir = context['pressure_direction']
    
    best_outlet = None
    best_score = -999
    
    for mate in teammates:
        mate_dist = distance(receiver.pos, mate.pos)
        
        if mate_dist < 5.0 * M_TO_PX or mate_dist > 30.0 * M_TO_PX:
            continue
        
        if opponent_will_intercept(receiver.pos, mate.pos, opponents, PASS_SPEED):
            continue
        
        nearest_def_to_mate = 999
        if opponents:
            nearest_def_to_mate = min([distance(mate.pos, o.pos) for o in opponents])
        
        if nearest_def_to_mate < 3.0 * M_TO_PX:
            continue

        if not _in_front(receiver, mate):
            continue                                    # (28 Nov: not behind his back - see FT_ARC)

        score = 50.0
        score += (30.0 - mate_dist / M_TO_PX)
        score += (nearest_def_to_mate / M_TO_PX) * 2.0
        
        to_mate = (mate.pos - receiver.pos).normalize()
        
        if pressure_dir == "front":
            facing_dot = receiver.facing.dot(to_mate)
            if facing_dot > 0.3:
                score -= 30.0
        
        if score > best_score:
            best_score = score
            best_outlet = mate
    
    if not best_outlet and fallback:
        gk_or_cbs = [p for p in teammates if p.role in ["GK", "LCB", "RCB"] and _in_front(receiver, p)]
        if gk_or_cbs:
            best_outlet = min(gk_or_cbs, key=lambda p: distance(receiver.pos, p.pos))
    
    return best_outlet


def execute_first_time_pass(receiver, outlet, ball, current_time, mechanics, opponents):
    """Executes a first-time pass using proper passing physics."""
    
    mechanics.execute_pass(receiver, outlet, ball, current_time, opponents)

    receiver.state = "first_time_pass"
    receiver.has_ball = False


# =============================================================================
# TOUCH INTENT SELECTION
# =============================================================================

def choose_first_touch_intent(receiver, context, opponents):
    """
    Chooses what TYPE of touch to take.
    Priority: PUSH > SET > KILL
    """
    
    pressure_dir = context['pressure_direction']
    pressure_urgency = context['pressure_urgency']
    exit_lanes = context['exit_lanes']
    
    # PUSH
    if pressure_urgency == "Calm" and exit_lanes['safe_touch_lanes']:
        push_dir = choose_push_direction(receiver, pressure_dir, exit_lanes, opponents)
        if push_dir:
            return "push", push_dir
    
    # SET
    if pressure_urgency in ["Calm", "Pressured"] and exit_lanes['safe_touch_lanes']:
        set_dir = choose_set_direction(receiver, pressure_dir, exit_lanes)
        if set_dir:
            return "set", set_dir
    
    # KILL
    kill_dir = choose_kill_direction(receiver, pressure_dir, exit_lanes)
    return "kill", kill_dir


def choose_push_direction(receiver, pressure_dir, exit_lanes, opponents):
    """Choose direction for PUSH touch."""
    
    goal_pos = Vector2(_ends.goal_x(receiver.team), HEIGHT / 2)
    to_goal = (goal_pos - receiver.pos).normalize()
    
    for lane in exit_lanes['safe_touch_lanes']:
        if lane.dot(to_goal) > 0.5:
            return lane
    
    if exit_lanes['safe_touch_lanes']:
        return exit_lanes['safe_touch_lanes'][0]
    
    return None


def choose_set_direction(receiver, pressure_dir, exit_lanes):
    """Choose direction for SET touch."""
    
    if pressure_dir == "front":
        for lane in exit_lanes['safe_touch_lanes']:
            if receiver.facing.dot(lane) < 0.3:
                return lane
    
    elif pressure_dir == "outside":
        pitch_center = Vector2(WIDTH / 2, HEIGHT / 2)
        to_center = (pitch_center - receiver.pos).normalize()
        for lane in exit_lanes['safe_touch_lanes']:
            if lane.dot(to_center) > 0.5:
                return lane
    
    elif pressure_dir == "inside":
        pitch_center = Vector2(WIDTH / 2, HEIGHT / 2)
        to_center = (pitch_center - receiver.pos).normalize()
        for lane in exit_lanes['safe_touch_lanes']:
            if lane.dot(to_center) < -0.5:
                return lane
    
    elif pressure_dir == "back":
        for lane in exit_lanes['safe_touch_lanes']:
            if receiver.facing.dot(lane) > 0.5:
                return lane
    
    if exit_lanes['safe_touch_lanes']:
        return exit_lanes['safe_touch_lanes'][0]
    
    return None


def choose_kill_direction(receiver, pressure_dir, exit_lanes):
    """Choose direction for KILL touch."""
    
    if exit_lanes['shield_lanes']:
        return exit_lanes['shield_lanes'][0]
    
    return receiver.facing


# =============================================================================
# EXECUTE FIRST TOUCH (WITH REALISTIC PHYSICS!)
# =============================================================================

def execute_first_touch_with_physics(receiver, ball, intent, direction, current_time=None):
    """
    Executes the first touch with REALISTIC ball physics.
    Ball keeps momentum and rolls naturally.
    current_time is stamped on receiver.last_received_time so the carrier
    layer can enforce a settle window before allowing passing decisions.
    """
    
    # Touch distances
    if intent == "push":
        touch_distance = 4.0 * M_TO_PX
    elif intent == "set":
        touch_distance = 1.5 * M_TO_PX
    else:  # kill
        touch_distance = 0.5 * M_TO_PX
    
    # Cushion based on intent
    if intent == "kill":
        speed_mult = 0.2
    elif intent == "set":
        speed_mult = 0.4
    else:  # push
        speed_mult = 0.7
    
    # Player contribution
    player_contribution = receiver.vel * 0.3
    
    # Touch velocity
    touch_velocity = (ball.vel * speed_mult) + player_contribution + (direction * touch_distance * 2.0)
    
    # Clamp speed
    max_touch_speed = DRIBBLE_SPEED * 1.2
    if touch_velocity.length() > max_touch_speed:
        touch_velocity = touch_velocity.normalize() * max_touch_speed
    
    # Apply physics
    ball.vel = touch_velocity
    z = ball.z / M_TO_PX
    if z > KNEE_Z:
        # (5 Dec) taken on his thigh / chest / head: it stays up there and drops to his feet (core/game_objects.py)
        ball.vz = random.uniform(*POP_VZ[_air_kind(z)]) * M_TO_PX
        ball._drop_for = receiver
    else:
        ball.z = 0
        ball.vz = 0
    
    # Update receiver
    receiver.has_ball = True
    ball.owner = receiver
    ball.last_toucher = receiver
    ball.last_toucher_team = receiver.team
    receiver.facing = direction
    receiver.state = f"touch_{intent}"
    # Stamp receive time so carrier.py can enforce the settle window
    receiver.last_received_time = current_time if current_time is not None else -10.0


# =============================================================================
# DRIBBLE EXECUTION
# =============================================================================

def execute_dribble(dribbler, target_pos, ball, current_time, speed_mult=1.0):
    """Player dribbles toward a target position.

    speed_mult is stored on the player so _calculate_movement_speed() can
    read it.  This is how the carrier layer requests different speeds:
      0.25 → shield (barely moving)
      0.90 → normal dribble
      1.10 → sidestep burst
    Without this, the parameter was silently ignored and every dribble ran
    at the same 80-95% dribble-efficiency speed regardless of intent.
    """
    # Keep dribble targets safely inside the pitch (players now have
    # momentum, so a target on the line would carry the ball out)
    from config.constants import WIDTH, HEIGHT, M_TO_PX
    margin = 1.6 * M_TO_PX
    tx = min(max(target_pos.x, margin), WIDTH - margin)
    ty = min(max(target_pos.y, margin), HEIGHT - margin)
    dribbler.target = Vector2(tx, ty)
    dribbler.state = "dribble"
    dribbler._dribble_speed_mult = speed_mult   # consumed by _calculate_movement_speed
