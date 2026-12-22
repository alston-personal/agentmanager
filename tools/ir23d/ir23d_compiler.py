#!/usr/bin/env python3
"""Blender Headless IR23D Compiler: compiles agentos.character-ir/v1 + base rig into GLB/VRM."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    raw = sys.argv if argv is None else argv
    if "--" in raw:
        raw = raw[raw.index("--") + 1 :]
    parser = argparse.ArgumentParser(description="Compile character IR into a rigged 3D GLB/VRM via headless Blender.")
    parser.add_argument("--ir", required=True, help="Path to agentos.character-ir/v1 JSON.")
    parser.add_argument("--base", required=True, help="Path to base rigged VRM/GLB asset.")
    parser.add_argument("--out", required=True, help="Output .glb or .vrm file path.")
    return parser.parse_args(raw)


def compile_in_blender(ir_path: str, base_path: str, out_path: str) -> dict:
    import bpy  # type: ignore

    with open(ir_path, "r", encoding="utf-8") as f:
        ir_text = f.read()
    ir = json.loads(ir_text)
    ir_hash = hashlib.sha256(ir_text.encode("utf-8")).hexdigest()[:12]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=base_path)

    height_scale = float(ir.get("body", {}).get("height_scale", 1.0))
    armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    for arm in armatures:
        arm.scale = (height_scale, height_scale, height_scale)

    hair_rgba = ir.get("hair", {}).get("rgba")
    eye_rgba = ir.get("eyes", {}).get("iris_rgba")
    recolored: list[str] = []
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        target = None
        if "HAIR" in mat.name and hair_rgba:
            target = hair_rgba
        elif "EyeIris" in mat.name and eye_rgba:
            target = eye_rgba
        if target:
            for node in mat.node_tree.nodes:
                if node.type == "BSDF_PRINCIPLED":
                    node.inputs["Base Color"].default_value = tuple(target)
                    recolored.append(mat.name)
                    break

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out_path, export_format="GLB", export_yup=True)

    return {
        "schema": "agentos.ir23d-compile-receipt/v1",
        "ir_hash": ir_hash,
        "character_id": ir.get("character_id"),
        "blender_version": bpy.app.version_string,
        "armature_count": len(armatures),
        "bone_count": sum(len(a.data.bones) for a in armatures),
        "mesh_count": len(meshes),
        "recolored_materials": recolored,
        "output_path": out_path,
        "output_bytes": os.path.getsize(out_path),
    }


def main() -> int:
    args = parse_args()
    receipt = compile_in_blender(args.ir, args.base, args.out)
    print("IR23D_RECEIPT=" + json.dumps(receipt, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
