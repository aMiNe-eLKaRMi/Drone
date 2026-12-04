import unittest

from scripts.simulation.prepare_glb import (
    PARAPET_ENDUIT_BASE_COLOR,
    fix_parapet_enduit_materials,
)


class ParapetMaterialTests(unittest.TestCase):
    def test_only_enduit_materials_on_details_nodes_lose_the_black_atlas(self):
        document = {
            "materials": [
                {"name": "Enduit_0_preview.009", "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 4}, "roughnessFactor": 0.85}},
                {"name": "Fer_peint_preview.001", "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 2}}},
                {"name": "Enduit_0_preview.001", "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 10}}},
            ],
            "meshes": [
                {"primitives": [{"material": 0}, {"material": 1}, {"material": 2}]},
                {"primitives": [{"material": 0}]},
            ],
            "nodes": [
                {"name": "Details_preview_B000", "mesh": 0},
                {"name": "Facade_preview_B000_0", "mesh": 1},
            ],
        }

        changed = fix_parapet_enduit_materials(document)

        self.assertEqual(changed, [
            {"node": "Details_preview_B000", "material": "Enduit_0_preview.009_parapet_flat"},
            {"node": "Details_preview_B000", "material": "Enduit_0_preview.001_parapet_flat"},
        ])
        parapet = document["materials"][0]["pbrMetallicRoughness"]
        self.assertIn("baseColorTexture", parapet)
        self.assertEqual(parapet["roughnessFactor"], 0.85)
        self.assertIn("baseColorTexture", document["materials"][1]["pbrMetallicRoughness"])
        self.assertIn("baseColorTexture", document["materials"][2]["pbrMetallicRoughness"])
        for primitive in document["meshes"][0]["primitives"]:
            if primitive["material"] in (3, 4):
                fixed = document["materials"][primitive["material"]]["pbrMetallicRoughness"]
                self.assertNotIn("baseColorTexture", fixed)
                self.assertEqual(fixed["baseColorFactor"], PARAPET_ENDUIT_BASE_COLOR)
        self.assertEqual(document["meshes"][1]["primitives"][0]["material"], 0)


if __name__ == "__main__":
    unittest.main()
