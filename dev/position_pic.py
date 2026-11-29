"""Pictures of off-the-ball moments (29 Nov) from a dev/positions.py log.

Always drawn with the team on the ball attacking left to right:
  yellow = the man on the ball; blue = his team-mates, with an arrow to where each is heading and what he's doing;
  red = the other team (faint arrows: where they're heading).  Beside the pitch: each team-mate, how far his nearest
  marker is, and the chance a pass to him gets there right now (green = on, amber = risky, red = not on).
usage: python dev/position_pic.py <log.json> <out dir> [how many=8] [first number=1]
"""
import json, os, sys, math
from PIL import Image, ImageDraw, ImageFont

S, M = 8, 20
PANEL = 330
TOP = 56
W, H = 110 * S + 2 * M + PANEL, 70 * S + 2 * M + TOP
FB = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 15)
F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
FSB = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 12)
FM = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 12)
WHAT = {"support": "support", "run": "run", "hold": "hold", "defend": "defend", "press": "press", "chase": "chase",
        "intercept": "intercept", "guard": "keeper", "shield": "shield", "clear": "clear"}


def P(a, l):
    return (M + a * S, M + TOP + (l + 35) * S)


def arrow(dr, x0, y0, x1, y1, col, w=2, dash=False):
    L = math.hypot(x1 - x0, y1 - y0)
    if L < 6:
        return
    if dash:
        n = int(L // 8)
        for i in range(0, n, 2):
            a, b = i / n, min(1, (i + 1) / n)
            dr.line([x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b], fill=col, width=w)
    else:
        dr.line([x0, y0, x1, y1], fill=col, width=w)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    h = 8
    dr.polygon([(x1, y1), (x1 - ux * h - uy * h * 0.5, y1 - uy * h + ux * h * 0.5),
                (x1 - ux * h + uy * h * 0.5, y1 - uy * h - ux * h * 0.5)], fill=col)


def third(a):
    return "their third" if a > 73 else "the middle third" if a > 37 else "his own third"


def picture(d, num):
    img = Image.new("RGB", (W, H), (20, 24, 28))
    dr = ImageDraw.Draw(img)
    dr.rectangle([P(0, -35), P(110, 35)], fill=(44, 104, 52), outline=(230, 230, 230), width=2)
    dr.line([P(55, -35), P(55, 35)], fill=(230, 230, 230), width=2)
    cx, cy = P(55, 0); dr.ellipse([cx - 9.15 * S, cy - 9.15 * S, cx + 9.15 * S, cy + 9.15 * S], outline=(230, 230, 230), width=2)
    for a0, a1 in ((0, 16.5), (93.5, 110)):
        dr.rectangle([P(a0, -20.16), P(a1, 20.16)], outline=(230, 230, 230), width=2)
    for a0, a1 in ((0, 5.5), (104.5, 110)):
        dr.rectangle([P(a0, -9.16), P(a1, 9.16)], outline=(230, 230, 230), width=2)
    for a in (37, 73):                                       # (the thirds, faintly)
        x, _ = P(a, 0); dr.line([x, P(0, -35)[1], x, P(0, 35)[1]], fill=(70, 130, 78), width=1)
    dr.text((M, 8), f"Moment P{num}", font=FB, fill=(255, 255, 255))
    dr.text((M + 120, 8), f"Blue on the ball, attacking  →   {d['carrier']} has it in {third(d['a'])}, "
            + (f"pressed (man {d['near_carrier']:.0f} m away)" if d["pressed"] else f"not pressed (nearest man {d['near_carrier']:.0f} m)"),
            font=F, fill=(230, 230, 230))
    dr.text((M + 120, 28), "arrows = where each man is heading;  dashed orange = a run he's making", font=F, fill=(170, 180, 190))
    for o in d["opps"]:                                      # theirs
        x, y = P(o["a"], o["l"]); tx, ty = P(o["ta"], o["tl"])
        arrow(dr, x, y, tx, ty, (240, 140, 140), 1)
        dr.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(220, 60, 60), outline=(255, 255, 255))
        dr.text((x + 7, y + 2), o["role"], font=F, fill=(255, 200, 200))
    for m in d["mates"]:                                     # ours
        x, y = P(m["a"], m["l"]); tx, ty = P(m["ta"], m["tl"])
        run = m.get("run")
        arrow(dr, x, y, tx, ty, (255, 170, 40) if run else (150, 200, 255), 3 if run else 2, dash=bool(run))
        dr.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(60, 110, 230), outline=(255, 255, 255), width=2)
        dr.text((x + 8, y - 15), m["role"], font=FSB, fill=(220, 235, 255))
    x, y = P(d["a"], d["l"])
    dr.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(250, 220, 40), outline=(20, 20, 20), width=2)
    dr.ellipse([x + 6, y + 3, x + 12, y + 9], fill=(255, 255, 255), outline=(0, 0, 0))
    dr.text((x + 11, y - 18), d["carrier"], font=FSB, fill=(255, 240, 150))
    # panel
    px = M + 110 * S + 16
    dr.text((px, TOP + M), "His team-mates", font=FB, fill=(255, 255, 255))
    dr.text((px, TOP + M + 22), "who      doing          marker   pass", font=FM, fill=(160, 170, 180))
    order = sorted([m for m in d["mates"] if not m["gk"]], key=lambda m: -m["a"])
    yy = TOP + M + 42
    for m in order:
        doing = ("run: " + m["run"].replace("_", " ")) if m.get("run") else WHAT.get(m["state"], m["state"])
        p = m["p"]
        col = (110, 220, 110) if p >= 0.8 else (240, 190, 60) if p >= 0.6 else (240, 90, 90)
        dr.text((px, yy), f"{m['role']:<8} {doing[:14]:<14} {m['marker']:>4.0f} m", font=FM, fill=(225, 230, 235))
        dr.text((px + 262, yy), f"{100 * p:>3.0f}%", font=FM, fill=col)
        yy += 19
    yy += 10
    dr.text((px, yy), "marker = his nearest opponent", font=F, fill=(150, 160, 170)); yy += 16
    dr.text((px, yy), "pass = chance a pass to him gets", font=F, fill=(150, 160, 170)); yy += 16
    dr.text((px, yy), "there right now", font=F, fill=(150, 160, 170)); yy += 22
    free_ahead = [m for m in order if m["ahead"] > 3 and m["p"] >= 0.8]
    dr.text((px, yy), f"Free ahead of the ball: {len(free_ahead)}", font=FSB,
            fill=(110, 220, 110) if free_ahead else (240, 90, 90))
    return img


def pick(moments, n):
    """A spread: own third / middle / their third, both teams, not too close together in time."""
    bands = {"own": [], "mid": [], "fin": []}
    for d in moments:
        bands["own" if d["a"] <= 37 else "mid" if d["a"] <= 73 else "fin"].append(d)
    want = {"own": round(n * 0.3), "mid": round(n * 0.4)}
    want["fin"] = n - want["own"] - want["mid"]
    out = []
    for k, lst in bands.items():
        if not lst:
            continue
        step = max(1, len(lst) // max(1, want[k]))
        out += lst[::step][:want[k]]
    return sorted(out, key=lambda d: d["t"])[:n]


if __name__ == "__main__":
    log, od = sys.argv[1], sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    first = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    os.makedirs(od, exist_ok=True)
    chosen = pick(json.load(open(log)), n)
    for i, d in enumerate(chosen):
        picture(d, first + i).save(os.path.join(od, f"P{first + i:02d}.png"))
    json.dump(chosen, open(os.path.join(od, "moments.json"), "w"))
    print("pictures", len(chosen))
