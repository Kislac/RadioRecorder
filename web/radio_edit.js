const editor = document.getElementById("editor");
const editGroup = document.getElementById("editGroup");
const editChannel = document.getElementById("editChannel");
const editField = document.getElementById("editField");
const editValue = document.getElementById("editValue");
const editError = document.getElementById("editError");
const writeRadio = document.getElementById("writeRadio");
const radioConfirmDialog = document.getElementById("radioConfirmDialog");
const radioConfirmTitle = document.getElementById("radioConfirmTitle");
const radioConfirmMessage = document.getElementById("radioConfirmMessage");
const radioConfirmList = document.getElementById("radioConfirmList");
const radioConfirmWarning = document.getElementById("radioConfirmWarning");
const radioConfirmApply = document.getElementById("radioConfirmApply");
const radioConfirmChecks = document.getElementById("radioConfirmChecks");
const radioConfirmRisk = document.getElementById("radioConfirmRisk");
const preflightEnabled = document.getElementById("preflightEnabled");
const verifyAfterWrite = document.getElementById("verifyAfterWrite");
const realtimeEnabled = document.getElementById("realtimeEnabled");
let pendingConfirmation = null;
let realtimePending = null;
let realtimeResult = null;
let fieldSchema = [];
let editSnapshot = null;
let queuedChanges = [];
let editorRevision = "";
let bulkWrite = null;

const fieldLabels = {squelch:"0 SQL", save:"3 SAVE", vox:"4 VOX", backlight:"6 ABR", dualWatch:"7 TDR", beep:"8 BEEP", timeoutRaw:"9 TOT", voiceRaw:"14 VOICE", dtmfSidetoneRaw:"16 DTMFST", scanResumeRaw:"18 SC-REV", pttIdRaw:"19 PTT-ID", pttDelayRaw:"20 PTT-LT", displayARaw:"21 MDF-A", displayBRaw:"22 MDF-B", busyLockRaw:"23 BCL", autoLockRaw:"24 AUTOLK", standbyLedRaw:"29 WT-LED", rxLedRaw:"30 RX-LED", txLedRaw:"31 TX-LED", alarmModeRaw:"32 AL-MOD", txPriorityRaw:"34 TDR-AB", tailEliminateRaw:"35 STE", repeaterTailRaw:"36 RP-STE", repeaterDelayRaw:"37 RPT-RL", powerOnModeRaw:"38 PONMSG", rogerRaw:"39 ROGER", frequencyHz:"Frequency · MHz", offsetHz:"26 OFFSET · MHz", rxHz:"RX · MHz", txHz:"TX · MHz", rxToneRaw:"RX DCS/CTCSS", txToneRaw:"TX DCS/CTCSS", shiftRaw:"25 SFT-D", signalCodeRaw:"17 S-CODE", stepRaw:"1 STEP", powerRaw:"2 TXP", bandwidthRaw:"5 W/N", name:"Channel name", scanRaw:"Scan", channelA:"Channel A", channelB:"Channel B", workModeRaw:"VFO/MR", activeLineRaw:"Active line", keypadLockRaw:"Keypad lock", fmRadioEnabledRaw:"FM radio", aniCode:"15 ANI-ID", alarmCode:"Alarm code", aniModeRaw:"ANI transmit", toneOnRaw:"DTMF tone duration", toneOffRaw:"DTMF gap"};
const choices = {voiceRaw:["Off","English","Chinese"], save:["Off","1:1","1:2","1:3","1:4"], dtmfSidetoneRaw:["OFF","DT-ST","ANI-ST","DT+ANI"], scanResumeRaw:["TO","CO","SE"], pttIdRaw:["OFF","BOT","EOT","BOTH"], aniModeRaw:["OFF","BOT","EOT","BOTH"], displayARaw:["CH","NAME","FREQ"], displayBRaw:["CH","NAME","FREQ"], shiftRaw:["OFF","+","-"], powerRaw:["HIGH","LOW"], stepRaw:["2.5 kHz","5 kHz","6.25 kHz","10 kHz","12.5 kHz","20 kHz","25 kHz","50 kHz"], alarmModeRaw:["SITE","TONE","CODE"], txPriorityRaw:["OFF","A","B"], powerOnModeRaw:["FULL","MSG"], activeLineRaw:["A","B"], workModeRaw:["VFO","MR"]};
Object.assign(fieldLabels, {create:"Create channel", delete:"Delete channel", line1:"Startup message 1", line2:"Startup message 2"});
const queuedKey = change => `${change.group}:${change.index ?? ""}:${change.field}`;
function formatQueuedValue(change) {
  if (change.value === null) return "TX OFF";
  const group = change.group.startsWith("vfo") ? "vfo" : change.group;
  const field = fieldSchema.find(item => item.group === group && item.field === change.field);
  return field?.kind === "frequency" ? (change.value / 1000000).toFixed(change.field === "offsetHz" ? 3 : 5) : change.value;
}
function radioChangeDescription(change) {
  const label = fieldLabels[change.field] || change.field;
  const translated = typeof window !== "undefined" && window.RR_I18N ? window.RR_I18N.translate(label) : label;
  const prefix = change.group === "channel" ? `CH ${change.index}` : change.group;
  return `${prefix} · ${translated}${change.field === "create" || change.field === "delete" ? "" : ": " + formatQueuedValue(change)}`;
}

