const readRadio = document.getElementById("readRadio");
const checkRadio = document.getElementById("checkRadio");
const wiring = document.getElementById("wiring");
const radioStatus = document.getElementById("radioStatus");
const radioStatusText = document.getElementById("radioStatusText");
const progress = document.getElementById("progress");
const result = document.getElementById("result");
const image = document.getElementById("image");
const exportButton = document.getElementById("export");
let busy = false;
let snapshot = null;
let timer;
let readClock = null;
let requireRadioRead = false;
let recoveryReadStarted = false;
let partialBulkWrite = false;
let toastTimer;
let lastAutomaticError = "";
function dismissRadioToast() {
  const toast = document.getElementById("radioToast");
  clearTimeout(toastTimer);
  if (typeof toast.hidePopover === "function" && toast.matches(":popover-open")) toast.hidePopover();
  toast.hidden = true;
}
function showRadioToast(error, kind, automatic = false) {
  const message = error?.message || String(error);
  if (automatic && message === lastAutomaticError) return;
  if (automatic) lastAutomaticError = message;
  const toast = document.getElementById("radioToast");
  toast.dataset.kind = kind;
  toast.setAttribute("role", kind === "success" ? "status" : "alert");
  document.getElementById("radioToastText").textContent = typeof window !== "undefined" && window.RR_I18N ? window.RR_I18N.translate(message) : message;
  toast.hidden = false;
  if (typeof toast.showPopover === "function") toast.showPopover();
  clearTimeout(toastTimer);
  toastTimer = setTimeout(dismissRadioToast, 10000);
}
function radioNotifyError(error, automatic = false) { showRadioToast(error, "error", automatic); }
function radioNotifySuccess(message) { showRadioToast(message, "success"); }
document.getElementById("radioToastClose").addEventListener("click", dismissRadioToast);

