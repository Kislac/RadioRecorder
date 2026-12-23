import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
SCHEMATIC = ROOT / "hardware" / "RadioRecorder.kicad_sch"
BOARD = ROOT / "hardware" / "RadioRecorder.kicad_pcb"


def kicad_cli():
    installed = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad" / "10.0" / "bin" / "kicad-cli.exe"
    return shutil.which("kicad-cli") or (str(installed) if installed.is_file() else None)


def kicad_python():
    if cli := kicad_cli():
        interpreter = Path(cli).with_name("python.exe")
        if interpreter.is_file():
            return str(interpreter)
    return None


class KiCadSchematicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not SCHEMATIC.is_file():
            raise AssertionError("The KiCad prototype schematic is missing")
        cli = kicad_cli()
        if cli is None:
            raise unittest.SkipTest("KiCad CLI is required to validate electrical nets")
        with tempfile.TemporaryDirectory() as output:
            netlist = Path(output) / "schematic.xml"
            subprocess.run(
                [cli, "sch", "export", "netlist", "--format", "kicadxml",
                 "--output", str(netlist), str(SCHEMATIC)],
                check=True, capture_output=True, text=True,
            )
            cls.export = ElementTree.parse(netlist).getroot()
        cls.components = {
            comp.get("ref"): comp.findtext("value")
            for comp in cls.export.findall("./components/comp")
            if comp.find("./property[@name='exclude_from_board']") is None
        }
        cls.bridge_refs = {
            comp.get("ref") for comp in cls.export.findall("./components/comp")
            if comp.find("libsource").get("part") == "WIRE_BRIDGE"
        }
        cls.nets = {
            net.get("name").removeprefix("/"): {
                (node.get("ref"), node.get("pin"))
                for node in net.findall("node") if node.get("ref") not in cls.bridge_refs
            }
            for net in cls.export.findall("./nets/net")
        }
        cls.open_pins = {
            (node.get("ref"), node.get("pin"))
            for net in cls.export.findall("./nets/net")
            if net.get("name", "").startswith("unconnected-")
            for node in net.findall("node")
            if "no_connect" in node.get("pintype", "")
        }

    def test_all_modules_and_audio_passives_are_in_schematic(self):
        self.assertEqual(set(self.components) - self.bridge_refs, {
            "U1", "U2", "U3", "U4", "U6",
            "T1", "T2", "JP1", "JP2", "J2", "J3", "J5", "J6", "J7", "J8",
            "C1", "C2", "C3", "R1", "R2", "R3", "R4",
            "H1", "H2", "H3", "H4",
        })
        for ref, value in (("R4", "470R"), ("R1", "10k"), ("C1", "100nF"),
                           ("C2", "4.7nF"), ("C3", "22uF")):
            with self.subTest(ref=ref):
                self.assertIn(value, self.components[ref])
        self.assertTrue((ROOT / "hardware" / "sym-lib-table").is_file())
        self.assertTrue((ROOT / "hardware" / "RadioRecorder.kicad_sym").is_file())

    def test_gpio_and_module_signals_use_separate_nets(self):
        expected = {
            "I2C_SDA": {("U1", "3"), ("U5", "1"), ("U6", "1"), ("J6", "4")},
            "I2C_SCL": {("U1", "4"), ("U5", "2"), ("U6", "2"), ("J6", "3")},
            "LOCAL_WS": {("U1", "26"), ("U2", "1")},
            "LOCAL_BCLK": {("U1", "25"), ("U2", "2")},
            "LOCAL_DIN": {("U1", "16"), ("U2", "3")},
            "RADIO_WS": {("U1", "18"), ("U3", "1")},
            "RADIO_BCLK": {("U1", "10"), ("U3", "2")},
            "RADIO_DIN": {("U1", "7"), ("U3", "3")},
            "MIC_BCLK": {("U1", "5"), ("U4", "1")},
            "MIC_WS": {("U1", "6"), ("U4", "2")},
            "MIC_SD": {("U1", "11"), ("U4", "3")},
            "PTT_IN": {("U1", "15"), ("J5", "1")},
            "PROGRAM_GND_IN2": {("U1", "17"), ("J5", "4")},
            "LOCAL_SPK_P": {("U2", "8"), ("LS1", "1")},
            "LOCAL_SPK_N": {("U2", "9"), ("LS1", "2")},
        }
        for name, pins in expected.items():
            with self.subTest(net=name):
                self.assertEqual(self.nets[name], pins)

    def test_audio_bias_and_isolation_boundaries(self):
        for pins in ({("C3", "2"), ("T1", "1")},
                     {("T1", "3"), ("C1", "1")},
                     {("C1", "2"), ("R1", "1")},
                     {("R4", "2"), ("T2", "1")}):
            with self.subTest(pins=pins):
                self.assertIn(pins, self.nets.values())
        self.assertEqual(self.nets["ADC_GPIO1"], {
            ("U1", "23"), ("R1", "2"), ("R2", "2"), ("R3", "1"), ("C2", "1"),
        })
        self.assertEqual(self.nets["TX_SPK_P"], {("U3", "8"), ("R4", "1")})
        self.assertEqual(self.nets["TX_SPK_N"], {("T2", "2"), ("U3", "9")})
        self.assertEqual(self.nets["RX_RADIO_SPK_P"], {("J2", "4"), ("C3", "1")})
        self.assertEqual(self.nets["RX_RADIO_SPK_N"], {
            ("J2", "1"), ("J2", "2"), ("T1", "2"), ("SW1", "1"), ("SW2", "1"),
        })
        self.assertEqual(self.nets["TX_RADIO_MIC_P"], {("J3", "3"), ("T2", "3")})
        self.assertEqual(self.nets["TX_RADIO_MIC_N"], {
            ("J3", "1"), ("J3", "2"), ("T2", "4"), ("SW1", "2"), ("JP1", "2"),
        })
        for ref, pins in (("J3", ("4",)),):
            for pin in pins:
                with self.subTest(ref=ref, pin=pin):
                    self.assertIn((ref, pin), self.open_pins)
        for forbidden in (("U2", "9"), ("U3", "9"), ("T1", "1"),
                          ("T2", "3"), ("T2", "4")):
            self.assertNotIn(forbidden, self.nets["ESP_GND"])
        self.assertEqual(self.nets["UART_TX"], {("U1", "9"), ("JP1", "1")})
        self.assertEqual(self.nets["UART_RX"], {("U1", "8"), ("JP2", "1")})

    def test_rx_and_tx_paths_are_separate_and_grouped(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        for ref, x, y in (
            ("J2", 76.2, 198.12), ("C3", 121.92, 198.12),
            ("T1", 167.64, 203.2), ("C1", 222.25, 203.2),
            ("R1", 261.62, 203.2), ("J3", 322.58, 81.28),
            ("T2", 274.32, 81.28), ("R4", 233.68, 76.2),
            ("U3", 167.64, 86.36),
        ):
            with self.subTest(ref=ref):
                angle = 180 if ref == "J2" else 0
                self.assertIn(f"(at {x:g} {y:g} {angle})", drawing)
        self.assertIn("(start 35 162)\n\t\t(end 404 245)", drawing)
        self.assertNotIn("(start 36 247)\n\t\t(end 108 283)", drawing)
        self.assertIn("(start 110 247)\n\t\t(end 230 285)", drawing)
        self.assertNotIn(("J2", "3"), self.open_pins)
        self.assertIn(("J3", "4"), self.open_pins)

    def test_radio_jacks_reach_transformers_through_visible_wires(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        segments = re.findall(
            r'\(wire\s+\(pts\s+\(xy ([\d.]+) ([\d.]+)\)\s+'
            r'\(xy ([\d.]+) ([\d.]+)\)',
            drawing,
        )
        neighbors = {}
        for ax, ay, bx, by in segments:
            a, b = (float(ax), float(ay)), (float(bx), float(by))
            neighbors.setdefault(a, set()).add(b)
            neighbors.setdefault(b, set()).add(a)

        def connected(start, end):
            reached = {start}
            stack = [start]
            while stack:
                for next_point in neighbors.get(stack.pop(), ()):
                    if next_point == end:
                        return True
                    if next_point not in reached:
                        reached.add(next_point)
                        stack.append(next_point)
            return start == end

        for start, end in (
            ((88.9, 195.58), (114.3, 198.12)),  # J2 TIP -> C3
            ((88.9, 203.2), (154.94, 200.66)),  # J2 SLEEVE -> T1 A2
            ((88.9, 200.66), (154.94, 200.66)),  # J2 RING2 -> T1 A2
            ((309.88, 81.28), (287.02, 81.28)),  # J3 RING1 -> T2 B1
            ((309.88, 76.2), (287.02, 83.82)),   # J3 SLEEVE -> T2 B2
            ((309.88, 78.74), (287.02, 83.82)),  # J3 RING2 -> T2 B2
            ((177.8, 83.82), (226.06, 76.2)),    # U3 SPK+ -> R4
            ((177.8, 86.36), (261.62, 78.74)),   # U3 SPK- -> T2 A2
        ):
            with self.subTest(start=start, end=end):
                self.assertTrue(connected(start, end), f"No visible wire route: {start} -> {end}")
        self.assertTrue("(no_connect\n\t\t(at 88.9 198.12)" not in drawing)
        self.assertFalse(re.search(r"\(junction\s+\(at 294\.64 81\.28\)", drawing))

    def test_radio_jacks_show_radio_side_trs_contact_mapping(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        for line in (
            "J2 -> RADIO SPK (2.5mm TRS plug)",
            "1 SLEEVE: SPK- / PTT",
            "2 RING2: SPK- / PTT (TRS shorts to 1)",
            "3 RING1: TX DATA (plug-in programming only)",
            "4 TIP: SPK+",
            "J3 -> RADIO MIC (3.5mm TRS plug)",
            "1 SLEEVE: MIC- / PTT / RX",
            "2 RING2: MIC- / PTT / RX (TRS shorts to 1)",
            "3 RING1: MIC+",
            "4 TIP: +3V3 (not connected)",
            "1/2 tied on PCB; isolated from ESP GND",
        ):
            with self.subTest(line=line):
                self.assertIn(f'(text "{line}"', drawing)

    def test_external_relay_contacts_and_removable_uart_leads_stay_open(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        for ref in ("SW1", "SW2"):
            with self.subTest(ref=ref):
                self.assertIsNotNone(re.search(
                    rf'\(symbol\s+\(lib_id "RadioRecorder:EXTERNAL_OPEN_LINK"\)'
                    rf'.*?\(in_bom no\)\s+\(on_board no\).*?'
                    rf'\(property "Reference" "{ref}"',
                    drawing, re.DOTALL,
                ))
        self.assertEqual(self.nets["RX_RADIO_SPK_N"], {
            ("J2", "1"), ("J2", "2"), ("T1", "2"), ("SW1", "1"), ("SW2", "1"),
        })
        self.assertEqual(self.nets["TX_RADIO_MIC_N"], {
            ("J3", "1"), ("J3", "2"), ("T2", "4"), ("SW1", "2"), ("JP1", "2"),
        })
        self.assertEqual(self.nets["ESP_GND"] & {
            ("SW2", "2"), ("SW1", "2"), ("J2", "1"),
        }, {("SW2", "2")})
        self.assertEqual(self.nets["UART_TX"], {
            ("U1", "9"), ("JP1", "1"),
        })
        self.assertEqual(self.nets["UART_RX"], {
            ("U1", "8"), ("JP2", "1"),
        })
        self.assertEqual(self.nets["RADIO_TX_DATA"], {("J2", "3"), ("JP2", "2")})
        self.assertNotIn(("J2", "3"), self.open_pins)
        self.assertIn(("J3", "4"), self.open_pins)
        self.assertIn('(label "RX_RADIO_SPK_P"\n\t\t(at 109.22 198.12 90)', drawing)

    def test_programming_headers_replace_uart_test_cable_without_merging_audio_ground(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        self.assertNotIn("J1", self.components)
        self.assertNotIn('(text "UART TEST CABLE"', drawing)
        self.assertNotIn('(label "PTT_IN2"', drawing)
        self.assertEqual(self.nets["PROGRAM_GND_IN2"], {("U1", "17"), ("J5", "4")})
        self.assertIn('(text "RADIO_RX_DATA = J3 SLEEVE / MIC-"', drawing)
        self.assertIn('(text "RADIO_RX_DATA (J3 SLEEVE)"', drawing)
        self.assertEqual(self.nets["TX_RADIO_MIC_N"], {
            ("J3", "1"), ("J3", "2"), ("T2", "4"), ("SW1", "2"), ("JP1", "2"),
        })
        self.assertEqual(self.nets["UART_TX"], {("U1", "9"), ("JP1", "1")})
        self.assertEqual(self.nets["UART_RX"], {("U1", "8"), ("JP2", "1")})
        self.assertEqual(self.nets["RADIO_TX_DATA"], {("J2", "3"), ("JP2", "2")})
        for ref in ("JP1", "JP2"):
            self.assertIn((ref, "3"), self.open_pins)
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for physical jumper checks")
        script = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "print(json.dumps({f.GetReference():{"
            "'footprint':f.GetFPIDAsString(),"
            "'path':f.GetPath().AsString(),"
            "'pads':{a.GetNumber():[a.GetNetname(),p.ToMM(a.GetPosition().y)] "
            "for a in f.Pads()}} for f in b.GetFootprints() "
            "if f.GetReference() in ('JP1','JP2','J1')}))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", script, str(BOARD)],
            capture_output=True, text=True, check=True,
        )
        expected = {
            "JP1": {"1": ["/UART_TX", 80], "2": ["/TX_RADIO_MIC_N", 82.54],
                    "3": ["unconnected-(JP1-PARK-Pad3)", 85.08]},
            "JP2": {"1": ["/UART_RX", 80], "2": ["/RADIO_TX_DATA", 82.54],
                    "3": ["unconnected-(JP2-PARK-Pad3)", 85.08]},
        }
        actual = json.loads(result.stdout)
        self.assertEqual(set(actual), set(expected))
        for ref in ("JP1", "JP2"):
            component = next(comp for comp in self.export.findall("./components/comp")
                             if comp.get("ref") == ref)
            self.assertEqual(actual[ref]["pads"], expected[ref])
            self.assertEqual(actual[ref]["path"], "/" + component.findtext("tstamps"))
            self.assertEqual(component.findtext("footprint"),
                             "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical")
            self.assertEqual(actual[ref]["footprint"], component.findtext("footprint"))
            self.assertEqual(component.find("libsource").get("lib"), "RadioRecorder")
            self.assertEqual(component.find("libsource").get("part"), "PROG_PARK_HEADER")

    def test_external_xh_connectors_keep_display_off_board_and_power_separate(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        self.assertNotIn("U5", self.components)
        self.assertEqual(
            {ref for ref in self.components if ref in ("J5", "J6", "J7")},
            {"J5", "J6", "J7"},
        )
        self.assertEqual(self.nets["USB_5V"] & {("J7", "1")}, {("J7", "1")})
        self.assertEqual(self.nets["ESP_GND"] & {("J7", "2")}, {("J7", "2")})
        for net, pin in (("ESP_3V3", "1"), ("ESP_GND", "2"),
                         ("I2C_SCL", "3"), ("I2C_SDA", "4")):
            with self.subTest(net=net):
                self.assertIn(("J6", pin), self.nets[net])
        self.assertIsNotNone(re.search(
            r'\(lib_id "RadioRecorder:OLED_MODULE"\).*?'
            r'\(on_board no\).*?\(property "Reference" "U5"',
            drawing, re.DOTALL,
        ))
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for XH connector validation")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "print(json.dumps({f.GetReference():{'id':f.GetFPIDAsString(),"
            "'path':f.GetPath().AsString(),"
            "'pads':{a.GetNumber():[a.GetNetname(),"
            "round(p.ToMM(a.GetDrillSize().x),2),"
            "round(p.ToMM(a.GetPosition().x-f.GetPosition().x),2),"
            "round(p.ToMM(a.GetPosition().y-f.GetPosition().y),2)]"
            " for a in f.Pads()},"
            "'models':[m.m_Filename for m in f.Models()]}"
            " for f in b.GetFootprints() "
            "if f.GetReference() in ('U5','J5','J6','J7')}))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD)],
            capture_output=True, text=True, check=True,
        )
        actual = json.loads(result.stdout)
        self.assertEqual(set(actual), {"J5", "J6", "J7"})
        names = {
            "J5": "JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
            "J6": "JST_XH_B4B-XH-A_1x04_P2.50mm_Vertical",
            "J7": "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical",
        }
        for ref, count in (("J5", 4), ("J6", 4), ("J7", 2)):
            with self.subTest(ref=ref):
                component = next(comp for comp in self.export.findall("./components/comp")
                                 if comp.get("ref") == ref)
                self.assertEqual(actual[ref]["path"], "/" + component.findtext("tstamps"))
                self.assertEqual(actual[ref]["id"],
                                 "Connector_JST:" + names[ref])
                self.assertEqual(actual[ref]["id"], component.findtext("footprint"))
                self.assertEqual(set(actual[ref]["pads"]), {str(p) for p in range(1, count + 1)})
                self.assertTrue(all(info[1] == (1 if ref == "J7" else 0.95)
                                    for info in actual[ref]["pads"].values()))
                self.assertEqual(len(actual[ref]["models"]), 1)
                self.assertTrue(actual[ref]["models"][0].endswith(names[ref] + ".step"))
                places = [actual[ref]["pads"][str(pin)][2:]
                          for pin in range(1, count + 1)]
                for first, second in zip(places, places[1:]):
                    self.assertAlmostEqual(abs(second[0] - first[0]) +
                                           abs(second[1] - first[1]), 2.5)
        expected_nets = {
            "J5": ("PTT_IN", "USB_5V", "ESP_GND", "PROGRAM_GND_IN2"),
            "J6": ("ESP_3V3", "ESP_GND", "I2C_SCL", "I2C_SDA"),
            "J7": ("USB_5V", "ESP_GND"),
        }
        for ref, nets in expected_nets.items():
            with self.subTest(ref=ref):
                self.assertEqual(
                    [actual[ref]["pads"][str(pin)][0].removeprefix("/")
                     for pin in range(1, len(nets) + 1)],
                    list(nets),
                )

    def test_radio_pad_nets_match_schematic_without_joining_esp_ground(self):
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for radio pad checks")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "refs={'J2','J3','T1','T2','C3'}\n"
            "print(json.dumps({f.GetReference():{a.GetNumber():a.GetNetname() "
            "for a in f.Pads()} for f in b.GetFootprints() "
            "if f.GetReference() in refs}))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD)],
            capture_output=True, text=True, check=True,
        )
        actual = json.loads(result.stdout)
        for ref, pins in {
            "J2": {"1": "/RX_RADIO_SPK_N", "2": "/RX_RADIO_SPK_N",
                   "3": "/RADIO_TX_DATA", "4": "/RX_RADIO_SPK_P"},
            "J3": {"1": "/TX_RADIO_MIC_N", "2": "/TX_RADIO_MIC_N",
                   "3": "/TX_RADIO_MIC_P"},
            "T1": {"2": "/RX_RADIO_SPK_N"},
            "T2": {"3": "/TX_RADIO_MIC_P", "4": "/TX_RADIO_MIC_N"},
            "C3": {"1": "/RX_RADIO_SPK_P"},
        }.items():
            for pin, net in pins.items():
                with self.subTest(ref=ref, pin=pin):
                    self.assertEqual(actual[ref][pin], net)
                    self.assertNotEqual(net, "/ESP_GND")
        self.assertEqual(actual["J2"]["3"], "/RADIO_TX_DATA")
        self.assertTrue(actual["J3"]["4"].startswith("unconnected-"))

    def test_encoder_moves_off_board_to_five_pin_xh_cable(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        self.assertIsNotNone(re.search(
            r'\(lib_id "RadioRecorder:ENCODER_MODULE"\).*?'
            r'\(on_board no\).*?\(property "Reference" "U7".*?'
            r'\(property "Footprint" ""',
            drawing, re.DOTALL,
        ))
        names = ("ENC_CLK", "ENC_DT", "ENC_SW", "ESP_3V3", "ESP_GND")
        for pin, net in enumerate(names, 1):
            with self.subTest(pin=pin):
                self.assertEqual(self.nets[net] & {("U7", str(pin)), ("J8", str(pin))},
                                 {("U7", str(pin)), ("J8", str(pin))})
        component = next(c for c in self.export.findall("./components/comp")
                         if c.get("ref") == "J8")
        name = "JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical"
        self.assertEqual(component.findtext("footprint"), "Connector_JST:" + name)
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for encoder connector validation")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "print(json.dumps({f.GetReference():{'id':f.GetFPIDAsString(),"
            "'path':f.GetPath().AsString(),"
            "'pads':{a.GetNumber():[a.GetNetname(),round(p.ToMM(a.GetDrillSize().x),2),"
            "round(p.ToMM(a.GetFPRelativePosition().x),2)] for a in f.Pads()},"
            "'models':[m.m_Filename for m in f.Models()]}"
            " for f in b.GetFootprints() if f.GetReference() in ('U7','J8','J6')}))\n"
        )
        result = subprocess.run([interpreter, "-c", inspector, str(BOARD)],
                                capture_output=True, text=True, check=True)
        board = json.loads(result.stdout)
        self.assertEqual(set(board), {"J6", "J8"})
        self.assertEqual(board["J8"]["id"], component.findtext("footprint"))
        self.assertEqual(board["J8"]["path"], "/" + component.findtext("tstamps"))
        self.assertEqual(set(board["J8"]["pads"]), {str(p) for p in range(1, 6)})
        for pin, net in enumerate(names, 1):
            self.assertEqual(board["J8"]["pads"][str(pin)],
                             ["/" + net, 0.95, (pin - 1) * 2.5])
        self.assertEqual(len(board["J8"]["models"]), 1)
        self.assertTrue(board["J8"]["models"][0].endswith(name + ".step"))
        preview = BOARD.with_name("RadioRecorder-placement-preview.svg").read_text(encoding="utf-8")
        self.assertIn("<desc>J8</desc>", preview)
        self.assertNotIn("<desc>U7</desc>", preview)

    def test_audio_passives_have_visible_wires_not_just_matching_labels(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        spans = re.findall(
            r'\(wire\s+\(pts\s+\(xy ([\d.]+) ([\d.]+)\)\s+'
            r'\(xy ([\d.]+) ([\d.]+)\)',
            drawing,
        )
        long_wires = [
            (float(start), float(end), float(y))
            for start, y, end, other_y in spans
            if y == other_y and float(end) - float(start) >= 20
        ]
        self.assertGreaterEqual(len(long_wires), 4, "RX/TX series components need visible connections")
        self.assertGreaterEqual(
            len(re.findall(r"\(junction\s+\(at ", drawing)), 2,
            "The ADC bias/filter branches need visible junctions",
        )

    def test_functional_blocks_group_the_schematic_components(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        frames = [
            tuple(map(float, corners))
            for corners in re.findall(
                r'\(rectangle\s+\(start ([\d.]+) ([\d.]+)\)\s+'
                r'\(end ([\d.]+) ([\d.]+)\)', drawing,
            )
        ]
        labels = {
            name: (float(x), float(y))
            for name, x, y in re.findall(
                r'\(text "([^"]+)"\s+\(exclude_from_sim no\)\s+'
                r'\(at ([\d.]+) ([\d.]+) 0\)\s+'
                r'\(effects\s+\(font\s+\(size 1\.3 1\.3\)', drawing,
            )
        }
        parts = {
            ref: (float(x), float(y))
            for x, y, ref in re.findall(
                r'\(symbol\s+\(lib_id "RadioRecorder:[^"]+"\)\s+'
                r'\(at ([\d.]+) ([\d.]+) (?:0|90|180|270)\).*?'
                r'\(property "Reference" "([^"]+)"', drawing, re.DOTALL,
            )
        }
        groups = {
            "ESP32-S3 CAM CARRIER": ("U1",),
            "LOCAL SPEAKER OUTPUT": ("U2", "LS1"),
            "TX: MAX - R4 - T2 - 3.5mm TRRS (trial)": ("U3", "R4", "T2", "J3"),
            "LOCAL MICROPHONE": ("U4",),
            "I2C DISPLAY": ("U5", "J6"),
            "I2C CLOCK": ("U6",),
            "USER CONTROLS": ("U7", "J8"),
            "RADIO RELAYS - PTT + PROGRAMMING": ("J5", "J7"),
            "RX: 2.5mm TRRS - C3 - T1 - ADC": (
                "J2", "C3", "T1", "C1", "R1", "R2", "R3", "C2",
            ),
            "PROGRAMMING JUMPERS - PARK 2-3 FOR AUDIO": ("JP1", "JP2"),
        }
        for name, refs in groups.items():
            with self.subTest(block=name):
                x, y = labels[name]
                matching = [
                    (left, top, right, bottom)
                    for left, top, right, bottom in frames
                    if left < x < right and top < y < bottom
                ]
                self.assertEqual(len(matching), 1)
                left, top, right, bottom = matching[0]
                for ref in refs:
                    px, py = parts[ref]
                    self.assertTrue(left < px < right and top < py < bottom, ref)

    def test_pcb_prototype_places_provisional_pth_pads_with_back_routes(self):
        self.assertTrue(BOARD.is_file())
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for the PCB placement check")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "f=list(b.GetFootprints())\n"
            "print(json.dumps({'locations': {x.GetReference(): "
            "[p.ToMM(x.GetPosition().x),p.ToMM(x.GetPosition().y)] for x in f},"
            "'pads':{x.GetReference():{a.GetNumber():"
            "[p.ToMM(a.GetPosition().x),p.ToMM(a.GetPosition().y),"
            "p.ToMM(a.GetDrillSize().x),a.GetNetname(),a.GetAttribute()==p.PAD_ATTRIB_PTH]"
            " for a in x.Pads()} for x in f},"
            "'value_positions':{x.GetReference():p.ToMM(x.Value().GetPosition().y) for x in f},"
            "'tracks':len(list(b.GetTracks())),"
            "'width':p.ToMM(b.GetBoardEdgesBoundingBox().GetWidth()),"
            "'height':p.ToMM(b.GetBoardEdgesBoundingBox().GetHeight())}))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD)],
            capture_output=True, text=True, check=True,
        )
        placement = json.loads(result.stdout)
        self.assertEqual(set(placement["locations"]), set(self.components))
        pads = placement["pads"]
        self.assertEqual({ref: len([number for number in items if number])
                          for ref, items in pads.items()
                          if items and not ref.startswith("H") and ref not in self.bridge_refs}, {
            "U1": 40, "R1": 2, "R2": 2, "R3": 2, "R4": 2,
            "C1": 2, "C2": 2, "C3": 2, "T1": 4, "T2": 4,
            "J2": 4, "J3": 4, "J5": 4, "J6": 4, "J7": 2, "J8": 5,
            "JP1": 3, "JP2": 3,
            "U2": 9, "U3": 9, "U4": 6, "U6": 6,
        })
        self.assertTrue(all(
            info[4] and info[2] == (0.95 if ref in ("J5", "J6", "J8") else 1)
            for ref, part in pads.items() if ref not in self.bridge_refs
            for number, info in part.items() if number
        ))
        esp = pads["U1"]
        self.assertAlmostEqual(abs(esp["1"][1] - esp["21"][1]), 25.4)
        self.assertAlmostEqual(abs(esp["20"][0] - esp["1"][0]), 48.26)
        self.assertAlmostEqual(abs(esp["40"][0] - esp["21"][0]), 48.26)
        for ref in ("R1", "R2", "R3", "R4"):
            self.assertAlmostEqual(math.dist(pads[ref]["1"][:2], pads[ref]["2"][:2]), 12.7)
        for ref in ("C1", "C2"):
            self.assertAlmostEqual(pads[ref]["2"][0] - pads[ref]["1"][0], 5.08)
            self.assertGreater(placement["value_positions"][ref], pads[ref]["1"][1] + 1)
        self.assertAlmostEqual(pads["C3"]["2"][0] - pads["C3"]["1"][0], 2.5)
        self.assertEqual(pads["C3"]["1"][3], "/RX_RADIO_SPK_P")
        self.assertEqual(pads["C3"]["2"][3], pads["T1"]["1"][3])
        for ref in ("J2", "J3"):
            self.assertAlmostEqual(pads[ref]["1"][1] - pads[ref]["4"][1], 7.62)
        self.assertEqual(pads["J2"]["3"][3], "/RADIO_TX_DATA")
        self.assertTrue(pads["J3"]["4"][3].startswith("unconnected-"))
        for ref in ("T1", "T2"):
            self.assertAlmostEqual(pads[ref]["2"][0] - pads[ref]["1"][0], 7.2)
            self.assertAlmostEqual(pads[ref]["3"][1] - pads[ref]["1"][1], 10.8)
        for ref, pin, net in (
            ("U1", "23", "/ADC_GPIO1"), ("R1", "2", "/ADC_GPIO1"),
            ("R2", "2", "/ADC_GPIO1"), ("R3", "1", "/ADC_GPIO1"),
            ("C2", "1", "/ADC_GPIO1"), ("U1", "1", "/ESP_3V3"),
            ("R2", "1", "/ESP_3V3"), ("R3", "2", "/ESP_GND"),
        ):
            with self.subTest(ref=ref, pin=pin):
                self.assertEqual(pads[ref][pin][3], net)
        self.assertEqual(pads["C1"]["2"][3], pads["R1"]["1"][3])
        for ref, pins in {
            "J5": {"1": ("U1", "15"), "2": ("U1", "20"),
                   "3": ("U1", "40"), "4": ("U1", "17")},
        }.items():
            for pin, (other_ref, other_pin) in pins.items():
                with self.subTest(ref=ref, pin=pin):
                    self.assertEqual(pads[ref][pin][3], pads[other_ref][other_pin][3])
        self.assertGreater(placement["tracks"], 0)
        self.assertAlmostEqual(placement["width"], 100, delta=0.1)
        self.assertAlmostEqual(placement["height"], 75, delta=0.1)
        places = placement["locations"]
        self.assertLess(places["T1"][0], places["U1"][0] + 10)
        self.assertGreater(places["T1"][1], places["U1"][1])
        self.assertLess(places["T1"][0], places["U3"][0])
        self.assertLess(places["J6"][1], places["U2"][1])
        self.assertLess(places["U2"][1], places["J2"][1])
        for pin, net in (("8", "/LOCAL_SPK_P"), ("9", "/LOCAL_SPK_N")):
            self.assertEqual(pads["U2"][pin][3], net)
            self.assertGreater(pads["U2"][pin][1], pads["U2"]["3"][1])
            self.assertLess(95 - pads["U2"][pin][1], 5)
        self.assertIn("SINGLE-SIDED PROTOTYPE", BOARD.read_text(encoding="utf-8"))
        preview = BOARD.with_name("RadioRecorder-placement-preview.svg")
        self.assertTrue(preview.is_file())
        self.assertGreater(preview.stat().st_size, 1000)

    def test_usb_and_radio_jacks_face_different_edges_with_clear_footprints(self):
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for board placement validation")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "def bounds(rect):\n"
            " return [round(p.ToMM(v),2) for v in "
            "(rect.GetLeft(),rect.GetTop(),rect.GetRight(),rect.GetBottom())]\n"
            "parts={}\n"
            "for f in b.GetFootprints():\n"
            " if f.GetDuplicatePadNumbersAreJumpers(): continue\n"
            " body=f.GetCourtyard(p.F_CrtYd).BBox()\n"
            " if f.GetReference() in ('U2','U3'):\n"
            "  body=next(x for x in f.GraphicalItems() if isinstance(x,p.PCB_SHAPE)"
            " and x.GetLayer()==p.F_Fab and x.GetShapeStr()=='Rect').GetBoundingBox()\n"
            " parts[f.GetReference()]={'bounds':bounds(body),"
            "'angle':f.GetOrientationDegrees(),"
            "'reference':[round(p.ToMM(v),2) for v in f.Reference().GetPosition()]}\n"
            " if f.GetReference()=='U1':\n"
            "  parts['U1']['usb']=[bounds(x.GetBoundingBox()) for x in "
            "f.GraphicalItems() if isinstance(x,p.PCB_SHAPE) and "
            "x.GetLayer()==p.F_SilkS and x.GetShapeStr()=='Rect']\n"
            "  parts['U1']['antenna']=[bounds(x.GetBoundingBox()) for x in "
            "f.GraphicalItems() if isinstance(x,p.PCB_SHAPE) and "
            "x.GetLayer()==p.F_Fab and x.GetShapeStr()=='Rect' and "
            "p.ToMM(x.GetBoundingBox().GetWidth())<10]\n"
            "print(json.dumps({'board':bounds(b.GetBoardEdgesBoundingBox()),"
            "'parts':parts,'tracks':len(list(b.GetTracks()))}))\n"
        )
        result = subprocess.run([interpreter, "-c", inspector, str(BOARD)],
                                capture_output=True, text=True, check=True)
        geometry = json.loads(result.stdout)
        parts = geometry["parts"]
        left, top, right, bottom = geometry["board"]
        self.assertEqual(parts["U1"]["angle"] % 360, 270)
        self.assertLess(parts["U1"]["bounds"][0] - left, 5)
        self.assertGreater(parts["U1"]["reference"][0], left + 2)
        self.assertEqual(len(parts["U1"]["usb"]), 2)
        self.assertEqual(len(parts["U1"]["antenna"]), 1)
        self.assertLess(min(rect[0] for rect in parts["U1"]["usb"]) - left, 3)
        self.assertLess(max(rect[2] for rect in parts["U1"]["usb"]) - left, 12)
        self.assertGreater(parts["U1"]["antenna"][0][0],
                           max(rect[2] for rect in parts["U1"]["usb"]) + 35)
        for ref in ("J2", "J3"):
            with self.subTest(jack=ref):
                self.assertEqual(parts[ref]["angle"], 180)
                self.assertLess(bottom - parts[ref]["bounds"][3], 1)
                self.assertGreater(parts[ref]["bounds"][3] - top, 30)
        self.assertGreater(geometry["tracks"], 0)
        for ref, item in parts.items():
            box = item["bounds"]
            self.assertGreaterEqual(box[0], left, ref)
            self.assertGreaterEqual(box[1], top, ref)
            self.assertLessEqual(box[2], right, ref)
            self.assertLessEqual(box[3], bottom, ref)
        cli = kicad_cli()
        if cli:
            with tempfile.TemporaryDirectory() as output:
                report = Path(output) / "drc.json"
                subprocess.run([cli, "pcb", "drc", "--format", "json",
                                "-o", str(report), str(BOARD)],
                               check=True, capture_output=True, text=True)
                drc = json.loads(report.read_text(encoding="utf-8"))
                self.assertEqual([v for v in drc["violations"] if v["severity"] == "error"], [])

    def test_single_sided_board_has_filled_ground_and_octilinear_back_bridges(self):
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for copper layer validation")
        inspector = (
            "import contextlib,json,pcbnew as p,sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0,sys.argv[2])\n"
            "from generate_kicad_wires import discover,generate\n"
            "path=Path(sys.argv[1])\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "settings=json.loads(path.with_suffix('.wires.json').read_text())\n"
            "with contextlib.redirect_stdout(sys.stderr):\n"
            " results=generate(path,settings,False)\n"
            "print(json.dumps({'zones':[(z.GetNetname(),z.GetLayerSet().Contains(p.B_Cu),"
            "z.GetLayerSet().Contains(p.F_Cu),z.HasFilledPolysForLayer(p.B_Cu),"
            "z.GetIslandRemovalMode()==p.ISLAND_REMOVAL_MODE_ALWAYS,"
            "z.HitTestFilledArea(p.B_Cu,p.VECTOR2I(p.FromMM(77),p.FromMM(38)))) "
            "for z in b.Zones() if not z.GetIsRuleArea()],"
            "'wire_deltas':[[d.GetEnd().x-d.GetStart().x,d.GetEnd().y-d.GetStart().y] "
            "for d in b.GetDrawings() if d.GetLayer()==p.User_2],"
            "'settings':settings,'discovered':discover(b,settings),'calculated':results,"
            "'models':{f.GetReference():[m.m_Filename for m in f.Models()] "
            "for f in b.GetFootprints() if f.GetDuplicatePadNumbersAreJumpers()},"
            "'antenna_keepouts':[(z.GetZoneName(),"
            "[round(p.ToMM(v),1) for v in "
            "(z.GetBoundingBox().GetLeft(),z.GetBoundingBox().GetTop(),"
            "z.GetBoundingBox().GetRight(),z.GetBoundingBox().GetBottom())],"
            "z.GetLayerSet().Contains(p.B_Cu),z.GetDoNotAllowTracks(),"
            "z.GetDoNotAllowZoneFills()) "
            "for z in b.Zones() if z.GetIsRuleArea()],"
            "'tracks':[(t.GetLayerName(),p.ToMM(t.GetWidth()),"
            "isinstance(t,p.PCB_VIA)) for t in b.GetTracks()]}))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD), str(ROOT / "scripts")],
            capture_output=True, text=True, check=True,
        )
        copper = json.loads(result.stdout)
        self.assertEqual(copper["zones"], [["/ESP_GND", True, False, True, True, False]])
        self.assertTrue(copper["wire_deltas"])
        for dx, dy in copper["wire_deltas"]:
            self.assertTrue(dx or dy)
            self.assertTrue(not dx or not dy or abs(dx) == abs(dy), (dx, dy))
        settings = copper["settings"]
        self.assertGreater(len(settings), 0)
        self.assertEqual({entry["ref"] for entry in settings}, self.bridge_refs)
        self.assertEqual(set(copper["models"]), self.bridge_refs)
        self.assertEqual(copper["discovered"], settings)
        self.assertEqual(copper["calculated"], settings)
        for entry in settings:
            ref = entry["ref"]
            with self.subTest(wire=ref):
                self.assertEqual(entry["side"], "back")
                self.assertEqual(entry["tail"], 0)
                self.assertGreater(entry["length_mm"], 0)
                model = f"3d_models/wire_bridges/{ref}.step"
                self.assertEqual(copper["models"][ref], ["${KIPRJMOD}/" + model])
                self.assertTrue((BOARD.parent / model).is_file())
        self.assertEqual(copper["antenna_keepouts"],
                         [["ESP ANTENNA - NO COPPER", [72.3, 23, 83.2, 53],
                           True, True, True]])
        self.assertGreater(len(copper["tracks"]), 0)
        for layer, width, via in copper["tracks"]:
            self.assertEqual(layer, "B.Cu")
            self.assertAlmostEqual(width, 0.4)
            self.assertFalse(via)
        with tempfile.TemporaryDirectory() as output:
            report = Path(output) / "drc.json"
            subprocess.run([kicad_cli(), "pcb", "drc", "--schematic-parity", "--severity-all",
                            "--format", "json", "-o", str(report), str(BOARD)],
                           check=True, capture_output=True, text=True)
            drc = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(drc["unconnected_items"], [])
        self.assertEqual([v for v in drc["schematic_parity"]
                          if v["severity"] == "error" or any(
                              re.search(r"\bW\d+\b", item["description"])
                              for item in v["items"])], [])
        for violation in drc["violations"]:
            if violation["severity"] == "error":
                self.assertTrue(violation.get("excluded"), violation)
                self.assertEqual(violation["type"], "pth_inside_courtyard")
                self.assertRegex(violation["items"][0]["description"], r"\bof W\d+$")

    def test_microphone_footprint_matches_module_and_schematic(self):
        footprint_id = "RadioRecorder_Modules:INMP441_M_Module"
        component = next(comp for comp in self.export.findall("./components/comp")
                         if comp.get("ref") == "U4")
        self.assertEqual(component.findtext("footprint"), footprint_id)
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for the microphone footprint check")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "lib=p.FootprintLoad(sys.argv[2],'INMP441_M_Module')\n"
            "fp=next(f for f in b.GetFootprints() if f.GetReference()=='U4')\n"
            "def pads(f):\n"
            " return {a.GetNumber():[p.ToMM(a.GetPosition().x-f.GetPosition().x),"
            "p.ToMM(a.GetPosition().y-f.GetPosition().y),p.ToMM(a.GetDrillSize().x),"
            "a.GetNetname(),a.GetAttribute()==p.PAD_ATTRIB_PTH] for a in f.Pads()}\n"
            "def models(f):\n"
            " return [[m.m_Filename,m.m_Offset.z,m.m_Rotation.x,m.m_Rotation.z] for m in f.Models()]\n"
            "print(json.dumps({'id':fp.GetFPIDAsString(),'board':pads(fp),'lib':pads(lib),"
            "'board_models':models(fp),'lib_models':models(lib),"
            "'board_attr':fp.GetAttributes(),'lib_attr':lib.GetAttributes(),"
            "'count':sum(f.GetReference()=='U4' for f in b.GetFootprints())}))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD),
             str(ROOT / "hardware" / "RadioRecorder_Modules.pretty")],
            capture_output=True, text=True, check=True,
        )
        actual = json.loads(result.stdout)
        self.assertEqual(actual["id"], footprint_id)
        self.assertEqual(actual["count"], 1)
        self.assertEqual(actual["board_attr"], actual["lib_attr"])
        expected = {
            "1": (2.54, 3.81, "/MIC_BCLK"),
            "2": (0, 3.81, "/MIC_WS"),
            "3": (2.54, -3.81, "/MIC_SD"),
            "4": (-2.54, 3.81, "/ESP_GND"),
            "5": (0, -3.81, "/ESP_3V3"),
            "6": (-2.54, -3.81, "/ESP_GND"),
        }
        for number, (x, y, net) in expected.items():
            with self.subTest(pad=number):
                for source in ("board", "lib"):
                    pad = actual[source][number]
                    self.assertAlmostEqual(pad[0], x)
                    self.assertAlmostEqual(pad[1], y)
                    self.assertAlmostEqual(pad[2], 1)
                    self.assertTrue(pad[4])
                self.assertEqual(actual["board"][number][3], net)
        self.assertEqual(set(actual["board"]), set(expected))
        self.assertEqual(set(actual["lib"]), set(expected))
        model = actual["board_models"]
        self.assertEqual(model, actual["lib_models"])
        self.assertEqual(len(model), 1)
        self.assertTrue(model[0][0].endswith("INMP441 I2S Microphone Module v15.step"))
        self.assertEqual(model[0][1:], [4, -90, 90])

    def test_microphone_symbol_has_two_physical_header_sides(self):
        expected = {
            6: ("GND", -12.7, 6.35, 0, "ESP_GND"),
            5: ("VDD", -12.7, 1.27, 0, "ESP_3V3"),
            3: ("SD", -12.7, -3.81, 0, "MIC_SD"),
            4: ("L/R", 12.7, 6.35, 180, "ESP_GND"),
            2: ("WS", 12.7, 1.27, 180, "MIC_WS"),
            1: ("SCK", 12.7, -3.81, 180, "MIC_BCLK"),
        }
        for path in (ROOT / "hardware" / "RadioRecorder.kicad_sym", SCHEMATIC):
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8")
                pins = source.split('(symbol "INMP441_MODULE_1_1"', 1)[1]
                pins = pins.split("(embedded_fonts no)", 1)[0]
                actual = {
                    int(number): (name, float(x), float(y), int(angle))
                    for x, y, angle, name, number in re.findall(
                        r'\(pin passive line\s+\(at (-?[\d.]+) (-?[\d.]+) '
                        r'(\d+)\).*?\(name "([^"]+)".*?\(number "(\d+)"',
                        pins, re.DOTALL,
                    )
                }
                self.assertEqual(actual, {
                    number: values[:4] for number, values in expected.items()
                })
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        for number, (_, x, y, _, net) in expected.items():
            with self.subTest(pin=number):
                endpoint_x = 167.64 + x
                endpoint_y = 132.08 - y
                label_x = 149.86 if x < 0 else 185.42
                angle = 180
                wire = (f"(xy {endpoint_x:g} {endpoint_y:g}) "
                        f"(xy {label_x:g} {endpoint_y:g})")
                self.assertTrue(wire in drawing, f"U4 pin {number} wire missing")
                label = (f'(label "{net}"\n\t\t(at {label_x:g} '
                         f'{endpoint_y:g} {angle})')
                self.assertTrue(label in drawing, f"U4 pin {number} label missing")
                self.assertIn(("U4", str(number)), self.nets[net])

    def test_esp_footprint_matches_header_order_and_assembly(self):
        footprint_id = "RadioRecorder_Modules:ESP32_S3_CAM_Module"
        component = next(comp for comp in self.export.findall("./components/comp")
                         if comp.get("ref") == "U1")
        self.assertEqual(component.findtext("footprint"), footprint_id)
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for the ESP footprint check")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "lib=p.FootprintLoad(sys.argv[2],'ESP32_S3_CAM_Module')\n"
            "f=next(x for x in b.GetFootprints() if x.GetReference()=='U1')\n"
            "def pads(x):\n"
            " return {a.GetNumber():[round(p.ToMM(a.GetPosition().x-x.GetPosition().x),3),"
            "round(p.ToMM(a.GetPosition().y-x.GetPosition().y),3),"
            "p.ToMM(a.GetDrillSize().x),a.GetNetname()] for a in x.Pads()}\n"
            "def models(x):\n"
            " return [[m.m_Filename,m.m_Offset.x,m.m_Offset.y,m.m_Offset.z,"
            "m.m_Rotation.x,m.m_Rotation.y,"
            "m.m_Rotation.z] for m in x.Models()]\n"
            "print(json.dumps({'id':f.GetFPIDAsString(),'board':pads(f),'lib':pads(lib),"
            "'board_models':models(f),'lib_models':models(lib),"
            "'board_attr':f.GetAttributes(),'lib_attr':lib.GetAttributes(),"
            "'count':sum(x.GetReference()=='U1' for x in b.GetFootprints())}))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD),
             str(ROOT / "hardware" / "RadioRecorder_Modules.pretty")],
            capture_output=True, text=True, check=True,
        )
        actual = json.loads(result.stdout)
        self.assertEqual(actual["id"], footprint_id)
        self.assertEqual(actual["count"], 1)
        self.assertEqual(actual["board_attr"], actual["lib_attr"])
        self.assertEqual(len(actual["board"]), 40)
        self.assertEqual(len(actual["lib"]), 40)
        nets = {
            pin: name
            for name, nodes in self.nets.items()
            for ref, pin in nodes if ref == "U1"
        }
        for side, first in ((-12.7, 1), (12.7, 21)):
            for row in range(20):
                number = str(first + row)
                expected = [side, round(-24.13 + row * 2.54, 3), 1]
                with self.subTest(pad=number):
                    self.assertEqual(actual["board"][number][:3],
                                     [-expected[1], expected[0], expected[2]])
                    self.assertEqual(actual["lib"][number][:3], expected)
                    self.assertEqual(actual["board"][number][3].removeprefix("/"),
                                     nets[number])
        self.assertEqual(actual["board_models"], actual["lib_models"])
        self.assertEqual(len(actual["board_models"]), 1)
        model = actual["board_models"][0]
        self.assertTrue(model[0].endswith("Freenove_ESP32-S3-WROOM-CAM_with_OV2640_Headers.step"))
        self.assertEqual(model[1:], [0, 0, 4, -90, 0, 90])

    def test_esp_schematic_has_physical_left_and_right_header_order(self):
        left = ("3V3", "RST", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO15",
                "GPIO16", "GPIO17", "GPIO18", "GPIO8", "GPIO3", "GPIO46",
                "GPIO9", "GPIO10", "GPIO11", "GPIO12", "GPIO13", "GPIO14", "5V")
        right = ("GPIO43", "GPIO44", "GPIO1", "GPIO2", "GPIO42", "GPIO41",
                 "GPIO40", "GPIO39", "GPIO38", "GPIO37", "GPIO36", "GPIO35",
                 "GPIO0", "GPIO45", "GPIO48", "GPIO47", "GPIO21", "GPIO20",
                 "GPIO19", "GND")
        for path in (ROOT / "hardware" / "RadioRecorder.kicad_sym", SCHEMATIC):
            with self.subTest(path=path):
                source = path.read_text(encoding="utf-8")
                pins = source.split('(symbol "ESP32_S3_CAM_HEADERS_1_1"', 1)[1]
                pins = pins.split("(embedded_fonts no)", 1)[0]
                actual = {
                    int(number): (name, float(x), float(y), int(angle))
                    for x, y, angle, name, number in re.findall(
                        r'\(pin passive line\s+\(at (-?[\d.]+) (-?[\d.]+) '
                        r'(\d+)\).*?\(name "([^"]+)".*?\(number "(\d+)"',
                        pins, re.DOTALL,
                    )
                }
                self.assertEqual(len(actual), 40)
                for side, labels, first, x, angle in (
                    ("left", left, 1, -12.7, 0),
                    ("right", right, 21, 12.7, 180),
                ):
                    for index, name in enumerate(labels):
                        with self.subTest(side=side, pin=first + index):
                            label, px, py, direction = actual[first + index]
                            self.assertEqual(label, name)
                            self.assertAlmostEqual(px, x)
                            self.assertAlmostEqual(py, 49.53 - index * 2.54)
                            self.assertEqual(direction, angle)
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        for index in range(20):
            number = 21 + index
            y = f"{29.21 + index * 2.54:.2f}".rstrip("0").rstrip(".")
            endpoint = re.escape(f"88.9 {y}")
            wire = re.search(
                rf"\(xy {endpoint}\) \(xy 93\.98 {re.escape(y)}\)", drawing,
            )
            open_pin = re.search(rf"\(no_connect\s+\(at {endpoint}\)", drawing)
            with self.subTest(right_pin=number):
                self.assertEqual(bool(wire) + bool(open_pin), 1)
                self.assertEqual((("U1", str(number)) in self.open_pins), bool(open_pin))
                if wire:
                    self.assertRegex(
                        drawing, rf'\(label "[^"]+"\s+\(at 93\.98 {re.escape(y)} 0\)',
                    )

    def test_board_mounting_holes_are_npth_and_clear_of_edges(self):
        schematic_holes = {
            comp.get("ref"): comp
            for comp in self.export.findall("./components/comp")
            if comp.get("ref", "").startswith("H")
        }
        self.assertEqual(set(schematic_holes), {"H1", "H2", "H3", "H4"})
        for ref, comp in schematic_holes.items():
            with self.subTest(ref=ref):
                self.assertEqual(comp.find("libsource").get("lib"), "Mechanical")
                self.assertEqual(comp.find("libsource").get("part"), "MountingHole")
                self.assertEqual(comp.findtext("footprint"),
                                 "MountingHole:MountingHole_3.2mm_M3")
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for mounting hole validation")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "items={}\n"
            "for f in b.GetFootprints():\n"
            " if f.GetReference().startswith('H'):\n"
            "  a=list(f.Pads())\n"
            "  items[f.GetReference()]=[f.GetFPIDAsString(),"
            "round(p.ToMM(f.GetPosition().x),2),round(p.ToMM(f.GetPosition().y),2),"
            "len(a),p.ToMM(a[0].GetDrillSize().x),"
            "a[0].GetAttribute()==p.PAD_ATTRIB_NPTH,a[0].GetNumber(),"
            "f.GetPath().AsString()]\n"
            "print(json.dumps(items))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD)],
            capture_output=True, text=True, check=True,
        )
        for ref, x, y in (("H1", 97, 24.5), ("H2", 115, 25),
                          ("H3", 25, 90.8), ("H4", 116, 91)):
            with self.subTest(ref=ref):
                self.assertEqual(json.loads(result.stdout)[ref], [
                    "MountingHole:MountingHole_3.2mm_M3", x, y,
                    1, 3.2, True, "",
                    "/" + schematic_holes[ref].findtext("tstamps"),
                ])

    def test_display_clock_encoder_and_four_pin_transformers(self):
        footprints = {
            "U6": ("DS3231_RTC_6Pin", {"4": (-18.03, -6.35), "3": (-18.03, -3.81),
                                        "1": (-18.03, -1.27), "2": (-18.03, 1.27),
                                        "5": (-18.03, 3.81), "6": (-18.03, 6.35)},
                   "DS3231 RTC Straight.step"),
            "T1": ("EI14_4Pin_Prototype", {"1": (-3.6, -5.4), "2": (3.6, -5.4),
                                            "3": (-3.6, 5.4), "4": (3.6, 5.4)},
                   "EI14_YELLOW.stp"),
            "T2": ("EI14_4Pin_Prototype", {"1": (-3.6, -5.4), "2": (3.6, -5.4),
                                            "3": (-3.6, 5.4), "4": (3.6, 5.4)},
                   "EI14_YELLOW.stp"),
        }
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for module footprint checks")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "items={}\n"
            "for ref,name in json.loads(sys.argv[3]).items():\n"
            " f=next(x for x in b.GetFootprints() if x.GetReference()==ref)\n"
            " lib=p.FootprintLoad(sys.argv[2],name)\n"
            " def pads(x):\n"
            "  return {a.GetNumber():[round(p.ToMM(a.GetFPRelativePosition().x),2),"
            "round(p.ToMM(a.GetFPRelativePosition().y),2),"
            "a.GetNetname(),a.GetAttribute()==p.PAD_ATTRIB_PTH] "
            "for a in x.Pads() if a.GetNumber()}\n"
            " def models(x):\n"
            "  return [[m.m_Filename,m.m_Offset.x,m.m_Offset.y,m.m_Offset.z,"
            "m.m_Rotation.x,m.m_Rotation.y,"
            "m.m_Rotation.z] for m in x.Models()]\n"
            " items[ref]={'id':f.GetFPIDAsString(),'board':pads(f),'lib':pads(lib),"
            "'board_models':models(f),'lib_models':models(lib),"
            "'board_attr':f.GetAttributes(),'lib_attr':lib.GetAttributes()}\n"
            "print(json.dumps(items))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD),
             str(ROOT / "hardware" / "RadioRecorder_Modules.pretty"),
             json.dumps({ref: name for ref, (name, _, _) in footprints.items()})],
            capture_output=True, text=True, check=True,
        )
        actual = json.loads(result.stdout)
        nets = {
            (ref, pin): name
            for name, nodes in self.nets.items()
            for ref, pin in nodes
        }
        transforms = {
            "U6": [0, 0, 6.5, 180, 0, 0],
            "T1": [0, 0, 5, 0, 0, 0],
            "T2": [0, 0, 5, 0, 0, 0],
        }
        for ref, (name, pads, model_name) in footprints.items():
            with self.subTest(ref=ref):
                component = next(comp for comp in self.export.findall("./components/comp")
                                 if comp.get("ref") == ref)
                self.assertEqual(component.findtext("footprint"),
                                 "RadioRecorder_Modules:" + name)
                item = actual[ref]
                self.assertEqual(item["id"], "RadioRecorder_Modules:" + name)
                self.assertEqual(item["board_attr"], item["lib_attr"])
                self.assertEqual(set(item["board"]), set(pads))
                self.assertEqual(set(item["lib"]), set(pads))
                for number, (x, y) in pads.items():
                    self.assertEqual(item["board"][number][:2], [x, y])
                    self.assertEqual(item["lib"][number][:2], [x, y])
                    self.assertTrue(item["board"][number][3])
                    self.assertEqual(item["board"][number][2].removeprefix("/"),
                                     nets[(ref, number)])
                self.assertEqual(item["board_models"], item["lib_models"])
                self.assertEqual(len(item["board_models"]), 1)
                self.assertTrue(item["board_models"][0][0].endswith(model_name))
                self.assertEqual(item["board_models"][0][1:], transforms[ref])

    def test_flat_rtc_model_and_three_standoff_holes_follow_source_geometry(self):
        source = ROOT / "hardware" / "3d_models" / "ds3231-rtc-module-1.snapshot.2"
        original = source / "DS3231 RTC.step"
        straight = source / "DS3231 RTC Straight.step"
        self.assertTrue(original.is_file())
        self.assertTrue(straight.is_file())
        self.assertNotEqual(original.read_bytes(), straight.read_bytes())
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for RTC mounting-hole validation")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "lib=p.FootprintLoad(sys.argv[2],'DS3231_RTC_6Pin')\n"
            "board=next(f for f in b.GetFootprints() if f.GetReference()=='U6')\n"
            "def holes(f):\n"
            " return sorted([[round(p.ToMM(a.GetFPRelativePosition().x),2),"
            "round(p.ToMM(a.GetFPRelativePosition().y),2),"
            "round(p.ToMM(a.GetDrillSize().x),2),a.GetNetname()]"
            " for a in f.Pads() if not a.GetNumber() and "
            "a.GetAttribute()==p.PAD_ATTRIB_NPTH])\n"
            "print(json.dumps({'board':holes(board),'lib':holes(lib),"
            "'position':[p.ToMM(board.GetPosition().x),p.ToMM(board.GetPosition().y)],"
            "'pins':{a.GetNumber():a.GetNetname() for a in board.Pads()"
            " if a.GetNumber()}}))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD),
             str(ROOT / "hardware" / "RadioRecorder_Modules.pretty")],
            capture_output=True, text=True, check=True,
        )
        actual = json.loads(result.stdout)
        holes = [[-11.6, -9, 2, ""], [-11.6, 9, 2, ""], [14.9, 9, 2, ""]]
        self.assertEqual(actual["lib"], holes)
        self.assertEqual(actual["board"], holes)
        self.assertEqual(actual["position"], [105, 50])
        self.assertEqual(actual["pins"], {
            "4": "/ESP_GND", "3": "/ESP_3V3",
            "1": "/I2C_SDA", "2": "/I2C_SCL",
            "5": "unconnected-(U6-SQW-Pad5)",
            "6": "unconnected-(U6-32K-Pad6)",
        })

    def test_module_silkscreen_and_trrs_geometry_keep_unused_radio_contacts_open(self):
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for silkscreen validation")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "result={}\n"
            "for ref,name in json.loads(sys.argv[3]).items():\n"
            " board=next(x for x in b.GetFootprints() if x.GetReference()==ref)\n"
            " lib=p.FootprintLoad(sys.argv[2],name)\n"
            " def inspect(f):\n"
            "  origin=f.GetPosition()\n"
            "  return {'id':f.GetFPIDAsString(),"
            "'labels':[[t.GetText(),round(p.ToMM(t.GetPosition().x-origin.x),3),"
            "round(p.ToMM(t.GetPosition().y-origin.y),3),p.ToMM(t.GetTextHeight())]"
            " for t in f.GraphicalItems() if isinstance(t,p.PCB_TEXT)"
            " and t.GetLayer()==p.F_SilkS],"
            "'pads':{a.GetNumber():[round(p.ToMM(a.GetPosition().x-origin.x),3),"
            "round(p.ToMM(a.GetPosition().y-origin.y),3),a.GetNetname()]"
            " for a in f.Pads() if a.GetNumber()},"
            "'models':[[m.m_Filename,m.m_Offset.z,m.m_Rotation.z]"
            " for m in f.Models()]}\n"
            " result[ref]={'board':inspect(board),'lib':inspect(lib)}\n"
            "print(json.dumps(result))\n"
        )
        modules = {
            "U1": "ESP32_S3_CAM_Module",
            "U2": "MAX98357A_Module", "U3": "MAX98357A_Module",
            "U4": "INMP441_M_Module",
            "U6": "DS3231_RTC_6Pin",
            "T1": "EI14_4Pin_Prototype", "T2": "EI14_4Pin_Prototype",
            "J2": "TRRS_Breakout_4Pin_Provisional",
            "J3": "TRRS_Breakout_4Pin_Provisional",
        }
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD),
             str(ROOT / "hardware" / "RadioRecorder_Modules.pretty"),
             json.dumps(modules)],
            capture_output=True, text=True, check=True,
        )
        actual = json.loads(result.stdout)
        expected = {
            "U1": [
                (pin, label)
                for names, start in ((
                    ("3V3", "RST", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO15",
                     "GPIO16", "GPIO17", "GPIO18", "GPIO8", "GPIO3", "GPIO46",
                     "GPIO9", "GPIO10", "GPIO11", "GPIO12", "GPIO13", "GPIO14", "5V"), 1
                ), (
                    ("GPIO43", "GPIO44", "GPIO1", "GPIO2", "GPIO42", "GPIO41",
                     "GPIO40", "GPIO39", "GPIO38", "GPIO37", "GPIO36", "GPIO35",
                     "GPIO0", "GPIO45", "GPIO48", "GPIO47", "GPIO21", "GPIO20",
                     "GPIO19", "GND"), 21
                ))
                for pin, label in enumerate(names, start)
            ],
            "U2": list(enumerate(
                ("RC", "BCLK", "DIN", "GAIN", "SD", "GND", "VIN", "SPK+", "SPK-"), 1
            )),
            "U3": list(enumerate(
                ("RC", "BCLK", "DIN", "GAIN", "SD", "GND", "VIN", "SPK+", "SPK-"), 1
            )),
            "U4": [(6, "GND"), (5, "VDD"), (3, "SD"),
                   (4, "L/R"), (2, "WS"), (1, "SCK")],
            "U6": [(4, "GND"), (3, "VCC"), (1, "SDA"), (2, "SCL"),
                   (5, "SQW"), (6, "32K")],
            "T1": [(1, "A1"), (2, "A2"), (3, "B1"), (4, "B2")],
            "T2": [(1, "A1"), (2, "A2"), (3, "B1"), (4, "B2")],
            "J2": [(1, "SLEEVE"), (2, "RING2"), (3, "RING1"), (4, "TIP")],
            "J3": [(1, "SLEEVE"), (2, "RING2"), (3, "RING1"), (4, "TIP")],
        }
        for ref, pins in expected.items():
            with self.subTest(ref=ref):
                board, lib = actual[ref]["board"], actual[ref]["lib"]
                self.assertEqual(board["id"], "RadioRecorder_Modules:" + modules[ref])
                labels = lib["labels"]
                if ref == "U1":
                    labels = [[text, -y, x, height]
                              for text, x, y, height in labels]
                if ref == "U6":
                    labels = [[text, y, -x, height] for text, x, y, height in labels]
                if ref in ("J2", "J3", "U2"):
                    labels = [[text, -x, -y, height]
                              for text, x, y, height in labels]
                self.assertEqual(sorted(board["labels"]), sorted(labels))
                self.assertEqual(
                    sorted(label for label, *_ in board["labels"]),
                    sorted(label for _, label in pins),
                )
                for number, name in pins:
                    pad_x, pad_y, _ = board["pads"][str(number)]
                    expected_position = lib["pads"][str(number)][:2]
                    if ref == "U1":
                        expected_position = [-expected_position[1], expected_position[0]]
                    if ref == "U6":
                        expected_position = [expected_position[1], -expected_position[0]]
                    if ref in ("J2", "J3", "U2"):
                        expected_position = [-coord for coord in expected_position]
                    self.assertEqual(board["pads"][str(number)][:2], expected_position)
                    matches = [label for label in board["labels"] if label[0] == name]
                    self.assertEqual(len(matches), 1)
                    _, text_x, text_y, height = matches[0]
                    self.assertGreaterEqual(height, 0.8)
                    if ref == "U1":
                        self.assertLessEqual(abs(text_y - pad_y), 8)
                        self.assertLessEqual(abs(text_x - pad_x), 5.3)
                        self.assertAlmostEqual(text_x, pad_x, delta=0.01)
                    else:
                        self.assertLessEqual(abs(text_y - pad_y),
                                             8 if ref in ("U2", "U3") else 5.3)
                        self.assertLessEqual(abs(text_x - pad_x), 8)
                    if ref in ("J2", "J3"):
                        self.assertAlmostEqual(text_y, pad_y, delta=0.01)
                    if ref in ("T1", "T2", "U6"):
                        self.assertAlmostEqual(text_x, pad_x, delta=0.01)
        for ref in ("J2", "J3"):
            item = actual[ref]["board"]
            self.assertEqual(item["models"], actual[ref]["lib"]["models"])
            self.assertTrue(item["models"][0][0].endswith("TRRSBreakout.step"))
            self.assertEqual(item["models"][0][1:], [2, 180])
            self.assertEqual([
                item["pads"][str(pin)][:2] for pin in range(1, 5)
            ], [[7.566, 3.858], [7.566, 1.318],
                [7.566, -1.222], [7.566, -3.762]])
            for number in (() if ref == "J2" else (4,)):
                self.assertTrue(item["pads"][str(number)][2].startswith("unconnected-"))
                self.assertIn((ref, str(number)), self.open_pins)
            if ref == "J2":
                self.assertEqual(item["pads"]["3"][2], "/RADIO_TX_DATA")
            component = next(comp for comp in self.export.findall("./components/comp")
                             if comp.get("ref") == ref)
            self.assertEqual(component.findtext("footprint"), item["id"])

    def test_passive_footprints_and_external_headers_match_the_netlist(self):
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for passive/header checks")
        names = {
            **{ref: "Resistor_THT_P12.70_Provisional"
               for ref in ("R1", "R2", "R3", "R4")},
            **{ref: "Ceramic_THT_P5.08_Provisional"
               for ref in ("C1", "C2")},
            "C3": "Bipolar_Radial_D5_P2.50_ECEA1EN220XI",
        }
        inspector = (
            "import json,pcbnew as p,sys\n"
            "board=p.LoadBoard(sys.argv[1]);out={}\n"
            "for ref,name in json.loads(sys.argv[3]).items():\n"
            " f=next(x for x in board.GetFootprints() if x.GetReference()==ref)\n"
            " lib=p.FootprintLoad(sys.argv[2],name)\n"
            " def check(x):\n"
            "  origin=x.GetPosition()\n"
            "  return {'id':x.GetFPIDAsString(),"
            "'pads':{a.GetNumber():[round(p.ToMM(a.GetFPRelativePosition().x),2),"
            "round(p.ToMM(a.GetFPRelativePosition().y),2),"
            "p.ToMM(a.GetDrillSize().x),a.GetNetname()] for a in x.Pads()},"
            "'silk':[(t.GetText(),p.ToMM(t.GetTextHeight()))"
            " for t in x.GraphicalItems() if isinstance(t,p.PCB_TEXT)"
            " and t.GetLayer()==p.F_SilkS],"
            "'silk_boxes':[[round(p.ToMM(s.GetStart().x-origin.x),2),"
            "round(p.ToMM(s.GetStart().y-origin.y),2),"
            "round(p.ToMM(s.GetEnd().x-origin.x),2),"
            "round(p.ToMM(s.GetEnd().y-origin.y),2)]"
            " for s in x.GraphicalItems() if isinstance(s,p.PCB_SHAPE)"
            " and s.GetLayer()==p.F_SilkS],"
            "'fab_circle_radii':[round(p.ToMM(s.GetEnd().x-s.GetStart().x),2)"
            " for s in x.GraphicalItems() if isinstance(s,p.PCB_SHAPE)"
            " and s.GetLayer()==p.F_Fab and s.GetShape()==p.SHAPE_T_CIRCLE],"
            "'models':[[m.m_Filename,m.m_Offset.x,m.m_Offset.y,m.m_Offset.z]"
            " for m in x.Models()]}\n"
            " f.SetOrientationDegrees(0)\n"
            " out[ref]={'board':check(f),'library':check(lib)}\n"
            "print(json.dumps(out))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD),
             str(ROOT / "hardware" / "RadioRecorder_Modules.pretty"),
             json.dumps(names)],
            capture_output=True, text=True, check=True,
        )
        actual = json.loads(result.stdout)
        expected_pads = {
            **{ref: {"1": (-6.35, 0), "2": (6.35, 0)}
               for ref in ("R1", "R2", "R3", "R4")},
            **{ref: {"1": (-2.54, 0), "2": (2.54, 0)}
               for ref in ("C1", "C2")},
            "C3": {"1": (-1.25, 0), "2": (1.25, 0)},
        }
        names_by_pin = {
            "C3": ["NP"],
        }
        net_pins = {
            (ref, pin): net.removeprefix("/")
            for net, nodes in self.nets.items() for ref, pin in nodes
        }
        for ref, expected in expected_pads.items():
            with self.subTest(ref=ref):
                component = next(c for c in self.export.findall("./components/comp")
                                 if c.get("ref") == ref)
                board, lib = actual[ref]["board"], actual[ref]["library"]
                self.assertEqual(component.findtext("footprint"),
                                 "RadioRecorder_Modules:" + names[ref])
                self.assertEqual(board["id"], component.findtext("footprint"))
                for pin, position in expected.items():
                    self.assertEqual(board["pads"][pin][:2], list(position))
                    self.assertEqual(lib["pads"][pin][:2], list(position))
                    self.assertEqual(board["pads"][pin][2], 1)
                    self.assertEqual(
                        board["pads"][pin][3].removeprefix("/"),
                        net_pins[(ref, pin)],
                    )
                self.assertEqual(len(board["pads"]), len(expected))
                self.assertEqual(board["silk"], lib["silk"])
                self.assertEqual(sorted(text for text, _ in board["silk"]),
                                 sorted(names_by_pin.get(ref, [])))
                self.assertTrue(all(height >= 0.8 for _, height in board["silk"]))
                self.assertEqual(board["models"], lib["models"])
                if ref in ("R1", "R2", "R3", "R4"):
                    self.assertEqual(board["silk_boxes"], [[-4.65, -1.7, 4.65, 1.7]])
                    self.assertEqual(board["silk_boxes"], lib["silk_boxes"])
                    self.assertEqual(len(board["models"]), 1)
                    self.assertTrue(board["models"][0][0].endswith(
                        "R_Axial_DIN0309_L9.0mm_D3.2mm_P12.70mm_Horizontal.step"))
                    self.assertEqual(board["models"][0][1:], [-6.35, 0, 0])
                elif ref in ("C1", "C2"):
                    self.assertEqual(len(board["models"]), 1)
                    self.assertTrue(board["models"][0][0].endswith(
                        "C_Disc_D5.0mm_W2.5mm_P5.00mm.step"))
                    self.assertEqual(board["models"][0][1:], [-2.54, 0, 0])
                elif ref == "C3":
                    self.assertIn("ECEA1EN220XI", self.components[ref])
                    self.assertEqual(len(board["models"]), 1)
                    self.assertTrue(board["models"][0][0].endswith(
                        "C_Radial_D5.0mm_H11.0mm_P2.00mm.step"))
                    self.assertEqual(board["models"][0][1:], [-1, 0, 0])
                    self.assertTrue((Path(kicad_cli()).parent.parent / "share" / "kicad" /
                                     "3dmodels" / "Capacitor_THT.3dshapes" /
                                     "C_Radial_D5.0mm_H11.0mm_P2.00mm.step").is_file())
                else:
                    self.assertEqual(board["models"], [])
        self.assertEqual(actual["C3"]["board"]["fab_circle_radii"], [2.5])
        self.assertNotIn("J4", self.components)
        self.assertNotIn("U8", self.components)
        self.assertEqual(self.nets["PROGRAM_GND_IN2"], {("U1", "17"), ("J5", "4")})
        self.assertEqual(self.nets["LOCAL_SPK_P"], {("U2", "8"), ("LS1", "1")})
        self.assertEqual(self.nets["LOCAL_SPK_N"], {("U2", "9"), ("LS1", "2")})

    def test_speaker_symbol_is_external_and_max_outputs_have_no_board_connector(self):
        drawing = SCHEMATIC.read_text(encoding="utf-8")
        self.assertTrue('(text "OFF-BOARD 2-WIRE SPEAKER CABLE"' in drawing)
        self.assertTrue(
            '(text "U2 SPK+/- screw terminals -> loose wires -> LS1; no PCB traces"' in drawing
        )
        symbol = drawing.split('(lib_id "RadioRecorder:SPEAKER_EXTERNAL")', 1)[1]
        symbol = symbol.split("\n\t(symbol", 1)[0]
        self.assertIn('(property "Reference" "LS1"', symbol)
        self.assertIn('(property "Footprint" ""', symbol)
        self.assertIn("(on_board no)", symbol)
        self.assertIn('(property "Value" "4 ohm / 3 W', symbol)
        for path in (SCHEMATIC, ROOT / "hardware" / "RadioRecorder.kicad_sym"):
            library = path.read_text(encoding="utf-8")
            self.assertIn('(symbol "SPEAKER_EXTERNAL_0_1"', library)
            self.assertIn("(polyline", library.split('(symbol "SPEAKER_EXTERNAL_0_1"', 1)[1])
        self.assertNotIn("LS1", self.components)
        self.assertNotIn("J4", self.components)
        self.assertNotIn("J4", BOARD.read_text(encoding="utf-8"))
        interpreter = kicad_python()
        if interpreter is None:
            self.skipTest("KiCad Python is required for MAX board pad checks")
        inspector = (
            "import json,pcbnew as p,sys\n"
            "b=p.LoadBoard(sys.argv[1])\n"
            "u=next(f for f in b.GetFootprints() if f.GetReference()=='U2')\n"
            "print(json.dumps({a.GetNumber():a.GetNetname() for a in u.Pads() "
            "if a.GetNumber() in ('8','9')}))\n"
        )
        result = subprocess.run(
            [interpreter, "-c", inspector, str(BOARD)],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(result.stdout),
                         {"8": "/LOCAL_SPK_P", "9": "/LOCAL_SPK_N"})


if __name__ == "__main__":
    unittest.main()
