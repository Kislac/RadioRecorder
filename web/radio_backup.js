const radioBackupFolder = "/radio-backups";

function radioBackupFilename(name, now = new Date()) {
  name = name.trim();
  if (!name) {
    const pad = (value, length = 2) => String(value).padStart(length, "0");
    name = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}_${pad(now.getHours())}-${pad(now.getMinutes())}-${pad(now.getSeconds())}-${pad(now.getMilliseconds(), 3)}`;
  }
  if (name.length > 60 || /[\x00-\x1f\x7f\\/:*?"<>|]/.test(name) || /[. ]$/.test(name) ||
      name === "." || name === ".." || /^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(name) || /^\.rr-/i.test(name)) throw Error("Invalid backup name.");
  return /\.json$/i.test(name) ? name : name + ".json";
}

function backupValue(state, group, field, index) {
  const source = group === "channel" ? state.channels.find(channel => channel.number === index) : state[group];
  if (!source) return undefined;
  if (group === "channel" && field === "bandwidthRaw") return source.bandwidth === "Wide" ? 1 : source.bandwidth === "Narrow" ? 0 : undefined;
  if (group === "channel" && field === "scanRaw") return typeof source.scan === "boolean" ? Number(source.scan) : undefined;
  if (group === "channel" && field === "name" && typeof source.name === "string") return source.name.trimEnd();
  return source[field];
}

function radioBackupData(state, category, schema) {
  if (!state || !Array.isArray(state.channels) || !["settings", "channels", "both"].includes(category)) throw Error("No complete radio snapshot available.");
  const changes = [];
  for (const field of schema) {
    const groups = field.group === "vfo" ? ["vfoA", "vfoB"] : [field.group];
    for (const group of groups) {
      if ((group === "channel") !== (category === "channels") && category !== "both") continue;
      const indices = group === "channel" ? state.channels.map(channel => channel.number) : [undefined];
      for (const index of indices) {
        const value = backupValue(state, group, field.field, index);
        if (value === undefined) throw Error("Radio snapshot is missing a writable value.");
        const change = {group, field:field.field, value};
        if (index !== undefined) change.index = index;
        changes.push(change);
      }
    }
  }
  return {format:"RadioRecorder radio backup", version:1, category, firmware:state.firmware.trim(), changes};
}

function radioBackupChanges(backup, state, schema) {
  if (!backup || backup.format !== "RadioRecorder radio backup" || backup.version !== 1 ||
      !["settings", "channels", "both"].includes(backup.category) || !Array.isArray(backup.changes) ||
      backup.changes.length > 2000 || backup.firmware !== state.firmware.trim()) throw Error("Invalid or incompatible radio backup.");
  const seen = new Set(), changes = [];
  for (const item of backup.changes) {
    if (!item || typeof item !== "object" || Array.isArray(item)) throw Error("Invalid radio backup value.");
    const group = item.group, field = item.field;
    if (!["settings", "vfoA", "vfoB", "channel", "dtmf"].includes(group)) throw Error("Invalid radio backup group.");
    if ((group === "channel" && backup.category === "settings") || (group !== "channel" && backup.category === "channels")) throw Error("Invalid radio backup category.");
    const definition = schema.find(entry => entry.group === (group === "vfoA" || group === "vfoB" ? "vfo" : group) && entry.field === field);
    const expectedKeys = group === "channel" ? ["group", "field", "value", "index"] : ["group", "field", "value"];
    if (!definition || Object.keys(item).length !== expectedKeys.length || !expectedKeys.every(key => Object.hasOwn(item, key)) ||
        (group === "channel" && (!Number.isInteger(item.index) || !state.channels.some(channel => channel.number === item.index)))) throw Error("Backup contains an unsupported or missing channel or field.");
    const key = `${group}:${item.index ?? ""}:${field}`;
    if (seen.has(key)) throw Error("Backup contains duplicate fields.");
    seen.add(key);
    const value = item.value;
    if (definition.kind === "text") {
      const alphabet = group === "channel" ? /^[A-Z0-9 !@#$%^&*()+\-=\[\]:";'<>?,./]*$/ : field === "aniCode" ? /^[0-9]*$/ : /^[0-9 *#ABCD]*$/;
      if (typeof value !== "string" || value.length > definition.max || !alphabet.test(value)) throw Error("Invalid radio backup value.");
    } else if (value === null && group === "channel" && field === "txHz") {
    } else if (!Number.isInteger(value) || value < 0 || value > definition.max) throw Error("Invalid radio backup value.");
    else if (definition.kind === "frequency" && (field === "offsetHz" ? value % 1000 !== 0 : value % 10 !== 0 || !((value >= 130000000 && value <= 176000000) || (value >= 400000000 && value <= 520000000)))) throw Error("Invalid radio backup value.");
    else if (definition.kind === "tone" && !(value <= 210 || value === 65535 || menuToneValues.includes(value))) throw Error("Invalid radio backup value.");
    const comparableValue = group === "channel" && field === "name" ? value.trimEnd() : value;
    if (backupValue(state, group, field, item.index) !== comparableValue) changes.push(item);
  }
  return changes;
}

let radioBackupBusy = false;
let pendingRadioBackup = null;
let radioBackupAction = "load";

async function radioBackupRequest(path, body) {
  const options = body === undefined ? {cache:"no-store"} : {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)};
  const response = await fetch(path, {...options, signal:AbortSignal.timeout(15000)});
  if (!response.ok) throw Error(await response.text());
  return response.json();
}

async function refreshRadioBackups() {
  const select = document.getElementById("radioBackupFile");
  const previous = select.value;
  select.replaceChildren();
  let after = "", revision = "";
  do {
    const query = new URLSearchParams({dir:radioBackupFolder, sort:"date", order:"desc", after, revision});
    const response = await fetch("/api/files?" + query, {cache:"no-store", signal:AbortSignal.timeout(15000)});
    if (response.status === 404) break;
    if (!response.ok) throw Error(await response.text());
    const page = await response.json();
    for (const item of page.items) if (!item.directory && /\.json$/i.test(item.name)) addOption(select, item.path, item.name);
    after = page.next || "";
    revision = page.revision;
  } while (after);
  if ([...select.options].some(option => option.value === previous)) select.value = previous;
  document.getElementById("radioBackupLoad").disabled = radioBackupBusy || !select.value;
}

async function uploadRadioBackup(data, name) {
  const filename = radioBackupFilename(name);
  const directory = await fetch("/api/files?" + new URLSearchParams({dir:radioBackupFolder, sort:"name", order:"asc"}), {cache:"no-store", signal:AbortSignal.timeout(15000)});
  if (directory.status === 404) await radioBackupRequest("/api/files/mkdir", {path:radioBackupFolder});
  else if (!directory.ok) throw Error(await directory.text());
  const payload = new Blob([JSON.stringify(data)], {type:"application/json"});
  let job = await radioBackupRequest("/api/files/jobs", {action:"upload", destination:`${radioBackupFolder}/${filename}`, bytes:payload.size});
  let transfer = null, transferError = null;
  const started = Date.now();
  try {
    while (!["complete", "failed", "cancelled"].includes(job.state)) {
      if (Date.now() - started > 60000) throw Error("Backup upload timed out.");
      if (job.state === "ready" && !transfer) {
        const url = job.transferPort ? `http://${location.hostname}:${job.transferPort}/upload?id=${job.id}` : `/transfer/upload?id=${job.id}`;
        transfer = fetch(url, {method:"PUT", headers:{"Content-Type":"application/octet-stream"}, body:payload, signal:AbortSignal.timeout(60000)}).then(response => {
          if (!response.ok) throw Error("Backup upload failed.");
        }).catch(error => { transferError = error; });
      }
      if (transferError) throw transferError;
      await new Promise(resolve => setTimeout(resolve, 300));
      job = await radioBackupRequest("/api/files/jobs/status?id=" + job.id);
    }
    if (transfer) await transfer;
    if (transferError) throw transferError;
    if (job.state !== "complete") throw Error(job.error || "Backup upload failed.");
    return filename;
  } catch (error) {
    await radioBackupRequest("/api/files/jobs/cancel?id=" + job.id, {}).catch(() => {});
    throw error;
  }
}

