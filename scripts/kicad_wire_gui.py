"""Local wire generator UI, launched from KiCad's PCB scripting console."""

import json
from pathlib import Path

import pcbnew
import wx

from generate_kicad_wires import discover, generate
from wire_geometry import WireSpec


COLORS = {
    "Orange": "#E69F00", "Red": "#D32F2F", "Blue": "#1976D2",
    "Green": "#388E3C", "Yellow": "#FFEB3B", "Black": "#212121",
    "White": "#FFFFFF", "Brown": "#795548",
}
FIELDS = (
    ("diameter", "Copper dia."), ("insulation", "Insulation wall"),
    ("height", "Height"), ("bend_radius", "Bend radius"), ("tail", "Solder tail"),
)


class WireBridgeAction(pcbnew.ActionPlugin):
    def defaults(self):
        self.name = "RadioRecorder Wire Bridges"
        self.category = "3D models"
        self.description = "Configure and generate STEP models for wire bridges"
        self.show_toolbar_button = False

    def Run(self):
        show()


def show():
    live = pcbnew.GetBoard()
    parent = wx.FindWindowByName("PcbFrame")
    try:
        if live is None or not live.GetFileName():
            raise ValueError("Save the PCB before opening the wire generator.")
        path = Path(live.GetFileName()).resolve()
        if not path.is_file():
            raise ValueError("Save the PCB before opening the wire generator.")
        config = path.with_suffix(".wires.json")
        previous = json.loads(config.read_text(encoding="utf-8")) if config.exists() else []
        entries = discover(pcbnew.LoadBoard(str(path)), previous)
        if not entries:
            raise ValueError("No complete wire paths found on Wire.Front or Wire.Back.")
        with WireDialog(parent, path, config, live, entries) as dialog:
            dialog.ShowModal()
    except (OSError, ValueError, KeyError, TypeError) as error:
        wx.MessageBox(str(error), "Wire bridges", wx.OK | wx.ICON_ERROR, parent)


class WireDialog(wx.Dialog):
    def __init__(self, parent, path, config, live, entries):
        super().__init__(parent, title="Wire bridges", style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self.path, self.config, self.live = path, config, live
        self.rows = []
        panel = wx.ScrolledWindow(self)
        panel.SetScrollRate(8, 8)
        grid = wx.FlexGridSizer(len(FIELDS) + 4, 7, 8)
        for heading in ("Wire / layer", *(label for _, label in FIELDS), "Insulation color",
                        "Cut length", "Actual height"):
            grid.Add(wx.StaticText(panel, label=heading), flag=wx.ALIGN_CENTER_VERTICAL)
        defaults = WireSpec()
        for entry in entries:
            grid.Add(wx.StaticText(panel, label=f"{entry['ref']} / {entry['side']}"),
                     flag=wx.ALIGN_CENTER_VERTICAL)
            numbers = {}
            for key, _ in FIELDS:
                numbers[key] = wx.TextCtrl(panel, value=str(entry.get(key, getattr(defaults, key))),
                                           size=(70, -1))
                grid.Add(numbers[key])
            color = wx.ColourPickerCtrl(panel, colour=wx.Colour(entry.get("color", defaults.color)),
                                        style=wx.CLRP_DEFAULT_STYLE | wx.CLRP_USE_TEXTCTRL)
            presets = wx.Choice(panel, choices=("Presets", *COLORS))
            presets.SetSelection(0)
            presets.Bind(wx.EVT_CHOICE, lambda event, picker=color: self.set_preset(event, picker))
            swatch = wx.BoxSizer(wx.HORIZONTAL)
            swatch.Add(color, flag=wx.RIGHT, border=4)
            swatch.Add(presets)
            grid.Add(swatch)
            length = wx.StaticText(panel, label=self.metric(entry, "length_mm"))
            height = wx.StaticText(panel, label=self.metric(entry, "effective_height_mm"))
            grid.Add(length, flag=wx.ALIGN_CENTER_VERTICAL)
            grid.Add(height, flag=wx.ALIGN_CENTER_VERTICAL)
            self.rows.append((entry, numbers, color, length, height))
        panel.SetSizer(grid)
        fit = grid.GetMinSize()
        panel.SetMinSize((fit.width + 24, min(fit.height + 16, 350)))
        layout = wx.BoxSizer(wx.VERTICAL)
        layout.Add(wx.StaticText(self, label="All dimensions in mm. Bend diameter = 2 x bend radius."),
                   flag=wx.ALL, border=12)
        layout.Add(panel, proportion=1, flag=wx.EXPAND | wx.LEFT | wx.RIGHT, border=12)
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        button = wx.Button(self, label="Generate STEP")
        button.Bind(wx.EVT_BUTTON, self.on_generate)
        buttons.Add(button, flag=wx.RIGHT, border=8)
        buttons.Add(wx.Button(self, wx.ID_CANCEL, "Close"))
        layout.Add(buttons, flag=wx.ALL | wx.ALIGN_RIGHT, border=12)
        self.SetSizerAndFit(layout)
        self.CentreOnParent()

    @staticmethod
    def metric(entry, key):
        return f"{entry[key]:.2f}" if key in entry else "-"

    @staticmethod
    def set_preset(event, picker):
        if event.GetString() in COLORS:
            picker.SetColour(wx.Colour(COLORS[event.GetString()]))

    def on_generate(self, _event):
        try:
            settings = [
                dict(entry, **{
                    **{key: float(control.GetValue().strip().replace(",", "."))
                       for key, control in numbers.items()},
                    "color": color.GetColour().GetAsString(wx.C2S_HTML_SYNTAX),
                })
                for entry, numbers, color, _, _ in self.rows
            ]
            with wx.BusyCursor():
                results = generate(self.path, settings, True, config_path=self.config, live=self.live)
            for (_, _, _, length, height), result in zip(self.rows, results):
                length.SetLabel(self.metric(result, "length_mm"))
                height.SetLabel(self.metric(result, "effective_height_mm"))
            self.Layout()
            wx.MessageBox("STEP files and lengths saved. Use Reload Board in the 3D Viewer.",
                          "Wire bridges", wx.OK | wx.ICON_INFORMATION, self)
        except (OSError, TypeError, ValueError) as error:
            wx.MessageBox(str(error), "Wire generation failed", wx.OK | wx.ICON_ERROR, self)
