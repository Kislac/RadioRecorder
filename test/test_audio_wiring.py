import unittest
from pathlib import Path
from xml.etree import ElementTree


WIRING = Path(__file__).resolve().parents[1] / "docs" / "wiring"


class IsolatedAudioWiringTests(unittest.TestCase):
    def diagram(self, name):
        root = ElementTree.parse(WIRING / name).getroot()
        parts = {element.get("id") for element in root.iter() if element.get("id")}
        labels = " ".join(element.text or "" for element in root.iter())
        return root, parts, labels

    def test_receive_dc_block_and_separate_returns(self):
        root, parts, labels = self.diagram("radio-receive-isolated.svg")
        self.assertIn("rx-dc-block", parts)
        self.assertIn("rx-radio-winding", parts)
        self.assertIn("rx-esp-winding", parts)
        self.assertIn("rx-esp-return", parts)
        self.assertIn("rx-adc-attenuator", parts)
        self.assertIn("SPK-?", labels)
        self.assertIn("ESP GND ONLY", labels)
        self.assertIn("R1 10 kohm", labels)
        self.assertEqual(root.get("viewBox"), "0 0 1400 740")

    def test_transmit_speaker_trial_and_separate_manual_ptt(self):
        _, parts, labels = self.diagram("radio-transmit-isolated.svg")
        self.assertIn("tx-series-resistor", parts)
        self.assertIn("tx-speaker-return", parts)
        self.assertIn("tx-radio-return", parts)
        self.assertNotIn("tx-mic-dc-block", parts)
        self.assertIn("tx-ptt-contact", parts)
        self.assertIn("MAX98357A SPK+", labels)
        self.assertIn("MAX98357A SPK-", labels)
        self.assertIn("470 ohm", labels)
        self.assertIn("DC bias", labels)
        self.assertIn("NO, open at rest", labels)
        self.assertIn("Do not connect SPK- to ESP GND", labels)

    def test_receive_and_transmit_diagrams_are_linked(self):
        docs = (WIRING.parent / "functional-hardware.md").read_text(encoding="utf-8")
        for diagram in ("radio-receive-isolated.svg", "radio-transmit-isolated.svg"):
            self.assertIn("(wiring/" + diagram + ")", docs)
            self.assertTrue((WIRING / diagram).is_file())

    def test_aliexpress_transformers_require_measured_windings(self):
        docs = (WIRING.parent / "functional-hardware.md").read_text(encoding="utf-8")
        gpio_map = (WIRING.parent / "device-gpio-map.md").read_text(encoding="utf-8")
        _, _, rx_labels = self.diagram("radio-receive-isolated.svg")
        _, _, tx_labels = self.diagram("radio-transmit-isolated.svg")
        self.assertIn("Type 1", docs)
        self.assertIn("Type 3", docs)
        self.assertIn("Type 1", rx_labels)
        self.assertIn("Type 3", tx_labels)
        self.assertIn("C3", rx_labels)
        self.assertIn("DC bias", tx_labels)
        self.assertIn("BCLK=GPIO18, WS=GPIO13, DIN=GPIO15", tx_labels)
        for wiring in ("BCLK → GPIO42", "RC → GPIO41 (WS/LRC)", "BCLK → GPIO18",
                   "RC → GPIO13 (WS/LRC)", "DIN → GPIO15"):
            self.assertIn(wiring, gpio_map)
        self.assertIn("középleágazás", docs)
        self.assertIn("multiméterrel", docs)

    def test_both_max98357a_modules_list_physical_pin_labels(self):
        gpio_map = (WIRING.parent / "device-gpio-map.md").read_text(encoding="utf-8")
        pin_table = gpio_map.split("A MAX98357A modulon olvasható fizikai feliratok", 1)[1].split("Az `SD`", 1)[0]
        pins = [tuple(cell.strip() for cell in row.strip().strip("|").split("|"))
                for row in pin_table.splitlines() if row.startswith("| ")]
        self.assertEqual([row[0] for row in pins[2:]],
                         ["1. RC", "2. BCLK", "3. DIN", "4. GAIN", "5. SD", "6. GND", "7. Vin"])
        for pin, local, radio in (("5. SD", "ESP 3V3", "ESP 3V3"), ("2. BCLK", "GPIO42", "GPIO18"),
                                  ("1. RC", "GPIO41", "GPIO13"), ("3. DIN", "GPIO11", "GPIO15")):
            self.assertIn((pin, local, radio), pins)

    def test_pcb_mechanical_inventory_distinguishes_measured_from_unknown(self):
        path = WIRING.parent / "pcb-mechanical.md"
        self.assertTrue(path.is_file())
        inventory = path.read_text(encoding="utf-8")
        for detail in ("2,54 mm", "12,70 mm", "5,08-7,62 mm", "10,16 x 12,70 mm",
                       "18,4 x 12,6 mm", "SLEEVE", "RING2", "RING1", "TIP",
                       "INMP441", "2x3", "10,16 mm", "nem igazolt"):
            with self.subTest(detail=detail):
                self.assertIn(detail, inventory)
        self.assertIn("(docs/pcb-mechanical.md)",
                      (WIRING.parent.parent / "README.md").read_text(encoding="utf-8"))
        for missing in ("1x6 foglalat", "2x3 helyett", "nincs a nyákon", "nincs új vezetősáv"):
            self.assertIn(missing, inventory)

    def test_rx_adc_is_working_but_radio_contact_mapping_is_unverified(self):
        gpio_map = (WIRING.parent / "device-gpio-map.md").read_text(encoding="utf-8")
        adc_row = next(row for row in gpio_map.splitlines() if row.startswith("| Rádióhang RX trafós ADC-kör"))
        self.assertIn("600 ohmos leválasztó trafó", adc_row)
        self.assertIn("működő valós bekötés", adc_row)
        self.assertIn("rádiókábelhez menő bekötés még nem igazolt", adc_row)
        self.assertNotIn("ADC-próbakör", adc_row)

    def test_gpio_map_lists_component_pins_without_splitting_gain_rows(self):
        gpio_map = (WIRING.parent / "device-gpio-map.md").read_text(encoding="utf-8")
        table = gpio_map.split("## Jelenlegi kiosztás", 1)[1].split("A MAX98357A modulon", 1)[0]
        rows = [row for row in table.splitlines() if row.startswith("| ")]
        self.assertTrue(all(row.count("|") == 4 for row in rows), "Each device needs three columns")
        self.assertEqual([cell.strip() for cell in rows[0].strip("|").split("|")],
                 ["Eszköz / jel", "Alkatrész pinje → bekötés", "Kiegészítő információ / állapot"])
        self.assertFalse(any(row.startswith("| GAIN_SLOT") for row in rows))
        local = next(row for row in rows if row.startswith("| Helyi MAX98357A"))
        radio = next(row for row in rows if row.startswith("| Második MAX98357A"))
        for label in ("1. RC → GPIO41 (WS/LRC)", "2. BCLK → GPIO42", "3. DIN → GPIO11",
                  "4. GAIN → javasolt: szabadon", "5. SD → ESP 3V3", "6. GND → ESP GND",
                  "7. Vin → ellenőrzött USB 5 V"):
            self.assertIn(label, local.split("|")[2])
        self.assertIn("SPK+ / SPK- → a külön hangszóró", local.split("|")[3])
        self.assertIn("GND 100 kΩ-on át → +15 dB", local.split("|")[3])
        self.assertIn("VDD 100 kΩ-on át → +3 dB", local.split("|")[3])
        for label in ("1. RC → GPIO13 (WS/LRC)", "2. BCLK → GPIO18", "3. DIN → GPIO15",
                  "4. GAIN → javasolt: szabadon", "5. SD → ESP 3V3", "6. GND → ESP GND",
                  "7. Vin → ellenőrzött USB 5 V"):
            self.assertIn(label, radio.split("|")[2])
        self.assertIn("GPIO17 (ESP TX)", table)
        self.assertIn("GPIO16 (ESP RX)", table)

    def test_component_diagrams_cover_each_module_and_isolated_audio(self):
        path = WIRING / "connection-diagrams.md"
        self.assertTrue(path.is_file(), "The shared component wiring diagrams are missing")
        diagrams = path.read_text(encoding="utf-8")
        modules = {
            "ESP32-S3 és microSD": ("esp32-sd.svg", ("GPIO38", "GPIO39", "GPIO40", "GPIO43", "GPIO44")),
            "Helyi MAX98357A és hangszóró": ("local-max98357a.svg", ("GPIO42", "GPIO41", "GPIO11", "SPK+", "SPK-", "3V3", "5 V")),
            "4 ohmos hangszóró": ("local-speaker.svg", ("4 ohm", "SPK+", "SPK-")),
            "Rádiós MAX98357A és TX trafó": ("radio-max98357a.svg", ("GPIO18", "GPIO13", "GPIO15", "470 ohm", "C_TX", "SPK-")),
            "Rádió RX trafó és ADC": ("radio-receive-isolated.svg", ("GPIO1", "C3", "ESP GND ONLY")),
            "INMP441 mikrofon": ("inmp441.svg", ("GPIO6", "GPIO7", "GPIO8", "L/R", "3V3")),
            "OLED kijelző": ("oled.svg", ("GPIO4", "GPIO5", "3V3")),
            "DS3231 RTC": ("ds3231.svg", ("GPIO4", "GPIO5", "VBAT", "3V3")),
            "ROT-1AB enkóder": ("rot-1ab.svg", ("GPIO21", "GPIO47", "GPIO14", "3V3")),
            "PTT relé": ("ptt-relay.svg", ("GPIO10", "COM", "NO", "LOW")),
            "Rádióprogramozási UART": ("radio-uart.svg", ("GPIO17", "GPIO16", "2.5 mm sleeve", "3.5 mm sleeve", "GND")),
            "Összesített bekötés": ("system-overview.svg", ("GPIO1", "GPIO10", "GPIO16", "GPIO17", "GPIO18", "GPIO42", "C3", "C_TX")),
        }
        self.assertNotIn("```mermaid", diagrams)
        for heading, (filename, required) in modules.items():
            with self.subTest(heading=heading):
                self.assertIn(f"## {heading}", diagrams)
                self.assertIn(f"![{heading}]({filename})", diagrams)
                root, parts, labels = self.diagram(filename)
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertIn("title", parts)
                self.assertIn("desc", parts)
                self.assertTrue(any(element.tag.endswith("path") for element in root.iter()))
                for label in required:
                    self.assertIn(label, labels)
        self.assertIn("radio-transmit-isolated.svg", diagrams)
        self.assertIn("NOT APPROVED", self.diagram("radio-max98357a.svg")[2])
        self.assertIn("NOT PERMANENT", self.diagram("radio-uart.svg")[2])
        for diagram in ("local-max98357a.svg", "radio-max98357a.svg"):
            self.assertIn("RC (WS / LRC signal)", self.diagram(diagram)[2])
        _, speaker_parts, _ = self.diagram("local-speaker.svg")
        self.assertIn("voice-coil", speaker_parts)
        self.assertIn("cone", speaker_parts)
        self.assertIn("(wiring/connection-diagrams.md)",
                      (WIRING.parent / "device-gpio-map.md").read_text(encoding="utf-8"))
        self.assertIn("(docs/wiring/connection-diagrams.md)",
                  (WIRING.parent.parent / "README.md").read_text(encoding="utf-8"))

    def test_esp32_pinout_lists_physical_header_order(self):
        pinout = WIRING.parent / "ESP32-S3-N16R8 CAM – Pinout Documentation.md"
        docs = pinout.read_text(encoding="utf-8")
        self.assertIn("(wiring/2026-10-24_11h20_03_Dac_Demo.png)", docs)
        table = docs.split("## Physical header order", 1)[1].split("\n## ", 1)[0]
        rows = [line.split("|")[1:-1] for line in table.splitlines() if line.startswith("| ")]
        self.assertEqual([[cell.strip() for cell in row] for row in rows[2:]], [
            [str(index), left, right] for index, (left, right) in enumerate(zip(
                ("3V3", "RST", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO15", "GPIO16", "GPIO17", "GPIO18",
                 "GPIO8", "GPIO3", "GPIO46", "GPIO9", "GPIO10", "GPIO11", "GPIO12", "GPIO13", "GPIO14", "5V"),
                ("GPIO43", "GPIO44", "GPIO1", "GPIO2", "GPIO42", "GPIO41", "GPIO40", "GPIO39", "GPIO38", "GPIO37",
                 "GPIO36", "GPIO35", "GPIO0", "GPIO45", "GPIO48", "GPIO47", "GPIO21", "GPIO20", "GPIO19", "GND")), 1)
        ])
        self.assertIn("(docs/ESP32-S3-N16R8%20CAM%20%E2%80%93%20Pinout%20Documentation.md)",
                      (WIRING.parent.parent / "README.md").read_text(encoding="utf-8"))
        for document in (WIRING.parent / "functional-hardware.md", WIRING.parent / "hardware-options.md",
                 WIRING.parent.parent / "requirements.md"):
            self.assertTrue("ESP32-S3-N16R8%20CAM%20%E2%80%93%20Pinout%20Documentation.md" in
                    document.read_text(encoding="utf-8"), document.name)
        self.assertIn("| USB D− | GPIO20 |", docs)
        self.assertIn("| USB D+ | GPIO19 |", docs)

    def test_retired_wiring_diagrams_are_not_published(self):
        documents = [WIRING.parent.parent / "README.md", WIRING.parent / "functional-hardware.md",
                     WIRING.parent / "UV5R audio interface.md"]
        for name in ("radio-receive-adc.svg", "radio-pdm-output.svg"):
            self.assertFalse((WIRING / name).exists())
            for document in documents:
                with self.subTest(diagram=name, document=document.name):
                    self.assertNotIn(name, document.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()