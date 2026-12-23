import json
import math
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from scripts.wire_geometry import WireSpec, make_wire, paths_within, wire_solids
from test_kicad_schematic import BOARD, ROOT, kicad_cli, kicad_python


CREATE_WIRE_FIXTURE = """
import pcbnew as p
from pathlib import Path

def create_wire_fixture(path):
    b = p.BOARD()
    b.GetDesignSettings().SetBoardThickness(p.FromMM(1.6))
    b.SetCopperLayerCount(2)
    edge = p.PCB_SHAPE(b)
    edge.SetShape(p.SHAPE_T_RECT)
    edge.SetLayer(p.Edge_Cuts)
    edge.SetStart(p.VECTOR2I(p.FromMM(20), p.FromMM(20)))
    edge.SetEnd(p.VECTOR2I(p.FromMM(60), p.FromMM(50)))
    b.Add(edge)
    net = p.NETINFO_ITEM(b, '/WIRE_TEST')
    b.Add(net)
    for ref, y in (('W1', 30), ('W2', 40)):
        f = p.FootprintLoad(str(Path(path).parent / 'RadioRecorder_Modules.pretty'),
                            'UART_RX_WireBridge')
        f.SetReference(ref)
        pads = list(f.Pads())
        f.SetPosition(p.VECTOR2I(p.FromMM(25), p.FromMM(y)))
        pads[0].SetPosition(p.VECTOR2I(p.FromMM(25), p.FromMM(y)))
        pads[1].SetPosition(p.VECTOR2I(p.FromMM(45), p.FromMM(y)))
        b.Add(f)
        for pad in pads:
            pad.SetNet(net)
        d = p.PCB_SHAPE(b)
        d.SetShape(p.SHAPE_T_SEGMENT)
        d.SetLayer(p.User_1)
        d.SetStart(pads[0].GetPosition())
        d.SetEnd(pads[1].GetPosition())
        b.Add(d)
    return b
"""


class WireGeometryTests(unittest.TestCase):
    def test_underside_bridge_can_end_flush_on_the_component_side(self):
        spec = WireSpec(tail=0)
        wire = make_wire(((0, 0), (12, 0)), "back", 1.6, spec)
        self.assertEqual(wire.centerline[0][2], 0)
        self.assertEqual(wire.centerline[-1][2], 0)
        copper, *_ = wire_solids(wire.centerline, spec)
        self.assertAlmostEqual(max(z for _, _, z in copper[2]), 0)
        with self.assertRaisesRegex(ValueError, "solder tail"):
            WireSpec(tail=-0.1)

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
            [python, "-c", CREATE_WIRE_FIXTURE +
             "import sys, tempfile, wx\n"
             "from types import SimpleNamespace\n"
             "from unittest.mock import patch\n"
             "sys.path.insert(0, sys.argv[2])\n"
             "import kicad_wire_gui as gui\n"
             "app = wx.App(False)\n"
             "frame = wx.Frame(None, name='PcbFrame')\n"
             "temp = tempfile.TemporaryDirectory()\n"
             "path = str(Path(temp.name) / 'fixture.kicad_pcb')\n"
             "assert p.SaveBoard(path, create_wire_fixture(sys.argv[1]))\n"
             "board = p.LoadBoard(path)\n"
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
             "    assert opened == ['W1', 'W2'], opened\n"
             "finally:\n"
             "    frame.Destroy()\n",
             str(BOARD), str(ROOT / "scripts")],
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_wire_fixture_step_imports_on_both_faces(self):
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
            copy = output / "model.kicad_pcb"
            run(python, "-c", CREATE_WIRE_FIXTURE +
                "import sys\n"
                "assert p.SaveBoard(sys.argv[2], create_wire_fixture(sys.argv[1]))\n",
                str(BOARD), str(copy))
            run(python, "-c",
                "import pcbnew as p,sys,json\n"
                "from pathlib import Path\n"
                "sys.path.insert(0,sys.argv[2])\n"
                "from generate_kicad_wires import discover,generate\n"
                "path=Path(sys.argv[1]); config=path.with_suffix('.wires.json')\n"
                "live=p.LoadBoard(str(path)); settings=discover(live,[])\n"
                "assert {item['ref'] for item in settings} == {'W1','W2'}\n"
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
