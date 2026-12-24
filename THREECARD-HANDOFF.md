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
- **Left-hand fist: OPEN (Task 1). True hooks/arcs: OPEN (Task 2).**