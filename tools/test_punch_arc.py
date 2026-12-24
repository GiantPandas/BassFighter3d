"""Unit tests for the hook-arc geometry in kimodo_punch_constraint.py.

Runs WITHOUT torch/kimodo (the tested functions are pure python; the module's
heavy imports live inside main()). Verifies the constraint tool's new hook
path authors a real arc instead of a straight guard->impact rail:

  python tools/test_punch_arc.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kimodo_punch_constraint import hook_waypoints, spread_frames  # noqa: E402

GUARD = (-0.18, 1.38, 0.18)
IMPACT = (-0.05, 1.33, 0.70)
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("  " + detail if detail else ""))
    if not cond:
        fails.append(name)


# --- hook_waypoints: shape ---
wps = hook_waypoints(GUARD, IMPACT, 0.28, 3)
check("waypoint count", len(wps) == 3, str(len(wps)))

# endpoints excluded; interior points strictly between in z (forward swing)
zs = [w[2] for w in wps]
check("z monotonic guard->impact", zs[0] < zs[1] < zs[2] and GUARD[2] < zs[0] and zs[2] < IMPACT[2],
      f"zs={[round(z, 3) for z in zs]}")

# the arc bulges to the striker's RIGHT (negative x) beyond the chord:
# at the apex (t=0.5 for n=3 midpoint... n=3 -> t=0.25/0.5/0.75; middle wp = apex)
apex = wps[1]
chord_x_at_apex_z = None
# chord param: z(t) = gz + t*(iz-gz) -> t at apex z
t_at = (apex[2] - GUARD[2]) / (IMPACT[2] - GUARD[2])
chord_x = GUARD[0] + t_at * (IMPACT[0] - GUARD[0])
check("apex bulges right of chord", apex[0] < chord_x - 0.2,
      f"apex_x={apex[0]:.3f} chord_x={chord_x:.3f} bulge={chord_x - apex[0]:.3f}m")

# y stays within the guard/impact band (no vertical crazy)
check("y within band", min(GUARD[1], IMPACT[1]) - 0.05 <= apex[1] <= max(GUARD[1], IMPACT[1]) + 0.05,
      f"apex_y={apex[1]:.3f}")

# bulge=0 collapses to (near) the straight chord
flat = hook_waypoints(GUARD, IMPACT, 0.0, 3)
max_dev = max(abs(f[0] - (GUARD[0] + t * (IMPACT[0] - GUARD[0])))
              for f, t in zip(flat, (0.25, 0.5, 0.75)))
check("bulge=0 -> straight chord", max_dev < 0.02, f"max_dev={max_dev:.4f}")

# degenerate guard==impact does not crash
deg = hook_waypoints((0, 1, 0), (0, 1, 0), 0.3, 2)
check("degenerate endpoints safe", len(deg) == 2 and deg[0][0] < 0, str([tuple(round(v, 2) for v in p) for p in deg]))

# --- spread_frames ---
fr = spread_frames(3, 22)
check("frames count", len(fr) == 5, str(fr))
check("frames endpoints", fr[0] == 0 and fr[-1] == 22, str(fr))
check("frames strictly increasing", all(b > a for a, b in zip(fr, fr[1:])), str(fr))

fr_small = spread_frames(3, 2)   # impact too small -> bumped, still valid
check("tiny impact bumped", fr_small[0] == 0 and fr_small[-1] == 5
      and all(b > a for a, b in zip(fr_small, fr_small[1:])), str(fr_small))

fr_zero = spread_frames(0, 28)   # straight path: [0, 28]
check("zero waypoints = straight", fr_zero == [0, 28], str(fr_zero))

print()
if fails:
    print(f"{len(fails)} FAILURES: {fails}")
    sys.exit(1)
print("all hook-arc geometry tests passed")