"""Retargets a mocap FBX (any humanoid rig) onto the game's UAL skeleton and
exports a Godot-ready GLB animation library.

Pipeline: FBX in -> bone mapping (tools/mocap_bone_map.json) -> delta-world
rotation retarget onto the base model skeleton -> 30fps bake -> GLB out
(structure matches the UAL packs, so Godot's animation_library importer
produces the proven "Armature/Skeleton3D:<bone>" tracks).

Run:
  blender --background --python tools/moc_import.py -- INPUT.fbx OUTPUT.glb \
      [--mirror] [--map tools/mocap_bone_map.json] [--fps 30] \
      [--target assets/characters/base/Superhero_Male_FullBody.gltf]

--mirror: film was shot mirrored (subject's right on screen-left). Swaps
left/right mappings and mirrors rotations + root translation.
Writes OUTPUT.glb plus OUTPUT.report.json (mapping coverage, scale, frames).
"""
import bpy
import json
import math
import os
import re
import sys
from mathutils import Matrix, Quaternion, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------- hand poses
# Procedural finger poses layered on retargeted motion. Kimodo (and the UAL packs)
# leave the finger bones at a static open/rest pose, so the hand never closes. A
# pose curls each finger segment about its bone-local flexion axis, composed as
#   world_matrix @ Matrix.Rotation(radians(angle)*sign, 4, axis)
# before keying. Angles are degrees per segment.
#
# CURL AXES are derived GEOMETRICALLY per bone from the rig's rest skeleton
# (compute_geo_curl_axes): the flexion axis a = d x n_palm (finger direction x
# palm normal), which lies IN the palm plane so the fingertip folds DOWN into
# the palm -- a real fist. (An earlier attempt used d x perp(palm-centre - mid),
# which came out parallel to the palm normal and folded the fingers SIDEWAYS
# into each other -- adduction, not flexion.) The sign is auto-decided per hand
# by a trial curl. The legacy table axis/sign remain as a CLI escape hatch
# (--axis_l/--sign_l override the left hand only).
HAND_POSES = {
    "open": {},  # explicit no-op: leave the retargeted (rest) hand as-is
    "fist": {
        "sign_r": 1.0,
        "sign_l": 1.0,
        "fingers": {"01": 12, "02": 86, "03": 90, "04_leaf": 54},
        "thumb": {"01": 20, "02": 34, "03": 28, "04_leaf": 10},
    },
    "relaxed": {
        "sign_r": 1.0,
        "sign_l": -1.0,
        "fingers": {"01": 6, "02": 30, "03": 32, "04_leaf": 18},
        "thumb": {"01": 8, "02": 14, "03": 12, "04_leaf": 5},
    },
}