function selectedField() {
  const group = editGroup.value.startsWith("vfo") ? "vfo" : editGroup.value;
  return fieldSchema.find(field => field.group === group && field.field === editField.value);
}
function currentValue(field) {
  const source = editGroup.value === "channel" ? editSnapshot.channels.find(channel => channel.number === Number(editChannel.value)) : editSnapshot[editGroup.value];
  if (editGroup.value === "channel" && field === "bandwidthRaw") return source?.bandwidth === "Wide" ? 1 : 0;
  if (editGroup.value === "channel" && field === "scanRaw") return source?.scan ? 1 : 0;
  return source?.[field];
}
function addOption(select, value, label) {
  const option = document.createElement("option");
  option.value = value;
  option.textContent = label;
  select.append(option);
}
function renderEditValue() {
  editValue.replaceChildren();
  const field = selectedField();
  if (!field || !editSnapshot) return;
  const current = currentValue(field.field);
  let control;
  let options = choices[field.field];
  if (field.field === "bandwidthRaw") options = editGroup.value === "channel" ? ["Narrow","Wide"] : ["Wide","Narrow"];
  if (["standbyLedRaw","rxLedRaw","txLedRaw"].includes(field.field)) options = ["Off","Blue","Orange","Purple"];
  if (field.kind === "tone" || options) {
    control = document.createElement("select");
    if (options) options.forEach((label, value) => addOption(control, value, label));
    else {
      addOption(control, 0, "Off");
      dtcs.forEach((code, index) => { addOption(control, index + 1, `D${String(code).padStart(3,"0")}N`); addOption(control, index + 106, `D${String(code).padStart(3,"0")}R`); });
      [670,693,719,744,770,797,825,854,885,915,948,974,1000,1035,1072,1109,1148,1188,1230,1273,1318,1365,1413,1462,1514,1567,1598,1622,1655,1679,1713,1738,1773,1799,1835,1862,1899,1928,1966,1995,2035,2065,2107,2181,2257,2291,2336,2418,2503,2541].forEach(value => addOption(control, value, `${value / 10} Hz`));
    }
    control.value = current === 65535 ? "0" : String(current);
  } else {
    control = document.createElement("input");
    control.type = field.kind === "text" ? "text" : field.max === 1 ? "checkbox" : "number";
    if (control.type === "checkbox") control.checked = current === 1;
    else if (field.kind === "text") {
      control.maxLength = field.max;
      if (editGroup.value === "startup") control.pattern = "[ -~]*";
      control.value = editGroup.value === "startup" ? (current || "").trimEnd() : (current || "").trim();
    }
    else {
      control.min = "0";
      control.max = String(field.kind === "frequency" ? field.max / 1000000 : field.max);
      control.step = field.kind === "frequency" ? field.field === "offsetHz" ? "0.001" : "0.00001" : "1";
      control.value = current == null ? "" : String(field.kind === "frequency" ? current / 1000000 : current);
    }
  }
  control.setAttribute("aria-label", fieldLabels[field.field] || field.field);
  editValue.append(control);
  if (field.field === "txHz") {
    const disabled = document.createElement("label");
    const toggle = document.createElement("input");
    toggle.type = "checkbox";
    toggle.id = "disableChannelTx";
    toggle.checked = current === null;
    control.disabled = toggle.checked;
    toggle.addEventListener("change", () => { control.disabled = toggle.checked; });
    disabled.append(toggle, document.createTextNode("Disable transmission"));
    editValue.append(disabled);
  }
}
function renderEditFields() {
  editField.replaceChildren();
  const group = editGroup.value.startsWith("vfo") ? "vfo" : editGroup.value;
  for (const field of fieldSchema.filter(field => field.group === group)) addOption(editField, field.field, fieldLabels[field.field] || field.field);
  document.getElementById("editChannelLabel").hidden = group !== "channel";
  renderEditValue();
}
function renderQueued() {
  const list = document.getElementById("pendingChanges");
  list.replaceChildren();
  queuedChanges.forEach((change, index) => {
    const item = document.createElement("li");
    const label = radioChangeDescription(change);
    item.append(document.createTextNode(label));
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "Remove";
    remove.addEventListener("click", () => {
      if (typeof removeChannelTransaction === "function" && removeChannelTransaction(change)) {
        renderQueued(); return;
      }
      if (change.group === "channel" && queuedChanges.some(item => item.group === "channel" && item.index === change.index && item.field === "create")) {
        queuedChanges = queuedChanges.filter(item => item.group !== "channel" || item.index !== change.index);
      } else queuedChanges.splice(index, 1);
      renderQueued();
    });
    item.append(remove);
    list.append(item);
  });
  document.getElementById("discardChanges").disabled = busy || !queuedChanges.length;
  if (!queuedChanges.length) document.getElementById("radioBackupWarning").hidden = true;
  writeRadio.disabled = busy || !queuedChanges.length || !wiring.checked;
  if (typeof syncMenuChanges === "function") syncMenuChanges();
  if (typeof renderChannelChanges === "function") renderChannelChanges();
  if (snapshot && typeof renderChannels === "function") renderChannels(snapshot);
}
function queueMenuChange(change) {
  if (realtimeEnabled.checked) {
    if (busy || !wiring.checked || editor.hidden || queuedChanges.length) {
      if (!busy) radioNotifyError("Confirm wiring and clear pending changes first.");
      return false;
    }
    startRealtimeWrite(change);
    return true;
  }
  const next = queuedChanges.filter(item => queuedKey(item) !== queuedKey(change));
  next.push(change);
  if (next.length > 2000 || !makeWriteBatch([change], editorRevision, !preflightEnabled.checked, verifyAfterWrite.checked).length) {
    radioNotifyError("At most 2000 changes may be staged.");
    return false;
  }
  queuedChanges = next;
  editError.textContent = "";
  renderQueued();
  return true;
}
function clearMenuChange(group, field) {
  queuedChanges = queuedChanges.filter(change => change.group !== group || change.field !== field);
  renderQueued();
}
function radioEditorUpdate(state) {
  preflightEnabled.disabled = verifyAfterWrite.disabled = realtimeEnabled.disabled = busy;
  if (state.state === "unverified") {
    queuedChanges = [];
    editorRevision = "";
    preflightEnabled.checked = false;
    verifyAfterWrite.checked = true;
  }
  const available = state.state === "done" && state.writeSupported && fieldSchema.length;
  editor.hidden = !available;
  document.getElementById("writeAvailability").textContent = state.state === "done" && !state.writeSupported ? "Writing is permitted only for the verified N5R2407BFB297 radio variant." : "";
  if (!available) return;
  editSnapshot = state;
  if (editorRevision !== state.revision) {
    if (typeof channelMoves !== "undefined") channelMoves.clear();
    queuedChanges = bulkWrite ? bulkWrite.remaining.slice() : [];
    editorRevision = state.revision;
    if (state.operation !== "write") {
      preflightEnabled.checked = false;
      verifyAfterWrite.checked = true;
    }
    editChannel.replaceChildren();
    for (const channel of state.channels) addOption(editChannel, channel.number, `${channel.number} ${channel.name.trim()}`);
    renderEditFields();
  }
  renderQueued();
}
editGroup.addEventListener("change", renderEditFields);
editField.addEventListener("change", renderEditValue);
editChannel.addEventListener("change", renderEditValue);
wiring.addEventListener("change", renderQueued);
realtimeEnabled.addEventListener("change", () => {
  if (realtimeEnabled.checked && queuedChanges.length) {
    realtimeEnabled.checked = false;
    radioNotifyError("Discard or write pending changes before enabling real-time writing.");
  }
  document.getElementById("realtimeWarning").hidden = !realtimeEnabled.checked;
  document.getElementById("realtimeModeStatus").textContent = realtimeEnabled.checked ? "Writing immediately" : "Staged changes";
});
async function startRealtimeWrite(change) {
  const changes = Array.isArray(change) ? change : [change];
  realtimePending = {group:changes[0].group, field:changes[0].field, index:changes[0].index};
  realtimeResult = null;
  editError.textContent = "";
  clearTimeout(timer);
  busy = true;
  readRadio.disabled = checkRadio.disabled = wiring.disabled = true;
  if (typeof setMenuBusy === "function") setMenuBusy(true);
  try {
    render(await request("/api/radio/write?confirm=WRITE%20UV5R", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({revision:editorRevision,changes,skipPreflight:!preflightEnabled.checked,verifyAfterWrite:true,verifyChangedOnly:true})}));
  } catch (error) {
    render({state:"error", operation:"write", error:error.message, bytesRead:0, totalBytes:0});
  }
  timer = setTimeout(poll, 500);
}
function makeWriteBatch(changes, revision, skipPreflight, verifyAfterWrite) {
  const batch = [];
  const includedChannels = new Set();
  for (const change of changes) {
    const channel = change.group === "channel" ? change.index : null;
    if (channel !== null && includedChannels.has(channel)) continue;
    const group = channel === null ? [change] : changes.filter(item => item.group === "channel" && item.index === channel);
    const next = [...batch, ...group];
    if (next.length > 32 || JSON.stringify({action:"append", token:"0123456789abcdef", revision, sequence:2000, changes:next}).length > 4096) break;
    batch.push(...group);
    if (channel !== null) includedChannels.add(channel);
  }
  return batch;
}
async function sendNextBulkBatch() {
  if (!bulkWrite) return;
  const operation = bulkWrite;
  const stagePath = "/api/radio/stage?confirm=WRITE%20UV5R";
  const stage = payload => request(stagePath, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)});
  let commitSent = false;
  busy = true;
  clearTimeout(timer);
  readRadio.disabled = checkRadio.disabled = wiring.disabled = writeRadio.disabled = true;
  if (typeof setMenuBusy === "function") setMenuBusy(true);
  try {
    await stage({action:"begin", token:operation.token, revision:operation.revision, skipPreflight:operation.skipPreflight, verifyAfterWrite:operation.verifyAfterWrite});
    while (operation.remaining.length) {
      if (bulkWrite !== operation) throw Error("Radio state changed during preparation.");
      const batch = makeWriteBatch(operation.remaining, operation.revision, operation.skipPreflight, operation.verifyAfterWrite);
      if (!batch.length) throw Error("A change is too large to write.");
      document.getElementById("radioBatchStatus").textContent = `Preparing radio changes batch ${operation.batchNumber + 1}...`;
      await stage({action:"append", token:operation.token, revision:operation.revision, sequence:operation.batchNumber, changes:batch});
      const selected = new Set(batch);
      operation.remaining = operation.remaining.filter(change => !selected.has(change));
      operation.batchNumber += 1;
    }
    if (bulkWrite !== operation) throw Error("Radio state changed during preparation.");
    operation.phase = "committing";
    document.getElementById("radioBatchStatus").textContent = "Writing and verifying radio changes...";
    commitSent = true;
    const state = await stage({action:"commit", token:operation.token, revision:operation.revision, sequence:operation.batchNumber});
    operation.phase = "writing";
    render(state);
  } catch (error) {
    if (commitSent) {
      stage({action:"cancel", token:operation.token}).catch(() => {});
      render({state:"error", operation:"write", error:error.message, bytesRead:0, totalBytes:0});
    }
    else {
      await stage({action:"cancel", token:operation.token}).catch(() => {});
      bulkWrite = null;
      busy = false;
      wiring.disabled = false;
      readRadio.disabled = checkRadio.disabled = !wiring.checked;
      radioNotifyError(error);
      document.getElementById("radioBatchStatus").textContent = "Radio changes were not written.";
      if (typeof setMenuBusy === "function") setMenuBusy(false);
      renderQueued();
    }
  }
  timer = setTimeout(poll, 500);
}
function advanceBulkWrite(state) {
  if (!bulkWrite) return;
  if (state.state === "unverified" && !bulkWrite.verifyAfterWrite) {
    document.getElementById("radioBatchStatus").textContent = "Write acknowledged without verification. Read the radio again.";
    bulkWrite = null; queuedChanges = []; editorRevision = ""; requireRadioRead = true; recoveryReadStarted = false; partialBulkWrite = false; return;
  }
  if (state.state === "error" || state.state === "unverified") {
    document.getElementById("radioBatchStatus").textContent = "Radio write stopped. Read again before retrying.";
    bulkWrite = null; queuedChanges = []; editorRevision = ""; requireRadioRead = true; recoveryReadStarted = false; partialBulkWrite = true; return;
  }
  if (bulkWrite.phase !== "writing") return;
  if (state.state !== "done" || state.operation !== "write" || !state.writeVerified || state.revision === bulkWrite.revision) return;
  const matches = typeof backupValue === "function" && bulkWrite.current.every(change => {
    const expected = change.group === "startup" || change.group === "channel" && change.field === "name" ? change.value.trimEnd() : change.value;
    return backupValue(state, change.group, change.field, change.index) === expected;
  });
  if (!matches) {
    render({state:"error", operation:"write", error:"Verified radio values do not match the submitted changes.", bytesRead:0, totalBytes:0});
    return;
  }
  document.getElementById("radioBatchStatus").textContent = "All radio changes verified.";
  bulkWrite = null;
}
function showRadioConfirmation(action) {
  if (busy || !queuedChanges.length || (action === "write" && !wiring.checked)) return;
  pendingConfirmation = {action, revision: editorRevision, changes: JSON.stringify(queuedChanges),
                         skipPreflight: !preflightEnabled.checked, verifyAfterWrite: verifyAfterWrite.checked};
  radioConfirmTitle.textContent = action === "write" ? "Write radio settings?" : "Discard all changes?";
  radioConfirmMessage.textContent = action === "write" ? "The following changes will be written:" : "The following pending changes will be removed:";
  radioConfirmChecks.hidden = action !== "write";
  radioConfirmChecks.textContent = action !== "write" ? "" : !preflightEnabled.checked ?
    (verifyAfterWrite.checked ? "Pre-write comparison: skipped. Read-back verification: enabled." : "Pre-write comparison: skipped. Read-back verification: skipped.") :
    (verifyAfterWrite.checked ? "Pre-write comparison: enabled. Read-back verification: enabled." : "Pre-write comparison: enabled. Read-back verification: skipped.");
  radioConfirmRisk.hidden = action !== "write" || (preflightEnabled.checked && verifyAfterWrite.checked);
  radioConfirmRisk.textContent = !preflightEnabled.checked && !verifyAfterWrite.checked ?
    "Pre-write comparison and read-back are skipped. A stale snapshot may overwrite other settings; the result will not be verified. Same-model radios may share identifiers." :
    !preflightEnabled.checked ? "Pre-write comparison is skipped. A stale snapshot may overwrite other settings in the same block. Same-model radios may share identifiers." :
    "Read-back is skipped. The result will not be verified; read the radio again before further changes.";
  radioConfirmWarning.hidden = action !== "write";
  radioConfirmWarning.textContent = !document.getElementById("radioBackupWarning").hidden && action === "write" ?
    "Download the original backup first. Do not disconnect power or cables while writing. UV-5R transmission on PMR446 is generally not permitted under licence-exempt PMR446 rules, even on LOW. Check compliance before transmitting." :
    "Download the original backup first. Do not disconnect power or cables while writing.";
  radioConfirmApply.textContent = action === "write" ? "Write to radio" : "Discard changes";
  radioConfirmList.replaceChildren();
  for (const change of queuedChanges) {
    const item = document.createElement("li");
    item.textContent = radioChangeDescription(change);
    radioConfirmList.append(item);
  }
  radioConfirmDialog.showModal();
}
document.getElementById("discardChanges").addEventListener("click", () => showRadioConfirmation("discard"));
document.getElementById("radioConfirmCancel").addEventListener("click", () => radioConfirmDialog.close());
radioConfirmDialog.addEventListener("keydown", event => {
  if (event.key === "Escape") {
    event.preventDefault();
    radioConfirmDialog.close();
  }
});
radioConfirmDialog.addEventListener("close", () => { pendingConfirmation = null; });
document.getElementById("editForm").addEventListener("submit", event => {
  event.preventDefault();
  const field = selectedField();
  if (!field || busy) return;
  const control = editValue.firstElementChild;
  if (!control.reportValidity()) return;
  const disabled = document.getElementById("disableChannelTx");
  let value = disabled?.checked ? null : field.kind === "text" ? control.value : control.type === "checkbox" ? Number(control.checked) : Number(control.value);
  if (field.kind === "frequency" && value !== null) value = Math.round(value * 1000000);
  const change = {group:editGroup.value, field:field.field, value};
  if (change.group === "channel") change.index = Number(editChannel.value);
  queueMenuChange(change);
});
writeRadio.addEventListener("click", () => showRadioConfirmation("write"));
radioConfirmApply.addEventListener("click", async () => {
  const confirmation = pendingConfirmation;
  radioConfirmDialog.close();
  if (!confirmation) return;
  if (busy || confirmation.revision !== editorRevision || confirmation.changes !== JSON.stringify(queuedChanges) ||
      (confirmation.action === "write" && (confirmation.skipPreflight !== !preflightEnabled.checked || confirmation.verifyAfterWrite !== verifyAfterWrite.checked)) ||
      !queuedChanges.length || (confirmation.action === "write" && (!wiring.checked || editor.hidden))) {
    radioNotifyError("Radio state or pending changes changed. Review them and try again.");
    return;
  }
  if (confirmation.action === "discard") {
    queuedChanges = [];
    if (typeof channelMoves !== "undefined") channelMoves.clear();
    renderQueued();
    return;
  }
  if (makeWriteBatch(queuedChanges, editorRevision, confirmation.skipPreflight, confirmation.verifyAfterWrite).length !== queuedChanges.length) {
    const tokenBytes = new Uint8Array(8);
    crypto.getRandomValues(tokenBytes);
    const token = Array.from(tokenBytes, value => value.toString(16).padStart(2, "0")).join("");
    bulkWrite = {remaining:queuedChanges.slice(), current:queuedChanges.slice(), skipPreflight:confirmation.skipPreflight, verifyAfterWrite:confirmation.verifyAfterWrite,
           revision:editorRevision, batchNumber:0, phase:"staging", token};
    await sendNextBulkBatch();
    return;
  }
  clearTimeout(timer);
  busy = true;
  writeRadio.disabled = readRadio.disabled = true;
  try {
    render(await request("/api/radio/write?confirm=WRITE%20UV5R", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({revision:editorRevision,changes:queuedChanges,skipPreflight:confirmation.skipPreflight,verifyAfterWrite:confirmation.verifyAfterWrite})}));
  } catch (error) { requireRadioRead = true; recoveryReadStarted = false; render({state:"error", operation:"write", error:error.message, bytesRead:0, totalBytes:0}); }
  timer = setTimeout(poll, 500);
});
request("/api/radio/schema").then(schema => {
  if (!Array.isArray(schema.fields)) throw new Error("Invalid field schema");
  fieldSchema = schema.fields;
  if (snapshot) radioEditorUpdate(snapshot);
  if (snapshot && typeof renderRadioMenu === "function") renderRadioMenu(snapshot, true);
}).catch(error => { radioNotifyError(error); });