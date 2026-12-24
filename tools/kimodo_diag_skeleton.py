"""Diagnose the Kimodo skeleton: joint names, rest pose, neutral FK geometry.

Loads the model once (q4 + Qwen adapter) and prints everything needed to author a
right-hand punch end-effector constraint: joint layout, which skeleton the model
uses (30 vs 77), rest-pose local rotations, and the neutral FK positions of the
root / hands / arm chain so we can set realistic punch targets + facing.

Run:  ~/kimodo-venv/bin/python tools/kimodo_diag_skeleton.py
"""
import os
import sys

ADAPTER_DIR = os.path.expanduser("~/kimodo-qwen-adapter")


def main():
    sys.path.insert(0, ADAPTER_DIR)
    import torch
    from kimodo.model.load_model import load_model
    from kimodo_qwen_encoder import QwenKimodoEncoder, quantize_kimodo

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device: {device}")
    enc = QwenKimodoEncoder.from_pretrained(
        "ubaada/kimodo-qwen3-0.6b-adapter", device=device, quant="q4")
    model = load_model("Kimodo-SOMA-RP-v1.2", device=device, text_encoder=enc)
    model = quantize_kimodo(model, "q4")

    skel = model.skeleton
    print("\n=== SKELETON (model.skeleton) ===")
    print("name:", skel.name, "| nbjoints:", skel.nbjoints, "| root_idx:", skel.root_idx)
    out = model.output_skeleton
    print("output_skeleton:", out.name, "| nbjoints:", out.nbjoints)
    print("right_hand_joint_names:", skel.right_hand_joint_names)
    print("left_hand_joint_names:", skel.left_hand_joint_names)
    print("hip_joint_names:", skel.hip_joint_names)
    print("right_foot_joint_names:", skel.right_foot_joint_names)
    print("has rest_pose_local_rot:", hasattr(skel, "rest_pose_local_rot"))
    print("has neutral_joints:", hasattr(skel, "neutral_joints"))
    print("has global_rot_offsets:", hasattr(skel, "global_rot_offsets"))

    print("\n=== JOINT LAYOUT (idx: name <- parent) ===")
    for i, (nm, par) in enumerate(skel.bone_order_names_with_parents):
        print(f"{i:3d}: {nm} <- {par}")

    # Right-hand parent chain (root -> ... -> hand)
    print("\n=== RIGHT HAND PARENT CHAIN ===")
    rh = skel.right_hand_joint_names[0]
    ri = skel.bone_index[rh]
    chain = []
    cur = ri
    parent_of = skel.bone_parents
    while cur is not None and cur >= 0:
        chain.append(cur)
        cur = parent_of.get(skel.bone_order_names[cur], None)
        if cur is not None:
            cur = skel.bone_index.get(cur, -1)
        else:
            cur = -1
    for idx in reversed(chain):
        print(f"  {idx:3d}: {skel.bone_order_names[idx]}")

    # Neutral FK geometry
    print("\n=== NEUTRAL FK GEOMETRY ===")
    with torch.no_grad():
        if hasattr(skel, "rest_pose_local_rot"):
            lr = skel.rest_pose_local_rot
            print("rest_pose_local_rot shape:", tuple(lr.shape), lr.dtype)
            if lr.dim() == 3:
                lr = lr.unsqueeze(0)
            lr = lr.to(device)
        else:
            lr = torch.eye(3).expand(1, skel.nbjoints, 3, 3).contiguous().to(device)
            print("using identity local rots (no rest_pose_local_rot)")

        root_pos = torch.zeros(1, 3, device=device)
        if hasattr(skel, "neutral_joints"):
            nj = skel.neutral_joints.to(device)
            print("neutral_joints shape:", tuple(nj.shape))
            root_pos[0, 1] = float(nj[skel.root_idx, 1])
        greps, posed, _ = skel.fk(lr, root_pos)
        posed = posed[0]  # [J, 3]
        print("posed shape:", tuple(posed.shape))

        def show(name):
            if name in skel.bone_index:
                i = skel.bone_index[name]
                print(f"  {name:24s} idx={i:3d} pos=({posed[i,0]:+.3f},{posed[i,1]:+.3f},{posed[i,2]:+.3f})")

        show(skel.bone_order_names[skel.root_idx])
        for nm in skel.right_hand_joint_names[:2]:
            show(nm)
        for nm in skel.left_hand_joint_names[:2]:
            show(nm)
        for cand in ("Head", "Neck", "Spine2", "Spine1", "RightArm", "RightForeArm",
                     "RightHand2", "RH-shift", "RightShoulder"):
            show(cand)
        # facing estimate: nose/toe direction -> print a few foot + head xz
        print("\n  facing estimate (XZ):")
        for nm in skel.right_foot_joint_names + skel.left_foot_joint_names:
            show(nm)

        # arm span: right hand to right shoulder-ish (upper chest)
        print("\n  right-hand neutral pos:", posed[ri].tolist())


if __name__ == "__main__":
    main()