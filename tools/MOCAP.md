# Mocap pipeline: video-capture FBX → in-game animation

Turns a humanoid motion-capture **FBX** (from any video-to-mocap AI tool) into a
Godot-ready **GLB animation library** that drives the game's UAL skeleton, then
wires it into a move.

```
your FBX ──> tools/moc_import.py (Blender) ──> assets/animations/<clip>.glb
                                                            │
              tools/check_mocap.gd (Godot) <── validates ───┘
                                                            │
                          fighter_model.gd LIBRARIES + MoveData <── wires it in
```

## Text-to-motion with NVIDIA Kimodo (no mocap needed)

`tools/kimodo_gen.py` generates skeletal motion from a text prompt using
[NVIDIA Kimodo](https://github.com/nv-tlabs/kimodo) + the lightweight
[Qwen3-0.6B encoder adapter](https://github.com/ubaada/kimodo-qwen-adapter)
(q4 quantization runs in <1 GB VRAM — fine on the laptop's RTX 3050 Ti).
Outputs a **BVH** on the SOMA-77 skeleton, which `moc_import.py` retargets to
the UAL skeleton like any other source:

```sh
# 1. prompt -> BVH (first run downloads ~2.5 GB of weights; needs ~/kimodo-venv)
~/kimodo-venv/bin/python tools/kimodo_gen.py \
    "A fighter throws a strong right cross punch." \
    tools/test_data/kimodo_punch.bvh --frames 60 --quant q4

# 2. BVH -> UAL GLB (Kimodo-specific bone map: SOMA 'LeftLeg' is the THIGH,
#    unlike Mixamo where 'Leg' is the shin)
~/blender/blender --background --python tools/moc_import.py -- \
    tools/test_data/kimodo_punch.bvh assets/animations/kimodo_punch.glb \
    --map tools/kimodo_bone_map.json

# 3. validate (same as the FBX path)
~/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . --import
~/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . \
    -s res://tools/check_mocap.gd -- res://assets/animations/kimodo_punch.glb
```

Licences: Kimodo code Apache-2.0, checkpoints NVIDIA Open Model License
(commercial use OK, no ownership claim on generated motion). `moc_import.py`
accepts `.bvh` input natively (reads Frame Time from the file for fps).
Kimodo constraints (target poses, end-effector paths) are not yet wired —
pure text prompts only; add via `kimodo_gen.py --constraints` if needed.

**Full end-to-end recipe** (batch generation, prompt-design rules, character-GIF renders, the
interactive pick sheet for user curation via `tools/make_picksheet.py`, and the rename/commit
flow): see [`ANIMATION_RECIPE.md`](ANIMATION_RECIPE.md) in this repo (the agent-automated
version lives in the `godot-game-dev` skill).

## 1. Convert an FBX

```sh
~/blender/blender --background --python tools/moc_import.py -- \
    /path/to/your_capture.fbx assets/animations/my_move.glb
```

Options (after the two paths):

| flag | meaning |
|---|---|
| `--mirror` | footage was mirrored (subject's right on screen-left). Swaps L/R bone mapping + mirrors rotations & root travel. |
| `--fps 30` | output bake rate (default 30, matches the UAL packs). |
| `--clip NAME` | clip name inside the GLB (default: FBX filename). |
| `--map FILE` | bone-name mapping (default `tools/mocap_bone_map.json`). |
| `--target FILE` | target skeleton glTF (default the base model). |

Writes `<clip>.glb` + `<clip>.glb.report.json` (mapping coverage, scale, frame
count — check `unmapped_source`/`unmapped_target` there).

What it does: imports the FBX, maps its bones onto the game skeleton, retargets
with the delta-world-rotation method (scale-normalised by leg length), bakes at
the output fps, and exports a GLB **with a dummy skinned mesh** — the skin is
what makes Godot's importer build the `Skeleton3D` and emit the proven
`Armature/Skeleton3D:<bone>` track paths. Stray/duplicate actions are stripped
before export (they poison the AnimationPlayer mixer).

## 2. Validate

```sh
~/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . --import
~/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . \
    -s res://tools/check_mocap.gd -- res://assets/animations/my_move.glb
```

Checks: loads as an `AnimationLibrary`, every track path is
`Armature/Skeleton3D:*`, and posing the clip actually moves bones (no NaN).
Exit 0 = good.

## 3. Wire into the game

1. `scripts/fighter/fighter_model.gd` — add the library:
   ```gdscript
   const LIBRARIES := {
       &"ual1": preload("res://assets/animations/UAL1_Standard.glb"),
       &"ual2": preload("res://assets/animations/UAL2_Standard.glb"),
       &"fight": preload("res://assets/animations/fight_anims.res"),
       &"mocap": preload("res://assets/animations/my_move.glb"),
   }
   ```
   (One library per GLB; give each mocap clip its own key, or reuse one key if
   the GLB holds several clips.)
2. The move's `MoveData` (`scripts/fighter/move_data.gd`) references it as
   `"mocap/<clip>"` in `animation` / `animation_impact` / `animation_end`, plus
   startup/active/recovery ticks and damage — same as the UAL moves.
3. Playtest. `tests/sim_test.gd` should stay at 0 failures.

## Bone mapping

`tools/mocap_bone_map.json` maps source bone names → game bones:
- `explicit`: exact (normalised) names — add your tool's quirks here first.
- `rules`: ordered substring patterns (thigh/calf/foot/arms/hands/spine/neck…).
- Fingers: `<fingerword><segment>` → `index_02_l` etc.
- Side detected from `left/right/_l/_r` tokens or concatenated names.

Unmapped source bones are ignored; unmapped target bones keep the rest pose.
The report JSON tells you exactly what mapped — extend `explicit` as new rigs
show up.

**Recommended source: Unreal Mannequin FBX.** If your mocap tool can retarget to
an Unreal/UE4/UE5 mannequin (e.g. RGB MoCap's "Unreal Mannequin FBX" target), use
it — the game skeleton uses those exact bone names (`pelvis`, `spine_01`,
`upperarm_l`, `index_01_l`, `ball_l`, …), so mapping is near 1:1. Verified: a full
UE5 mannequin maps **52/53** bones (only `spine_04` has no game counterpart — the
game spine stops at `spine_03`). Mixamo-style rigs also map cleanly. Fingers and
the toe `ball` bones are handled for both `_l`-suffixed and concatenated names.

## Test fixture

`tools/test_data/test_punch.fbx` (generated by `tools/mocap_test_rig.py`) is a
synthetic Mixamo-named right cross. Regenerate + re-verify the whole chain:

```sh
~/blender/blender --background --python tools/mocap_test_rig.py
~/blender/blender --background --python tools/moc_import.py -- \
    tools/test_data/test_punch.fbx assets/animations/mocap_test.glb
~/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . --import
~/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . \
    -s res://tools/check_mocap.gd -- res://assets/animations/mocap_test.glb
```

## Known limitations (v1)

- Nearest-frame resampling (fine for 24/30/60 fps sources; no interpolation).
- No foot-skate cleanup — root travel is scaled, not grounded.
- `--mirror` is a basic L/R swap + rotation mirror; check the result.
- Fingers only map if the source rig has them.
