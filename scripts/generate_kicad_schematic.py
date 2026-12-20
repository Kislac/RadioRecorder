"""Generate the KiCad-only prototype schematic from the documented connections."""

from pathlib import Path
from uuid import uuid5, NAMESPACE_URL


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "hardware" / "RadioRecorder.kicad_sch"
LIBRARY = ROOT / "hardware" / "RadioRecorder.kicad_sym"
PROJECT = "RadioRecorder"
GRID = 2.54


def uid(key):
    return str(uuid5(NAMESPACE_URL, f"RadioRecorder/schematic/{key}"))


def quote(value):
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def xy(value):
    return f"{value:.4f}".rstrip("0").rstrip(".")


def effects(size=1.27, justify=""):
    return f'(effects (font (size {size} {size})) {justify})'


def symbol_definition(name, pins, width=20.32):
    passive = name in ("RESISTOR_THT", "CAPACITOR_THT")
    transformer = name == "TRANSFORMER_2W"
    height = 7.62 if passive else max(15.24, (len(pins) + 1) * GRID)
    top = height / 2
    half = 2.54 if passive else width / 2
    prefix = ("LS" if name == "SPEAKER" else
              "R" if name == "RESISTOR_THT" else
              "C" if name == "CAPACITOR_THT" else
              "T" if name == "TRANSFORMER_2W" else
              "J" if name in ("TRRS_BREAKOUT", "UART_TEST_CABLE") else "U")
    lines = [
        f'(symbol "RadioRecorder:{name}"',
        '(pin_numbers (hide yes))',
        '(pin_names (offset 0.508)' + (' (hide yes)' if passive else '') + ')',
        '(in_bom yes) (on_board yes)',
        f'(property "Reference" {quote(prefix)} (at 0 {xy(top + 2.54)} 0) {effects()})',
        f'(property "Value" {quote(name)} (at 0 {xy(-top - 2.54)} 0) {effects()})',
        f'(property "Footprint" "" (at 0 0 0) {effects(justify="(hide yes)")})',
    ]
    if passive:
        lines.append(
            f'(symbol "{name}_0_1" (rectangle (start -2.54 1.27) '
            '(end 2.54 -1.27) (stroke (width 0.254) (type default)) '
            '(fill (type background))))'
        )
    else:
        lines.append(
            f'(symbol "{name}_0_1" (rectangle (start {xy(-half)} {xy(top)}) '
            f'(end {xy(half)} {xy(-top)}) (stroke (width 0.254) (type default)) '
            '(fill (type background))))'
        )
    lines.append(f'(symbol "{name}_1_1"')
    endpoints = []
    for number, pin in enumerate(pins, 1):
        y = 0 if passive else top - number * GRID
        right = (passive and number == 2) or (transformer and number > 2)
        px = half + (5.08 if passive else GRID) if right else -half - (5.08 if passive else GRID)
        angle = 180 if right else 0
        endpoints.append((px, y))
        lines.append(
            f'(pin passive line (at {xy(px)} {xy(y)} {angle}) '
            f'(length {xy(5.08 if passive else GRID)}) (name {quote(pin)} {effects(1.0)}) '
            f'(number {quote(number)} {effects(1.0)}))'
        )
    lines.append(")")
    lines.append(")")
    return "\n".join(lines), height, endpoints


definitions = {}
components = []
objects = []
connections = {}
placements = {}
anchors = {}
direct = {
    "RX_PRIMARY_CAP": (("C3", 2), ("T1", 1)),
    "RX_SECONDARY": (("T1", 3), ("C1", 1)),
    "RX_AC_COUPLED": (("C1", 2), ("R1", 1)),
    "TX_PRIMARY_IN": (("R4", 2), ("T2", 1)),
}
adc_branch = (("R1", 2), ("R2", 2), ("R3", 1), ("C2", 1))
direct_pins = {pin for pair in direct.values() for pin in pair} | set(adc_branch)


