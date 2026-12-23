import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from scripts.wire_geometry import WireSpec, make_wire, paths_within, wire_solids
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
        gap = 2 * spec.outer_radius + 0.39
        self.assertGreaterEqual(second.height - first.height, gap)
        self.assertFalse(paths_within(first.centerline, second.centerline, gap))
        self.assertAlmostEqual(second.length - first.length, 2 * (second.height - first.height))
        back = make_wire(path, "back", 1.6, spec, [first])
        self.assertEqual(back.height, spec.height)
        self.assertAlmostEqual(min(z for _, _, z in back.centerline), -1.6 - spec.height)
        self.assertEqual(back.centerline[0][2], spec.tail)
        with self.assertRaisesRegex(ValueError, "still collide"):
            make_wire(((0, 0), (0, 20)), "front", 1.6, spec, [first])

    def test_nearby_but_clear_wires_keep_the_requested_height(self):
        spec = WireSpec()
        first = make_wire(((0, 0), (20, 0)), "front", 1.6, spec)
        path = ((23.2, -10), (23.2, 10))
        alone = make_wire(path, "front", 1.6, spec)
        nearby = make_wire(path, "front", 1.6, spec, [first])
        self.assertEqual(nearby.height, spec.height)
        self.assertEqual(nearby.length, alone.length)

    def test_jacket_ends_before_both_bends_on_either_face(self):
        spec = WireSpec(color="#1976D2", insulation=0.3)
        for side in ("front", "back"):
            wire = make_wire(((0, 0), (12, 0)), side, 1.6, spec)
            copper, jacket = list(wire_solids(wire.centerline, spec))
            self.assertEqual(copper[1], "#B87333")
            self.assertEqual(jacket[1], spec.color)
            for solid in (copper, jacket):
                edges = {}
                for face in solid[3]:
                    for a, b in zip(face, (*face[1:], face[0])):
                        edges[a, b] = edges.get((a, b), 0) + 1
                self.assertTrue(all(count == edges.get((b, a)) == 1
                                    for (a, b), count in edges.items()))
            self.assertAlmostEqual(max(abs(y) for _, y, _ in copper[2]), 0.4)
            self.assertAlmostEqual(max(abs(y) for _, y, _ in jacket[2]), 0.7)
            rings = [jacket[2][i:i + 16] for i in range(0, len(jacket[2]), 16)]
            ring_x = [sum(x for x, _, _ in ring) / len(ring) for ring in rings]
            self.assertAlmostEqual(min(ring_x), spec.bend_radius)
            self.assertAlmostEqual(max(ring_x), 12 - spec.bend_radius)


class KiCadWireIntegrationTests(unittest.TestCase):
    def test_wire_action_opens_dialog_inside_editor(self):
        python = kicad_python()
        if python is None:
            self.skipTest("KiCad 10 Python is required")
        completed = subprocess.run(
            [python, "-c",
             "import sys, wx\n"
             "from types import SimpleNamespace\n"
             "from unittest.mock import patch\n"
             "sys.path.insert(0, sys.argv[2])\n"
             "import kicad_wire_gui as gui\n"
             "app = wx.App(False)\n"
             "frame = wx.Frame(None, name='PcbFrame')\n"
             "board = gui.pcbnew.LoadBoard(sys.argv[1])\n"
             "opened = []\n"
             "def inspect_dialog():\n"
             "    dialog = next(window for window in frame.GetChildren() "
             "if isinstance(window, gui.WireDialog))\n"
             "    opened.extend(entry['ref'] for entry, *_ in dialog.rows)\n"
             "    dialog.EndModal(wx.ID_CANCEL)\n"
             "try:\n"
             "    wx.CallAfter(inspect_dialog)\n"
             "    with patch.object(wx, 'GetApp', return_value=SimpleNamespace()), "
             "patch.object(gui.pcbnew, 'GetBoard', return_value=board):\n"
             "        gui.WireBridgeAction().Run()\n"
             "    assert 'W1' in opened, opened\n"
             "finally:\n"
             "    frame.Destroy()\n",
             str(BOARD), str(ROOT / "scripts")],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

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
            self.assertAlmostEqual(low, (-2.60 if side == "front" else -4.70) / 1000, delta=0.00002)
            self.assertAlmostEqual(high, (3.10 if side == "front" else 1.00) / 1000, delta=0.00002)
            used = {p["material"] for p in primitives}
            colors = [scene["materials"][i]["pbrMetallicRoughness"]["baseColorFactor"][:3] for i in used]
            self.assertEqual(len(colors), 2)
            self.assertTrue(any(r > g > b for r, g, b in colors))
            self.assertTrue(any(b > g > r for r, g, b in colors))

        with tempfile.TemporaryDirectory() as output:
            output = Path(output)
            drc = output / "drc.json"
            run(cli, "pcb", "drc", "--schematic-parity", "--format", "json",
                "-o", str(drc), str(BOARD))
            findings = json.loads(drc.read_text(encoding="utf-8"))
            self.assertEqual([finding for finding in findings["violations"]
                              if finding["type"] != "isolated_copper"], [])
            for entry in findings["unconnected_items"] + findings["schematic_parity"]:
                self.assertNotRegex(json.dumps(entry), r"/UART_RX|\bW1\b")
            copy = output / "model.kicad_pcb"
            shutil.copyfile(BOARD, copy)
            run(python, "-c",
                "import pcbnew as p,sys,json\n"
                "from pathlib import Path\n"
                "sys.path.insert(0,sys.argv[2])\n"
                "from generate_kicad_wires import discover,generate\n"
                "path=Path(sys.argv[1]); config=path.with_suffix('.wires.json')\n"
                "live=p.LoadBoard(str(path)); settings=discover(live,[])\n"
                "assert {item['ref'] for item in settings} >= {'W1'}\n"
                "for item in settings: item['color']='#1976D2'\n"
                "path.with_name(f'~{path.name}.lck').touch()\n"
                "generate(path,settings,True,config_path=config,live=live)\n"
                "assert json.loads(config.read_text())[0]['length_mm']>0\n"
                "before=path.read_bytes(),config.read_bytes()\n"
                "live.FindFootprintByReference('W1').SetValue('unsaved')\n"
                "try: generate(path,settings,True,config_path=config,live=live)\n"
                "except ValueError as e: assert 'unsaved changes' in str(e)\n"
                "else: raise AssertionError('dirty PCB accepted')\n"
                "assert before==(path.read_bytes(),config.read_bytes())\n",
                str(copy), str(ROOT / "scripts"))
            export_wire(copy, output / "front.glb", "front")
            run(python, "-c",
                "import pcbnew as p,sys,json\n"
                "from pathlib import Path\n"
                "sys.path.insert(0,sys.argv[2])\n"
                "from generate_kicad_wires import discover,generate\n"
                "path=Path(sys.argv[1]); b=p.LoadBoard(str(path))\n"
                "for d in b.GetDrawings():\n"
                " if d.GetLayer()==p.User_1: d.SetLayer(p.User_2)\n"
                "assert p.SaveBoard(str(path),b)\n"
                "cfg=path.with_suffix('.wires.json'); settings=discover(b,json.loads(cfg.read_text()))\n"
                "generate(path,settings,True,config_path=cfg,live=b)\n",
                str(copy), str(ROOT / "scripts"))
            export_wire(copy, output / "back.glb", "back")