function renderChannelChanges() {
  for (const row of document.querySelectorAll("#channels tr[data-channel]")) {
    const changes = queuedChanges.filter(change => change.group === "channel" && change.index === Number(row.dataset.channel));
    row.lastElementChild.textContent = changes.map(change => {
      const label = fieldLabels[change.field] || change.field;
      return `${window.RR_I18N ? window.RR_I18N.translate(label) : label}: ${formatQueuedValue(change)}`;
    }).join(" · ");
  }
}

function stageRadioBackup(backup) {
  if (queuedChanges.length) throw Error("Discard or write pending changes before loading a backup.");
  if (!snapshot || !snapshot.writeSupported || !fieldSchema.length) throw Error("Read a supported radio first.");
  const changes = radioBackupChanges(backup, snapshot, fieldSchema);
  realtimeEnabled.checked = false;
  document.getElementById("realtimeWarning").hidden = true;
  queuedChanges = changes;
  editError.textContent = "";
  renderQueued();
  document.getElementById("radioBackupWarning").hidden = backup.preset !== "PMR446" || !changes.length;
  document.getElementById("radioBackupStatus").textContent = changes.length ? `Loaded ${changes.length} pending changes.` : "Backup matches the radio; no changes needed.";
}

function radioBackupUpdate(state) {
  if (typeof document === "undefined") return;
  if (pendingRadioBackup && state.state === "error") {
    pendingRadioBackup = null;
    document.getElementById("radioBackupStatus").textContent = "Radio read failed; backup was not loaded.";
  } else if (pendingRadioBackup && state.state === "done" && snapshot && fieldSchema.length) {
    const backup = pendingRadioBackup;
    pendingRadioBackup = null;
    try { stageRadioBackup(backup); } catch (error) { document.getElementById("radioBackupStatus").textContent = error.message; }
  }
  const working = radioBackupBusy || Boolean(pendingRadioBackup);
  document.getElementById("radioBackupProgress").hidden = !working;
  document.getElementById("radioBackupProgressText").textContent = radioBackupAction === "save" ? "Saving backup..." : "Loading backup...";
  document.getElementById("radioBackupSave").disabled = working || busy || !snapshot || !fieldSchema.length;
  document.getElementById("radioBackupLoad").disabled = working || busy || !document.getElementById("radioBackupFile").value;
  document.getElementById("radioBackupRefresh").disabled = working || busy;
}

