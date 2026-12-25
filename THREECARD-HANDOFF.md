# Threecard handoff — BassFighter3d animation tasks

**From:** Minty (hermes-Minty, Linux box) · **Date:** 2026-12-24 · **Repo:** https://github.com/GiantPandas/BassFighter3d (`main`)

You're picking up two animation tasks Minty can't finish here. **Kimodo (the text-to-motion model) is NOT installed on Threecard**, so you can't run stage 1 (BVH generation). Everything below is scoped so you can still do the work: the left-hand fix is fully testable without Kimodo, and the hook/arc task has a no-Kimodo path (Task 2).

## Setup

- Clone the repo. You need **Godot 4.7.2** + **Blender 4.2** (headless). Minty keeps them at `~/godot` and `~/blender`; install your own if missing — **ask Raver before installing software** (standing rule).
- The pipeline is `tools/make_anim.py` (one command: gen → retarget → Godot import → register → render skeleton GIF). Run `python3 tools/make_anim.py --help`. Stages **2–5** (retarget / import / register / render) need only Blender + Godot + an existing BVH. Stage **1** (gen) needs Kimodo — **skip it with `--skip-gen`** and reuse a BVH from `tools/test_data/`.
- No-Kimodo test loop (retarget an existing BVH → GIF):

  ```
  python3 tools/make_anim.py <name> --type punch --skip-gen --seed 7 --impact-frame 22
  ```

## Task 1 — LEFT-HAND FIST BUG  *(fully testable without Kimodo)*

> **RESOLVED 2026-12-24** (Windows/godotgamedev session) — both hands now fold
> the fingers **down into the palm** (a true fist). This corrects the earlier
> "geometric axis" resolution, which used the wrong axis.
>
> - **Root cause:** the first geometric fix curled about
>   `d × perp(palm_centre − mid)` ("move the tail toward the palm"). But `d` and
>   `perp(...)` both lie IN the palm plane, so that axis comes out **parallel to
>   the palm normal** — rotating about it swept the fingers **within the palm
>   plane**, folding them **sideWAYS into each other** (adduction), not down into
>   the palm. Raver caught it on the rendered hand. The tip→palm metric **could
>   not see this**: adducted tips also land near the palm centre, so the build
>   passed the metric + the open-hand negative control while still a sideways claw.
> - **Fix (`tools/moc_import.py` → `compute_geo_curl_axes`):** the curl axis is
>   now the true **flexion axis** `a = d × n_palm` (finger direction × palm
>   normal). It lies IN the palm plane, perpendicular to the finger, so rotation
>   swings the fingertip **out of the palm plane toward the palm surface** — a
>   real fist. `a` is mathematically ⊥ to `n_palm` (the old axis was ∥ to it).
>   Mapped into the bone rest-local frame (`R0ᵀ @ a`) so the curl stays
>   hand-attached when posed; the **sign** is auto-decided per hand by a trial
>   curl of the middle-finger chain (tip landing closest to the palm = flexion;
>   hyper-extension throws it far away). The `d × n` cross product already
>   handles the L/R mirror. Rig-independent; `--axis_l`/`--sign_l` remain a
>   legacy escape hatch, and `make_anim.py --axis-l` defaults to geometric.
> - **Verified direction-aware (the metric that actually matters):**
>   - `tools/probe_adduction.py` (Blender, rest rig): old axis is 0°/180° from
>     the palm normal, curl displacement out-of-plane ≈ 0.001 vs in-plane ≈ 0.028
>     → **adduction**. New axis is **90.0°** from the palm normal on all 8 finger
>     bones, out-of-plane ≈ 0.024 dominates → **flexion**.
>   - `tools/probe_sign_test.py`: sign +1 with `d × n` folds the tip into the
>     palm on BOTH hands (tip→palm 0.053 R / 0.052 L) vs 0.100/0.101 for
>     hyper-extension → +1 is correct, and the mirror is handled.
>   - `tools/probe_hands_verify.gd` (Godot, posed clip, impact frame): seg2 curl
>     **91–108°** with tips 0.017–0.048 from the palm → deep curl into the palm.
>   - `tools/render_hand_closeup.gd` (Godot, `HAND_MESH=1` for the real mesh):
>     zoomed per-hand render built from the hand's palm frame. The skeleton SIDE
>     view shows the fingers hooking **down into the palm**; the mesh is skinned
>     (40 finger joints) so the pose shows on the hand.
> - **Lesson for future hand work:** tip→palm distance **cannot distinguish**
>   flexion from adduction (both land near the palm). To verify a fist, check the
>   curl axis is ⊥ the palm normal (flexion) / ∥ it (adduction), or render from
>   the **side** where the curl plane is visible. Use `render_hand_closeup.gd`;
>   full-body GIF frames are too small to judge fingers.
> - **Note on the old "anti-parallel X axes" claim:** on the base rig's rest
>   frames the mirror is exact (axis |dot| = 1.00; only `thumb_01` differs). The
>   left-hand failure was the *wrong axis* (adduction), not a rig asymmetry.
>
> **Thumb follow-up (same day) — the fist read as THUMBS-DOWN.** With the fingers
> fixed, Raver flagged the thumb: it rode the *finger* flexion axis `d × n_palm`
> and reused the middle-finger sign, so it swung **down past the wrist** instead
> of wrapping. A fist's thumb moves in **opposition/adduction** — it sweeps across
> the palm over the curled fingers, a different plane than "down into the palm."
> - **Fix (`compute_geo_curl_axes`):** the thumb now curls about a **target-driven
>   axis** `d × (T − h)` toward the **knuckle line** `T` = midpoint of the 4 MCP
>   knuckles (computable in rest space, rig-independent), and its **sign is
>   calibrated per hand by its own trial curl** (thumb chain → knuckle line),
>   separate from the finger sign. Fingers keep `d × n_palm`.
> - **Verified:** `tools/probe_thumb.py` searches axis+sign against the curled
>   finger-mass target — thumb-tip distance **0.092 → 0.042**, and the tip lifts
>   from *below* the finger mass (z 1.301 = literally thumbs-down) to *above* it
>   (z 1.451). Mesh close-ups (punch + guard hand) both show a clenched fist with
>   the thumb wrapped over the front of the curled fingers; skeleton tip-to-wrist
>   is identical L/R (0.1299 / 0.1302). **Caveat:** `render_hand_closeup.gd`'s
>   per-hand camera can misread a curled hand as open — confirm with a full-body
>   mesh crop, not the close-up alone.