def compute_geo_curl_axes(tgt_arm, finger_bones):
    """Per-bone (axis_local, sign) that curls each finger/thumb into a fist, from
    the rig's REST geometry. Pose at rest here.

    FINGERS -- flexion axis a = d x n_palm (finger direction x palm normal). It
    lies IN the palm plane, perpendicular to the finger, so rotation swings the
    fingertip OUT of the palm plane toward the palm surface: a real fist, folded
    DOWN into the palm. (An earlier axis, d x perp(palm-centre - mid), came out
    PARALLEL to n and swept the fingers sideways within the palm plane --
    adduction, folding them into each other.)

    THUMB -- anatomically different: its fist motion sweeps it ACROSS the palm so
    the tip lies over the front of the curled fingers, not out-of-plane flexion.
    Curling the thumb about the finger flexion axis pushes it the wrong way (a
    "thumbs-down"). So the thumb curls about a TARGET-DRIVEN axis a = d x (T - h)
    toward the knuckle line T (midpoint of the MCP knuckles), folding it across
    the palm over the fingers.

    SIGN -- decided per hand by a trial curl (the same top-down composition the
    retarget uses): the fingers use the middle-finger chain and the sign whose
    tip lands CLOSEST to the palm centre is flexion; the thumb uses its own chain
    and the sign whose tip lands CLOSEST to the knuckle line is the wrapped one.
    A hyper-extension throws the tip far away. The cross products handle the L/R
    mirror; axes are mapped into each bone's rest-local frame (R0^T @ a) so the
    curl stays hand-attached when the pose moves.
    """
    pb = tgt_arm.pose.bones
    bones = tgt_arm.data.bones
    FINGERS = ("index", "middle", "ring", "pinky")
    SEGS = ("01", "02", "03", "04_leaf")
    TEST_ANG = {"01": 30.0, "02": 60.0, "03": 70.0, "04_leaf": 40.0}
    THUMB_TEST_ANG = {"01": 20.0, "02": 34.0, "03": 28.0, "04_leaf": 10.0}
    axes = {}           # bn -> bone-local curl axis
    is_thumb = {}       # bn -> True for thumb bones
    hand_info = {}      # side -> {tails, palm, knuckle, finger_chain, thumb_chain}
    for side in ("_l", "_r"):
        heads, tails = {}, {}
        for bn in finger_bones:
            if not bn.endswith(side) or bn not in pb:
                continue
            heads[bn] = pb[bn].head.copy()
            tails[bn] = pb[bn].tail.copy()
        if not heads:
            continue
        mcps = [heads[f"{f}_01{side}"] for f in FINGERS if f"{f}_01{side}" in heads]
        hand_bn = f"hand{side}"
        if len(mcps) < 2 or hand_bn not in pb:
            continue
        wrist = pb[hand_bn].head.copy()
        knuckle = sum(mcps, Vector()) / len(mcps)
        palm = knuckle + 0.3 * (wrist - knuckle)
        mi = heads.get(f"index_01{side}")
        mm = heads.get(f"middle_01{side}")
        mp = heads.get(f"pinky_01{side}")
        if mi is None or mm is None or mp is None:
            continue
        n_palm = (mi - mp).cross(wrist - mm)
        if n_palm.length < 1e-8:
            continue
        n_palm = n_palm.normalized()
        hand_info[side] = {
            "tails": tails, "palm": palm, "knuckle": knuckle,
            "finger_chain": [bn for bn in (f"middle_{s}{side}" for s in SEGS) if bn in heads],
            "thumb_chain": [bn for bn in (f"thumb_{s}{side}" for s in SEGS) if bn in heads],
        }
        for bn in heads:
            thumb = bn.startswith("thumb_")
            if not thumb and not any(bn.startswith(f + "_") for f in FINGERS):
                continue
            b = bones[bn]
            h, t = heads[bn], tails[bn]
            d = t - h
            if d.length < 1e-6:
                # zero-length leaf: inherit the parent segment's direction
                d = (h - heads[b.parent.name]) if (b.parent and b.parent.name in heads) else Vector((0, 1, 0))
            d = d.normalized()
            if thumb:
                # fold ACROSS the palm toward the knuckle line (over the fingers)
                a_w = d.cross(knuckle - h)
                if a_w.length < 1e-6:
                    a_w = d.cross(n_palm)
            else:
                # flexion: fold DOWN into the palm
                a_w = d.cross(n_palm)
                if a_w.length < 1e-6:
                    # finger aimed (near) straight out of the palm plane
                    a_w = d.cross(wrist - h)
            if a_w.length < 1e-6:
                continue
            a_w = a_w.normalized()
            R0 = b.matrix_local.to_3x3()
            a_l = R0.transposed() @ a_w
            if a_l.length < 1e-8:
                continue
            axes[bn] = a_l.normalized()
            if thumb:
                is_thumb[bn] = True

    def trial_sign(chain, tails, target, ang_table):
        """Sign whose curled tip lands closest to `target` (flexion/wrap, not
        hyper-extension). Returns 1.0 if the chain is too short to decide."""
        if len(chain) < 2:
            return 1.0
        rest_world = {bn: bones[bn].matrix_local.copy() for bn in chain}
        best_sign, best_dist = 1.0, None
        for sign in (1.0, -1.0):
            M, parent = {}, None
            for bn in chain:
                seg = "04_leaf" if "_leaf" in bn else bn.split("_")[1]
                R = Matrix.Rotation(math.radians(ang_table[seg]) * sign, 4, axes[bn])
                if parent is None:
                    M[bn] = rest_world[bn] @ R
                else:
                    M[bn] = M[parent] @ (rest_world[parent].inverted() @ rest_world[bn]) @ R
                parent = bn
            leaf = chain[-1]
            tip = M[leaf] @ (rest_world[leaf].inverted() @ tails[leaf])
            dist = (tip - target).length
            if best_dist is None or dist < best_dist:
                best_dist, best_sign = dist, sign
        return best_sign

    finger_sign, thumb_sign = {}, {}
    for side, info in hand_info.items():
        finger_sign[side] = trial_sign(info["finger_chain"], info["tails"], info["palm"], TEST_ANG)
        thumb_sign[side] = trial_sign(info["thumb_chain"], info["tails"], info["knuckle"], THUMB_TEST_ANG)

    out = {}
    for bn, a_l in axes.items():
        side = "_l" if bn.endswith("_l") else "_r"
        sign = thumb_sign.get(side, 1.0) if bn in is_thumb else finger_sign.get(side, 1.0)
        out[bn] = (a_l, sign)
    return out