if (typeof document !== "undefined") {
  const backupStatus = document.getElementById("radioBackupStatus");
  document.getElementById("radioBackupRefresh").addEventListener("click", () => refreshRadioBackups().catch(error => { backupStatus.textContent = error.message; }));
  document.getElementById("radioBackupFile").addEventListener("change", () => radioBackupUpdate({}));
  document.getElementById("radioBackupSave").addEventListener("click", async () => {
    if (radioBackupBusy || !snapshot || busy) return;
    radioBackupAction = "save";
    radioBackupBusy = true;
    backupStatus.textContent = "";
    radioBackupUpdate({});
    try {
      const category = document.getElementById("radioBackupCategory").value;
      const backup = radioBackupData(snapshot, category, fieldSchema);
      radioBackupChanges(backup, snapshot, fieldSchema);
      const filename = await uploadRadioBackup(backup, document.getElementById("radioBackupName").value);
      await refreshRadioBackups();
      document.getElementById("radioBackupFile").value = `${radioBackupFolder}/${filename}`;
      backupStatus.textContent = "Backup saved to SD.";
    } catch (error) { backupStatus.textContent = error.message; }
    finally { radioBackupBusy = false; radioBackupUpdate({}); }
  });
  document.getElementById("radioBackupLoad").addEventListener("click", async () => {
    if (radioBackupBusy || busy) return;
    if (!wiring.checked) { backupStatus.textContent = "Confirm radio wiring before loading."; return; }
    if (queuedChanges.length) { backupStatus.textContent = "Discard or write pending changes before loading a backup."; return; }
    radioBackupAction = "load";
    radioBackupBusy = true;
    backupStatus.textContent = "";
    radioBackupUpdate({});
    try {
      const response = await fetch("/file?" + new URLSearchParams({path:document.getElementById("radioBackupFile").value}), {cache:"no-store", signal:AbortSignal.timeout(15000)});
      if (!response.ok) throw Error(await response.text());
      const text = await response.text();
      if (text.length > 262144) throw Error("Radio backup is too large.");
      const backup = JSON.parse(text);
      if (snapshot && snapshot.state === "done") stageRadioBackup(backup);
      else { pendingRadioBackup = backup; backupStatus.textContent = "Reading radio before loading backup..."; readRadio.click(); }
    } catch (error) { backupStatus.textContent = error.message; }
    finally { radioBackupBusy = false; radioBackupUpdate({}); }
  });
  refreshRadioBackups().catch(error => { backupStatus.textContent = error.message; });
}