def add(ref, kind, value, pins, x, y, nets, *, footprint="", note=""):
    if kind not in definitions:
        definitions[kind] = symbol_definition(kind, pins)
    assert definitions[kind][0].count("(pin passive line") == len(pins)
    assert len(pins) == len(nets)
    _, height, endpoints = definitions[kind]
    symbol_id = uid(ref)
    placements[ref] = (pins, nets)
    props = [
        f'(property "Reference" {quote(ref)} (at {xy(x)} {xy(y - height / 2 - 1.27)} 0) {effects()})',
        f'(property "Value" {quote(value)} (at {xy(x)} {xy(y + height / 2 + 3.81)} 0) {effects()})',
        f'(property "Footprint" {quote(footprint)} (at {xy(x)} {xy(y)} 0) {effects(justify="(hide yes)")})',
    ]
    if note:
        props.append(
            f'(property "Review" {quote(note)} (at {xy(x)} {xy(y)} 0) '
            f'{effects(justify="(hide yes)")})'
        )
    components.append(
        f'(symbol (lib_id "RadioRecorder:{kind}") (at {xy(x)} {xy(y)} 0) '
        f'(unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid "{symbol_id}") '
        + " ".join(props)
        + f' (instances (project "{PROJECT}" (path "/{uid("root")}" (reference "{ref}") (unit 1)))))'
    )
    for index, net in enumerate(nets, 1):
        px = x + endpoints[index - 1][0]
        py = y - endpoints[index - 1][1]
        anchors[(ref, index)] = (px, py)
        if net is None:
            objects.append(f'(no_connect (at {xy(px)} {xy(py)}) (uuid "{uid(ref + str(index) + "nc")}"))')
            continue
        connections.setdefault(net, []).append((ref, pins[index - 1]))
        if (ref, index) in direct_pins:
            continue
        right = endpoints[index - 1][0] > 0
        end = px + (22.86 if right else -5.08)
        objects.append(
            f'(wire (pts (xy {xy(px)} {xy(py)}) (xy {xy(end)} {xy(py)})) '
            f'(stroke (width 0) (type default)) (uuid "{uid(ref + str(index) + "wire")}"))'
        )
        objects.append(
            f'(label {quote(net)} (at {xy(end)} {xy(py)} 0) '
            f'{effects(1.0, "(justify left bottom)" if right else "(justify right bottom)")} '
            f'(uuid "{uid(ref + str(index) + "label")}"))'
        )


def wire(net, index, start, end):
    if start == end:
        return
    objects.append(
        f'(wire (pts (xy {xy(start[0])} {xy(start[1])}) '
        f'(xy {xy(end[0])} {xy(end[1])})) '
        f'(stroke (width 0) (type default)) '
        f'(uuid "{uid(net + str(index) + "wire")}"))'
    )


def connect_pair(net, first, second):
    start, end = anchors[first], anchors[second]
    if start[1] == end[1]:
        wire(net, 0, start, end)
    else:
        corner = (end[0], start[1])
        wire(net, 0, start, corner)
        wire(net, 1, corner, end)


def connect_adc_branch():
    top = (330.2, 180.34)
    right = (330.2, 203.2)
    lower = (284.48, 203.2)
    lower_branch = (284.48, 228.6)
    for index, (start, end) in enumerate((
        (anchors[("R2", 2)], top),
        (anchors[("C2", 1)], top),
        (top, right),
        (anchors[("R1", 2)], lower),
        (lower, right),
        (lower, lower_branch),
        (lower_branch, anchors[("R3", 1)]),
    )):
        wire("ADC_GPIO1", index, start, end)
    for index, point in enumerate((top, lower)):
        objects.append(
            f'(junction (at {xy(point[0])} {xy(point[1])}) (diameter 0) '
            f'(color 0 0 0 0) (uuid "{uid("adcjunction" + str(index))}"))'
        )
    objects.append(
        f'(label "ADC_GPIO1" (at {xy(right[0])} {xy(right[1])} 0) '
        f'{effects(1.0, "(justify left bottom)")} (uuid "{uid("adcbranchlabel")}"))'
    )


def esp():
    left = [
        "3V3", "RST", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO15",
        "GPIO16", "GPIO17", "GPIO18", "GPIO8", "GPIO3", "GPIO46",
        "GPIO9", "GPIO10", "GPIO11", "GPIO12", "GPIO13", "GPIO14", "5V",
    ]
    right = [
        "GPIO43", "GPIO44", "GPIO1", "GPIO2", "GPIO42", "GPIO41",
        "GPIO40", "GPIO39", "GPIO38", "GPIO37", "GPIO36", "GPIO35",
        "GPIO0", "GPIO45", "GPIO48", "GPIO47", "GPIO21", "GPIO20",
        "GPIO19", "GND",
    ]
    mapping = {
        "3V3": "ESP_3V3", "5V": "USB_5V", "GND": "ESP_GND",
        "GPIO1": "ADC_GPIO1", "GPIO4": "I2C_SDA", "GPIO5": "I2C_SCL",
        "GPIO6": "MIC_BCLK", "GPIO7": "MIC_WS", "GPIO8": "MIC_SD",
        "GPIO10": "PTT_IN", "GPIO11": "LOCAL_DIN",
        "GPIO13": "RADIO_WS", "GPIO14": "ENC_SW", "GPIO15": "RADIO_DIN",
        "GPIO16": "UART_RX", "GPIO17": "UART_TX", "GPIO18": "RADIO_BCLK",
        "GPIO21": "ENC_CLK", "GPIO41": "LOCAL_WS", "GPIO42": "LOCAL_BCLK",
        "GPIO47": "ENC_DT",
    }
    # Header order is from the board photograph; built-in SD/UART/USB are not new parts.
    add("U1", "ESP32_S3_CAM_HEADERS", "ESP32-S3-N16R8 CAM",
        left + right, 76.2, 78.74,
        [mapping.get(pin) for pin in left + right],
        note="Header order from photo; verify actual board; camera disconnected")


