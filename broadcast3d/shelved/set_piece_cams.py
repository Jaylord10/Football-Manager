"""SHELVED (2 Dec 2026, Jay: "for free kicks and corners id just like the normal tv view please").

The TV director's cut-away cameras for set pieces: for a free kick within shooting range, behind the taker looking
over the wall at the goal; for a corner, high over the corner flag looking across the box.  Nothing imports this
file - it's just kept safe here.

To put it back:
  1. paste `_viewer_set_piece_cam` (below) into broadcast3d/viewer.py, above `TV_FOV`, and add
     `Viewer._set_piece_cam = _viewer_set_piece_cam` with the other Viewer assignments;
  2. in the TV branch of the camera code, straight after `self.camLens.setFov(self.cam_fov)`, put `CALL`.
"""

CALL = '''
            sp = self._set_piece_cam(fr, bx, by, dt)                        # (a free kick near the box, a corner:
            if sp is not None:                                              #  cut to a closer camera, as TV does)
                (px_, py_, pz_), (lx_, ly_, lz_), f_ = sp
                self.cam.setPos(px_, py_, pz_)
                self.cam.lookAt(lx_, ly_, lz_)
                self.camLens.setFov(f_)
'''

# (needs `math`, `HX`, `HY` from viewer.py)
def _viewer_set_piece_cam(self, fr, bx, by, dt):
    """A free kick within shooting range: behind the taker, looking over the wall at the goal.  A corner: high
    over the corner of the pitch, looking across the box.  The TV director cuts to it while the kick's set up and
    holds it a moment after (the ball on its way), then cuts back to the gantry.  -> (pos, look at, fov) or None"""
    r = fr.get("r")
    st = getattr(self, "_sp", None)
    kind = {"corner_kick": "corner"}.get(r[0], r[0]) if r else None    # (1 Dec: the engine calls it "corner_kick" -
    if kind in ("free_kick", "corner") and not fr.get("c"):           #  so this camera never came on for corners)
        if st is None or st["kind"] != kind or st.get("done"):
            sx = 1 if bx > 0 else -1
            gx = sx * HX
            if kind == "corner":
                sy = 1 if by > 0 else -1
                st = {"kind": "corner", "t": 0.0, "after": 0.0,
                      "pos": (sx * (HX - 1.5), sy * (HY - 1.5), 9.0), "look": (sx * (HX - 8.0), -sy * 1.0, 0.0),
                      "fov": 46.0}           # (1 Dec: the goal and the six-yard box in the picture, not cut off)
            else:
                d = math.hypot(gx - bx, by)
                if d > 32.0 or d < 9.0:
                    self._sp = None
                    return None
                ux, uy = (bx - gx) / d, by / d
                px_ = max(-HX + 0.5, min(HX - 0.5, bx + ux * 8.5))
                py_ = max(-HY + 0.5, min(HY - 0.5, by + uy * 8.5))
                st = {"kind": "free_kick", "t": 0.0, "after": 0.0, "pos": (px_, py_, 2.6),
                      "look": (gx, 0.0, 1.1), "fov": 42.0}
            self._sp = st
        st["t"] += dt
        return (st["pos"], st["look"], st["fov"]) if st["t"] > 1.2 else None
    if st is not None and not st.get("done"):
        if st["t"] > 1.2 and st["after"] < 0.8 and not fr.get("c"):       # (the kick's taken: a moment more)
            st["after"] += dt
            return st["pos"], st["look"], st["fov"]
        st["done"] = True
    return None
