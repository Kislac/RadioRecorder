"""Create a measured-pitch, partly populated PTH preview, not a manufacturable board."""

from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

import pcbnew as pcb


ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "hardware" / "RadioRecorder.kicad_pcb"
PREVIEW = BOARD.with_name("RadioRecorder-placement-preview.svg")
SCHEMATIC = BOARD.with_suffix(".kicad_sch")
OUTLINE = (20, 20, 220, 160)

# Nominal visual envelopes in millimetres. Except for the TRRS body and pitch
# estimates, these are NOT measured dimensions of the purchased modules.
PARTS = {
    "U1": (49, 80, 35, 68, "ESP32-S3 CAM"),
    "U2": (122, 70, 27, 20, "MAX LOCAL"),
    "U3": (164, 81, 27, 20, "MAX RADIO"),
    "U4": (84, 62, 17, 18, "INMP441"),
    "U5": (118, 39, 42, 23, "OLED"),
    "U6": (170, 39, 35, 23, "RTC"),
    "U7": (202, 38, 22, 20, "ENCODER"),
    "U8": (198, 108, 22, 24, "PTT RELAY"),
    "LS1": (200, 72, 19, 13, "EXT SPEAKER"),
    "T1": (96, 107, 20, 22, "RX EI14"),
    "T2": (164, 114, 20, 22, "TX EI14"),
    "J1": (47, 138, 21, 11, "UART CABLE"),
    "J2": (85, 142, 18.4, 12.6, "RX TRRS"),
    "J3": (112, 142, 18.4, 12.6, "TX TRRS"),
    "C1": (87, 127, 8, 5, "100n"),
    "C2": (174, 142, 8, 5, "4n7"),
    "C3": (74, 112, 11, 9, "22u?"),
    "R1": (105, 127, 17, 5, "10k"),
    "R2": (129, 126, 17, 5, "10k"),
    "R3": (152, 142, 17, 5, "10k"),
    "R4": (138, 112, 17, 5, "470R"),
}


def pos(x, y):
    return pcb.VECTOR2I(pcb.FromMM(x), pcb.FromMM(y))


def segment(parent, layer, start, end, width=0.15):
    line = pcb.PCB_SHAPE(parent)
    line.SetShape(pcb.SHAPE_T_SEGMENT)
    line.SetLayer(layer)
    line.SetStart(pos(*start))
    line.SetEnd(pos(*end))
    line.SetWidth(pcb.FromMM(width))
    parent.Add(line)


def pad_positions(ref):
    if ref == "U1":
        return [
            (number, x, (number - start) * 2.54 - 24.13)
            for start, x in ((1, -12.7), (21, 12.7))
            for number in range(start, start + 20)
        ]
    if ref in ("R1", "R2", "R3", "R4"):
        return [(1, -6.35, 0), (2, 6.35, 0)]
    if ref in ("C1", "C2"):
        return [(1, -2.54, 0), (2, 2.54, 0)]
    if ref in ("J2", "J3"):
        return [(number, -6.7, (number - 1) * 2.54 - 3.81)
                for number in range(1, 5)]
    if ref in ("T1", "T2"):
        return [(1, -5.08, -6.35), (2, 5.08, -6.35),
                (3, -5.08, 6.35), (4, 5.08, 6.35)]
    return []


cli = Path(sys.executable).with_name("kicad-cli.exe")
with tempfile.TemporaryDirectory() as output:
    netlist = Path(output) / "electrical.xml"
    subprocess.run(
        [str(cli), "sch", "export", "netlist", "--format", "kicadxml",
         "--output", str(netlist), str(SCHEMATIC)],
        check=True, capture_output=True, text=True,
    )
    schematic = ElementTree.parse(netlist).getroot()
pin_nets = {
    (node.get("ref"), node.get("pin")): net.get("name")
    for net in schematic.findall("./nets/net")
    if not net.get("name", "").startswith("unconnected-")
    for node in net.findall("node")
}
refs = {component.get("ref") for component in schematic.findall("./components/comp")}
if set(PARTS) != refs:
    raise ValueError(f"Board parts differ from the schematic: {set(PARTS) ^ refs}")