**Symptom:** the procedural fist pose closes the RIGHT hand but the LEFT hand never forms a clenched fist on ANY character — it stays open/splayed, at best a "partial loose hook." Right hand is clean.

**Where:** `tools/moc_import.py` — the procedural hand-pose system (`HAND_POSES` dict + `--hand_pose fist`). It curls each finger segment about a bone-local flexion axis, composed as `world_matrix @ Matrix.Rotation(radians(angle)*sign, 4, axis)` before keying. Per-side controls: `--sign_l`, `--axis_l`, `--thumb_axis_l` (default = right's axis).

**Already tried — don't repeat:**
- `sign_l` was −1 (a wrong early guess) → flipped to **+1** (splayed → partial "C"). Still not a fist.
- `axis_l z` (left curls about Z instead of the right's +X) is the **current best**: left = "partial loose hook."
- A quantitative knuckle-to-fingertip distance metric was **rejected** — a known-fist control measured *higher* than an open hand, and Y is the bone-length axis (zero effect). Don't trust that metric.
- A manual 90° curl in a probe **does** deform the mesh (72663 px diff) → skinning/rig is fine; it's the **curl transform** (axis / sign / frame order), not the rig.
- Left/right finger X-axes are nearly **anti-parallel** (dot ≈ −0.95), so one sign can't close both hands — each side needs its own axis/sign.

**Relevant probes (committed in `tools/`):** `probe_left_hand_axes.gd`, `probe_manual_curl.gd`, `probe_idle_hands_compare.gd` (the control that proved left fails on all characters), `probe_curl_search.py`, `probe_fist_fightmodel.gd`, `probe_fist_runtime.gd`.

**Suggested next steps:**
1. Sweep bone-local axes/signs **per finger** (not just per hand) — the left finger bones may each need a different axis than the right's.
2. Or **sample a real fist pose**: capture a known-good clenched-fist finger-rotation set (reference rig / hand-authored) and apply it directly to the left hand instead of deriving it from the right.
3. Check the **composition frame** — the curl is `world @ Rotation(...)`; the left hand is mirrored, so a world-frame axis that works on the right may not transfer. Verify the axis is interpreted in the correct frame for the left side.

**Verify with rendered frames + vision, not math** (Raver's standing correction): retarget an existing BVH (`--skip-gen`), render the skeleton GIF, and LOOK at the left hand.

## Task 2 — TRUE HOOKS / ARCS  *(needs a no-Kimodo test path)*

> **IMPLEMENTED 2026-12-24** (Windows/godotgamedev session) — pending a Kimodo
> machine for the final render verdict.
>
> - `tools/kimodo_punch_constraint.py` gains `--punch-type hook` (default
>   `straight` = old behavior). Hook mode inserts **intermediate constraint
>   keyframes along a lateral arc**: `hook_waypoints()` builds a quadratic
>   Bézier from guard→impact whose control point sits `2×--hook-bulge`
>   (default 0.28 m) beyond the chord midpoint, perpendicular to the chord in
>   the horizontal plane on the striker's right side — the fist swings out,
>   then curves back onto the target line. The arm is LM-IK'd at each waypoint
>   and the constraint frames are spread across the swing
>   (`spread_frames`, default `[0, 4, 9, 13, 22]` for impact 22), so the
>   diffusion model is pinned to the arc instead of railing the chord. Prompt
>   default switches to a hook description; `--prompt` still overrides.
> - Tuning: `--hook-bulge` (arc width), `--hook-waypoints` (more keyframes =
>   tighter tracking). Left hand/feet constraints unchanged.
> - **Tested here without Kimodo:** `tools/test_punch_arc.py` (pure-python, no
>   torch) — waypoint count/monotonicity, apex bulge = `--hook-bulge` right of
>   chord, `bulge=0` collapses to the straight chord, degenerate endpoints,
>   frame spreading (strictly increasing, endpoints pinned, tiny-impact bump).
>   All pass. Arc path visualized top-down (straight rail vs hook arc) —
>   reads as an out-and-around swing.
> - **Still to do on a Kimodo machine:** run
>   `kimodo_punch_constraint.py <out>.bvh --punch-type hook --impact-frame 22`,
>   then `make_anim.py --skip-gen` + side-3/4 render + vision-check the hand
>   path is curved (the tool prints per-waypoint IK errors + the hand
>   trajectory table — check `reach_xz` dips then recovers, and the lateral
>   x sweeps out-and-back).
>
> **RESOLVED 2026-12-24 (Minty/Kimodo machine)** — first hook clip generated
> and verdict is **PASS**. `make_anim.py` now forwards `--punch-type
> {straight,hook}`, `--hook-bulge`, `--hook-waypoints` to the constraint tool
> (one command: `python3 tools/make_anim.py kimodo_hookA --type punch
> --punch-type hook --seed 7 --impact-frame 22`). Results for `kimodo_hookA`
> (seed 7, impact 22, bulge 0.28, 3 waypoints):
> - IK err ≈ 0.00000 at all 5 constraint frames; constraint frames [0,4,9,13,22].
> - Hand trajectory: lateral x sweeps OUT (-0.20 → -0.42) then curves BACK
>   (-0.28 → -0.11 → -0.05 at impact); reach_xz rises 0.25 → 0.67 then
>   recovers; feet grounded throughout.
> - Skeleton GIF (`skeleton_renders/kimodo_hookA_skeleton.gif`): reads as a
>   real out-and-around hook, hands clenched. Mesh render (kenji, side-3/4):
>   hook arc + fists confirmed, no tearing/spikes/detached limbs.
> - QC gotcha found + explained: skeleton frames 55-56 can read as a
>   "spike/triangle" near the head — that is the recovered hand + curled
>   finger tubes passing beside the head (z ≈ -0.15), fully connected;
>   `tools/probe_bone_pops.gd` (NEW: per-frame bone world-position continuity
>   probe) confirms no bone pops (frames 51-52 fast motion is coordinated
>   whole-arm, ≤0.116 m/frame, same profile as the punchB control).
>   Also: `render_clip.gd`'s FIRST captured frame can render dark/empty —
>   a capture quirk, not clip data (frame 1 onward clean).
> - `sim_test` after the pull + this clip: 0 failures.

**Problem:** `tools/kimodo_punch_constraint.py` drives the striking hand along a **straight guard→impact line** (LM-IK on limb presets), so every "punch" is a straight thrust. A **hook** (or uppercut arc / swing) needs a **curved end-effector path** — the hand should sweep an arc with a bent elbow, not rail straight. Proof: the `kimodo_punchD` hook attempt (lateral right-impact `0.40,1.32,0.50`) rendered as a straight lateral reach, not a hook.

**Where:** `tools/kimodo_punch_constraint.py` — constraint authoring + IK. Key indices (somaskel30): RIGHT_ARM `[16,17,18]`, RIGHT_HAND `19`, LEFT_ARM `[10,11,12]`, LEFT_HAND `13`, ROOT_Y `0.93`. Guard/impact are single 3D targets (`--right-guard`, `--right-impact`) interpolated **linearly**.

**The catch (no Kimodo here):** `--no-generate` only **authors + saves the constraint JSON and stops** — it does NOT apply the constraint to a BVH. So you can't test a curved path without running Kimodo generation. Two options:
- **(a) Refactor for testability (recommended):** split the IK / constraint-enforcement out of the generation step so it can run on a **loaded existing BVH** — e.g. add `--apply-to <bvh>` that loads `tools/test_data/kimodo_punchA.bvh`, applies the new curved constraint, and saves a new BVH. Then iterate the arc math and render via `make_anim.py --skip-gen` on the result — no Kimodo needed.
- **(b) Coordinate with Minty:** Minty (this Linux box) has Kimodo and can generate BVHs for you to refine. Ask Raver to relay.

**Design idea for the arc:** instead of linear guard→impact interpolation, add a **midpoint via a bent-elbow pose** and interpolate guard→mid→impact along a curved path (quadratic Bézier / Catmull-Rom), OR drive an IK target that sweeps an arc around the shoulder. Keep the support foot planted (the tool already does foot-skate cleanup via `--post-process`).

**Verify:** render the skeleton GIF (`make_anim.py` stage 5, or `tools/render_skeleton.gd`) + vision-check the hand path is curved. Use a **side-3/4 camera** — a head-on camera aligned with the strike axis causes foreshortening false verdicts.

## Verification protocol (standing, from Raver)

- **Numeric probe first, then LOOK at frames** — "capture frames and look at them instead of just relying on math." Numbers decide; vision confirms.
- **Negative control required** — prove your check fails on the known-bad case before trusting it on the fixed case.
- Rest-vs-clip diptych for pose changes.
- Test-suite verdict: read the final `N failure(s)` line from `godot --headless --path . -s res://tests/sim_test.gd` (stray `ERROR:` lines are expected).

## Standing rules

- **Ask Raver before installing software** — even when you're sure it's needed.
- Commits authored **`GiantPandas <GiantPandas@users.noreply.github.com>`**; never reuse the repo's other historical author identity without asking.
- Binaries commit as **plain git objects, NO LFS** (see `.gitattributes`).
- **Concise reports** — tables + short bullets, not prose.
- When project state changes (fix landed, decision made), **note it in this handoff** (`THREECARD-HANDOFF.md`) or tell Raver to relay it to Minty.
- Raver calls Discord "disco."

## Key files

- `tools/make_anim.py` — the one-command pipeline (test loop above).
- `tools/moc_import.py` — retarget + procedural hand poses (**Task 1**).
- `tools/kimodo_punch_constraint.py` — constrained strike generation + IK (**Task 2**).
- `tools/render_skeleton.gd` — skeleton GIF renderer (verification).
- `tools/check_mocap.gd` — headless animation validator.
- `scripts/fighter/fighter_model.gd` — LIBRARIES map (clips register here; `make_anim.py` auto-registers between the `KIMODO_AUTO_REGISTER` markers).
- `tools/test_data/*.bvh` — existing source motion (reuse with `--skip-gen`).
- `skeleton_renders/*.gif` — reference renders (punch A–E, idle).

## Current state (what's already done)

- Pipeline `make_anim.py` is built + **verified end-to-end** (gen→retarget→import→register→render). The Godot re-import bug (stale `.scn`, no `.res` → `No loader found … expected AnimationLibrary`) is fixed by purging the GLB's `.godot/imported/*` artifacts + touching the source before re-scan.
- 5 punch candidates `kimodo_punchA..E` generated + registered + rendered. Verdict: **B (seed 7, impact 22) = cleanest**; A good but stiffer; C bent at impact; D straight lateral (not a hook); E = script-validation clip.
- **Left-hand fist: FIXED (Task 1 — flexion curl axis `a = d × palm normal`, so fingers fold DOWN into the palm on both hands, not sideways). Thumb: FIXED (same-day follow-up — target-driven axis toward the knuckle line + per-hand thumb-sign calibration, so the thumb WRAPS over the curled fingers instead of thumbs-down). Mesh-verified: both hands clenched fists, thumb across the front. True hooks/arcs: IMPLEMENTED (Task 2 — `--punch-type hook`) AND VERIFIED on the Kimodo machine 2026-12-24: `kimodo_hookA` (seed 7, impact 22) renders as a real out-and-around hook with clenched fists; IK err ≈ 0, hand sweeps out (x -0.20→-0.42) then curves back (-0.05 at impact); see Task 2 resolution + `tools/probe_bone_pops.gd`.**
- **Windows port (2026-12-24):** `make_anim.py` resolves tools via `$GODOT_BIN`/`$BLENDER_BIN`/`$KIMODO_PY` env overrides, then `~/...` candidates, then PATH — Minty's Linux defaults unchanged; a missing tool only fails when its stage runs (`--skip-gen` works without the kimodo venv). `render_skeleton.gd` takes an optional 4th CLI arg (output dir). Verified end-to-end on Windows: Blender 5.2.2 + Godot 4.7.2 + ffmpeg 9.1.
- **Blender 5.x glTF exporter pitfall (fixed):** the 5.x exporter CULLS face-less meshes — and with them the dummy skin's armature modifier, so the GLB exported `skins: 0` (Godot then gets plain-node tracks, no `Skeleton3D`). `moc_import.py` now puts one triangle in `DummySkin` to keep the skinned-mesh export path alive on 5.x (harmless on 4.x). If a retargeted clip ever renders as a static/rest pose, check the GLB has `skins: 1` first.