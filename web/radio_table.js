const menuDefinitions = [
  ["SQL", "Carrier squelch", "0 leaves the receiver open; 1–9 progressively suppress weaker signals.", "settings", "squelch"],
  ["STEP", "VFO tuning step", "Selects the increment used when tuning in frequency mode. Values are in kHz.", "vfo", "stepRaw"],
  ["TXP", "Transmit power", "HIGH and LOW select the radio's power setting for each VFO. Actual power depends on the radio.", "vfo", "powerRaw"],
  ["SAVE", "Battery saver", "OFF disables saving; 1:1–1:4 set the receive/sleep cycle ratio.", "settings", "save"],
  ["VOX", "Voice-operated transmit", "OFF disables automatic transmission; 1–10 set the activation sensitivity.", "settings", "vox"],
  ["W/N", "Channel bandwidth", "Wide and Narrow select the FM channel bandwidth for each VFO.", "vfo", "bandwidthRaw"],
  ["ABR", "Backlight timeout", "OFF disables automatic backlight; other values are seconds.", "settings", "backlight"],
  ["TDR", "Dual watch", "Periodically monitors both displayed frequencies; OFF monitors the selected side.", "settings", "dualWatch"],
  ["BEEP", "Keypad beep", "Enables or disables the radio's keypress confirmation sound.", "settings", "beep"],
  ["TOT", "Transmit timeout", "Limits continuous transmission. Stored value 0 means 15 seconds, 1 means 30 seconds; each step adds 15 seconds.", "settings", "timeoutRaw"],
  ["R-DCS", "Receive DCS", "Digital receive squelch code. A VFO has one receive tone: selecting DCS replaces any receive CTCSS tone.", "vfo", "rxToneRaw", "dcs"],
  ["R-CTCS", "Receive CTCSS", "Analog receive squelch tone in Hz. Selecting CTCSS replaces any receive DCS code.", "vfo", "rxToneRaw", "ctcss"],
  ["T-DCS", "Transmit DCS", "Digital code sent with transmission. Selecting DCS replaces any transmit CTCSS tone.", "vfo", "txToneRaw", "dcs"],
  ["T-CTCS", "Transmit CTCSS", "Analog tone sent with transmission. Selecting CTCSS replaces any transmit DCS code.", "vfo", "txToneRaw", "ctcss"],
  ["VOICE", "Voice prompts", "OFF disables announcements; ENG and CHI select the voice language on supported firmware.", "settings", "voiceRaw"],
  ["ANI-ID", "Automatic identification", "The stored ANI identification code. It may be sent when PTT is pressed or released, depending on ANI mode.", "dtmf", "aniCode"],
  ["DTMFST", "DTMF sidetone", "OFF is silent; DT-ST plays manual tones, ANI-ST plays identification tones, DT+ANI plays both.", "settings", "dtmfSidetoneRaw"],
  ["S-CODE", "Signalling code", "Selects one of the 15 DTMF PTT-ID codes. Displayed 1–15; stored index 0–14.", "vfo", "signalCodeRaw"],
  ["SC-REV", "Scan resume", "TO resumes after a time; CO resumes after the carrier disappears; SE stops scanning.", "settings", "scanResumeRaw"],
  ["PTT-ID", "PTT identification", "OFF sends none; BOT sends at press, EOT at release, BOTH at both times. Channel settings may differ.", "settings", "pttIdRaw"],
  ["PTT-LT", "PTT identification delay", "Stored delay code for PTT-ID transmission. The unit is model-dependent; the raw code is shown.", "settings", "pttDelayRaw"],
  ["MDF-A", "Display A mode", "CH shows the channel number, NAME the stored name, and FREQ the frequency.", "settings", "displayARaw"],
  ["MDF-B", "Display B mode", "CH shows the channel number, NAME the stored name, and FREQ the frequency.", "settings", "displayBRaw"],
  ["BCL", "Busy channel lockout", "When enabled, transmission is blocked on a busy channel. Per-channel settings may differ.", "settings", "busyLockRaw"],
  ["AUTOLK", "Automatic keypad lock", "Automatically locks the radio keypad after inactivity when enabled.", "settings", "autoLockRaw"],
  ["SFT-D", "Repeater shift direction", "OFF uses the same frequency; + or − offsets transmit relative to receive.", "vfo", "shiftRaw"],
  ["OFFSET", "Repeater frequency offset", "Frequency difference applied to TX when shift is enabled; shown in MHz.", "vfo", "offsetHz"],
  ["MEM-CH", "Save channel", "Radio keypad action, not a stored value. Channel creation is not supported here."],
  ["DEL-CH", "Delete channel", "Radio keypad action, not a stored value. Channel deletion is not supported here."],
  ["WT-LED", "Standby backlight", "OFF, blue, orange or purple backlight while the radio is idle.", "settings", "standbyLedRaw"],
  ["RX-LED", "Receive backlight", "OFF, blue, orange or purple backlight while receiving.", "settings", "rxLedRaw"],
  ["TX-LED", "Transmit backlight", "OFF, blue, orange or purple backlight while transmitting.", "settings", "txLedRaw"],
  ["AL-MOD", "Alarm mode", "SITE sounds locally; TONE transmits an alarm tone; CODE sends the configured alarm code.", "settings", "alarmModeRaw"],
  ["BAND", "VFO band", "Stored VFO band flag. Radio variants may interpret this differently; verify on the radio. This field is read-only.", "vfo", "bandRaw"],
  ["TDR-AB", "Dual-watch TX priority", "OFF follows the active side; A or B selects a transmit-priority side.", "settings", "txPriorityRaw"],
  ["STE", "Squelch tail elimination", "Enables the radio's transmit squelch-tail elimination function.", "settings", "tailEliminateRaw"],
  ["RP-STE", "Repeater tail elimination", "OFF or levels 1–10 select repeater tail elimination.", "settings", "repeaterTailRaw"],
  ["RPT-RL", "Repeater tail delay", "OFF disables the delay; levels 1–10 correspond to 100–1000 ms.", "settings", "repeaterDelayRaw"],
  ["PONMSG", "Power-on display", "FULL shows the full display; MSG shows the programmed startup message.", "settings", "powerOnModeRaw"],
  ["ROGER", "Roger beep", "Enables a tone at the end of transmission.", "settings", "rogerRaw"],
  ["RESET", "Reset action", "Radio keypad action, not a stored value. Reset is not supported here."]
];
const additionalDefinitions = [
  ["MSG 1", "Startup message 1", "Up to seven printable ASCII characters. Displayed at power-on when PONMSG is MSG.", "startup", "line1"],
  ["MSG 2", "Startup message 2", "Up to seven printable ASCII characters. Displayed at power-on when PONMSG is MSG.", "startup", "line2"],
  ["FIRMWARE", "Firmware", "Firmware identification read from the radio. This field is read-only.", "root", "firmware"],
  ["VFO FREQ", "VFO frequency", "The receive frequency of VFO A and B in MHz; changing it also selects the corresponding band.", "vfo", "frequencyHz"],
  ["DISPLAY", "Active display line", "Selects whether line A or B is active.", "settings", "activeLineRaw"],
  ["VFO/MR", "Operating mode", "VFO selects frequency mode; MR selects stored memory channels.", "settings", "workModeRaw"],
  ["MR A", "Channel A", "Stored memory-channel index for display line A, from 0 to 127.", "settings", "channelA"],
  ["MR B", "Channel B", "Stored memory-channel index for display line B, from 0 to 127.", "settings", "channelB"],
  ["KEYLOCK", "Keypad lock", "Current stored keypad-lock state.", "settings", "keypadLockRaw"],
  ["FM", "FM radio enabled", "Allows the broadcast FM radio function when enabled.", "settings", "fmRadioEnabledRaw"],
  ["ALARM", "Alarm enabled", "Stored alarm-function enable flag. This field is read-only.", "settings", "alarmEnabledRaw"],
  ["RESET MENU", "RESET menu available", "Stored RESET menu availability flag. This field is read-only.", "settings", "resetMenuEnabledRaw"],
  ["MENU", "Menu access", "Stored menu-access flag. This field is read-only.", "settings", "menusEnabledRaw"],
  ["STEP RAW", "Global step code", "Raw global step code; VFO-specific STEP values appear in menu 1. This field is read-only.", "settings", "stepRaw"],
  ["SHIFT RAW", "Global shift code", "Raw global shift code; VFO-specific SFT-D values appear in menu 25. This field is read-only.", "settings", "shiftRaw"],
  ["BAND RAW", "Global band code", "Raw global band code. Interpretation can vary by radio; this field is read-only.", "settings", "bandRaw"],
  ["ROGER RX", "Receive roger setting", "Raw receive-side roger setting. This field is read-only.", "settings", "rogerRxRaw"]
];
const menuChoices = {
  save: ["OFF", "1:1", "1:2", "1:3", "1:4"], voiceRaw: ["OFF", "ENG", "CHI"],
  dtmfSidetoneRaw: ["OFF", "DT-ST", "ANI-ST", "DT+ANI"], scanResumeRaw: ["TO", "CO", "SE"],
  pttIdRaw: ["OFF", "BOT", "EOT", "BOTH"], displayARaw: ["CH", "NAME", "FREQ"],
  displayBRaw: ["CH", "NAME", "FREQ"], standbyLedRaw: ["OFF", "BLUE", "ORANGE", "PURPLE"],
  rxLedRaw: ["OFF", "BLUE", "ORANGE", "PURPLE"], txLedRaw: ["OFF", "BLUE", "ORANGE", "PURPLE"],
  alarmModeRaw: ["SITE", "TONE", "CODE"], txPriorityRaw: ["OFF", "A", "B"],
  powerOnModeRaw: ["FULL", "MSG"], shiftRaw: ["OFF", "+", "-"], powerRaw: ["HIGH", "LOW"],
  bandwidthRaw: ["Wide", "Narrow"], bandRaw: ["VHF", "UHF"],
  activeLineRaw: ["A", "B"], workModeRaw: ["VFO", "MR"]
};
const menuToneValues = [670,693,719,744,770,797,825,854,885,915,948,974,1000,1035,1072,1109,1148,1188,1230,1273,1318,1365,1413,1462,1514,1567,1598,1622,1655,1679,1713,1738,1773,1799,1835,1862,1899,1928,1966,1995,2035,2065,2107,2181,2257,2291,2336,2418,2503,2541];
let menuRenderedRevision = null;
let menuControls = [];
let menuSyncKey = null;

