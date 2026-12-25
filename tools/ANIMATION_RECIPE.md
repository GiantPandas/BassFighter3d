# Making New Animations — Recipe

End-to-end guide for turning a motion idea into a clip that works in the game:
**prompt → generate (NVIDIA Kimodo) → retarget (Blender) → validate → register → QC render →
pick → honest rename → commit.** Follow this and your clip will import, play, and keep the test
suite green. For import/retarget/bone-mapping internals see [MOCAP.md](MOCAP.md). (When working
with the Hermes agent, the same workflow lives in the `godot-game-dev` skill's
`references/animation-generation.md` / `strike-generation.md` / `candidate-curation.md`.)

Paths below assume this machine's layout (`~/kimodo-venv`, `~/godot/...`, `~/blender/...`,
`~/.hermes/tools/ffmpeg-...`) — adjust to yours.

---

## How a clip reaches the game

```
prompt / constraints
   └─ tools/kimodo_gen.py      ->  BVH (SOMA-77 skeleton)        [~/kimodo-venv]
        └─ tools/moc_import.py ->  assets/animations/<clip>.glb + .report.json   [Blender]
             └─ Godot --import ->  .glb.import
                  └─ fighter_model.gd LIBRARIES  ->  register under a key
                       └─ (wire into a MoveData moveset)  ->  playable
```

`tools/make_anim.py` chains all of the above in one command — most work goes through it.

## Environment

| Tool | Path |
|---|---|
| Kimodo venv | `~/kimodo-venv/bin/python` |
| Godot | `~/godot/Godot_v4.7.2-stable_linux.x86_64` |
| Blender | `~/blender/blender` |
| ffmpeg | `~/.hermes/tools/ffmpeg-9.0.1-linux-x64/bin/ffmpeg` |

- Kimodo uses `nvidia/Kimodo-SOMA-RP-v1.2` + the qwen adapter, quantized to **q4** (<1 GB VRAM,
  fits an RTX 3050 Ti). First run downloads ~2.5 GB of weights.
- **Run one Kimodo job at a time** (VRAM). Chain batches in a *script file* with a `pgrep` wait
  loop; don't put clip-name words on the launcher command line (it self-matches the waiter and
  deadlocks — bracket the pattern, e.g. `[k]imodo`).
- QC renders need a display: prefix with `DISPLAY=:0`.

## Pick your path

| Goal | Path | Notes |
|---|---|---|
| Groove / expressive / locomotion (idle, walk, taunt, victory fist, spin) | **Prompt-only** | Vivid prompt → a few seeds → keep what looks good → rename to what it does. |
| Strike that must land (punch / hook / uppercut) | **Prompt-only seed sweep (recommended)** | Adherence is probabilistic per seed; sweep seeds, score, keep the best. |
| Strike that must land at an exact point/frame | Constrained IK (`--type punch`) | **Caution:** constrained takes can warp the whole body ("jello person") even while passing every numeric check. Always get a human visual verdict before committing. |
| Move from real mocap footage | FBX → `moc_import.py` | See [MOCAP.md](MOCAP.md). |

## Step 1 — Write the prompt

**Strikes — wording controls everything.** Three rules (each fixes a measured failure):

1. **Give the target an external referent** — "toward an opponent's head / gut / chin". A bare
   "punch to the head" is read as punching *yourself* (the fist stops near your own head).
2. **Name the striking hand** — "straight **right** punch". Unspecified hand = coin flip.
3. **Add extension language** — "extending the right arm fully". Without it the punch stays bent.

Worked example (this wording took one punch type from **0/4** seeds landing to **3/3**):

```
A person in a boxing stance throws a straight right punch forward toward an opponent's head,
extending the right arm fully, then returns to a high guard.
```

Vary the target (head / gut / chin), the arc (straight / rising uppercut / hook) and the finish
(returns to guard / stays extended) for variety.

**Locomotion / expressive** — don't over-constrain. One or two behaviours, vivid:

```
A person bounces lightly on the balls of their feet in a boxing guard, throws two quick feints,
then settles back into the stance.
```

## Step 2 — Generate

One clip:

```bash
~/kimodo-venv/bin/python tools/make_anim.py <name> \
    --prompt "..." --frames 60 --seed 42 \
    --detrend-root --hand-pose fist --char beefytommy
```

Sweep seeds (generate a batch, BVH-only first — fast, no Blender/Godot):

```bash
for s in 47 48 49; do
  ~/kimodo-venv/bin/python tools/make_anim.py <name>_s$s \
      --prompt "..." --frames 60 --seed $s \
      --no-register --no-render --skip-retarget --skip-import
done
```

Flags that matter: `--detrend-root` (kills root drift — **always use**), `--hand-pose fist`
(bakes clenched fists; Kimodo's raw finger channels are static/open), `--char` (the character
you QC on — this project ships `beefytommy`), `--frames` (60 @ 30 fps), `--seed`.

> Judge a BVH-only sweep by **BVH existence** — `--skip-retarget` exits non-zero when the GLB
> isn't there yet, even though the BVH generated fine.

## Step 3 — Score (optional; weeds out duds, never promotes)

Raw-export each take's skeleton, then measure reach, which hand leads, and the ending:

```bash
~/blender/blender --background --python tools/bvh_export_json.py -- \
    tools/test_data/<name>_s<S>.bvh /tmp/<name>_s<S>_raw.json
```