# ---------------------------------------------------------------- args
def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {"mirror": False, "fps": 30.0, "clip": None, "hand_pose": None,
            "axis_l": None, "sign_l": None, "detrend_root": False,
            "map": os.path.join(REPO, "tools", "mocap_bone_map.json"),
            "target": os.path.join(REPO, "assets", "characters", "base", "Superhero_Male_FullBody.gltf")}
    positional = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--mirror":
            opts["mirror"] = True
        elif a == "--detrend-root":
            opts["detrend_root"] = True
        elif a in ("--fps", "--sign_l"):
            opts[a[2:]] = float(argv[i + 1])
            i += 1
        elif a in ("--map", "--target", "--clip", "--hand_pose", "--axis_l"):
            opts[a[2:]] = argv[i + 1]
            i += 1
        else:
            positional.append(a)
        i += 1
    if len(positional) < 2:
        print("usage: blender --background --python tools/moc_import.py -- INPUT.fbx OUTPUT.glb [options]")
        sys.exit(2)
    return positional[0], positional[1], opts


# ---------------------------------------------------------------- mapping
def norm_name(name, prefixes):
    n = name
    for p in prefixes:
        if n.lower().startswith(p.lower()):
            n = n[len(p):]
            break
    return re.sub(r"[^a-z0-9]", "", n.lower())


def side_of(name):
    n = name.lower()
    tokens = re.split(r"[^a-z0-9]+", n)
    if "left" in tokens or "l" in tokens:
        return "l"
    if "right" in tokens or "r" in tokens:
        return "r"
    # concatenated names like "LeftHandIndex1" (no separators)
    if "left" in n:
        return "l"
    if "right" in n:
        return "r"
    return None


def _strip_side(n, side):
    """Remove the side indicator from an already-normalized (alnum, lowercase) name."""
    spelled = "left" if side == "l" else "right"
    n = re.sub(spelled + r"$", "", n)   # spelled-out suffix
    n = re.sub(r"^" + spelled, "", n)   # spelled-out prefix
    if n.endswith(side):                # single-char suffix (_l / _r)
        n = n[:-1]
    return n


def _seg_norm(seg):
    """Normalize a finger-segment token to the game's naming (01..03, 04_leaf)."""
    s = seg.lower()
    if s in ("end", "leaf"):
        return "04_leaf"
    if s.isdigit():
        v = int(s)
        return "04_leaf" if v >= 4 else "%02d" % v
    return "01"


def map_bones(src_names, tgt_names, cfg, mirror):
    prefixes = cfg.get("strip_prefixes", [])
    explicit = cfg.get("explicit", {})
    rules = cfg.get("rules", [])
    fingers = cfg.get("finger_words", {})
    exclude_fingers = cfg.get("exclude_fingers", False)
    tgt_set = set(tgt_names)
    mapping, unmapped = {}, []
    for src in src_names:
        side = side_of(src)
        norm = norm_name(src, prefixes)
        # Optional finger exclusion: cross-skeleton finger retargeting is unreliable
        # (Kimodo SOMA fingers fling the game's finger meshes). Skip finger bones
        # entirely so they stay at the target's rest pose instead of falling through
        # to the (hand|wrist) rule and collapsing onto the hand bone.
        if exclude_fingers and side:
            core = _strip_side(norm, side)
            if any(re.search(word + r"(\d+|end|leaf)?$", core) for word in fingers):
                unmapped.append(src)
                continue
        tgt = None
        # 1) explicit (try side-suffixed variants too)
        cands = [norm]
        if side:
            cands += [norm + "_" + side, side + "_" + norm, norm + side]
        for c in cands:
            if c in explicit:
                tgt = explicit[c]
                break
        # 2) finger chains: <fingerword><segment>, side-stripped + multi-digit
        if tgt is None and side:
            core = _strip_side(norm, side)
            for word, base in fingers.items():
                m = re.search(word + r"(\d+|end|leaf)?$", core)
                if m:
                    seg = m.group(1) or "1"
                    tgt = f"{base}_{_seg_norm(seg)}_{side}"
                    break
        # 3) ordered substring rules
        if tgt is None:
            for rule in rules:
                if re.search(rule["pattern"], norm) and not (rule.get("exclude") and re.search(rule["exclude"], norm)):
                    base = rule["target"]
                    tgt = f"{base}_{side}" if side and base in ("thigh", "calf", "foot", "ball", "ball_leaf", "upperarm", "lowerarm", "hand", "clavicle") else base
                    break
        if tgt is None or tgt not in tgt_set:
            unmapped.append(src)
            continue
        if mirror and tgt.endswith("_l"):
            tgt = tgt[:-2] + "_r"
        elif mirror and tgt.endswith("_r"):
            tgt = tgt[:-2] + "_l"
        mapping[src] = tgt
    return mapping, unmapped