esp()

add("U2", "MAX98357A_MODULE", "MAX98357A LOCAL",
    ["RC", "BCLK", "DIN", "GAIN", "SD", "GND", "Vin", "SPK+", "SPK-"],
    167.64, 38.1,
    ["LOCAL_WS", "LOCAL_BCLK", "LOCAL_DIN", None, "ESP_3V3",
     "ESP_GND", "USB_5V", "LOCAL_SPK_P", "LOCAL_SPK_N"],
    note="SPK- is not GND; output pins and module footprint unverified")
add("LS1", "SPEAKER", "4 ohm / 3 W", ["+", "-"], 233.68, 38.1,
    ["LOCAL_SPK_P", "LOCAL_SPK_N"], note="Off-board speaker")

add("U3", "MAX98357A_MODULE", "MAX98357A RADIO",
    ["RC", "BCLK", "DIN", "GAIN", "SD", "GND", "Vin", "SPK+", "SPK-"],
    167.64, 86.36,
    ["RADIO_WS", "RADIO_BCLK", "RADIO_DIN", None, "ESP_3V3",
     "ESP_GND", "USB_5V", "TX_SPK_P", "TX_SPK_N"],
    note="Isolated experimental load; not approved for radio")
add("R4", "RESISTOR_THT", "470R", ["1", "2"], 233.68, 76.2,
    ["TX_SPK_P", "TX_PRIMARY_IN"], note="THT pitch approx 12.70 mm, verify body")
add("T2", "TRANSFORMER_2W", "EI14 Type 3 TX 600:600",
    ["A1", "A2", "B1", "B2"], 299.72, 81.28,
    ["TX_PRIMARY_IN", "TX_SPK_N", None, None],
    note="A/B are logical windings only; identify physical pins by continuity")

add("U4", "INMP441_MODULE", "INMP441-M",
    ["SCK", "WS", "SD", "L/R", "VDD", "GND"], 167.64, 132.08,
    ["MIC_BCLK", "MIC_WS", "MIC_SD", "ESP_GND", "ESP_3V3", "ESP_GND"],
    note="Physical 2x3 pad order not verified")
add("U5", "OLED_MODULE", "D096-12864-I2C-GV-WH",
    ["SDA", "SCL", "VCC", "GND"], 233.68, 129.54,
    ["I2C_SDA", "I2C_SCL", "ESP_3V3", "ESP_GND"],
    note="Verify controller and module pin order")
add("U6", "RTC_MODULE", "DS3231+AT24C32 RTCM",
    ["SDA", "SCL", "VCC", "GND", "SQW", "32K"], 299.72, 129.54,
    ["I2C_SDA", "I2C_SCL", "ESP_3V3", "ESP_GND", None, None],
    note="Check backup-cell charging circuit before installing cell")
add("U7", "ENCODER_MODULE", "ROT-1AB",
    ["CLK", "DT", "SW", "+", "GND"], 370.84, 86.36,
    ["ENC_CLK", "ENC_DT", "ENC_SW", "ESP_3V3", "ESP_GND"])
add("U8", "PTT_RELAY_MODULE", "RELC-1CH-5V-UNI",
    ["IN", "VCC", "GND", "COM", "NO"], 370.84, 132.08,
    ["PTT_IN", "USB_5V", "ESP_GND", None, None],
    note="Contacts OPEN; boot default and module polarity need physical test")

add("T1", "TRANSFORMER_2W", "EI14 Type 1 RX 600:600",
    ["A1", "A2", "B1", "B2"], 167.64, 203.2,
    ["RX_PRIMARY_CAP", None, "RX_SECONDARY", "ESP_GND"],
    note="RX radio winding OPEN until level/jack/winding verification")
add("C3", "CAPACITOR_THT", "22uF >=25V bipolar CANDIDATE",
    ["1", "2"], 121.92, 198.12, [None, "RX_PRIMARY_CAP"],
    note="Radio-side DC block value and connection pending measurement")
add("C1", "CAPACITOR_THT", "100nF", ["1", "2"], 222.25, 203.2,
    ["RX_SECONDARY", "RX_AC_COUPLED"])
add("R1", "RESISTOR_THT", "10k", ["1", "2"], 261.62, 203.2,
    ["RX_AC_COUPLED", "ADC_GPIO1"])
