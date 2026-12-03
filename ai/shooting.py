from pygame.math import Vector2
from core.utils import distance, clamp, opponent_will_intercept, angle_between
from config.constants import WIDTH, HEIGHT, M_TO_PX, PASS_SPEED
import core.ends as _ends

def evaluate_shoot_decision(carrier, opponents, teammates):
    """
    Decides YES/NO on shooting using a Deduction Model.
    Start Score: 100 (Perfect Shot). Threshold: 50.
    
    🔧 FIXED VERSION - Players now shoot from realistic distances!
    """
    
    # --- 1. SETUP ---
    goal_pos = Vector2(_ends.goal_x(carrier.team), HEIGHT / 2)
    to_goal = goal_pos - carrier.pos
    dist_m = to_goal.length() / M_TO_PX
    
    attack_dir = Vector2(_ends.sign(carrier.team), 0.0)
    angle_deviation = angle_between(to_goal.normalize(), attack_dir)
    
    finishing = carrier.attributes.get("Finishing", 10)
    teamwork = carrier.attributes.get("Teamwork", 10)

    # --- 2. HARD GATES (Absolutely NO shooting) ---
    if dist_m > 30.0: return False, 0.0  # Too far (30m = 33 yards max)
    if angle_deviation > 70: return False, 0.0  # Too wide
    
    # NEW: Don't shoot if you're in your own half (too desperate!)
    if _ends.attacks_right(carrier.team) and carrier.pos.x < WIDTH * 0.5:
        return False, 0.0
    elif not _ends.attacks_right(carrier.team) and carrier.pos.x > WIDTH * 0.5:
        return False, 0.0

    # --- 2b. FAST TRACK: Inside the penalty area, facing goal → ALWAYS shoot.
    # Real players don't run a scoring model from 12 yards — they just pull the trigger.
    # Gate: within 16.5 m (penalty area depth), angle less than 45°.
    # We keep the "being literally tackled" (< 1.5 m) as the only exception —
    # if a defender is that close the shot almost certainly gets blocked/deflected.
    if dist_m <= 16.5 and angle_deviation < 45:
        nearest_def_now = 999
        if opponents:
            nearest_def_now = min(distance(carrier.pos, o.pos) for o in opponents)
        # ...but a man CLEAN THROUGH doesn't hit it from the edge of the box: he takes it on
        # towards the penalty spot (a calmer man a bit closer) unless a defender is about to
        # catch him or the keeper comes rushing out at him.
        if dist_m > _close_in(carrier) and _clean_through(carrier, opponents, goal_pos, nearest_def_now):
            return False, 0.0
        if nearest_def_now > 1.5 * M_TO_PX:
            return True, 100.0

    # --- 3. DEDUCTIONS (Start at 100) ---
    score = 100.0
    
    # A. DISTANCE.  From outside the box it takes a real shooter (Long Shots) and a reason not to do
    # something better: about a third of real shots come from outside the box (Opta, Premier League
    # 2024-25: 31.7%) - here it was over half, because almost anyone with a sight of goal from 20-25 m hit it.
    if dist_m < 8.0:
        deduction = 0.0
    elif dist_m < 16.5:
        deduction = 10.0
    elif dist_m < 20.0:
        deduction = LONG_DED[0]
    elif dist_m < 25.0:
        deduction = LONG_DED[1]
    else:
        deduction = LONG_DED[2]
    score -= deduction
    if dist_m >= 16.5:
        ls = carrier.attributes.get("Long Shots", finishing)
        if ls > 25:
            ls /= 5.0
        score += (ls - 12.0) * LONG_SKILL

    # B. ANGLE (Same as before)
    if angle_deviation > 45: 
        score -= 25.0  # Very wide
    elif angle_deviation > 25: 
        score -= 10.0  # Slightly wide
        
    # C. PRESSURE & BLOCKERS
    nearest_def_dist = 999
    blockers_in_way = count_defenders_in_cone(carrier.pos, goal_pos, opponents)
    
    if opponents:
        nearest_def_dist = min([distance(carrier.pos, o.pos) for o in opponents])

    # Pressure Penalties
    if nearest_def_dist < 1.5 * M_TO_PX: 
        score -= 25.0  # Being tackled!
    elif nearest_def_dist < 3.0 * M_TO_PX: 
        score -= 10.0  # Defender close
    
    # Blocker Penalties
    if blockers_in_way > 0:
        closest_blocker_dist = 999
        for o in opponents:
            if is_in_cone(carrier.pos, goal_pos, o.pos):
                d = distance(carrier.pos, o.pos)
                if d < closest_blocker_dist: 
                    closest_blocker_dist = d
        
        # Only penalize if blocker is REALLY close
        if closest_blocker_dist < 4.0 * M_TO_PX: 
            score -= 15.0  # Close blocker
        elif closest_blocker_dist < 8.0 * M_TO_PX:
            score -= 8.0  # Distant blocker
             
        # Multiple blockers
        if blockers_in_way >= 2: 
            score -= 10.0

    # D. CONTEXT - Should I do something else instead?

    # 1. Sweaty Pass Option (tap-in for teammate)
    is_opposed = nearest_def_dist < 3.0 * M_TO_PX
    bad_angle = angle_deviation > 25
    
    # Only suggest passing if you're in a BAD position - or a long way out with a man better placed
    if (is_opposed or bad_angle or dist_m >= 16.5) and check_sweaty_option(carrier, teammates, opponents, goal_pos):
        pass_penalty = 10.0 + (teamwork * 0.5)  # Reduced penalty
        score -= pass_penalty

    # 2. Room to run: a long way out with nobody in front of him, he drives on into the box instead
    if dist_m >= LONG_DRIVE_FROM and not _blocked_ahead(carrier, goal_pos, opponents):
        score -= LONG_DRIVE_ON

    # E. 🔧 FIXED: Finishing Stat Bonus (was dividing by 100, should be 20!)
    finishing_bonus = (finishing / 20.0) * 10.0  # Now gives up to +10 points!
    score += finishing_bonus

    # F. BONUS: Reward shooting from the "sweet spot" (10-18m)
    if 10.0 <= dist_m <= 18.0:
        score += 8.0  # Good position — but keep the threshold high enough to prefer build-up

    # G. CLEAN THROUGH: he doesn't shoot from distance - he runs at the keeper.
    # (This used to be a big BONUS for shooting, so a man clean through fired
    # from 25-30 m.)  Through on goal, a real player carries it on and shoots
    # from inside the box (the fast track above) - unless a defender is about
    # to catch him or the keeper is rushing out at him, then he hits it now.
    # ("Clean through" used to need no defender within 8 m - so a man with a defender trailing
    # 3-4 m behind him, never going to catch him, still fired from 20-25 m.)
    if dist_m > BREAKAWAY_SHOOT and _clean_through(carrier, opponents, goal_pos, nearest_def_dist):
        return False, 0.0

    # --- 4. VERDICT ---
    final_score = clamp(score, 0.0, 100.0)
    should_shoot = final_score >= 62.0

    return should_shoot, final_score