board = pcb.BOARD()
board_nets = {}
for name in set(pin_nets.values()):
    board_nets[name] = pcb.NETINFO_ITEM(board, name)
    board.Add(board_nets[name])
left, top, right, bottom = OUTLINE
corners = [(left, top), (right, top), (right, bottom), (left, bottom)]
for first, second in zip(corners, corners[1:] + corners[:1]):
    segment(board, pcb.Edge_Cuts, first, second, width=0.05)

for ref, (x, y, width, height, label) in PARTS.items():
    footprint = pcb.FOOTPRINT(board)
    footprint.SetReference(ref)
    footprint.SetValue(label)
    footprint.Reference().SetTextSize(pos(1.0, 1.0))
    footprint.Reference().SetPosition(pos(0, -height / 2 - 1.5))
    footprint.Reference().SetLayer(pcb.F_SilkS)
    footprint.Value().SetTextSize(pos(0.9, 0.9))
    footprint.Value().SetPosition(pos(0, height / 2 + 1.5 if ref in ("C1", "C2") else 0))
    footprint.Value().SetLayer(pcb.F_SilkS)
    footprint.Value().SetVisible(True)
    footprint.SetAttributes(pcb.FP_EXCLUDE_FROM_BOM | pcb.FP_EXCLUDE_FROM_POS_FILES)
    for a, b in zip(
        [(-width / 2, -height / 2), (width / 2, -height / 2),
         (width / 2, height / 2), (-width / 2, height / 2)],
        [(width / 2, -height / 2), (width / 2, height / 2),
         (-width / 2, height / 2), (-width / 2, -height / 2)],
    ):
        segment(footprint, pcb.F_SilkS, a, b)
    for number, pad_x, pad_y in pad_positions(ref):
        pad = pcb.PAD(footprint)
        pad.SetNumber(str(number))
        pad.SetAttribute(pcb.PAD_ATTRIB_PTH)
        pad.SetShape(pcb.PAD_SHAPE_CIRCLE)
        pad.SetSize(pos(1.9, 1.9))
        pad.SetDrillSize(pos(1.0, 1.0))
        layers = pcb.LSET.AllCuMask()
        layers.AddLayer(pcb.F_Mask)
        layers.AddLayer(pcb.B_Mask)
        pad.SetLayerSet(layers)
        pad.SetPosition(pos(pad_x, pad_y))
        footprint.Add(pad)
        # Winding and TRRS contacts have geometry, but no verified radio nets.
        if net := pin_nets.get((ref, str(number))):
            if ref not in ("T1", "T2", "J2", "J3"):
                pad.SetNet(board_nets[net])
    footprint.SetPosition(pos(x, y))
    board.Add(footprint)

warning = pcb.PCB_TEXT(board)
warning.SetText("PTH PREVIEW ONLY - NO ROUTES; VERIFY DRILLS AND MODULE PINOUTS")
warning.SetLayer(pcb.F_SilkS)
warning.SetTextSize(pos(1.1, 1.1))
warning.SetPosition(pos(122, 154))
board.Add(warning)

antenna = pcb.PCB_TEXT(board)
antenna.SetText("ESP ANTENNA AREA - KEEP CLEAR AFTER MEASUREMENT")
antenna.SetLayer(pcb.Dwgs_User)
antenna.SetTextSize(pos(0.8, 0.8))
antenna.SetPosition(pos(56, 32))
board.Add(antenna)

BOARD.parent.mkdir(parents=True, exist_ok=True)
pcb.SaveBoard(str(BOARD), board)
subprocess.run(
    [str(cli), "pcb", "export", "svg", "--mode-single", "--output",
     str(PREVIEW), "--layers", "F.SilkS,F.Cu,Edge.Cuts,Dwgs.User",
     "--page-size-mode", "2", "--exclude-drawing-sheet", "--black-and-white",
     str(BOARD)],
    check=True,
)
print(f"Generated {BOARD}: {len(PARTS)} outlines, "
      f"{sum(len(pad_positions(ref)) for ref in PARTS)} provisional PTH pads, no tracks")
