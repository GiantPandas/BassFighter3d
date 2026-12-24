"""Generate a Kimodo PUNCH using four-limb end-effector constraints.

A single right-hand constraint railed the hand but the body still spun/hopped
(the model's dynamic prior). So we constrain ALL FOUR limbs with one coherent
pose per keyframe -- right arm punching, left arm guarding, legs neutral and
grounded -- using four preset end-effector sets (the pattern the Kimodo demo
uses). Fixing the feet stops the spin/hop; fixing the left hand stops flailing.

The arm poses come from a small numerical-Jacobian (Levenberg-Marquardt) IK on
the somaskel30 skeleton. Legs/spine stay at identity (neutral standing).

Run:
  ~/kimodo-venv/bin/python tools/kimodo_punch_constraint.py \
      tools/test_data/kimodo_punch_c.bvh --frames 60 --impact-frame 28
"""
import argparse
import json
import os
import sys

ADAPTER_DIR = os.path.expanduser("~/kimodo-qwen-adapter")

# somaskel30 joint indices (from kimodo/skeleton/definitions.py bone order)
RIGHT_ARM = [16, 17, 18]   # RightShoulder, RightArm, RightForeArm
RIGHT_HAND = 19            # RightHand (end effector)
LEFT_ARM = [10, 11, 12]    # LeftShoulder, LeftArm, LeftForeArm
LEFT_HAND = 13             # LeftHand (end effector)
ROOT_Y = 0.93              # standing hip height (feet ~ on ground)


