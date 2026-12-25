"""Generate a motion clip from a text prompt with NVIDIA Kimodo + the lightweight
Qwen3-0.6B text-encoder adapter (fits <1 GB VRAM with q4), and export BVH for
tools/moc_import.py.

Pipeline: prompt -> Kimodo SOMA-77 motion -> BVH -> (moc_import.py) -> UAL GLB.

Run (needs ~/kimodo-venv with CUDA torch + kimodo + kimodo-qwen-adapter):
  ~/kimodo-venv/bin/python tools/kimodo_gen.py "A fighter throws a right cross." \
      out/kimodo_punch.bvh --frames 60 --quant q4

Weights download automatically from Hugging Face on first run (both repos are
ungated: nvidia/Kimodo-SOMA-RP-v1.2 + ubaada/kimodo-qwen3-0.6b-adapter).
"""
import argparse
import os
import sys

ADAPTER_DIR = os.path.expanduser("~/kimodo-qwen-adapter")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("prompt")
    ap.add_argument("out_bvh")
    ap.add_argument("--frames", type=int, default=90, help="clip length in frames (30 fps)")
    ap.add_argument("--steps", type=int, default=50, help="diffusion denoising steps")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--quant", default="q4", choices=("bf16", "fp16", "q8", "q4"),
                    help="q4 = <1 GB VRAM (RTX 3050 Ti friendly)")
    ap.add_argument("--post-process", action="store_true",
                    help="enable Kimodo post-processing (foot-contact cleanup; the "
                         "docs recommend it when foot plant matters)")
    args = ap.parse_args()

    sys.path.insert(0, ADAPTER_DIR)
    import torch
    from kimodo.model.load_model import load_model
    from kimodo.skeleton import global_rots_to_local_rots
    from kimodo.exports.bvh import save_motion_bvh
    from kimodo_qwen_encoder import QwenKimodoEncoder, quantize_kimodo

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device: {device}  quant: {args.quant}")

    enc = QwenKimodoEncoder.from_pretrained(
        "ubaada/kimodo-qwen3-0.6b-adapter", device=device, quant=args.quant)
    model = load_model("Kimodo-SOMA-RP-v1.2", device=device, text_encoder=enc)
    model = quantize_kimodo(model, args.quant)

    torch.manual_seed(args.seed)
    if device == "cuda":
        torch.cuda.manual_seed_all(args.seed)

    with torch.inference_mode():
        out = model(
            prompts=[args.prompt],
            num_frames=args.frames,
            num_denoising_steps=args.steps,
            post_processing=args.post_process,
            return_numpy=False,
            progress_bar=lambda x: x,
        )

    skel = model.output_skeleton  # SOMA 77-joint skeleton
    joints_pos = out["posed_joints"][0]                      # [T, 77, 3]
    joints_rot = out["global_rot_mats"][0]                   # [T, 77, 3, 3]
    local_rot_mats = global_rots_to_local_rots(joints_rot, skel)
    root_positions = joints_pos[:, skel.root_idx, :]

    os.makedirs(os.path.dirname(os.path.abspath(args.out_bvh)), exist_ok=True)
    save_motion_bvh(args.out_bvh, local_rot_mats, root_positions,
                    skeleton=skel, fps=model.fps, standard_tpose=True)
    print(f"OK: {args.frames} frames @ {model.fps}fps -> {args.out_bvh}")


if __name__ == "__main__":
    main()