For strikes a good take has: horizontal reach ≥ ~0.45 m, hand-to-hand ≥ ~0.40 m, and the
**hand ahead of the elbow** at the extended frame (elbow-leading = a dud — the arm never
extends). Put all takes in one table and rank. **Numbers rank candidates; they never make the
cut — a human decides (Step 5).**

## Step 4 — Retarget + register + render the winners

Reuse the BVH you already generated (skip Kimodo):

```bash
~/kimodo-venv/bin/python tools/make_anim.py <name> \
    --skip-gen --detrend-root --hand-pose fist --char beefytommy
```

That retargets (Blender) → GLB → Godot import → registers it in `fighter_model.gd` LIBRARIES.

Render a character GIF for QC ("attach it to a player model"):

```bash
# CLI: -- <char_id> <library/clip> [fps] [cam_offset "x,y,z"]
DISPLAY=:0 ~/godot/Godot_v4.7.2-stable_linux.x86_64 --path . \
    -s res://tools/render_clip.gd -- beefytommy <library_key>/<internal_anim> 30
# frames land in OUT_DIR/<char>_<clip>/ ; assemble:
~/.hermes/tools/ffmpeg-9.0.1-linux-x64/bin/ffmpeg -y -framerate 30 -i frame_%03d.png \
    -vf "scale=560:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse" <clip>.gif
```

`<library_key>` is the LIBRARIES key; `<internal_anim>` is the animation name inside the GLB
(usually the same — a renamed clip keeps its generation stem; check the `.report.json`).
**Clear stale frames first** (`rm <out>/frame_*.png`): render_clip's output dir is never cleared,
and a longer previous clip's leftover frames stitch onto your GIF as a frozen tail. Keep the
camera **perpendicular to the motion axis** (a strike aimed at the lens foreshortens to a stub).
The first captured frame can render dark — verify from frame 1 onward.

## Step 5 — QC and pick (a human is the gate)

Render one GIF per candidate, then decide by eye. For multiple candidates, build an interactive
pick sheet:

```bash
python3 tools/make_picksheet.py --manifest items.json --out /tmp/picks.html
```

`items.json` lists `{id, gif, label, stats}` per candidate; the tool base64-embeds every GIF into
one self-contained HTML page with a name box + trash checkbox per cell. Under the Hermes agent the
page submits the choices back automatically; standalone, use its copy-to-clipboard button. Open it
in a browser or the agent's preview pane.

Rules learned the hard way:

- **A human's eyes are the final gate.** Numbers rank; only a visual verdict makes a keeper. A
  clip that passes every metric can still read as "jello person pulled across the room."
- **Keepers get honest names** for what they actually generate (the QCer's words → snake_case
  clip ids), not what you intended.

## Step 6 — Apply the picks

For each keeper:

1. Rename the triple `assets/animations/<old>.glb` + `.glb.import` + `.glb.report.json` to the
   new snake_case id.
2. Add/update the key in `scripts/fighter/fighter_model.gd` `LIBRARIES` (between the
   `KIMODO_AUTO_REGISTER:BEGIN/END` markers):
   `&"<new_id>": preload("res://assets/animations/<new_id>.glb")`.
3. For trash: delete the GLB + `.import` + `.report` (+ BVH) and remove its LIBRARIES key — never
   leave a key pointing at a deleted file (a dangling preload breaks fresh clones).

Then update the project handoff doc and commit (author `GiantPandas`, plain git objects, no LFS).

## Verify before committing

```bash
# 1. each new GLB validates (loads as AnimationLibrary, tracks are Armature/Skeleton3D:*, no NaN)
~/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . \
    -s res://tools/check_mocap.gd -- res://assets/animations/<clip>.glb
# 2. re-import + every LIBRARIES preload path resolves
~/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . --import
# 3. sim suite stays green (read the final "N failure(s)" line; stray ERROR: lines are deliberate
#    negative-path tests)
~/godot/Godot_v4.7.2-stable_linux.x86_64 --headless --path . -s res://tests/sim_test.gd
```

## Gotchas checklist

- [ ] Constrained IK can "jello" — prefer prompt-only; constrained needs a human verdict.
- [ ] Prompt: external referent + explicit hand + extension language.
- [ ] `--detrend-root` + `--hand-pose fist` on every generation.
- [ ] Numbers rank, humans pick.
- [ ] Grep LIBRARIES for the key **before** generating — `make_anim.py`'s register step is
      idempotent, so a duplicate key orphans the new GLB ("already registered — leaving as-is").
- [ ] Renaming changes the LIBRARIES key + GLB filename, **not** the internal animation track name
      (it stays the generation stem). Reference clips as `<key>/<internal_anim>`.
- [ ] `rm <out>/frame_*.png` before each render_clip (output dir is never cleared).
- [ ] Camera perpendicular to the motion; first frame can be dark.
- [ ] BVH-only sweep: judge by BVH existence (`--skip-retarget` exits non-zero without a GLB).
- [ ] One Kimodo job at a time; script-file `pgrep` waits, bracket the pattern (`[k]imodo`).

## See also

- [MOCAP.md](MOCAP.md) — import/retarget internals, bone mapping, the FBX path, test fixture.
- Agent automation: `godot-game-dev` skill → `references/animation-generation.md`,
  `strike-generation.md`, `candidate-curation.md` (used when working with the Hermes agent).