LONG_DED       = (28.0, 42.0, 55.0)  # off the score from 16.5-20 m, 20-25 m, 25-30 m (was 25 / 40 / 50 from 16 m)
LONG_SKILL     = 1.5                 # per point of Long Shots above 12 (below 12: less keen)
LONG_DRIVE_FROM = 18.0               # m: further out than this with room in front of him...
LONG_DRIVE_ON  = 15.0                # ...he'd rather carry it on
AHEAD_M        = 7.0                 # (room: no defender within this, goal-side of him...
AHEAD_WIDE     = 4.0                 #  ...and this far either side of his line to goal)


def _blocked_ahead(carrier, goal_pos, opponents):
    to_goal = goal_pos - carrier.pos
    d = to_goal.length()
    if d < 1e-6:
        return True
    for o in (opponents or []):
        rel = o.pos - carrier.pos
        ahead = rel.dot(to_goal) / d
        if 0 < ahead < AHEAD_M * M_TO_PX and abs(rel.cross(to_goal)) / d < AHEAD_WIDE * M_TO_PX:
            return True
    return False


# Clean through (_clean_through): no defender within THROUGH_ROOM of him, none goal-side in his way,
# none who'll be on him within BREAKAWAY_CATCH seconds, and the keeper not within KEEPER_RUSH_M of him.
BREAKAWAY_SHOOT = 16.5    # m: outside the box, clean through, he doesn't shoot - he carries it on...
BREAKAWAY_CATCH = 1.0     # s
KEEPER_RUSH_M   = 6.5     # m (keeper this close: hit it now)


