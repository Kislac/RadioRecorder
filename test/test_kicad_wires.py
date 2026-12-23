import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from scripts.wire_geometry import WireSpec, make_wire, paths_within
from test_kicad_schematic import BOARD, ROOT, kicad_cli, kicad_python


class WireGeometryTests(unittest.TestCase):
    def test_exact_cut_length_includes_round_bends_and_solder_tails(self):
        spec = WireSpec(height=3, bend_radius=1, tail=1)
        wire = make_wire(((0, 0), (10, 0), (10, 8)), "front", 1.6, spec)
        self.assertAlmostEqual(wire.length, 18 + 2 * (3 + 1.6 + 1) - 6 + 1.5 * math.pi)
        self.assertEqual(wire.centerline[0], (0, 0, -2.6))
        self.assertEqual(wire.centerline[-1], (10, 8, -2.6))
        with self.assertRaisesRegex(ValueError, "not enough straight length"):
            make_wire(((0, 0), (1, 0)), "front", 1.6, spec)

    def test_crossing_raises_later_front_wire_but_not_the_back_wire(self):
        spec = WireSpec()
        first = make_wire(((0, 0), (20, 0)), "front", 1.6, spec)
        path = ((10, -10), (10, 10))
        second = make_wire(path, "front", 1.6, spec, [first])
        self.assertGreaterEqual(second.height - first.height, spec.diameter + 0.39)
        self.assertFalse(paths_within(first.centerline, second.centerline, spec.diameter + 0.39))
        self.assertAlmostEqual(second.length - first.length, 2 * (second.height - first.height))
        back = make_wire(path, "back", 1.6, spec, [first])
        self.assertEqual(back.height, spec.height)
        self.assertAlmostEqual(min(z for _, _, z in back.centerline), -1.6 - spec.height)
        self.assertEqual(back.centerline[0][2], spec.tail)
        with self.assertRaisesRegex(ValueError, "still collide"):
            make_wire(((0, 0), (0, 20)), "front", 1.6, spec, [first])


class KiCadWireIntegrationTests(unittest.TestCase):
    def test_project_bridge_is_closed_and_step_imports_on_both_faces(self):
        cli, python = kicad_cli(), kicad_python()
        if cli is None or python is None:
            self.skipTest("KiCad 10 CLI and Python are required")

        def run(*args):
            completed = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            return completed.stdout

        def export_wire(board, output, side):
            run(cli, "pcb", "export", "glb", "--no-board-body", "--component-filter", "W1",
                "--force", "-o", str(output), str(board))
            glb = output.read_bytes()
            length = struct.unpack_from("<I", glb, 12)[0]
            scene = json.loads(glb[20:20 + length])
            wire_node = next(node for node in scene["nodes"] if node.get("name") == "W1")
            model = scene["nodes"][wire_node["children"][0]]
            mesh = scene["meshes"][model["mesh"]]
            primitives = mesh["primitives"]
            positions = [scene["accessors"][p["attributes"]["POSITION"]] for p in primitives]
            low = min(p["min"][1] for p in positions)
            high = max(p["max"][1] for p in positions)
            self.assertAlmostEqual(low, (-2.60 if side == "front" else -4.50) / 1000, places=6)
            self.assertAlmostEqual(high, (2.90 if side == "front" else 1.00) / 1000, places=6)
            color = scene["materials"][primitives[0]["material"]]["pbrMetallicRoughness"]["baseColorFactor"]
            self.assertGreater(color[0], color[1])
            self.assertGreater(color[1], color[2])

        with tempfile.TemporaryDirectory() as output:
            output = Path(output)
            drc = output / "drc.json"
            run(cli, "pcb", "drc", "--schematic-parity", "--format", "json",
                "-o", str(drc), str(BOARD))
            findings = json.loads(drc.read_text(encoding="utf-8"))
            self.assertEqual(findings["violations"], [])
            for entry in findings["unconnected_items"] + findings["schematic_parity"]:
                self.assertNotRegex(json.dumps(entry), r"/UART_RX|\bW1\b")
            export_wire(BOARD, output / "front.glb", "front")

            back_board = output / "back.kicad_pcb"
            shutil.copyfile(BOARD, back_board)
            run(python, "-c",
                "import pcbnew as p,sys\n"
                "b=p.LoadBoard(sys.argv[1])\n"
                "for d in b.GetDrawings():\n"
                " if d.GetLayer()==p.User_1: d.SetLayer(p.User_2)\n"
                "assert p.SaveBoard(sys.argv[1],b)\n",
                str(back_board))
            config = back_board.with_suffix(".wires.json")
            config.write_text('[{"ref":"W1","side":"back"}]', encoding="utf-8")
            generated = run(python, str(ROOT / "scripts" / "generate_kicad_wires.py"),
                            str(back_board), "--apply")
            self.assertIn("W1 (back): cut length 151.14 mm", generated)
            export_wire(back_board, output / "back.glb", "back")
