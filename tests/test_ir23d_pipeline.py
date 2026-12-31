import unittest

from tools.ir23d.image2ir import SCHEMA_VERSION, validate_character_ir
from tools.ir23d.ir23d_compiler import parse_args


class TestIR23DPipeline(unittest.TestCase):
    def test_validate_character_ir_accepts_valid_payload(self):
        payload = {
            "schema": SCHEMA_VERSION,
            "character_id": "mio",
            "body": {"height_scale": 0.98, "build": "slim"},
            "hair": {"style_tag": "medium_layered", "rgba": [0.2, 0.2, 0.35, 1.0]},
            "eyes": {"style_tag": "anime_gentle", "iris_rgba": [0.5, 0.8, 0.98, 1.0]},
            "outfit": {"top_tag": "short_sleeve_tshirt", "bottom_tag": "casual_shorts"},
        }
        self.assertEqual(validate_character_ir(payload)["character_id"], "mio")

    def test_validate_character_ir_rejects_wrong_schema(self):
        with self.assertRaises(ValueError):
            validate_character_ir({"schema": "wrong/v0", "character_id": "mio"})

    def test_compiler_parse_args_after_blender_separator(self):
        args = parse_args(["blender", "--background", "--", "--ir", "a.json", "--base", "b.vrm", "--out", "c.glb"])
        self.assertEqual(args.ir, "a.json")
        self.assertEqual(args.base, "b.vrm")
        self.assertEqual(args.out, "c.glb")


if __name__ == "__main__":
    unittest.main()
