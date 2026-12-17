const channelFields = ["name", "rxHz", "txHz", "rxToneRaw", "txToneRaw", "bandwidthRaw", "powerRaw", "scanRaw", "busyLockRaw", "pttIdRaw", "signalCodeRaw"];
let channelDraft = null;
let channelRenderKey = "";
const channelMoves = new Map();

function removeChannelTransaction(change) {
  if (change.group !== "channel") return false;
  const move = [...channelMoves].find(([target, source]) => target === change.index || source === change.index);
  if (!move) return false;
  queuedChanges = queuedChanges.filter(item => item.group !== "channel" || !move.includes(item.index));
  channelMoves.delete(move[0]);
  return true;
}

function channelValues(channel) {
  return Object.fromEntries(channelFields.map(field => [field, field === "bandwidthRaw" ? Number(channel.bandwidth === "Wide") : field === "scanRaw" ? Number(channel.scan) : channel[field]]));
}
function channelRowChanges(values, original, number, state, schema) {
  if (!Number.isInteger(number) || number < 0 || number > 127) throw Error("Channel number must be between 0 and 127.");
  if (number !== original && state.channels.some(channel => channel.number === number)) throw Error("Channel number is already in use.");
  const backup = {format:"RadioRecorder radio backup", version:1, category:"channels", firmware:state.firmware.trim(),
    changes:channelFields.map(field => ({group:"channel", field, index:number, value:values[field]}))};
  const changes = radioBackupChanges(backup, state, schema);
  if (original !== null && original !== number) changes.push({group:"channel", field:"delete", index:original, value:1});
  return changes;
}
function channelIcon(symbol, title, action) {
  const button = document.createElement("button");
  button.type = "button"; button.className = "channel-icon"; button.textContent = symbol;
  button.title = title; button.setAttribute("aria-label", title); button.disabled = busy || !snapshot?.writeSupported;
  button.addEventListener("click", action);
  return button;
}
function channelError(error) { document.getElementById("channelError").textContent = error.message; }
function editChannelRow(channel, isNew = false) {
  if (busy || channelDraft || !snapshot?.writeSupported) return;
  const values = channelValues(channel);
  for (const change of queuedChanges.filter(item => item.group === "channel" && item.index === channel.number && channelFields.includes(item.field))) values[change.field] = change.value;
  channelDraft = {original:isNew ? null : channel.number, initialNumber:channel.number, number:channel.number, values, revision:editorRevision};
  document.getElementById("channelError").textContent = "";
  channelRenderKey = ""; renderChannels(snapshot);
}
function channelInput(field, value) {
  const options = field === "bandwidthRaw" ? ["Narrow", "Wide"] : field === "scanRaw" || field === "busyLockRaw" ? ["Off", "On"] : choices[field];
  const input = document.createElement(options || field.endsWith("ToneRaw") || field === "signalCodeRaw" ? "select" : "input");
  input.dataset.channelField = field; input.setAttribute("aria-label", fieldLabels[field] || "CH");
  if (input.tagName === "SELECT") {
    if (options) options.forEach((label, index) => addOption(input, index, label));
    else if (field === "signalCodeRaw") for (let index = 0; index < 15; index++) addOption(input, index, index + 1);
    else {
      addOption(input, 0, "Off");
      dtcs.forEach((code, index) => { addOption(input, index + 1, `D${String(code).padStart(3,"0")}N`); addOption(input, index + 106, `D${String(code).padStart(3,"0")}R`); });
      menuToneValues.forEach(tone => addOption(input, tone, `${tone / 10} Hz`));
      if (value === 65535) addOption(input, 65535, "Off");
    }
    if (![...input.options].some(option => option.value === String(value))) addOption(input, value, raw(value));
    input.value = String(value);
  } else {
    input.type = field === "name" ? "text" : "number";
    if (field === "name") { input.maxLength = 7; input.value = value.trimEnd(); }
    else {
      input.min = field === "number" ? "0" : "130";
      input.max = field === "number" ? "127" : "520";
      input.step = field === "number" ? "1" : "0.00001";
      input.value = value === null ? "" : field === "number" ? value : value / 1000000;
      input.required = field !== "txHz";
    }
  }
  input.addEventListener("input", () => {
    const value = field === "name" ? input.value : input.value === "" && field === "txHz" ? null : Number(input.value);
    if (field === "number") channelDraft.number = value;
    else channelDraft.values[field] = field === "rxHz" || field === "txHz" ? value === null ? null : Math.round(value * 1000000) : value;
  });
  return input;
}
function applyChannelDraft() {
  if (busy || !channelDraft || !snapshot) return;
  const row = document.querySelector("#channels .channel-editing");
  if ([...row.querySelectorAll("input,select")].some(input => !input.reportValidity())) return;
  try {
    if (channelDraft.revision !== editorRevision) throw Error("Radio state changed; edit the channel again.");
    const changes = channelRowChanges(channelDraft.values, channelDraft.original, channelDraft.number, snapshot, fieldSchema);
    if (channelDraft.number !== channelDraft.initialNumber && queuedChanges.some(item => item.group === "channel" && item.index === channelDraft.number)) throw Error("Channel number is already in use.");
    if (!changes.length) { channelDraft = null; channelRenderKey = ""; renderChannels(snapshot); return; }
    if (realtimeEnabled.checked) {
      if (!wiring.checked || queuedChanges.length || editor.hidden) throw Error("Confirm wiring and clear pending changes first.");
      channelDraft = null; startRealtimeWrite(changes); return;
    }
    const affected = new Set([channelDraft.original, channelDraft.initialNumber, channelDraft.number]);
    const next = queuedChanges.filter(item => item.group !== "channel" || !affected.has(item.index));
    if (next.length + changes.length > 2000) throw Error("At most 2000 changes may be staged.");
    queuedChanges = [...next, ...changes];
    if (channelDraft.original !== null && channelDraft.original !== channelDraft.number) channelMoves.set(channelDraft.number, channelDraft.original);
    if (channelMoves.has(channelDraft.initialNumber) && channelDraft.initialNumber !== channelDraft.number) {
      channelMoves.set(channelDraft.number, channelMoves.get(channelDraft.initialNumber)); channelMoves.delete(channelDraft.initialNumber);
    }
    channelDraft = null; renderQueued();
    channelRenderKey = ""; renderChannels(snapshot);
  } catch (error) { channelError(error); }
}
function renderChannels(state) {
  const key = JSON.stringify([state.revision, queuedChanges, Boolean(channelDraft), realtimeResult]);
  const available = !busy && state.writeSupported && fieldSchema.length > 0;
  document.getElementById("addChannel").disabled = !available || Boolean(channelDraft) || state.channels.length >= 128;
  if (channelRenderKey === key) {
    for (const input of document.querySelectorAll("#channels input,#channels select,#channels button")) input.disabled = !available;
    return;
  }
  channelRenderKey = key;
  if (channelDraft && channelDraft.revision !== state.revision) { channelDraft = null; channelError(Error("Radio state changed; edit the channel again.")); }
  const channels = document.getElementById("channels"); channels.replaceChildren();
  const rows = state.channels.slice();
  for (const change of queuedChanges.filter(item => item.group === "channel" && item.field === "create")) if (!rows.some(channel => channel.number === change.index)) {
    rows.push({number:change.index, name:"", rxHz:145500000, txHz:null, rxToneRaw:0, txToneRaw:0, bandwidth:"Narrow", powerRaw:1, scan:true, busyLockRaw:0, pttIdRaw:0, signalCodeRaw:0});
  }
  if (channelDraft?.original === null && !rows.some(channel => channel.number === channelDraft.number)) rows.push({number:channelDraft.number});
  rows.sort((first, second) => first.number - second.number);
  document.getElementById("count").textContent = `(${state.channels.length}/128)`;
  for (const channel of rows) {
    const editing = channelDraft && (channelDraft.original === channel.number || channelDraft.original === null && channelDraft.number === channel.number);
    const row = document.createElement("tr"); row.dataset.channel = channel.number;
    const actions = document.createElement("td"); actions.className = "channel-actions";
    row.append(actions);
    if (editing) {
      row.className = "channel-editing";
      actions.append(channelIcon("\u2713", "Apply channel", applyChannelDraft), channelIcon("\u00d7", "Cancel channel edit", () => { channelDraft = null; channelRenderKey = ""; renderChannels(state); }));
      for (const field of ["number", ...channelFields]) { const cell = document.createElement("td"); cell.append(channelInput(field, field === "number" ? channelDraft.number : channelDraft.values[field])); row.append(cell); }
    } else {
      const deleted = queuedChanges.some(item => item.group === "channel" && item.index === channel.number && item.field === "delete");
      row.classList.toggle("channel-deleted", deleted);
      if (!deleted) actions.append(channelIcon("\u270e", "Edit channel", () => editChannelRow(channel, !state.channels.some(item => item.number === channel.number))));
      const values = channelValues(channel);
      for (const change of queuedChanges.filter(item => item.group === "channel" && item.index === channel.number && channelFields.includes(item.field))) values[change.field] = change.value;
      const display = [channel.number, values.name, mhz(values.rxHz), values.txHz === null ? "TX OFF" : mhz(values.txHz), tone(values.rxToneRaw), tone(values.txToneRaw), values.bandwidthRaw ? "Wide" : "Narrow", power(values.powerRaw), onOff(values.scanRaw), onOff(values.busyLockRaw), pttId(values.pttIdRaw), values.signalCodeRaw + 1];
      for (const value of display) { const cell = document.createElement("td"); cell.textContent = value; row.append(cell); }
    }
    const pending = document.createElement("td"); row.append(pending); channels.append(row);
    if (realtimeResult?.group === "channel" && realtimeResult.index === channel.number) {
      actions.append(Object.assign(document.createElement("span"), {className:`setting-result ${realtimeResult.success ? "success" : "failure"}`, textContent:realtimeResult.success ? "\u2713" : "\u00d7", title:realtimeResult.success ? "Changed blocks verified" : "Write not verified; read the radio again"}));
    }
    if (!available) for (const input of row.querySelectorAll("input,select,button")) input.disabled = true;
  }
  renderChannelChanges();
}
function setChannelsBusy(disabled) {
  document.getElementById("addChannel").disabled = disabled || Boolean(channelDraft);
  for (const input of document.querySelectorAll("#channels input,#channels select,#channels button")) input.disabled = disabled;
}
document.getElementById("addChannel").addEventListener("click", () => {
  if (!snapshot) return;
  const used = new Set([...snapshot.channels.map(channel => channel.number), ...queuedChanges.filter(change => change.group === "channel").map(change => change.index)]);
  const number = Array.from({length:128}, (_, index) => index).find(index => !used.has(index));
  if (number === undefined) { channelError(Error("No free channel slots.")); return; }
  editChannelRow({number, name:"", rxHz:145500000, txHz:null, rxToneRaw:0, txToneRaw:0, bandwidth:"Narrow", powerRaw:1, scan:true, busyLockRaw:0, pttIdRaw:0, signalCodeRaw:0}, true);
  document.querySelector("#channels .channel-editing")?.scrollIntoView({block:"nearest"});
});