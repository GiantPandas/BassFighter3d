#!/usr/bin/env python3
"""make_anim.py — one-shot, repeatable Kimodo animation pipeline.

Wires the whole chain so a new clip is a single command:

    prompt/constraints -> BVH -> Blender retarget -> GLB -> Godot import
    -> LIBRARIES register -> skeleton GIF (QC)

It only ORCHESTRATES the existing, proven tools (it does not reimplement them):
  tools/kimodo_punch_constraint.py  (constrained strike generation)
  tools/kimodo_gen.py               (plain text-to-motion generation)
  tools/moc_import.py               (Blender retarget -> UAL GLB)
  Godot --import                   (asset import; .import flipped to animation_library)
  tools/render_skeleton.gd + ffmpeg(skeleton GIF QC render)

Examples
--------
# Constrained straight punch (the reliable strike shape — punchB quality):
  python3 tools/make_anim.py punchE --type punch --seed 42 --impact-frame 28

# Prompt-only clip (idle / taunt / anything non-strike):
  python3 tools/make_anim.py idle2 --prompt "A fighter bounces in a combat guard." \
      --frames 90 --seed 42

# Generate + import + register, but skip the QC render:
  python3 tools/make_anim.py kick2 --prompt "..." --no-render

# Re-run retarget/import/register/render on an EXISTING BVH (no regeneration):
  python3 tools/make_anim.py punchE --type punch --skip-gen

# QC-render only (clip already imported + registered):
  python3 tools/make_anim.py punchE --skip-gen --skip-retarget --skip-import --no-register

Every stage can be skipped: --skip-gen --skip-retarget --skip-import --no-register --no-render
Registration is idempotent (re-running the same name won't duplicate the LIBRARIES line).
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def _find_tool(env_key: str, *candidates: str):
    """Tool path or None: $env_key, then the per-candidate list
    (~/... expanded; bare names resolved via PATH). Keeps Minty's Linux
    defaults working while letting other machines point env vars at their
    own Godot/Blender/kimodo installs (or just have them on PATH).
    Lazy: a missing tool only fails when its stage actually runs, so
    --skip-gen works on machines without the kimodo venv."""
    v = os.environ.get(env_key)
    if v:
        return v
    for c in candidates:
        c2 = os.path.expanduser(c)
        if os.path.exists(c2):
            return c2
        found = shutil.which(c)
        if found:
            return found
    return None


def _require(tool, env_key: str, stage: str) -> str:
    if not tool:
        sys.exit(f"{stage}: tool not found (set ${env_key} to its path)")
    return tool


GODOT = _find_tool("GODOT_BIN", "~/godot/Godot_v4.7.2-stable_linux.x86_64", "godot")
BLENDER = _find_tool("BLENDER_BIN", "~/blender/blender", "blender")
KIMODO_PY = _find_tool("KIMODO_PY", "~/kimodo-venv/bin/python",
                       "~/kimodo-venv/Scripts/python.exe")
BONE_MAP = "tools/kimodo_bone_map.json"
BVH_DIR = REPO / "tools" / "test_data"
GLB_DIR = REPO / "assets" / "animations"
FIGHTER_MODEL = REPO / "scripts" / "fighter" / "fighter_model.gd"
_MINTY_SCRATCH = Path(os.path.expanduser("~/.hermes/profiles/minty-godotgamedev/cache/scratch"))
SCRATCH = Path(os.environ.get("HERMES_SCRATCH") or
               (_MINTY_SCRATCH if _MINTY_SCRATCH.exists() else
                Path(os.environ.get("TMPDIR") or ".")))
RENDER_DIR = SCRATCH / "kimodo_skeleton"          # render_skeleton.gd's hardcoded OUT_DIR
RENDER_OUT = REPO / "skeleton_renders"            # durable home for the GIFs
MARK_START = "# KIMODO_AUTO_REGISTER:BEGIN"
MARK_END = "# KIMODO_AUTO_REGISTER:END"


def log(msg: str) -> None:
    print(f"\n=== {msg} ===", flush=True)


def run(cmd, cwd=REPO, check=True):
    printable = " ".join(str(c) for c in cmd)
    print(f"+ {printable}", flush=True)
    r = subprocess.run([str(c) for c in cmd], cwd=str(cwd))
    if check and r.returncode != 0:
        sys.exit(f"FAILED (exit {r.returncode}): {printable}")
    return r


# ---------------------------------------------------------------- stages
def gen_bvh(args, bvh: Path) -> None:
    log(f"[1/5] generate BVH  (type={args.type})  -> {bvh.name}")
    _require(KIMODO_PY, "KIMODO_PY", "gen_bvh")
    bvh.parent.mkdir(parents=True, exist_ok=True)
    if args.type == "punch":
        cmd = [KIMODO_PY, "tools/kimodo_punch_constraint.py", bvh,
               "--frames", args.frames, "--seed", args.seed,
               "--impact-frame", args.impact_frame, "--quant", args.quant,
               "--steps", args.steps, "--punch-type", args.punch_type,
               "--hook-bulge", str(args.hook_bulge),
               "--hook-waypoints", str(args.hook_waypoints)]
        if args.right_impact:
            cmd.append(f"--right-impact={args.right_impact}")
        if args.right_guard:
            cmd.append(f"--right-guard={args.right_guard}")
        if args.left_guard:
            cmd.append(f"--left-guard={args.left_guard}")
        if args.prompt:
            cmd.append(f"--prompt={args.prompt}")
    else:
        if not args.prompt:
            sys.exit("--type prompt requires --prompt")
        cmd = [KIMODO_PY, "tools/kimodo_gen.py", args.prompt, bvh,
               "--frames", args.frames, "--seed", args.seed,
               "--quant", args.quant, "--steps", args.steps]
        if args.post_process:
            cmd.append("--post-process")
    run(cmd)
    if not bvh.exists():
        sys.exit(f"generation did not produce {bvh}")


def retarget(args, bvh: Path, glb: Path, clip: str) -> None:
    log(f"[2/5] retarget -> {glb.name}  (clip '{clip}', hand_pose={args.hand_pose})")
    _require(BLENDER, "BLENDER_BIN", "retarget")
    cmd = [BLENDER, "--background", "--python", "tools/moc_import.py", "--",
           bvh, glb, "--map", BONE_MAP, "--clip", clip]
    if args.hand_pose and args.hand_pose != "none":
        cmd += ["--hand_pose", args.hand_pose]
    if args.axis_l:
        cmd += ["--axis_l", args.axis_l]
    if args.sign_l is not None:
        cmd += ["--sign_l", str(args.sign_l)]
    if args.detrend_root:
        cmd.append("--detrend-root")
    run(cmd)
    if not glb.exists():
        sys.exit(f"retarget did not produce {glb}")


def godot_import(args, glb: Path) -> None:
    log("[3/5] Godot import  (scan -> flip animation_library -> purge -> re-scan)")
    _require(GODOT, "GODOT_BIN", "godot_import")
    imp = glb.parent / (glb.name + ".import")
    run([GODOT, "--headless", "--path", ".", "--import"])   # scan #1: generate the .import
    if not imp.exists():
        sys.exit(f"Godot did not create {imp}")
    txt = imp.read_text()
    if 'importer="animation_library"' in txt:
        log("      .import already animation_library")
    else:
        txt = txt.replace('importer="scene"', 'importer="animation_library"')
        txt = txt.replace('type="PackedScene"', 'type="AnimationLibrary"')
        imp.write_text(txt)
        log("      flipped .import -> animation_library")
    # Godot skips re-import when the source .glb checksum is unchanged, so flipping
    # the .import alone does NOT regenerate the resource (you get a stale .scn and
    # "No loader found ... expected type: AnimationLibrary"). Purge this GLB's stale
    # imported artifacts — the .md5 is the trigger — and touch the source so the
    # re-scan re-imports it fresh as animation_library (-> .res).
    imported = REPO / ".godot" / "imported"
    for f in imported.glob(glb.name + "-*"):
        f.unlink()
    os.utime(glb, None)
    run([GODOT, "--headless", "--path", ".", "--import"])   # re-scan: fresh animation_library import
    res = list(imported.glob(glb.name + "-*.res"))
    if not res:
        sys.exit(f"re-import did not produce a .res for {glb.name} — import failed")
    log(f"      re-imported as animation_library ({res[0].name})")


def register(args, name: str, glb: Path) -> None:
    entry = f'\t&"{name}": preload("res://assets/animations/{glb.name}"),'
    if args.no_register:
        print(f"\n[4/5] register SKIPPED. To use in-game, add to LIBRARIES in "
              f"fighter_model.gd:\n{entry}")
        return
    log(f"[4/5] register '{name}' in fighter_model.gd LIBRARIES")
    src = FIGHTER_MODEL.read_text()
    if re.search(rf'&"{re.escape(name)}":\s*preload', src):
        log(f"      '{name}' already registered — leaving as-is (idempotent)")
        return
    if MARK_START not in src or MARK_END not in src:
        # One-time fallback: create the marker block just before LIBRARIES' closing brace.
        m = re.search(r'(const LIBRARIES := \{.*?\n)(\})', src, re.S)
        if not m:
            sys.exit("cannot find LIBRARIES block / registration markers in "
                     f"{FIGHTER_MODEL}. Add the markers manually, then re-run.")
        src = src[:m.end(1)] + f"\t{MARK_START}\n\t{MARK_END}\n" + src[m.start(2):]
        FIGHTER_MODEL.write_text(src)
        src = FIGHTER_MODEL.read_text()
        log("      added registration markers to LIBRARIES")
    src = src.replace(MARK_START, MARK_START + "\n" + entry, 1)
    FIGHTER_MODEL.write_text(src)
    log(f"      registered '{name}'")


def render(args, name: str, clip: str) -> None:
    log(f"[5/5] render skeleton GIF  (char={args.char}, {name}/{clip})")
    _require(GODOT, "GODOT_BIN", "render")
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    for f in RENDER_DIR.glob("frame_*.png"):   # avoid stale-frame bleed between clips
        f.unlink()
    run([GODOT, "--path", ".", "-s", "res://tools/render_skeleton.gd", "--",
         args.char, f"{name}/{clip}", "30", str(RENDER_DIR)])
    frames = sorted(RENDER_DIR.glob("frame_*.png"))
    if not frames:
        sys.exit("render produced no frames (is a display available?)")
    gif = RENDER_DIR / f"{name}_skeleton.gif"
    vf = ("scale=480:-1:flags=lanczos,split[s0][s1];"
          "[s0]palettegen=max_colors=64[p];[s1][p]paletteuse=dither=bayer")
    run(["ffmpeg", "-y", "-framerate", "30", "-i", "frame_%03d.png",
         "-vf", vf, "-loop", "0", gif], cwd=RENDER_DIR)
    RENDER_OUT.mkdir(exist_ok=True)
    dest = RENDER_OUT / gif.name
    shutil.copy(gif, dest)
    print(f"\n      GIF -> {dest}  ({len(frames)} frames)")


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name", help="clip name (BVH/GLB stem AND the LIBRARIES key)")
    ap.add_argument("--type", default="prompt", choices=["prompt", "punch"],
                    help="punch = constrained strike; prompt = plain text-to-motion")
    ap.add_argument("--prompt", default=None, help="text prompt (required for --type prompt)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--frames", type=int, default=60, help="clip length (30 fps)")
    ap.add_argument("--steps", type=int, default=50, help="diffusion denoising steps")
    ap.add_argument("--quant", default="q4", choices=["bf16", "fp16", "q8", "q4"])
    ap.add_argument("--post-process", action="store_true",
                    help="prompt type: forward --post-process to kimodo_gen.py")
    ap.add_argument("--detrend-root", action="store_true",
                    help="retarget: subtract linear root XZ drift (stops slow "
                         "backward creep in prompt-only clips)")
    ap.add_argument("--impact-frame", type=int, default=28, help="punch: impact frame")
    ap.add_argument("--right-impact", default=None, help="punch: right-hand impact x,y,z")
    ap.add_argument("--right-guard", default=None, help="punch: right-hand guard x,y,z")
    ap.add_argument("--left-guard", default=None, help="punch: left-hand guard x,y,z")
    ap.add_argument("--punch-type", default="straight", choices=["straight", "hook"],
                    help="punch: straight guard->impact rail, or lateral hook arc")
    ap.add_argument("--hook-bulge", type=float, default=0.28,
                    help="punch hook: lateral bulge of the arc apex (metres)")
    ap.add_argument("--hook-waypoints", type=int, default=3,
                    help="punch hook: intermediate constraint keyframes on the arc")
    ap.add_argument("--hand-pose", default="fist", help="fist | relaxed | open | none")
    ap.add_argument("--axis-l", default=None,
                    help="left-hand curl axis override (default: geometric per-bone axes)")
    ap.add_argument("--sign-l", type=float, default=None, help="left-hand curl sign override")
    ap.add_argument("--clip", default=None, help="clip name inside the GLB (default: <name>)")
    ap.add_argument("--char", default="kenji", help="character used for the QC render")
    ap.add_argument("--skip-gen", action="store_true", help="reuse an existing BVH")
    ap.add_argument("--skip-retarget", action="store_true", help="reuse an existing GLB")
    ap.add_argument("--skip-import", action="store_true", help="clip already imported")
    ap.add_argument("--no-register", action="store_true", help="don't edit fighter_model.gd")
    ap.add_argument("--no-render", action="store_true", help="skip the QC skeleton GIF")
    args = ap.parse_args()

    clip = args.clip or args.name
    bvh = BVH_DIR / f"{args.name}.bvh"
    glb = GLB_DIR / f"{args.name}.glb"

    print(f"make_anim: name={args.name} type={args.type} clip={clip} seed={args.seed} "
          f"frames={args.frames} quant={args.quant} hand_pose={args.hand_pose}")

    if not args.skip_gen:
        gen_bvh(args, bvh)
    elif not bvh.exists():
        sys.exit(f"--skip-gen but {bvh} does not exist")
    if not args.skip_retarget:
        retarget(args, bvh, glb, clip)
    elif not glb.exists():
        sys.exit(f"--skip-retarget but {glb} does not exist")
    if not args.skip_import:
        godot_import(args, glb)
    register(args, args.name, glb)
    if not args.no_render:
        render(args, args.name, clip)

    log("DONE")
    print(f"  BVH : {bvh}")
    print(f"  GLB : {glb}")
    print(f"  clip: {args.name}/{clip}   (LIBRARIES key '{args.name}')")
    if not args.no_render:
        print(f"  GIF : {RENDER_OUT / (args.name + '_skeleton.gif')}")


if __name__ == "__main__":
    main()