BREAKAWAY_CLOSE = 11.0    # m: clean through inside the box, he goes on to about the penalty spot...
CLOSE_PER_COMPOSURE = 0.3 # ...a metre closer for every ~3 points of Composure above 10 (8-14 m)


def _close_in(carrier):
    comp = carrier.attributes.get("Composure", 10)
    return clamp(BREAKAWAY_CLOSE - (comp - 10) * CLOSE_PER_COMPOSURE, 8.0, 14.0)


def _clean_through(carrier, opponents, goal_pos, nearest_def, keeper_check=True):
    """Nobody to beat but the keeper: no defender on him, none goal-side of him (nearer the goal and
    roughly in his way) and none about to catch him from behind - and the keeper isn't rushing out."""
    if opponents and nearest_def <= THROUGH_ROOM * M_TO_PX:
        return False
    to_goal = goal_pos - carrier.pos
    d_goal = to_goal.length()
    if d_goal < 1e-6:
        return False
    for o in (opponents or []):
        rel = o.pos - carrier.pos
        ahead = rel.dot(to_goal) / d_goal                       # how far towards the goal he is
        if ahead > -1.0 * M_TO_PX and abs(rel.cross(to_goal)) / d_goal < max(3.0 * M_TO_PX, ahead * 0.7):
            return False                                        # goal-side, in his way
        if _closing_on(o, carrier, BREAKAWAY_CATCH):
            return False
    return not (keeper_check and _keeper_rushing(carrier, goal_pos))


def clean_through(carrier, outfield_opponents, goal_pos):
    """(For the keeper: is this man through on me with nobody else to beat?)"""
    nd = min((distance(carrier.pos, o.pos) for o in outfield_opponents), default=999.0)
    return _clean_through(carrier, outfield_opponents, goal_pos, nd, keeper_check=False)


THROUGH_ROOM = 3.0        # m: no defender closer than this...


def _closing_on(o, carrier, within_s):
    rel = carrier.pos - o.pos
    d = rel.length()
    if d < 1e-6:
        return True
    closing = o.vel.dot(rel / d) - carrier.vel.dot(rel / d)       # px/s he's gaining
    return d - max(0.0, closing) * within_s < 2.0 * M_TO_PX


def _keeper_rushing(carrier, goal_pos):
    try:
        import core.world as world
        keeper = next((o for o in world.opponents_of(carrier) if o.role == "GK"), None)
    except Exception:
        keeper = None
    if keeper is None:
        return False
    return distance(keeper.pos, carrier.pos) < KEEPER_RUSH_M * M_TO_PX


# --- SHOOTING SPECIFIC HELPERS (Same as before) ---

def count_defenders_in_cone(start, end, defenders):
    """Counts how many defenders are blocking the shot"""
    count = 0
    if not defenders: return 0
    for d in defenders:
        if is_in_cone(start, end, d.pos):
            count += 1
    return count


def is_in_cone(start, end, point):
    """Checks if a point is in the shooting cone"""
    to_end = end - start
    length = to_end.length()
    if length == 0:
        return False
    
    direction = to_end.normalize()
    to_point = point - start
    
    # Project point onto line
    proj = to_point.dot(direction)
    
    # Check if in front and not behind
    if 0 < proj < length:
        # Check perpendicular distance (width of cone)
        perp_dist = (to_point - direction * proj).length()
        if perp_dist < 2.5 * M_TO_PX: 
            return True
    return False


def check_sweaty_option(carrier, teammates, opponents, goal_pos):
    """
    Checks if there's a teammate in a much better position
    (closer to goal with clear pass lane)
    """
    dist_to_goal = distance(carrier.pos, goal_pos)
    
    for mate in teammates:
        d_mate_goal = distance(mate.pos, goal_pos)
        
        # Teammate must be significantly closer (at least 5m)
        if d_mate_goal < (dist_to_goal - 5.0 * M_TO_PX) and d_mate_goal < 15 * M_TO_PX:
            # And the pass must be clear
            if not opponent_will_intercept(carrier.pos, mate.pos, opponents, PASS_SPEED):
                return True
    
    return False