function menuSource(state, group) { return group === "root" ? state : state[group] || {}; }
function menuCurrent(state, group, field, kind) {
  const value = menuSource(state, group)[field];
  if (value == null) return "Not exported";
  if (kind === "dcs" || kind === "ctcss") {
    if (value === 0 || value === 65535) return "OFF";
    if (kind === "dcs" && value < 600 || kind === "ctcss" && value >= 600) return tone(value);
    return "OFF";
  }
  if (field === "frequencyHz" || field === "offsetHz") return `${mhz(value)} MHz`;
  if (field === "stepRaw") {
    const version = Number(state.firmware.match(/BFB(\d{3})/)?.[1]);
    const steps = version && version < 291 ? [2.5, 5, 6.25, 10, 12.5, 25] : [2.5, 5, 6.25, 10, 12.5, 20, 25, 50];
    return Number.isInteger(value) && value < steps.length ? `${steps[value]} kHz` : raw(value);
  }
  if (field === "timeoutRaw") return bounded(value, 40, number => number === 40 ? "OFF" : `${(number + 1) * 15} s`);
  if (field === "backlight") return bounded(value, 24, number => number ? `${number} s` : "OFF");
  if (field === "repeaterDelayRaw") return bounded(value, 10, number => number ? `${number * 100} ms` : "OFF");
  if (field === "signalCodeRaw") return bounded(value, 14, number => String(number + 1));
  if (group === "settings" && ["stepRaw", "shiftRaw", "bandRaw", "rogerRxRaw"].includes(field)) return raw(value);
  if (menuChoices[field]) return option(value, menuChoices[field]);
  const schema = fieldSchema.find(entry => entry.group === (group.startsWith("vfo") ? "vfo" : group) && entry.field === field);
  if (schema?.max === 1) return onOff(value);
  return String(value);
}
function menuOption(select, value, label) {
  const item = document.createElement("option");
  item.value = value;
  item.textContent = label;
  select.append(item);
}
function createMenuControl(state, group, field, kind, schema) {
  const wrapper = document.createElement("div");
  wrapper.className = "setting-input";
  const choices = menuChoices[field] || (schema.max === 1 ? ["OFF", "ON"] : null);
  const isTone = kind === "dcs" || kind === "ctcss";
  const useSelect = choices || isTone || field === "stepRaw" || field === "signalCodeRaw" || field === "timeoutRaw";
  const input = document.createElement(useSelect ? "select" : "input");
  input.setAttribute("aria-label", `${group} ${field}`);
  if (useSelect) {
    menuOption(input, "", "Unchanged");
    if (choices) choices.forEach((label, index) => menuOption(input, index, label));
    else if (isTone) {
      menuOption(input, 0, "OFF");
      if (kind === "dcs") dtcs.forEach((code, index) => { menuOption(input, index + 1, `D${String(code).padStart(3, "0")}N`); menuOption(input, index + 106, `D${String(code).padStart(3, "0")}R`); });
      else menuToneValues.forEach(value => menuOption(input, value, `${(value / 10).toFixed(1)} Hz`));
    } else if (field === "stepRaw") {
      const version = Number(state.firmware.match(/BFB(\d{3})/)?.[1]);
      (version && version < 291 ? [2.5, 5, 6.25, 10, 12.5, 25] : [2.5, 5, 6.25, 10, 12.5, 20, 25, 50]).forEach((value, index) => menuOption(input, index, `${value} kHz`));
    } else if (field === "signalCodeRaw") {
      for (let index = 0; index <= 14; index++) menuOption(input, index, index + 1);
    } else {
      for (let index = 0; index <= schema.max; index++) menuOption(input, index, `${(index + 1) * 15} s`);
    }
  } else {
    input.type = schema.kind === "text" ? "text" : "number";
    input.placeholder = "Unchanged";
    if (schema.kind === "text") { input.maxLength = schema.max; input.pattern = group === "startup" ? "[ -~]*" : "[0-9]*"; }
    else {
      input.min = "0";
      input.max = String(schema.kind === "frequency" ? schema.max / 1000000 : schema.max);
      input.step = schema.kind === "frequency" ? field === "frequencyHz" ? "0.00001" : "0.001" : "1";
    }
  }
  input.disabled = busy;
  input.addEventListener("change", () => {
    if (input.value === "" && group !== "startup") { clearMenuChange(group, field); return; }
    if (!input.reportValidity()) return;
    let value = schema.kind === "text" ? input.value : Number(input.value);
    if (schema.kind === "frequency") value = Math.round(value * 1000000);
    if (!queueMenuChange({group, field, value})) input.value = "";
  });
  const clear = document.createElement("button");
  clear.type = "button";
  clear.className = "setting-clear";
  clear.textContent = "×";
  clear.title = `Remove ${group} ${field} change`;
  clear.setAttribute("aria-label", clear.title);
  clear.addEventListener("click", () => clearMenuChange(group, field));
  const status = document.createElement("span");
  status.className = "setting-result";
  status.setAttribute("role", "status");
  wrapper.append(input, clear, status);
  menuControls.push({group, field, kind, schema, input, clear, status});
  return wrapper;
}
function showRealtimeResult() {
  for (const control of menuControls) {
    const matches = realtimeResult && realtimeResult.group === control.group && realtimeResult.field === control.field;
    control.status.textContent = matches ? realtimeResult.success ? "✓" : "×" : "";
    control.status.className = matches ? `setting-result ${realtimeResult.success ? "success" : "failure"}` : "setting-result";
    control.status.title = matches ? realtimeResult.success ? "Changed blocks verified" : "Write not verified; read the radio again" : "";
    control.status.setAttribute("aria-label", control.status.title);
  }
}
function setMenuBusy(disabled) {
  for (const control of menuControls) {
    control.input.disabled = disabled;
    control.clear.disabled = disabled || !queuedChanges.some(change => change.group === control.group && change.field === control.field);
  }
}
function syncMenuChanges() {
  const key = JSON.stringify(queuedChanges);
  if (key === menuSyncKey) return;
  menuSyncKey = key;
  for (const control of menuControls) {
    const change = queuedChanges.find(item => item.group === control.group && item.field === control.field);
    let value = change?.value;
    if (change && control.kind === "dcs" && value >= 600 || change && control.kind === "ctcss" && value > 0 && value < 600) value = undefined;
    if (value != null && control.schema.kind === "frequency") value /= 1000000;
    control.input.value = value == null ? "" : String(value);
    control.clear.disabled = busy || !change;
  }
}
function renderRadioMenu(state, force = false) {
  if (!force && menuRenderedRevision === state.revision) return;
  menuRenderedRevision = state.revision;
  const body = document.getElementById("settingsTable");
  body.replaceChildren();
  menuControls = [];
  menuSyncKey = null;
  menuDefinitions.concat(additionalDefinitions).forEach(([name, description, details, group, field, kind], index) => {
    const number = index < menuDefinitions.length ? index : "—";
    const row = document.createElement("tr");
    row.dataset.menu = number;
    for (const value of [number, name]) { const cell = document.createElement("td"); cell.textContent = value; row.append(cell); }
    const info = document.createElement("td");
    info.textContent = description;
    const extra = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "Details";
    const text = document.createElement("p");
    text.textContent = details;
    extra.append(summary, text);
    info.append(extra);
    row.append(info);
    const current = document.createElement("td");
    current.className = "setting-current";
    const editable = document.createElement("td");
    editable.className = "setting-edit";
    const groups = group === "vfo" ? ["vfoA", "vfoB"] : group ? [group] : [];
    if (!groups.length) { current.textContent = "Action"; editable.textContent = "Not supported"; editable.classList.add("read-only"); }
    for (const selectedGroup of groups) {
      const line = document.createElement("span");
      line.textContent = `${group === "vfo" ? selectedGroup.slice(-1) + ": " : ""}${menuCurrent(state, selectedGroup, field, kind)}`;
      current.append(line);
      const schema = fieldSchema.find(item => item.group === group && item.field === field);
      if (!schema || !state.writeSupported) { const unavailable = document.createElement("span"); unavailable.className = "read-only"; unavailable.textContent = group === "vfo" ? `${selectedGroup.slice(-1)}: Read-only` : "Read-only"; editable.append(unavailable); continue; }
      if (group === "vfo") { const label = document.createElement("label"); label.textContent = `VFO ${selectedGroup.slice(-1)}`; editable.append(label); }
      editable.append(createMenuControl(state, selectedGroup, field, kind, schema));
    }
    row.append(current, editable);
    body.append(row);
  });
  syncMenuChanges();
}