# ---------------------------------------------------------------- retarget
def main():
    in_fbx, out_glb, opts = parse_args()
    fps_out = float(opts["fps"])
    with open(opts["map"]) as f:
        cfg = json.load(f)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    # --- import source (FBX, or BVH — e.g. Kimodo text-to-motion output)
    bvh_frame_time = None
    if in_fbx.lower().endswith(".bvh"):
        import addon_utils
        addon_utils.enable("io_anim_bvh", default_set=False)
        bpy.ops.import_anim.bvh(filepath=in_fbx)
        # Blender's BVH importer doesn't set the scene fps; read it from the file
        with open(in_fbx, encoding="utf-8", errors="ignore") as f:
            for line in f:
                if "Frame Time:" in line:
                    bvh_frame_time = float(line.split()[-1])
                    break
    else:
        bpy.ops.import_scene.fbx(filepath=in_fbx)
    src_arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if not src_arms:
        print("ERROR: no armature in", in_fbx)
        sys.exit(1)
    src_arm = max(src_arms, key=lambda o: len(o.data.bones))
    src_arm.name = "SrcRig"  # free up the "Armature" name for the target (export structure must match the UAL packs)
    src_names = [b.name for b in src_arm.data.bones]

    # --- import target skeleton (the game's base model)
    before = {o.name for o in bpy.data.objects}
    bpy.ops.import_scene.gltf(filepath=opts["target"])
    tgt_arms = [o for o in bpy.data.objects if o.type == "ARMATURE" and o.name not in before]
    if not tgt_arms:
        print("ERROR: target glTF imported no armature:", opts["target"])
        sys.exit(1)
    tgt_arm = tgt_arms[0]
    tgt_arm.name = "Armature"  # match the UAL GLB node structure
    # drop meshes (source mesh + target mesh); we only ship the skeleton
    for o in [o for o in bpy.data.objects if o.type == "MESH"]:
        bpy.data.objects.remove(o, do_unlink=True)

    tgt_names = [b.name for b in tgt_arm.data.bones]
    mapping, unmapped = map_bones(src_names, tgt_names, cfg, opts["mirror"])
    tgt_mapped = set(mapping.values())
    unmapped_tgt = [n for n in tgt_names if n not in tgt_mapped]

    src_pb = src_arm.pose.bones
    tgt_pb = tgt_arm.pose.bones
    for pb in tgt_pb:
        pb.rotation_mode = "QUATERNION"

    # hierarchy depth order for top-down local conversion
    depth = {}
    def _depth(b):
        if b.name in depth:
            return depth[b.name]
        d = 0 if b.parent is None else _depth(b.parent) + 1
        depth[b.name] = d
        return d
    order = sorted(tgt_names, key=lambda n: _depth(tgt_arm.data.bones[n]))

    # rest rotations/translations (armature space)
    src_rest_q = {n: src_arm.data.bones[n].matrix_local.to_quaternion() for n in src_names}
    src_rest_t = {n: src_arm.data.bones[n].matrix_local.to_translation() for n in src_names}
    tgt_rest_q = {n: tgt_arm.data.bones[n].matrix_local.to_quaternion() for n in tgt_names}
    tgt_rest_t = {n: tgt_arm.data.bones[n].matrix_local.to_translation() for n in tgt_names}

    # procedural hand pose: precompute each finger bone's extra local curl rotation
    hand_curl_m = {}
    hp_name = opts.get("hand_pose")
    if hp_name:
        if hp_name not in HAND_POSES:
            print(f"ERROR: unknown --hand_pose '{hp_name}'. Available: {sorted(HAND_POSES)}")
            sys.exit(1)
        pose = HAND_POSES[hp_name]
        if pose.get("fingers") or pose.get("thumb"):
            # CLI overrides for left-hand tuning without editing the table.
            # --axis_l switches the LEFT hand to the legacy single-axis mode
            # (escape hatch); default is geometric per-bone axes on both hands.
            legacy_l_axis = (opts.get("axis_l") or "").upper() or None
            sign_r = pose.get("sign_r", 1.0)
            sign_l = pose.get("sign_l", -1.0)
            finger_bones = [f"{f}_{s}{side}"
                            for f in ("index", "middle", "ring", "pinky", "thumb")
                            for s in ("01", "02", "03", "04_leaf")
                            for side in ("_l", "_r")]
            geo = compute_geo_curl_axes(
                tgt_arm, [b for b in finger_bones if b in tgt_mapped])
            n_geo = 0
            hand_curl_m = {}
            chains = {"fingers": ("index", "middle", "ring", "pinky"), "thumb": ("thumb",)}
            for group, chain_words in chains.items():
                for seg, ang in pose.get(group, {}).items():
                    for word in chain_words:
                        for side, sign in (("_r", sign_r), ("_l", sign_l)):
                            bn = f"{word}_{seg}{side}"
                            if bn not in tgt_mapped:
                                continue
                            if side == "_l" and legacy_l_axis:
                                hand_curl_m[bn] = Matrix.Rotation(
                                    math.radians(ang) * sign, 4, legacy_l_axis)
                            elif bn in geo:
                                a_l, sgn = geo[bn]
                                hand_curl_m[bn] = Matrix.Rotation(
                                    math.radians(ang) * sgn, 4, a_l)
                                n_geo += 1
                            else:
                                # no geometry (bone missing from palm refs):
                                # legacy fallback, table axis or +X
                                hand_curl_m[bn] = Matrix.Rotation(
                                    math.radians(ang) * sign, 4,
                                    (pose.get("axis", "x") if side == "_r"
                                     else pose.get("axis_l", pose.get("axis", "x"))).upper())
            if hand_curl_m:
                print(f"hand pose '{hp_name}': curling {len(hand_curl_m)} finger bones "
                      f"({n_geo} geometric axes"
                      f"{', left=legacy ' + legacy_l_axis if legacy_l_axis else ''})")

    # scale: leg length (hips -> ankle) source vs target
    def leg_len(arm_rest_t, hips, foot_l, foot_r):
        h = arm_rest_t[hips]
        return ((h - arm_rest_t[foot_l]).length + (h - arm_rest_t[foot_r]).length) / 2.0
    src_hips = next((s for s, t in mapping.items() if t == "pelvis"), None)
    src_fl = next((s for s, t in mapping.items() if t == "foot_l"), None)
    src_fr = next((s for s, t in mapping.items() if t == "foot_r"), None)
    scale = 1.0
    if src_hips and src_fl and src_fr:
        s_leg = leg_len(src_rest_t, src_hips, src_fl, src_fr)
        t_leg = leg_len(tgt_rest_t, "pelvis", "foot_l", "foot_r")
        if s_leg > 1e-6:
            scale = t_leg / s_leg

    mirror_m = Matrix.LocRotScale(Vector((-1, 1, 1)), Quaternion(), Vector((1, 1, 1))) if opts["mirror"] else None

    # source animation range
    action = src_arm.animation_data.action if src_arm.animation_data else None
    if action is None:
        print("ERROR: source armature has no animation")
        sys.exit(1)
    f0, f1 = action.frame_range
    # BVH: fps comes from the file's Frame Time; FBX: scene fps (set on import)
    src_fps = (1.0 / bvh_frame_time) if bvh_frame_time else (scene.render.fps or 30)
    duration = (f1 - f0) / src_fps
    n_frames = max(2, int(round(duration * fps_out)) + 1)

    # root bone of target = topmost bone (parent None)
    root_name = next(n for n in tgt_names if tgt_arm.data.bones[n].parent is None)
    root_rest_t = tgt_rest_t[root_name]

    # parent-space rest offsets (local translation each bone keeps relative to
    # its parent) — matrix_local is armature-space, so convert to parent space
    local_rest_t = {}
    for n in tgt_names:
        b = tgt_arm.data.bones[n]
        if b.parent is None:
            local_rest_t[n] = tgt_rest_t[n]
        else:
            wpar = tgt_arm.data.bones[b.parent.name].matrix_local
            local_rest_t[n] = (wpar.inverted() @ b.matrix_local).to_translation()

    # pin unmapped target bones at rest once
    for n in unmapped_tgt:
        tgt_pb[n].matrix = tgt_arm.data.bones[n].matrix_local

    scene.frame_start, scene.frame_end = 1, n_frames
    scene.render.fps = int(round(fps_out))

    # Optional root-drift removal: text-prompt clips often creep across the floor
    # (Kimodo bakes slow root travel — measured ~9 cm/s backwards on the slip).
    # Subtract the straight start->end trend from the hips' horizontal displacement
    # so the clip stays in place, keeping the vertical bob and all short-term motion.
    detrend0 = detrend1 = None
    if opts.get("detrend_root") and src_hips and n_frames > 1:
        _xs = []
        for i in range(n_frames):
            t = i / fps_out
            src_frame = f0 + (t / duration) * (f1 - f0) if duration > 0 else f0
            scene.frame_set(int(round(src_frame)))
            bpy.context.view_layer.update()
            dt = src_pb[src_hips].matrix.to_translation() - src_rest_t[src_hips]
            if opts["mirror"]:
                dt.x = -dt.x
            _xs.append((dt.x, dt.y))   # Blender horizontal plane is x,y (z is up)
        detrend0, detrend1 = _xs[0], _xs[-1]

    for i in range(n_frames):
        t = i / fps_out
        src_frame = f0 + (t / duration) * (f1 - f0) if duration > 0 else f0
        scene.frame_set(int(round(src_frame)))
        bpy.context.view_layer.update()

        # 1) source world rotations -> per-bone delta -> target world rotations
        world_q = {}
        for s, tg in mapping.items():
            rq = src_pb[s].matrix.to_quaternion()
            d = rq @ src_rest_q[s].inverted()
            if mirror_m is not None:
                d = (mirror_m @ d.to_matrix().to_4x4() @ mirror_m).to_quaternion()
            world_q[tg] = d @ tgt_rest_q[tg]

        # 2) root translation (scaled, mirrored) — the target's topmost bone may
        #    be unmapped (e.g. source has no root above hips), so it's handled
        #    explicitly here and gets the root motion.
        if src_hips:
            d_t = src_pb[src_hips].matrix.to_translation() - src_rest_t[src_hips]
            if opts["mirror"]:
                d_t.x = -d_t.x
            if detrend0 is not None:
                frac = i / (n_frames - 1)
                d_t.x -= detrend0[0] + (detrend1[0] - detrend0[0]) * frac
                d_t.y -= detrend0[1] + (detrend1[1] - detrend0[1]) * frac
            root_t = root_rest_t + d_t * scale
        else:
            root_t = root_rest_t

        def _key(pb, m):
            # pb.matrix is ARMATURE-SPACE (world): assign the composed world
            # matrix, Blender derives the parent-relative local transform.
            pb.matrix = m
            # CRITICAL: re-evaluate the depsgraph so this bone's world matrix is
            # current BEFORE the next (child) bone derives its local transform
            # from it. Without this, children solve against a stale parent and
            # the error compounds down the chain (arm stretches to metres).
            bpy.context.view_layer.update()
            pb.keyframe_insert(data_path="location", frame=i + 1)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=i + 1)
            pb.keyframe_insert(data_path="scale", frame=i + 1)

        # 3) top-down world composition: world[b] = world[parent] @ local[b]
        world_m = {}
        m_root = Matrix.Translation(root_t) @ tgt_rest_q[root_name].to_matrix().to_4x4()
        world_m[root_name] = m_root
        _key(tgt_pb[root_name], m_root)
        for n in order:
            if n == root_name or n not in world_q:
                continue
            parent = tgt_arm.data.bones[n].parent
            if parent and parent.name in world_q:
                r_local = world_q[parent.name].inverted() @ world_q[n]
            else:
                r_local = world_q[n]  # parent unmapped: stays at rest, fold rest into local
                if parent:
                    r_local = tgt_arm.data.bones[parent.name].matrix_local.to_quaternion().inverted() @ world_q[n]
            m_local = Matrix.Translation(local_rest_t[n]) @ r_local.to_matrix().to_4x4()
            if parent and parent.name in world_m:
                world_m[n] = world_m[parent.name] @ m_local
            elif parent:
                world_m[n] = tgt_arm.data.bones[parent.name].matrix_local @ m_local
            else:
                world_m[n] = m_local
            if n in hand_curl_m:
                world_m[n] = world_m[n] @ hand_curl_m[n]
            _key(tgt_pb[n], world_m[n])

    # --- dummy skinned mesh: without a skin Godot's glTF importer treats the
    # bones as plain nodes (tracks become full node paths). A skin makes it
    # create the Skeleton3D + "Armature/Skeleton3D:<bone>" tracks the game needs
    # (same structure as the UAL packs, whose Mannequin mesh plays this role).
    import bmesh
    bone_names = [b.name for b in tgt_arm.data.bones]
    mesh = bpy.data.meshes.new("DummySkin")
    bm = bmesh.new()
    for bn in bone_names:
        bm.verts.new(tgt_arm.data.bones[bn].matrix_local.to_translation())
    bm.verts.ensure_lookup_table()
    # Blender 5.x's glTF exporter CULLS face-less meshes — and with them the
    # armature modifier's SKIN (skins: 0 -> Godot gets plain-node tracks
    # instead of "Armature/Skeleton3D:<bone>"). One triangle keeps the
    # skinned-mesh export path alive on 5.x; harmless (and ignored) on 4.x.
    if len(bm.verts) >= 3:
        bm.faces.new((bm.verts[0], bm.verts[1], bm.verts[2]))
    bm.to_mesh(mesh)
    bm.free()
    dummy = bpy.data.objects.new("DummyMesh", mesh)
    scene.collection.objects.link(dummy)
    dummy.parent = tgt_arm
    for i, bn in enumerate(bone_names):
        vg = dummy.vertex_groups.new(name=bn)
        vg.add([i], 1.0, "REPLACE")
    arm_mod = dummy.modifiers.new("Armature", "ARMATURE")
    arm_mod.object = tgt_arm

    # clean clip name (default: input file stem)
    clip_name = opts.get("clip") or os.path.splitext(os.path.basename(in_fbx))[0]

    # export sanity: the glTF exporter can pick up stray actions (it emitted a
    # rest-pose "Armature|Armature|ArmatureAction" duplicate that poisons the
    # mixer when played). Keep ONLY the intended action, clear NLA.
    # NB: BEFORE renaming — the source rig's imported action often holds the
    # same name (BVH/FBX stem == clip stem); renaming first collides and
    # Blender silently appends ".001" to the exported clip.
    if tgt_arm.animation_data:
        tgt_act = tgt_arm.animation_data.action
        for tr in list(tgt_arm.animation_data.nla_tracks):
            tgt_arm.animation_data.nla_tracks.remove(tr)
        for other in list(bpy.data.actions):
            if other != tgt_act:
                bpy.data.actions.remove(other)
        tgt_act.name = clip_name

    # --- export GLB (armature + dummy skin mesh)
    bpy.ops.object.select_all(action="DESELECT")
    tgt_arm.select_set(True)
    dummy.select_set(True)
    bpy.context.view_layer.objects.active = tgt_arm
    os.makedirs(os.path.dirname(os.path.abspath(out_glb)), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_force_sampling=True,
        export_yup=True,
        export_apply=False,
        export_skins=True,
        export_morph=False,
    )

    report = {
        "input": in_fbx, "output": out_glb, "frames": n_frames, "fps": fps_out,
        "duration_s": round(duration, 3), "scale": round(scale, 4), "mirror": opts["mirror"],
        "source_bones": len(src_names), "mapped": len(mapping),
        "mapping": mapping, "unmapped_source": unmapped, "unmapped_target": unmapped_tgt,
    }
    with open(out_glb + ".report.json", "w") as f:
        json.dump(report, f, indent=1)
    print(f"OK: {n_frames} frames @ {fps_out}fps, scale={scale:.3f}, mapped {len(mapping)}/{len(src_names)} source bones")
    print(f"unmapped source: {unmapped}")
    print(f"unmapped target (kept at rest): {unmapped_tgt}")
    print("WROTE", out_glb)


if __name__ == "__main__":
    main()