const mhz = value => value == null ? "—" : (value / 1000000).toFixed(5);
const dtcs = [23,25,26,31,32,36,43,47,51,53,54,65,71,72,73,74,114,115,116,122,125,131,132,134,143,145,152,155,156,162,165,172,174,205,212,223,225,226,243,244,245,246,251,252,255,261,263,265,266,271,274,306,311,315,325,331,332,343,346,351,356,364,365,371,411,412,413,423,431,432,445,446,452,454,455,462,464,465,466,503,506,516,523,526,532,546,565,606,612,624,627,631,632,645,654,662,664,703,712,723,731,732,734,743,754];
function tone(value) {
  if (value == null) return "Not exported";
  if (value === 0 || value === 65535) return "—";
  if (value >= 600) return `${(value / 10).toFixed(1)} Hz`;
  const reverse = value >= 106;
  const code = dtcs[value - (reverse ? 106 : 1)];
  return code === undefined ? `raw ${value}` : `D${String(code).padStart(3, "0")}${reverse ? "R" : "N"}`;
}
const raw = value => value == null ? "Not exported" : `Nyers: ${value}`;
const option = (value, choices) => Number.isInteger(value) && value >= 0 && value < choices.length ? choices[value] : raw(value);
const onOff = value => option(value, ["Off", "On"]);
const bounded = (value, maximum, format) => Number.isInteger(value) && value >= 0 && value <= maximum ? format(value) : raw(value);
const pttId = value => option(value, ["Off", "BOT", "EOT", "BOTH"]);
const power = value => option(value, ["HIGH", "LOW"]);
function renderDefinitions(element, values) {
  element.replaceChildren();
  for (const [label, value] of values) {
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = label;
    description.textContent = value == null ? "Not exported" : value;
    element.append(term, description);
  }
}
function addRow(table, values) {
  const row = document.createElement("tr");
  for (const value of values) {
    const cell = document.createElement("td");
    cell.textContent = value;
    row.append(cell);
  }
  table.append(row);
  return row;
}
function renderCodes(state) {
  const dtmf = state.dtmf || {};
  const startup = state.startup || {};
  const values = [
    ["ANI-ID", dtmf.aniCode?.trim() || (dtmf.aniCode == null ? "Not exported" : "Empty")],
    ["Alarm code", dtmf.alarmCode?.trim() || (dtmf.alarmCode == null ? "Not exported" : "Empty")],
    ["ANI transmit", pttId(dtmf.aniModeRaw)],
    ["DTMF tone duration", bounded(dtmf.toneOnRaw, 195, value => `${50 + value * 10} ms`)],
    ["DTMF gap", bounded(dtmf.toneOffRaw, 195, value => `${50 + value * 10} ms`)],
    ["Startup message 1", startup.line1], ["Startup message 2", startup.line2],
    ["6 + power-on 1", startup.alternateLine1], ["6 + power-on 2", startup.alternateLine2]
  ];
  for (let index = 1; index <= 15; ++index) values.push([`S-CODE ${index}`, dtmf[`code${index}`]?.trim() || (dtmf[`code${index}`] == null ? "Not exported" : "Empty")]);
  renderDefinitions(document.getElementById("codes"), values);
}
function showError(error) {
  radioNotifyError(error, true);
  radioStatusText.textContent = error.message;
  radioStatus.classList.add("error");
}
function renderReadElapsed() {
  const display = document.getElementById("radioReadDuration");
  if (!readClock) { display.textContent = ""; return; }
  const elapsed = readClock.elapsed + (readClock.active ? Math.max(0, performance.now() - readClock.updated) : 0);
  const text = `Read time: ${(elapsed / 1000).toFixed(1)} s`;
  const rendered = " · " + (window.RR_I18N ? window.RR_I18N.translate(text) : text);
  if (display.textContent !== rendered) display.textContent = rendered;
}
setInterval(renderReadElapsed, 250);
async function request(path, options) {
  const timeout = options?.method === "POST" ? 15000 : 10000;
  const response = await fetch(path, { cache: "no-store", ...options, signal: AbortSignal.timeout(timeout) });
  if (!response.ok) throw new Error(await response.text());
  return response.json();
}
function render(state) {
  if (requireRadioRead && state.state === "done") {
    if (recoveryReadStarted && state.operation === "read") { requireRadioRead = false; recoveryReadStarted = false; partialBulkWrite = false; }
    else state = {...state, state:"error", error:"Write not verified; read the radio again"};
  } else if (requireRadioRead && state.state === "error") recoveryReadStarted = false;
    busy = state.state === "reading" || state.state === "writing" || state.state === "checking" ||
      (typeof bulkWrite !== "undefined" && bulkWrite && bulkWrite.phase !== "writing");
  if ((partialBulkWrite || typeof bulkWrite !== "undefined" && bulkWrite) && state.state === "error") state.error = "Some batches may already have been written. Read again before retrying. " + state.error;
  if (typeof realtimePending !== "undefined" && realtimePending && !busy) {
    realtimeResult = {...realtimePending, success:state.state === "done" && state.operation === "write" && state.writeVerified && state.verificationScope === "changed-blocks"};
    realtimePending = null;
    if (!realtimeResult.success) { requireRadioRead = true; recoveryReadStarted = false; realtimeEnabled.checked = false; document.getElementById("realtimeWarning").hidden = true; }
  }
  readRadio.disabled = busy || !wiring.checked;
  checkRadio.disabled = busy || !wiring.checked;
  wiring.disabled = busy;
  const connectionStatus = document.getElementById("connectionStatus");
  connectionStatus.textContent = state.connectionState === "checking" ? "Checking radio connection..." : state.connectionState === "connected" ? "Radio responded to identification." : state.connectionState === "error" ? `Connection failed: ${state.connectionError}` : "";
  if (state.state === "checking") {
    if (typeof setMenuBusy === "function") setMenuBusy(true);
    if (typeof renderQueued === "function") renderQueued();
    return;
  }
  if (typeof setMenuBusy === "function") setMenuBusy(busy || state.state !== "done");
  if (typeof setChannelsBusy === "function") setChannelsBusy(busy || state.state !== "done" || !state.writeSupported);
  document.getElementById("realtimeModeStatus").textContent = typeof realtimeEnabled !== "undefined" && realtimeEnabled.checked ? "Writing immediately" : "Staged changes";
  progress.value = state.stage === "write" ? state.bytesWritten : state.bytesRead;
  progress.max = state.stage === "write" ? state.writeBytes : state.totalBytes;
  radioStatus.classList.toggle("error", state.state === "error" || state.state === "unverified");
  const stage = state.stage === "preparing" ? "Preparing radio" : state.stage === "preflight" ? "Preflight" : state.stage === "write" ? "Writing" : state.stage === "verify" ? "Verification" : "Reading";
  radioStatusText.textContent = state.state === "unverified" ? "Write acknowledged but not verified. Read the radio again before further changes." : state.state === "error" ? state.error : busy ? `${stage}: ${progress.value} / ${progress.max} bytes` : state.state === "done" ? `${state.writeVerified ? state.verificationScope === "changed-blocks" ? "Changed blocks verified" : "Write verified" : "Read complete"} · ${state.firmware}` : "No radio read yet.";
  if (state.state === "error" || state.state === "unverified") radioNotifyError(radioStatusText.textContent, true);
  else if (state.connectionState === "error") radioNotifyError(`Connection failed: ${state.connectionError}`, true);
  else lastAutomaticError = "";
  const clockNow = performance.now();
  const previousElapsed = readClock?.active && state.state === "reading" ? readClock.elapsed + Math.max(0, clockNow - readClock.updated) : 0;
  readClock = state.operation === "read" && Number.isFinite(state.readElapsedMs) && (state.readElapsedMs > 0 || state.state === "reading") ? {elapsed:Math.max(state.readElapsedMs, previousElapsed), updated:clockNow, active:state.state === "reading"} : null;
  renderReadElapsed();
  if (typeof radioEditorUpdate === "function") radioEditorUpdate(state);
  const keepRealtimeRow = typeof realtimePending !== "undefined" && (realtimePending || (realtimeResult && !realtimeResult.success && state.state === "error"));
  result.hidden = state.state !== "done" && !keepRealtimeRow;
  image.hidden = exportButton.hidden = state.state !== "done";
  if (state.state !== "done") { snapshot = null; if (typeof showRealtimeResult === "function") showRealtimeResult(); if (typeof advanceBulkWrite === "function") advanceBulkWrite(state); if (typeof radioBackupUpdate === "function") radioBackupUpdate(state); return; }
  snapshot = state;
  if (typeof renderRadioMenu === "function") renderRadioMenu(state);
  if (typeof showRealtimeResult === "function") showRealtimeResult();
  renderCodes(state);
  if (typeof renderChannels === "function") renderChannels(state);
  if (typeof renderChannelChanges === "function") renderChannelChanges();
  if (typeof radioBackupUpdate === "function") radioBackupUpdate(state);
  if (typeof advanceBulkWrite === "function") advanceBulkWrite(state);
}
async function poll() {
  clearTimeout(timer);
  try { render(await request("/api/radio")); }
  catch (error) { showError(error); }
  timer = setTimeout(poll, busy ? 500 : 3000);
}
wiring.addEventListener("change", () => { readRadio.disabled = checkRadio.disabled = busy || !wiring.checked; });
checkRadio.addEventListener("click", async () => {
  if (busy || !wiring.checked) return;
  clearTimeout(timer);
  busy = true;
  readRadio.disabled = checkRadio.disabled = wiring.disabled = true;
  try { render(await request("/api/radio/check?confirm=1", { method: "POST" })); }
  catch (error) { busy = false; wiring.disabled = false; readRadio.disabled = checkRadio.disabled = !wiring.checked; document.getElementById("connectionStatus").textContent = error.message; radioNotifyError(error); }
  timer = setTimeout(poll, 500);
});
readRadio.addEventListener("click", async () => {
  if (busy || !wiring.checked) return;
  if (typeof realtimeResult !== "undefined") realtimeResult = null;
  clearTimeout(timer);
  busy = true;
  readRadio.disabled = checkRadio.disabled = wiring.disabled = true;
  result.hidden = image.hidden = exportButton.hidden = true;
  snapshot = null;
  try { const state = await request("/api/radio/read?confirm=1", { method: "POST" }); if (requireRadioRead) recoveryReadStarted = true; render(state); }
  catch (error) { busy = false; wiring.disabled = false; readRadio.disabled = checkRadio.disabled = !wiring.checked; showError(error); if (typeof radioBackupUpdate === "function") radioBackupUpdate({state:"error"}); }
  timer = setTimeout(poll, 500);
});
exportButton.addEventListener("click", () => {
  if (!snapshot) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "uv5r-settings.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
poll();