def parse_vec3(s):
    x, y, z = (float(v) for v in s.split(","))
    return (x, y, z)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out_bvh")
    ap.add_argument("--frames", type=int, default=60)
    ap.add_argument("--steps", type=int, default=50)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--quant", default="q4")
    ap.add_argument("--impact-frame", type=int, default=28)
    ap.add_argument("--text-cfg", type=float, default=2.0)
    ap.add_argument("--constraint-cfg", type=float, default=8.0)
    ap.add_argument("--right-guard", type=parse_vec3, default=(-0.18, 1.38, 0.18))
    ap.add_argument("--right-impact", type=parse_vec3, default=(-0.05, 1.33, 0.70))
    ap.add_argument("--left-guard", type=parse_vec3, default=(0.18, 1.38, 0.18))
    ap.add_argument("--ik-iters", type=int, default=300)
    ap.add_argument("--prompt", default=(
        "A fighter throws a straight right punch, extending the right arm fully "
        "forward toward the target, then returns to guard."))
    ap.add_argument("--post-process", action="store_true",
                    help="apply post-processing (foot-skate cleanup + constraint enforcement)")
    ap.add_argument("--no-generate", action="store_true",
                    help="Only author + save the constraint (skip model generation)")
    args = ap.parse_args()

    sys.path.insert(0, ADAPTER_DIR)
    import torch
    from kimodo.model.load_model import load_model
    from kimodo.skeleton import global_rots_to_local_rots
    from kimodo.exports.bvh import save_motion_bvh
    from kimodo.geometry import axis_angle_to_matrix
    from kimodo.constraints import load_constraints_lst
    from kimodo_qwen_encoder import QwenKimodoEncoder, quantize_kimodo

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device: {device}  quant: {args.quant}")
    enc = QwenKimodoEncoder.from_pretrained(
        "ubaada/kimodo-qwen3-0.6b-adapter", device=device, quant=args.quant)
    model = load_model("Kimodo-SOMA-RP-v1.2", device=device, text_encoder=enc)
    model = quantize_kimodo(model, args.quant)
    skel = model.skeleton.to(device)
    J = skel.nbjoints
    assert skel.name == "somaskel30", f"expected somaskel30, got {skel.name} (J={J})"
    print(f"skeleton: {skel.name} J={J} root_idx={skel.root_idx}")

    root_pos = torch.tensor([0.0, ROOT_Y, 0.0], device=device)

    def fk_joints(arm_joints, flat):
        """FK a pose with only the given arm joints set; return [J,3] positions."""
        aa = torch.zeros(J, 3, device=device)
        aa[arm_joints] = flat.reshape(len(arm_joints), 3)
        mats = axis_angle_to_matrix(aa)
        _, posed, _ = skel.fk(mats.unsqueeze(0), root_pos.unsqueeze(0))
        return posed[0]                                            # [J,3]

    def solve_ik(arm_joints, hand_idx, target, label):
        # fk is not autograd-differentiable -> numerical-Jacobian Levenberg-Marquardt
        tgt = torch.tensor(target, device=device)
        n = len(arm_joints) * 3
        flat = torch.zeros(n, device=device)                       # start neutral
        eps = 1e-4
        lam = 1e-2
        best_err, best_flat = float("inf"), flat.clone()
        for it in range(args.ik_iters):
            hand = fk_joints(arm_joints, flat)[hand_idx]
            err_vec = tgt - hand
            err = (err_vec ** 2).sum().item()
            if err < best_err:
                best_err, best_flat = err, flat.clone()
            if err < 1e-5:
                break
            Jm = torch.zeros(3, n, device=device)
            for k in range(n):
                fp = flat.clone()
                fp[k] += eps
                Jm[:, k] = (fk_joints(arm_joints, fp)[hand_idx] - hand) / eps
            JT = Jm.T
            A = JT @ Jm + lam * torch.eye(n, device=device)
            b = JT @ err_vec
            try:
                delta = torch.linalg.solve(A, b)
            except Exception:
                delta = torch.linalg.lstsq(A, b).solution
            sn = delta.norm().item()
            if sn > 0.4:
                delta = delta * (0.4 / sn)
            new_flat = flat + delta
            new_err = ((fk_joints(arm_joints, new_flat)[hand_idx] - tgt) ** 2).sum().item()
            if new_err < err:
                flat = new_flat
                lam = max(lam * 0.6, 1e-6)
            else:
                lam = min(lam * 2.0, 1e3)
        print(f"  [{label}] err={best_err:.5f}  target={target}")
        return best_flat

    print("IK right arm:")
    aa_rg = solve_ik(RIGHT_ARM, RIGHT_HAND, args.right_guard, "R-guard")
    aa_ri = solve_ik(RIGHT_ARM, RIGHT_HAND, args.right_impact, "R-impact")
    print("IK left arm:")
    aa_lg = solve_ik(LEFT_ARM, LEFT_HAND, args.left_guard, "L-guard")

    def build_pose(aa_right, aa_left):
        aa = torch.zeros(J, 3, device=device)
        aa[RIGHT_ARM] = aa_right.reshape(len(RIGHT_ARM), 3)
        aa[LEFT_ARM] = aa_left.reshape(len(LEFT_ARM), 3)
        return aa                                                   # legs/spine identity

    pose_guard = build_pose(aa_rg, aa_lg)
    pose_impact = build_pose(aa_ri, aa_lg)

    # sanity: FK both poses, report hand + foot positions (hands on target, feet grounded)
    for name, pose in [("guard", pose_guard), ("impact", pose_impact)]:
        mats = axis_angle_to_matrix(pose)
        _, posed, _ = skel.fk(mats.unsqueeze(0), root_pos.unsqueeze(0))
        pos = posed[0]
        rh, lh = pos[RIGHT_HAND], pos[LEFT_HAND]
        lf, rf = pos[24], pos[28]
        print(f"  pose[{name}]: Rhand=({rh[0]:+.2f},{rh[1]:+.2f},{rh[2]:+.2f}) "
              f"Lhand=({lh[0]:+.2f},{lh[1]:+.2f},{lh[2]:+.2f}) "
              f"Lfoot_y={lf[1]:+.2f} Rfoot_y={rf[1]:+.2f}")

    impact_frame = min(args.impact_frame, args.frames - 1)
    frame_indices = [0, impact_frame]
    root_positions = [[0.0, ROOT_Y, 0.0], [0.0, ROOT_Y, 0.0]]
    smooth_root_2d = [[0.0, 0.0], [0.0, 0.0]]
    local_joints_rot = [pose_guard.tolist(), pose_impact.tolist()]

    def mk(type_name):
        return {
            "type": type_name,
            "frame_indices": frame_indices,
            "local_joints_rot": local_joints_rot,
            "root_positions": root_positions,
            "smooth_root_2d": smooth_root_2d,
        }

    constraints = [mk("right-hand"), mk("left-hand"),
                   mk("left-foot"), mk("right-foot")]
    constraint_path = os.path.splitext(args.out_bvh)[0] + ".constraints.json"
    with open(constraint_path, "w") as f:
        json.dump(constraints, f)
    print(f"saved {len(constraints)} constraint sets -> {constraint_path}")

    if args.no_generate:
        print("--no-generate: stopping after constraint authoring")
        return

    constraint_lst = load_constraints_lst(constraint_path, skel, device=device)
    print(f"loaded {len(constraint_lst)} constraint set(s)")

    torch.manual_seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    with torch.inference_mode():
        out = model(
            prompts=[args.prompt],
            num_frames=args.frames,
            num_denoising_steps=args.steps,
            constraint_lst=constraint_lst,
            cfg_type="separated",
            cfg_weight=[args.text_cfg, args.constraint_cfg],
            post_processing=args.post_process,
            return_numpy=False,
            progress_bar=lambda x: x,
        )

    # numerical check: hand + foot trajectories (SOMA-77 world) so we can see
    # whether the constraints track, independent of the render
    s77 = model.output_skeleton
    pj = out["posed_joints"][0]                                    # [T, 77, 3]
    idx = {k: s77.bone_index[getattr(s77, k + "_joint_names")[0]]
           for k in ["right_hand", "left_hand", "left_foot", "right_foot"]}
    print("trajectories (SOMA-77 world):")
    for fr in [0, 7, 14, 21, 28, 35, 42, 49, 56]:
        if fr < pj.shape[0]:
            p = pj[fr]
            rh = p[idx["right_hand"]]
            reach = (rh[0] ** 2 + rh[2] ** 2) ** 0.5
            lfy = p[idx["left_foot"]][1]
            rfy = p[idx["right_foot"]][1]
            print(f"  frame {fr:2d}: Rhand=({rh[0]:+.2f},{rh[1]:+.2f},{rh[2]:+.2f}) "
                  f"reach_xz={reach:.2f}  Lfoot_y={lfy:+.2f} Rfoot_y={rfy:+.2f}")

    skel77 = model.output_skeleton
    joints_pos = out["posed_joints"][0]
    joints_rot = out["global_rot_mats"][0]
    local_rot_mats = global_rots_to_local_rots(joints_rot, skel77)
    root_positions_out = joints_pos[:, skel77.root_idx, :]
    os.makedirs(os.path.dirname(os.path.abspath(args.out_bvh)), exist_ok=True)
    save_motion_bvh(args.out_bvh, local_rot_mats, root_positions_out,
                    skeleton=skel77, fps=model.fps, standard_tpose=True)
    print(f"OK: {args.frames} frames @ {model.fps}fps -> {args.out_bvh}")


if __name__ == "__main__":
    main()