add("R2", "RESISTOR_THT", "10k", ["1", "2"], 304.8, 180.34,
    ["ESP_3V3", "ADC_GPIO1"])
add("R3", "RESISTOR_THT", "10k", ["1", "2"], 304.8, 228.6,
    ["ADC_GPIO1", "ESP_GND"])
add("C2", "CAPACITOR_THT", "4.7nF", ["1", "2"], 345.44, 180.34,
    ["ADC_GPIO1", "ESP_GND"])

# The separate data cable is optional and its GND must not bridge isolated audio.
add("J1", "UART_TEST_CABLE", "UART1 separate cable",
    ["ESP_TX", "ESP_RX", "DATA_GND"], 76.2, 261.62,
    ["UART_TX", "UART_RX", None],
    note="DATA_GND intentionally OPEN; verify 2.5/3.5 mm contacts and 3.3V levels")
for ref, x, y, label in (("J2", 76.2, 226.06, "RX TRRS BREAKOUT"),
                          ("J3", 76.2, 180.34, "TX TRRS BREAKOUT")):
    add(ref, "TRRS_BREAKOUT", label,
        ["SLEEVE", "RING2", "RING1", "TIP"], x, y,
        [None] * 4,
        note="All contacts OPEN until cable pinout and radio interface verified")

assert all(len(pins) == len(nets) for pins, nets in placements.values())
assert "ESP_GND" not in {net for net in connections if net.startswith("TX_")}
for net, pair in direct.items():
    connect_pair(net, *pair)
connect_adc_branch()

for index, (name, x1, y1, x2, y2) in enumerate((
    ("ESP32-S3 CAM CARRIER", 35, 18, 107, 145),
    ("LOCAL SPEAKER OUTPUT", 140, 17, 265, 59),
    ("RADIO TX ISOLATED AUDIO - PENDING", 140, 62, 340, 109),
    ("LOCAL MICROPHONE", 140, 112, 200, 151),
    ("I2C DISPLAY", 204, 112, 267, 151),
    ("I2C CLOCK", 269, 112, 338, 151),
    ("USER CONTROLS", 343, 62, 406, 108),
    ("PTT RELAY - CONTACTS OPEN", 343, 112, 406, 155),
    ("RX AUDIO ADC WORKING CIRCUIT", 110, 166, 404, 245),
    ("RADIO CONTACTS / UART - PINOUT TBD", 36, 162, 108, 283),
)):
    objects.append(
        f'(rectangle (start {xy(x1)} {xy(y1)}) (end {xy(x2)} {xy(y2)}) '
        f'(stroke (width 0.254) (type default)) (fill (type none)) '
        f'(uuid "{uid("group" + str(index))}"))'
    )
    objects.append(
        f'(text {quote(name)} (at {xy(x1 + 2.54)} {xy(y1 + 3.81)} 0) '
        f'{effects(1.3, "(justify left)")} (uuid "{uid("groupname" + str(index))}"))'
    )
for index, (x, y, message) in enumerate((
    (40.64, 13.97, "PROTOTYPE SCHEMATIC - NOT APPROVED FOR FABRICATION OR RADIO CONNECTION"),
    (147.32, 186.0, "RX radio winding stays OPEN: verify transformer pins"),
    (112.0, 264.16, "TRRS, UART data GND and PTT contacts intentionally OPEN"),
)):
    # Keep safety annotations visible instead of hiding them in symbol properties.
    objects.append(
        f'(text {quote(message)} (at {xy(x)} {xy(y)} 0) {effects(1.0)} '
        f'(uuid "{uid("text" + str(index))}"))'
    )
OUTPUT.parent.mkdir(parents=True, exist_ok=True)
header = [
    '(kicad_sch (version 20250114) (generator "eeschema")',
    f'(uuid "{uid("root")}") (paper "A3")',
    '(title_block (title "RadioRecorder - prototype electrical wiring") '
    '(rev "A - NOT FOR FABRICATION") '
    '(comment 1 "Radio connectors and transformer physical pins require measurement"))',
    '(lib_symbols',
    *(definition[0] for definition in definitions.values()),
    ')',
]
OUTPUT.write_text(
    "\n".join(header + objects + components + ['(embedded_fonts no)', ')']) + "\n",
    encoding="utf-8",
)
LIBRARY.write_text(
    "\n".join(
        ['(kicad_symbol_lib (version 20250114) (generator "kicad_symbol_editor")']
        + [
            definition[0].replace(f'(symbol "RadioRecorder:{kind}"', f'(symbol "{kind}"', 1)
            for kind, definition in definitions.items()
        ]
        + [")"]
    ) + "\n",
    encoding="utf-8",
)
print(f"Generated {OUTPUT}: {len(components)} components, {len(connections)} nets")
