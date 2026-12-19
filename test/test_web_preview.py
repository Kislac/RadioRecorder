import http.client
import base64
import io
import json
from html.parser import HTMLParser
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import zipfile
from unittest.mock import patch
from urllib.parse import urlencode
from xml.etree import ElementTree

from scripts.preview_web import PreviewDevice, PreviewServer
from scripts.web_assets import AssetReferences, PAGES, WEB_ROOT, generate_header, render_page


class WebAssetTests(unittest.TestCase):
    def test_home_requests_do_not_accumulate_while_previous_response_is_pending(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for request backpressure regression")
        script = r"""
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/index.js','utf8');
const pending=[],nodes=new Map();let calls=0;
const context=vm.createContext({lastArchiveFetch:0,stateEl:{},recordAction:{},AbortSignal,
document:{querySelector(id){if(!nodes.has(id))nodes.set(id,{});return nodes.get(id)}},
fetch(){calls++;return new Promise(resolve=>pending.push(resolve))}});
vm.runInContext(source.slice(source.indexOf('let archiveRequestInFlight'),source.indexOf('lowpassToggle.addEventListener')),context);
const run=code=>vm.runInContext(code,context);
(async()=>{
const archive=run('refreshArchive()');await run('refreshArchive()');assert.equal(calls,1);
pending[0]({ok:false});await archive;
assert.equal(run('archiveRequestInFlight'),false);assert.ok(context.lastArchiveFetch>0);
const status=run('refresh()');await run('refresh()');assert.equal(calls,2);
pending[1]({ok:false});await status;assert.equal(run('statusRequestInFlight'),false);
const retry=run('refresh()');assert.equal(calls,3);pending[2]({ok:false});await retry;
assert.equal(run('statusRequestInFlight'),false);
const list=nodes.get('#recentRecordings');list.childElementCount=1;list.textContent='KEEP';
const scanning=run('refreshArchive()');pending[3]({ok:true,status:202,json:async()=>({files:[],scanning:true})});await scanning;
assert.equal(list.textContent,'KEEP');assert.ok(context.lastArchiveFetch<Date.now()-13000);
list.childElementCount=0;list.textContent='';
const firstScan=run('refreshArchive()');pending[4]({ok:true,status:202,json:async()=>({files:[],scanning:true})});await firstScan;
assert.equal(list.textContent,'Scanning recordings...');
})().catch(error=>{console.error(error);process.exitCode=1});
"""
        result = subprocess.run([node, "-"], input=script, cwd=WEB_ROOT.parent, capture_output=True,
                                text=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_http_freeze_trace_preserves_watchdog_and_traces_home_requests(self):
        source = (WEB_ROOT.parent / "src" / "web_server.cpp").read_text(encoding="utf-8")
        trace = source.split("class HttpRequestTrace {", 1)[1].split("bool webReady()", 1)[0]
        for marker in ("HTTP BEGIN", "HTTP END", "HTTP PAGE", "elapsedMs=", "taskWdtSubscribed=",
                       "heap_caps_get_largest_free_block", "esp_task_wdt_status(nullptr)"):
            self.assertIn(marker, trace)
        self.assertNotIn("watchdogResetCurrentTask", trace)
        self.assertNotIn("esp_task_wdt_reset", trace)
        for handler in ("sendStatus", "sendRecordings", "sendFiles"):
            self.assertIn("void " + handler + "() {\n  HttpRequestTrace trace;", source)
        for page in ("kPage", "kRadioPage", "kFilesPage", "kSettingsPage", "kTestPage", "kDacTestPage", "kAutomaticReplayPage"):
            self.assertIn("sendTracedPage(" + page + ");", source)
        main = (WEB_ROOT.parent / "src" / "main.cpp").read_text(encoding="utf-8")
        self.assertIn("esp_reset_reason()", main)
        handler = source.split("void sendRecordings() {", 1)[1].split("bool safeSdPath", 1)[0]
        self.assertNotIn("visitRecordings(", handler)
        self.assertNotIn(".step(", handler)
        self.assertIn("server.send(available ? 200 : 202", handler)
        self.assertIn("pollRecordingPages();", source)

    def test_radio_write_and_discard_use_app_confirmation(self):
        document = (WEB_ROOT / "radio.html").read_text(encoding="utf-8")
        script = (WEB_ROOT / "radio_edit.js").read_text(encoding="utf-8")
        self.assertIn('<dialog id="radioConfirmDialog"', document)
        self.assertIn('class="radio-commit-actions"', document)
        self.assertNotIn('id="writeConfirm"', document)
        self.assertNotIn('confirm(', script)
        self.assertIn('radioConfirmDialog.showModal()', script)
        self.assertIn('confirmation.changes !== JSON.stringify(queuedChanges)', script)
        self.assertIn('confirmation.revision !== editorRevision', script)

    def test_radio_save_scope_uses_dialog_and_channel_editor_keeps_fixed_tracks(self):
        document = (WEB_ROOT / "radio.html").read_text(encoding="utf-8")
        css = (WEB_ROOT / "radio.css").read_text(encoding="utf-8")
        self.assertIn('<dialog id="radioSaveDialog"', document)
        self.assertNotIn('id="radioBackupCategory"', document)
        self.assertEqual(document.count('name="radioSaveCategory"'), 3)
        self.assertGreater(document.index('id="radioBackupName"'), document.index('id="radioSaveDialog"'))
        self.assertIn('.channels-table { table-layout:fixed; min-width:1040px; }', css)
        self.assertIn('width:100%; min-width:0; max-width:100%; height:36px;', css)
        self.assertNotIn('width:120px; min-width:110px;', css)
        self.assertIn('.channels-table td:last-child { white-space:normal; overflow-wrap:anywhere; }', css)
        self.assertIn('inset:auto auto calc(16px + env(safe-area-inset-bottom, 0px)) 50%; transform:translateX(-50%);', css)
        self.assertIn('.radio-toast[data-kind="success"]', css)
        self.assertIn('bottom:calc(112px + env(safe-area-inset-bottom, 0px));', css)

    def test_radio_warning_defines_high_contrast_foreground(self):
        css = (WEB_ROOT / "radio.css").read_text(encoding="utf-8")
        self.assertIn("background: #fff3e8; color: #382015;", css)

    def test_radio_settings_use_one_editable_table(self):
        document = (WEB_ROOT / "radio.html").read_text(encoding="utf-8")
        script = (WEB_ROOT / "radio_table.js").read_text(encoding="utf-8")
        css = (WEB_ROOT / "radio.css").read_text(encoding="utf-8")
        self.assertIn('id="settingsTable"', document)
        self.assertNotIn('id="vfos"', document)
        self.assertIn('id="checkRadio"', document)
        self.assertIn('queueMenuChange({group, field, value})', script)
        self.assertIn('clearMenuChange(group, field)', script)
        self.assertNotIn('.setting-current, .setting-edit { display: grid', css)

    def test_radio_uses_separate_max98357a_i2s_pins_and_16_bit_frames(self):
        source = (WEB_ROOT.parent / "src" / "playback.cpp").read_text(encoding="utf-8")
        for gpio in ("kRadioBclkGpio = GPIO_NUM_18", "kRadioLrcGpio = GPIO_NUM_13",
                     "kRadioDataGpio = GPIO_NUM_15"):
            self.assertTrue(gpio in source, gpio)
        self.assertIn("config.gpio_cfg.bclk = kRadioBclkGpio", source)
        self.assertIn("config.gpio_cfg.ws = kRadioLrcGpio", source)
        self.assertIn("config.gpio_cfg.dout = kRadioDataGpio", source)
        self.assertNotIn("kDacBclkGpio", source)
        self.assertIn("kSpeakerBclkGpio = GPIO_NUM_42", source)
        self.assertIn("kSpeakerDataGpio = GPIO_NUM_11", source)
        radio_wav = source.split("bool radio = playbackTarget == PlaybackTarget::radio;", 1)[1]
        self.assertIn("I2S_STD_CLK_DEFAULT_CONFIG(44100)", radio_wav)
        self.assertIn("I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO)", radio_wav)
        self.assertIn("radioOutput[index * 4 + 3] = sample", radio_wav)
        self.assertLess(radio_wav.index("startDacOutput(outputHandle, dacConfig)"),
                radio_wav.index("startRadioSegment(keyedAt, releasedAt)"))

    def test_playback_ptt_cannot_be_released_by_manual_test(self):
        source = (WEB_ROOT.parent / "src" / "ptt_test.cpp").read_text(encoding="utf-8")
        self.assertIn('enum class PttOwner { none, test, playback }', source)
        self.assertIn('owner == PttOwner::test', source.split('void stopPttTest()', 1)[1].split('void pollPttTest()', 1)[0])
        self.assertIn('owner != PttOwner::none', source.split('bool startPttTest()', 1)[1])
        self.assertIn('owner != PttOwner::none', source.split('bool latchPttTest()', 1)[1])
        self.assertIn('owner == PttOwner::playback', source.split('void releasePlaybackPtt()', 1)[1])
        self.assertIn('esp_timer_start_once(playbackTimer', source)
        self.assertIn('timerArgs.name = "ptt-playback"', source)

    def test_dac_tone_keys_only_after_dac_is_ready_and_rekeys_before_tot(self):
        source = (WEB_ROOT.parent / "src" / "playback.cpp").read_text(encoding="utf-8")
        tone = source.split('static void playDacTone()', 1)[1].split('static void speakerLoop(', 1)[0]
        self.assertLess(tone.index('startDacOutput(outputHandle, config)'), tone.index('startRadioSegment(keyedAt, releasedAt)'))
        self.assertLess(tone.index('startRadioSegment(keyedAt, releasedAt)'), tone.index('i2s_channel_write(outputHandle'))
        self.assertIn('stopRadioSegment(outputHandle, true)', tone)
        self.assertIn('stopRadioSegment(outputHandle, enabled', tone)
        self.assertIn('(playbackRadioTotSeconds() - 1) * 1000UL - kRadioDrainReserveMs', tone)

    def test_radio_tot_is_validated_and_persisted_in_global_settings(self):
        playback = (WEB_ROOT.parent / "src" / "playback.cpp").read_text(encoding="utf-8")
        server = (WEB_ROOT.parent / "src" / "web_server.cpp").read_text(encoding="utf-8")
        self.assertIn('getUShort(kRadioTotKey, 60)', playback)
        self.assertIn('putUShort(kRadioTotKey, seconds)', playback)
        self.assertIn('totSeconds < 10 || totSeconds > 600', server)
        self.assertIn('playbackSetRadioTotSeconds(totSeconds)', server)
        self.assertIn('\\"radioTotSeconds\\":', server)
        self.assertIn('Radio DAC drain failed', playback)

    def test_device_playback_request_precedes_waveform_loading(self):
        script = (WEB_ROOT / "files.js").read_text(encoding="utf-8")
        branch = script.split('if (target === "browser") {', 1)[1].split('dialogVolume.addEventListener', 1)[0]
        self.assertLess(branch.index('playOnEsp(item.path, target)'),
                        branch.index('loadWaveform(item, target, session);', branch.index('} else {')))
        server = (WEB_ROOT.parent / "src/web_server.cpp").read_text(encoding="utf-8")
        waveform = server.split('void sendPlaybackWaveform()', 1)[1].split('void initWeb()', 1)[0]
        self.assertNotIn('playbackGetState() != PlaybackState::idle', waveform)

    def test_radio_wav_prepares_pcm_before_ptt_and_releases_on_pause_seek_tot(self):
        source = (WEB_ROOT.parent / "src" / "playback.cpp").read_text(encoding="utf-8")
        wav = source.split('static void speakerLoop(', 1)[1].split('static bool initSpeaker()', 1)[0]
        self.assertLess(wav.index('prepared = file.read(input'), wav.index('startRadioSegment(keyedAt, releasedAt)'))
        self.assertLess(wav.index('startRadioSegment(keyedAt, releasedAt)'), wav.index('i2s_channel_write(outputHandle'))
        self.assertIn('playbackPaused.load() ||', wav)
        self.assertIn('stopRadioSegment(outputHandle, true)', wav)
        self.assertIn('stopRadioSegment(outputHandle, false)', wav)
        self.assertIn('remaining -= count;', wav)
        self.assertIn('if (radio && !playbackPttActive())', wav)

    def test_phone_clock_script_runs_on_each_page_and_sends_utc(self):
        for page in PAGES:
            document = render_page(page)
            self.assertIn('"/api/time/auto?"', document)
            self.assertIn('Math.floor(Date.now() / 1000)', document)
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for browser clock sync regression")
        source = (WEB_ROOT / "clock_sync.js").read_text(encoding="utf-8")
        script = """
const assert = require('node:assert/strict');
let now = 1793690000000, callback;
const Date = {now: () => now};
const document = {visibilityState: 'visible', addEventListener: () => {}};
const sent = [];
const fetch = (url, options) => {sent.push([url, options.method]); return Promise.resolve();};
const setInterval = action => {callback = action;};
""" + source + """
assert.deepEqual(sent, [['/api/time/auto?epoch=1793690000', 'POST']]);
now += 300000;
callback();
assert.deepEqual(sent[1], ['/api/time/auto?epoch=1793690300', 'POST']);
document.visibilityState = 'hidden';
callback();
assert.equal(sent.length, 2);
"""
        result = subprocess.run([node, "-"], input=script, text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_real_home_exposes_recording_mode_and_source_choices(self):
        page = (Path(__file__).resolve().parents[1] / "web" / "index.html").read_text(encoding="utf-8")
        for name, value in (("recordMode", "manual"), ("recordMode", "auto"), ("recordSource", "radio"), ("recordSource", "microphone")):
            self.assertIn(f'name="{name}" value="{value}"', page)
        self.assertNotIn('id="toggle"', page)
        self.assertNotIn('id="micToggle"', page)
        self.assertIn('id="recordAction" type="button" disabled', page)
        self.assertIn('data-source="radio"', page)
        self.assertIn('data-source="microphone" hidden', page)
        self.assertNotIn('class="current-level"', page)
        script = (WEB_ROOT / "index.js").read_text(encoding="utf-8")
        self.assertIn('recordAction.addEventListener("click"', script)
        self.assertIn('recordActionPending = true', script)
        self.assertIn('await fetch(url, { method: "POST" })', script)
        self.assertIn('renderRecordAction(data)', script)
        self.assertIn('peak: null', script)
        self.assertIn('(seconds - 30) + "s"', script)
        self.assertIn('drawSignal();\nrefresh();', script)
        self.assertIn('else drawSignal(micSignalChart, micSignalHistory, 32768);', script)
        self.assertNotIn('home-spectrum-bands', (WEB_ROOT / "station.css").read_text(encoding="utf-8"))
        self.assertIn('signalPlot.hidden = false', script)
        self.assertIn('micSignalPlot.hidden = false', script)
        self.assertNotIn('id="speakerStop"', page)
        self.assertIn('id="speakerStop"', (WEB_ROOT / "files.html").read_text(encoding="utf-8"))
        files = (WEB_ROOT / "files.html").read_text(encoding="utf-8")
        actions = (WEB_ROOT / "file_actions.js").read_text(encoding="utf-8")
        self.assertIn('id="playbackDialog"', files)
        self.assertIn('id="playbackSeek" type="range"', files)
        self.assertIn('id="playbackPause"', files)
        self.assertIn('id="playbackVolume"', files)
        self.assertIn('<section class="player-controls"><h2>Volume</h2>', files)
        self.assertIn('openPlayback(item, "browser")', actions)
        self.assertIn('openPlayback(item, "speaker")', actions)
        self.assertIn('openPlayback(item, "radio")', actions)
        self.assertNotIn('name.append(audio)', actions)
        playback = (WEB_ROOT / "files.js").read_text(encoding="utf-8")
        self.assertIn('fetch("/api/play/waveform?path="', playback)
        self.assertIn('"/api/play/seek?offset="', playback)
        self.assertIn('"/api/play/pause?paused="', playback)
        styles = (WEB_ROOT / "station.css").read_text(encoding="utf-8")
        self.assertIn('.home-network > span > span { grid-template-columns:25px minmax(0,1fr); text-align:right; }', styles)
        self.assertNotIn('id="liveToggle"', page)
        hardware = (WEB_ROOT / "test.html").read_text(encoding="utf-8")
        self.assertIn('id="liveToggle"', hardware)
        self.assertIn('src="/live_audio.js"', hardware)
        live_script = (WEB_ROOT / "live_audio.js").read_text(encoding="utf-8")
        self.assertIn('new WebSocket(', live_script)
        self.assertIn('addEventListener("pagehide", stopLive)', live_script)
        self.assertIn('!data.liveReady || data.playback !== "idle"', live_script)
        self.assertIn('data.automatic?.microphone?.armed', live_script)
        self.assertIn('href="/station.css"', page)
        self.assertIn('background:#071b1ded', render_page("index"))
        self.assertIn('src="data:image/svg+xml;base64,', render_page("index"))
        self.assertEqual((Path(__file__).resolve().parents[1] / "web" / "logo.svg").read_bytes(), (Path(__file__).resolve().parents[1] / "docs" / "web-concepts" / "radio-logo-instrument.svg").read_bytes())

    def test_recording_home_has_live_archive_and_system_readout(self):
        page = (WEB_ROOT / "index.html").read_text(encoding="utf-8")
        script = (WEB_ROOT / "index.js").read_text(encoding="utf-8")
        for heading in ("01 / RECORDING", "02 / AUTOMATIC RULES", "03 / ARCHIVE"):
            self.assertIn(heading, page)
        self.assertLess(page.index("01 / RECORDING"), page.index("02 / AUTOMATIC RULES"))
        self.assertLess(page.index("02 / AUTOMATIC RULES"), page.index("03 / ARCHIVE"))
        for element_id in ("recentRecordings", "homeRtc", "homeAp", "homeSta", "homeStorage"):
            self.assertIn(f'id="{element_id}"', page)
        self.assertIn('fetch("/api/recordings?offset=0"', script)
        self.assertNotIn('fetch("/api/files?dir=%2F"', script)
        self.assertIn('recordingsResponse.status === 202', script)
        self.assertIn('data.state === "idle" && data.ready && !data.fileBusy', script)
        self.assertIn('recordings.files.slice(0, 3)', script)
        self.assertIn('label.textContent = file.name', script)

    def test_idle_recorder_does_not_disable_manual_recording_after_stop(self):
        recorder = (WEB_ROOT.parent / "src" / "recorder.cpp").read_text(encoding="utf-8")
        script = (WEB_ROOT / "index.js").read_text(encoding="utf-8")
        self.assertIn('return captureState.load() != CaptureState::idle && stopRequested.load()', recorder)
        self.assertIn('(busy && data.stopping)', script)

    def test_idle_monitor_and_network_have_distinct_real_data_states(self):
        page = (WEB_ROOT / "index.html").read_text(encoding="utf-8")
        script = (WEB_ROOT / "index.js").read_text(encoding="utf-8")
        firmware = (WEB_ROOT.parent / "src" / "wifi_manager.cpp").read_text(encoding="utf-8")
        self.assertIn('id="signalPlot"><canvas', page)
        self.assertIn('id="micSignalPlot"><canvas', page)
        self.assertNotIn('home-spectrum', page)
        self.assertNotIn('/api/spectrum', script)
        self.assertIn('drawSignal(micSignalChart, micSignalHistory, 32768)', script)
        self.assertIn('source === "radio" ? "RADIO / SIGNAL MONITOR" : "MICROPHONE / SIGNAL MONITOR"', script)
        self.assertIn('id="autoRadioStatus" role="status" hidden', page)
        self.assertIn('id="autoMicTime" hidden', page)
        self.assertNotIn('<footer>ESP32-S3 / microSD</footer>', page)
        for field in ("apSsid", "apIp", "staSsid", "staIp"):
            self.assertIn(f'cJSON_AddStringToObject(root, "{field}"', firmware)
            self.assertIn(f'data.wifi.{field}', script)
        device = PreviewDevice("ready")
        self.assertEqual((device.wifi["apSsid"], device.wifi["apIp"]), ("RadioRecorder", "192.168.4.1"))
        device.pending_network = (0, "Home WiFi", True)
        device.tick()
        self.assertEqual((device.wifi["staSsid"], device.wifi["staIp"]), ("Home WiFi", "192.168.1.80"))
        self.assertEqual(device.wifi["apIp"], "192.168.4.1")

    def test_spectrum_uses_active_source_pcm_and_rejects_idle_samples(self):
        device = PreviewDevice("ready")
        self.assertEqual(device.api("GET", "/api/spectrum", {"source": "microphone"})[0], 204)
        self.assertEqual(device.api("GET", "/api/spectrum", {"source": "other"})[0], 400)
        device.recording = True
        device.record_source = "microphone"
        code, samples = device.api("GET", "/api/spectrum", {"source": "microphone"})
        self.assertEqual((code, len(samples)), (200, 1024))
        self.assertEqual(device.api("GET", "/api/spectrum", {"source": "radio"})[0], 204)
        firmware = (WEB_ROOT.parent / "src" / "recorder.cpp").read_text(encoding="utf-8")
        self.assertIn('publishSpectrum(CaptureSource::microphone, pcmBuffer, pcmLength)', firmware)

    def test_recording_cues_have_eight_independent_persisted_choices(self):
        device = PreviewDevice("ready")
        code, defaults = device.api("GET", "/api/record-cues", {})
        self.assertEqual(code, 200)
        self.assertEqual(defaults, {
            "manualMic": {"start": 2, "stop": 2}, "manualRadio": {"start": 2, "stop": 2},
            "autoRadio": {"start": 1, "stop": 1}, "autoMic": {"start": 1, "stop": 1},
        })
        changes = {mode: dict(events) for mode, events in defaults.items()}
        changes["autoMic"]["stop"] = 0
        changes["manualRadio"]["start"] = 1
        self.assertEqual(device.api("POST", "/api/record-cues", changes), (200, changes))
        invalid = {mode: dict(events) for mode, events in changes.items()}
        invalid["autoRadio"]["start"] = 3
        self.assertEqual(device.api("POST", "/api/record-cues", invalid)[0], 400)
        invalid = {mode: dict(events) for mode, events in changes.items()}
        invalid["manualMic"]["unexpected"] = 1
        self.assertEqual(device.api("POST", "/api/record-cues", invalid)[0], 400)
        self.assertEqual(device.api("GET", "/api/record-cues", {})[1], changes)

        page = (WEB_ROOT / "settings.html").read_text(encoding="utf-8")
        script = (WEB_ROOT / "settings.js").read_text(encoding="utf-8")
        playback = (WEB_ROOT.parent / "src" / "playback.cpp").read_text(encoding="utf-8")
        recorder = (WEB_ROOT.parent / "src" / "recorder.cpp").read_text(encoding="utf-8")
        automatic = (WEB_ROOT.parent / "src" / "automatic_record.cpp").read_text(encoding="utf-8")
        for mode in defaults:
            for event in ("Start", "Stop"):
                self.assertIn(f'id="{mode}{event}"', page)
        self.assertIn('fetch("/api/record-cues", {', script)
        self.assertIn('preferences.putUShort(kRecordCueKey, settings)', playback)
        self.assertIn('playbackRecordCue(automaticFile.load(), microphone, true)', recorder)
        self.assertIn('if (valid) playbackRecordCue(automaticFile.load(), microphone, false)', recorder)
        self.assertIn('if (playbackCueActive())', automatic)
        self.assertIn('!playbackFileActive()', automatic)

    def test_waveform_and_pause_seek_keep_playback_position(self):
        device = PreviewDevice("ready")
        self.assertEqual(device.api("GET", "/api/play/waveform", {"path": "../REC00001.wav"})[0], 400)
        code, waveform = device.api("GET", "/api/play/waveform", {"path": "/REC00001.wav"})
        self.assertEqual(code, 200)
        self.assertEqual(waveform["bytes"], 88200)
        self.assertEqual(len(waveform["peaks"]), 128)
        self.assertGreater(max(waveform["peaks"]), 2000)
        self.assertEqual(device.api("POST", "/api/play", {"path": "/REC00001.wav", "target": "radio"})[0], 200)
        self.assertEqual(device.api("POST", "/api/play/pause", {"paused": "1"})[0], 200)
        self.assertTrue(device.api("GET", "/api/status", {})[1]["playbackPaused"])
        self.assertEqual(device.api("POST", "/api/play/seek", {"offset": "44100"})[0], 200)
        self.assertEqual(device.api("POST", "/api/play/pause", {"paused": "0"})[0], 200)
        self.assertFalse(device.api("GET", "/api/status", {})[1]["playbackPaused"])

    def test_home_automatic_summary_contains_only_rule_settings(self):
        script = (WEB_ROOT / "automatic.js").read_text(encoding="utf-8")
        self.assertIn('"RMS threshold: " + source.threshold + " · Silence: " + source.silenceSeconds', script)
        self.assertNotIn('"RMS: " + source.rms', script)

    def test_real_pages_share_station_navigation_and_automatic_settings_view(self):
        for name in PAGES:
            with self.subTest(page=name):
                page = (WEB_ROOT / (name + ".html")).read_text(encoding="utf-8")
                self.assertIn('href="/station.css"', page)
                self.assertIn('src="/logo.svg"', page)
                self.assertIn('href="/settings#autoSettings"', page)
                self.assertIn('href="/"', page)
                self.assertIn('<nav class="bottom-nav" aria-label="Main views">', page)
                self.assertIn('<details class="more-menu">', page)
                for destination in ('/radio', '/test', '/dac-test'):
                    self.assertIn(f'href="{destination}"', page)
        settings = (WEB_ROOT / "settings.html").read_text(encoding="utf-8")
        self.assertIn('<header id="autoSettings">', settings)
        self.assertIn('<section class="auto-settings">', settings)
        styles = (WEB_ROOT / "station.css").read_text(encoding="utf-8")
        self.assertIn('body:not(:has(#autoSettings:target)) .auto-settings { display:none; }', styles)

    def test_mobile_home_uses_demo_destinations_and_more_menu(self):
        page = (WEB_ROOT / "index.html").read_text(encoding="utf-8")
        styles = (WEB_ROOT / "station.css").read_text(encoding="utf-8")
        self.assertIn('<nav class="bottom-nav" aria-label="Main views">', page)
        self.assertIn('href="/settings#autoSettings"', page)
        self.assertIn('<details class="more-menu">', page)
        for path in ("/radio", "/test", "/dac-test"):
            self.assertIn(f'<a href="{path}">', page)
        self.assertIn('@media(max-width:700px)', styles)
        self.assertIn('body > header nav { display:none; }', styles)
        self.assertIn('.bottom-nav { display:none; }', styles)

    def test_original_web_design_remains_offline_in_variants(self):
        legacy = (Path(__file__).resolve().parents[1] / "docs" / "web-concepts" / "variants" / "legacy-live.html").read_text(encoding="utf-8")
        self.assertIn("--accent:#ad3d34", legacy)
        self.assertIn("Recording</h1>", legacy)
        self.assertIn("Automatic recording</h2>", legacy)
        self.assertNotIn("<script", legacy)
        self.assertNotIn("/api/", legacy)

    def test_instrument_logo_has_one_label_and_no_record_circle(self):
        concepts = Path(__file__).resolve().parents[1] / "docs" / "web-concepts"
        logo = ElementTree.parse(concepts / "radio-logo-instrument.svg").getroot()
        svg = "{http://www.w3.org/2000/svg}"
        self.assertEqual(["".join(label.itertext()) for label in logo.findall(f".//{svg}text")], ["RADIORECORDER"])
        wordmark = logo.find(f".//{svg}textPath")
        self.assertIsNotNone(wordmark)
        self.assertEqual(wordmark.get("href"), "#wordmarkArc")
        self.assertEqual(wordmark.get("startOffset"), "50%")
        self.assertEqual(logo.find(f".//{svg}path[@id='wordmarkArc']").get("d"), "M130 141 A171 171 0 0 1 382 141")
        self.assertTrue(any("M192 164a87 87" in path.get("d", "") for path in logo.findall(f".//{svg}path")))
        self.assertFalse(any(circle.get("cy") == "286" for circle in logo.findall(f".//{svg}circle")))
        page = (concepts / "radio-logo-concepts.html").read_text(encoding="utf-8")
        self.assertIn('src="radio-logo-instrument.svg"', page)

    def test_static_design_concepts_are_mobile_and_device_inert(self):
        concepts = Path(__file__).resolve().parents[1] / "docs" / "web-concepts" / "variants"
        css = (concepts / "concepts.css").read_text(encoding="utf-8")
        self.assertIn("@media (max-width: 700px)", css)
        self.assertIn(".bottom-nav", css)
        for name in ("field", "sky", "signal"):
            with self.subTest(name=name):
                page = (concepts / (name + ".html")).read_text(encoding="utf-8")
                HTMLParser(convert_charrefs=True).feed(page)
                self.assertIn('name="viewport"', page)
                self.assertIn('class="bottom-nav"', page)
                self.assertIn('class="record-button" disabled', page)
                self.assertIn('href="concepts.css"', page)
                for destination in ("field.html", "sky.html", "signal.html"):
                    self.assertIn('href="' + destination + '"', page)
                self.assertNotIn("/api/", page)
                self.assertNotIn("<script", page)

    def test_second_round_concepts_keep_originals_and_use_local_logos(self):
        concepts = Path(__file__).resolve().parents[1] / "docs" / "web-concepts" / "variants"
        css = (concepts / "round-two.css").read_text(encoding="utf-8")
        self.assertIn("@import url('concepts.css')", css)
        self.assertIn(".watch-panel .scope", css)
        for name in ("outpost", "archive", "watch"):
            with self.subTest(name=name):
                page = (concepts / (name + ".html")).read_text(encoding="utf-8")
                self.assertIn('name="viewport"', page)
                self.assertIn('href="round-two.css"', page)
                self.assertIn('class="bottom-nav"', page)
                self.assertIn('class="record-button" type="button" disabled', page)
                self.assertIn('MINTA · NEM ÉLŐ ADAT', page)
                self.assertIn('href="field.html"', page)
                for destination in ("outpost.html", "archive.html", "watch.html"):
                    self.assertIn('href="' + destination + '"', page)
                for image in ("images.png", "clearsky_icon.png"):
                    if '../pics/' + image in page:
                        self.assertTrue((concepts / ".." / "pics" / image).is_file())
                self.assertNotIn("/api/", page)
                self.assertNotIn("<script", page)

    def test_all_seven_concepts_have_bidirectional_navigation_and_status_examples(self):
        concepts = Path(__file__).resolve().parents[1] / "docs" / "web-concepts" / "variants"
        names = ("field", "sky", "signal", "outpost", "archive", "watch", "watch-sta")

        class ConceptNavigation(HTMLParser):
            def __init__(self):
                super().__init__()
                self.inside = False
                self.links = []

            def handle_starttag(self, tag, attrs):
                attributes = dict(attrs)
                if tag == "nav" and attributes.get("class") == "concept-switch":
                    self.inside = True
                if self.inside and tag == "a":
                    self.links.append((attributes.get("href"), attributes.get("aria-current")))

            def handle_endtag(self, tag):
                if tag == "nav":
                    self.inside = False

        for name in names:
            with self.subTest(name=name):
                page = (concepts / (name + ".html")).read_text(encoding="utf-8")
                navigation = ConceptNavigation()
                navigation.feed(page)
                self.assertEqual([link for link, _ in navigation.links], [item + ".html" for item in names])
                self.assertEqual([link for link, current in navigation.links if current == "page"], [name + ".html"])

        desktop_css = (concepts / "concepts.css").read_text(encoding="utf-8")
        self.assertIn(".bottom-nav { display: grid", desktop_css)
        self.assertIn("overflow-x: auto", desktop_css)
        watch = (concepts / "watch.html").read_text(encoding="utf-8")
        self.assertIn("RADIORECORDER<small>CLEAR SKY</small>", watch)
        for label in ("RTC <b>SYNC</b>", "WI-FI <b>AP AKTÍV</b>", "NET <b>AP / 192.168.4.1</b>", "TÁRHELY <b>6,2 GB SZABAD</b>"):
            self.assertIn(label, watch)
        external = (concepts / "watch-sta.html").read_text(encoding="utf-8")
        self.assertIn("STA <b>Bázis-01 / 192.168.0.52</b>", external)
        self.assertNotIn("AP + KÜLSŐ AKTÍV", external)
        mobile_css = (concepts / "round-two.css").read_text(encoding="utf-8")
        self.assertIn(".watch-sta .system-readout b { margin-left: auto; text-align: right; }", mobile_css)
        self.assertIn('class="record-button" type="button" disabled', external)
        self.assertNotIn("/api/", external)
        self.assertNotIn("<script", external)

    def test_station_subpages_are_navigable_and_simulations_stay_local(self):
        concepts = Path(__file__).resolve().parents[1] / "docs" / "web-concepts" / "demo"
        names = ("station-files", "station-auto", "station-settings", "station-radio", "station-hardware", "station-dac")
        home = (concepts / "station-home.html").read_text(encoding="utf-8")
        for name in ("station-files", "station-auto", "station-settings"):
            self.assertIn('href="' + name + '.html"', home)
        css = (concepts / "station.css").read_text(encoding="utf-8")
        self.assertIn("@import url('../variants/round-two.css')", css)
        for name in names:
            with self.subTest(name=name):
                page = (concepts / (name + ".html")).read_text(encoding="utf-8")
                self.assertIn('name="viewport"', page)
                self.assertIn('src="station.js"', page)
                self.assertIn('href="station.css"', page)
                self.assertIn('href="station-home.html"', page)
                self.assertIn('class="bottom-nav"', page)
                for destination in names:
                    self.assertIn('href="' + destination + '.html"', page)
                self.assertNotIn("/api/", page)
        for name in ("station-radio", "station-hardware"):
            self.assertIn("disabled", (concepts / (name + ".html")).read_text(encoding="utf-8"))
        script = (concepts / "station.js").read_text(encoding="utf-8")
        self.assertNotIn("fetch(", script)
        self.assertNotIn("XMLHttpRequest", script)
        self.assertNotIn("WebSocket", script)

    def test_station_demo_has_its_own_home_without_variant_navigation(self):
        demo = Path(__file__).resolve().parents[1] / "docs" / "web-concepts" / "demo"
        home = (demo / "station-home.html").read_text(encoding="utf-8")
        self.assertIn("<h1>Rögzítés</h1>", home)
        self.assertIn('name="recordMode" value="manual" checked', home)
        self.assertIn('name="recordMode" value="auto"', home)
        self.assertIn('id="historyGraph"', home)
        self.assertIn('id="spectrum"', home)
        self.assertIn('id="recordButton" type="button"', home)
        self.assertIn('MINTA<br>● OFFLINE', home)
        self.assertNotIn('class="concept-switch"', home)
        self.assertIn('href="station.css"', home)
        self.assertIn('href="station-home.html" aria-current="page"', home)
        for name in ("station-files", "station-auto", "station-settings", "station-radio", "station-hardware", "station-dac"):
            page = (demo / (name + ".html")).read_text(encoding="utf-8")
            self.assertIn('href="station-home.html"', page)
            self.assertNotIn('href="../variants/watch-sta.html"', page)
        for name in ("station-home", "station-files", "station-auto", "station-settings", "station-radio", "station-hardware", "station-dac"):
            page = (demo / (name + ".html")).read_text(encoding="utf-8")
            self.assertIn('>Rögzítés</a>', page)
            self.assertIn('>Automata beállítások</a>', page)
            self.assertNotIn('>Adásnapló</a>', page)
        auto = (demo / "station-auto.html").read_text(encoding="utf-8")
        self.assertIn('<h1>Automata beállítások</h1>', auto)
        self.assertIn('Szabály engedélyezve', auto)
        self.assertIn('href="station-home.html">Rögzítés megnyitása</a>', auto)

    def test_station_demo_uses_radiorecorder_badge_on_every_page(self):
        root = Path(__file__).resolve().parents[1] / "docs" / "web-concepts"
        self.assertTrue((root / "radio-logo-instrument.svg").is_file())
        for name in ("station-home", "station-files", "station-auto", "station-settings", "station-radio", "station-hardware", "station-dac"):
            with self.subTest(page=name):
                page = (root / "demo" / (name + ".html")).read_text(encoding="utf-8")
                self.assertIn('<img class="brand-emblem" src="../radio-logo-instrument.svg" alt="">', page)
                self.assertNotIn('src="../pics/images.png"', page)

    def test_concept_links_and_assets_resolve_after_folder_split(self):
        root = Path(__file__).resolve().parents[1] / "docs" / "web-concepts"
        variants = ("field", "sky", "signal", "outpost", "archive", "watch", "watch-sta")
        demo = ("station-home", "station-files", "station-auto", "station-settings", "station-radio", "station-hardware", "station-dac")
        documentation = (root.parent / "web-development.md").read_text(encoding="utf-8")

        class LocalReferences(HTMLParser):
            def __init__(self):
                super().__init__()
                self.paths = []

            def handle_starttag(self, tag, attrs):
                if tag in ("a", "link", "img", "script"):
                    attributes = dict(attrs)
                    reference = attributes.get("href") or attributes.get("src")
                    if reference and not reference.startswith(("#", "http:", "https:")):
                        self.paths.append(reference)

        for folder, names in (("variants", variants), ("demo", demo)):
            for name in names:
                with self.subTest(page=name):
                    page = root / folder / (name + ".html")
                    self.assertTrue(page.is_file())
                    self.assertIn(f"(web-concepts/{folder}/{name}.html)", documentation)
                    references = LocalReferences()
                    references.feed(page.read_text(encoding="utf-8"))
                    for reference in references.paths:
                        self.assertTrue((page.parent / reference).is_file(), (name, reference))
        self.assertIn("url('concepts.css')", (root / "variants" / "round-two.css").read_text(encoding="utf-8"))
        self.assertIn("url('../variants/round-two.css')", (root / "demo" / "station.css").read_text(encoding="utf-8"))

    def test_settings_runtime_advances_and_handles_rollover(self):
        self.assertIn('id="runtime"', render_page("settings"))
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for runtime regression")
        source = (WEB_ROOT / "settings.js").read_text(encoding="utf-8")
        runtime_script = "function formatUptime" + source.split("function formatUptime", 1)[1].split("async function loadClock", 1)[0]
        script = """
const assert = require('node:assert/strict');
let now = 0;
const performance = {now: () => now};
const output = {textContent: ''};
const document = {querySelector: () => output};
const clockZone = {}, clockCurrent = {}, clockStatus = {}, clockLocal = {};
const setInterval = () => {};
""" + runtime_script + """
for (const [seconds, expected] of [[0,'00:00:00 00:00:00'],[86399,'00:00:00 23:59:59'],
                                 [86400,'00:00:01 00:00:00'],[30*86400,'00:01:00 00:00:00'],
                                 [360*86400,'01:00:00 00:00:00'],[4294968,'00:01:19 17:02:48']]) {
  assert.equal(formatUptime(seconds), expected);
}
showClock({uptimeSeconds:59, zone:0, source:'rtc',local:'2026-11-01T16:21:28'});
assert.equal(output.textContent, '00:00:00 00:00:59');
now += 1000;
renderUptime();
assert.equal(output.textContent, '00:00:00 00:01:00');
showClock({uptimeSeconds:60, zone:0, source:'manual',local:'2030-01-01T00:00:00'});
assert.equal(output.textContent, '00:00:00 00:01:00');
showClock({uptimeSeconds:0, zone:0, source:'rtc'});
assert.equal(output.textContent, '00:00:00 00:00:00');
showClock({zone:0, source:'unset'});
assert.equal(output.textContent, 'Unavailable');
"""
        result = subprocess.run([node, "-"], input=script, text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_preview_runtime_is_independent_of_clock_changes(self):
        with patch("scripts.preview_web.time.monotonic", return_value=100):
            device = PreviewDevice("ready")
        with patch("scripts.preview_web.time.monotonic", return_value=100 + 50 * 86400):
            self.assertEqual(device.clock_info()["uptimeSeconds"], 50 * 86400)
            device.clock_epoch = 1793550088
            device.clock_source = "manual"
            device.clock_started_at = 100 + 50 * 86400
            self.assertEqual(device.clock_info()["uptimeSeconds"], 50 * 86400)

    def test_home_header_contains_device_date_and_time(self):
        page = render_page("index")
        intro = page.split('class="home-eyebrow"', 1)[1].split('</div>', 1)[0]
        self.assertIn('id="demoClock"', intro)
        self.assertEqual(page.count('id="demoClock"'), 1)
        script = (WEB_ROOT / "index.js").read_text(encoding="utf-8")
        self.assertIn('Date.parse(data.clock.local + "Z")', script)
        self.assertNotIn('demoBase = data.demoSeconds', script)

    def test_header_clock_rolls_over_dates_without_pc_timezone_conversion(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for the browser clock regression")
        source = (WEB_ROOT / "index.js").read_text(encoding="utf-8")
        clock_script = "let clockBase" + source.split("let clockBase", 1)[1].split("const signalHistory", 1)[0]
        script = """
const assert = require('node:assert/strict');
process.env.TZ = 'America/Los_Angeles';
let now = 0;
const performance = { now: () => now };
const element = { textContent: '', dateTime: '', removeAttribute: () => { element.dateTime = ''; } };
const document = { querySelector: () => element };
const setInterval = () => {};
""" + clock_script + """
for (const [source, prefix] of Object.entries({internet:'NTP', manual:'MANUAL', rtc:'RTC', phone:'PHONE', saved:'SAVED', default:'DEFAULT'})) {
  clockSource = source;
  clockBase = Date.parse('2026-11-01T16:10:02Z');
  demoSyncedAt = now;
  renderDemoClock();
  assert.equal(element.textContent, prefix + ' 2026.11.01. 16:10:02');
  assert.equal(element.dateTime, '2026-11-01T16:10:02');
}
for (const [start, expected] of [['2026-12-31T23:59:59','2027.01.01. 00:00:00'],
                               ['2028-02-28T23:59:59','2028.02.29. 00:00:00']]) {
  clockSource = 'rtc';
  clockBase = Date.parse(start + 'Z');
  demoSyncedAt = now;
  now += 1000;
  renderDemoClock();
  assert.equal(element.textContent, 'RTC ' + expected);
}
clockSource = 'unset';
renderDemoClock();
assert.equal(element.textContent, 'TIME UNSET');
assert.equal(element.dateTime, '');
clockSource = 'rtc';
clockBase = NaN;
renderDemoClock();
assert.equal(element.textContent, 'TIME UNSET');
"""
        result = subprocess.run([node, "-"], input=script, text=True, encoding="utf-8",
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_dac_tone_uses_independent_output_and_selectable_duration(self):
        root = WEB_ROOT.parent
        playback = (root / "src" / "playback.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        tone = playback.split('static void playDacTone()', 1)[1].split('static void speakerLoop(', 1)[0]
        self.assertIn('I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER)', playback)
        self.assertIn('startDacOutput(outputHandle, config)', tone)
        self.assertIn('i2s_new_channel(&channel, &outputHandle, nullptr)', playback)
        self.assertIn('gpio_reset_pin(kSpeakerDataGpio)', playback)
        self.assertIn('gpio_set_direction(kSpeakerDataGpio, GPIO_MODE_INPUT)', playback)
        self.assertLess(playback.index('i2s_del_channel(speakerHandle)', playback.index('static esp_err_t startDacOutput(')),
            playback.index('i2s_new_channel(&channel, &outputHandle, nullptr)', playback.index('static esp_err_t startDacOutput(')))
        self.assertIn('speakerReady = initSpeaker()', playback)
        self.assertIn('i2s_channel_write(outputHandle,', tone)
        self.assertNotIn('i2s_channel_write(speakerHandle,', tone)
        self.assertNotIn('recorderStartRadioOutput()', tone)
        self.assertNotIn('radioVolume.load()', tone)
        self.assertNotIn('radioBoost.load()', tone)
        self.assertIn('settings.durationSeconds', tone)
        self.assertIn('duration != "10" && duration != "30" && duration != "60" && duration != "0"', server)
        page = render_page("dac_test")
        for duration in ('10', '30', '60', '0'):
            self.assertIn(f'value="{duration}"', page)
        script = (WEB_ROOT / "dac_test.js").read_text(encoding="utf-8")
        style = (WEB_ROOT / "dac_test.css").read_text(encoding="utf-8")
        self.assertIn("data.set('duration', duration)", script)
        self.assertIn('/api/play/radio-volume?value=', script)
        self.assertIn('/api/play/radio-boost?value=', script)
        self.assertIn('Tone running until stopped', script)
        self.assertIn('#toneProgress[hidden] { display: none; }', style)
        self.assertIn('playbackStartTone(', playback)
        self.assertIn('playbackStopRequested.load()', playback)
        self.assertIn('server.on("/api/dac-tone", HTTP_POST', server)
        self.assertIn('server.on("/dac-test", HTTP_GET', server)
        self.assertIn('kDacTestPage', PAGES.values())

    def test_manual_dac_tone_remains_without_automatic_demo(self):
        root = WEB_ROOT.parent
        playback = (root / "src" / "playback.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        page = render_page("dac_test")
        self.assertNotIn('playbackStartDacDemo', playback)
        self.assertNotIn('dacDemoStep', server)
        self.assertNotIn('server.on("/api/dac-demo", HTTP_POST', server)
        self.assertNotIn('id="startDemo"', page)
        script = (WEB_ROOT / "dac_test.js").read_text(encoding="utf-8")
        self.assertNotIn("request('/api/dac-demo')", script)
        self.assertIn("request('/api/dac-tone'", script)
        self.assertIn("request('/api/play/stop')", script)

    def test_radio_page_is_manual_read_only_and_embedded(self):
        server = (WEB_ROOT.parent / "src" / "web_server.cpp").read_text(encoding="utf-8")
        script = (WEB_ROOT / "radio.js").read_text(encoding="utf-8")
        self.assertIn('server.on("/radio", HTTP_GET', server)
        self.assertIn('server.on("/api/radio/read", HTTP_POST', server)
        self.assertIn('server.arg("confirm") != "1"', server)
        self.assertIn('server.on("/api/radio/image", HTTP_GET', server)
        self.assertIn('server.on("/api/radio/write", HTTP_POST', server)
        self.assertIn('server.arg("confirm") != "WRITE UV5R"', server)
        self.assertIn('if (busy || !wiring.checked) return;', script)
        self.assertNotIn('innerHTML', script)
        self.assertIn('kRadioPage', PAGES.values())
        self.assertIn('GPIO17', render_page("radio"))

    def test_file_manager_pages_folders_before_files_and_loads_on_scroll(self):
        server = (WEB_ROOT.parent / "src" / "web_server.cpp").read_text(encoding="utf-8")
        script = (WEB_ROOT / "file_actions.js").read_text(encoding="utf-8")
        self.assertIn('fileManagerList(directoryPath, sort', server)
        self.assertIn('server.arg("revision")', server)
        self.assertIn('new IntersectionObserver(', script)
        self.assertIn('entries[0].isIntersecting', script)
        self.assertIn('if (!loading && more.getBoundingClientRect().top <= innerHeight + 240) load()', script)
        home = (WEB_ROOT / "index.html").read_text(encoding="utf-8")
        home_script = (WEB_ROOT / "index.js").read_text(encoding="utf-8")
        self.assertNotIn('id="files"', home)
        self.assertIn('fetch("/api/recordings?offset=0"', home_script)
        self.assertIn('destinationName', script)

    def test_file_actions_use_one_viewport_bound_menu(self):
        script = (WEB_ROOT / "file_actions.js").read_text(encoding="utf-8")
        styles = (WEB_ROOT / "files.css").read_text(encoding="utf-8")
        for label in ("Download as ZIP", "Download", "Play in browser", "Play on Speaker", "Play on Radio"):
            self.assertIn(label, script)
        self.assertIn('summary.textContent = "☰"', script)
        self.assertIn('options.append(download)', script)
        self.assertIn('options.append(actionButton("Download as ZIP"', script)
        self.assertIn('addEventListener("scroll"', script)
        self.assertIn('document.addEventListener("pointerdown"', script)
        self.assertIn('bottomNav.getBoundingClientRect().top', script)
        self.assertIn('position:fixed; z-index:6', styles)

    def test_dated_recording_and_file_api_firmware_contract(self):
        root = WEB_ROOT.parent
        recorder = (root / "src" / "recorder.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        control = (root / "src" / "app_control.cpp").read_text(encoding="utf-8")
        files_script = (WEB_ROOT / "file_actions.js").read_text(encoding="utf-8")
        self.assertIn('static constexpr time_t kMinEpoch = 946684800;', control)
        self.assertIn('clockDefault ? "default" : "saved"', control)
        self.assertIn('SD_MMC.mkdir(folder)', recorder)
        self.assertIn('"%Y-%m-%d"', recorder)
        for prefix in ('"MicMan"', '"RadioMan"', '"MicAut"', '"RadioAut"'):
            self.assertIn(prefix, recorder)
        self.assertIn("automaticFile.load()", recorder)
        self.assertIn('"%y%m%d_%H%M%S"', recorder)
        self.assertIn('server.on("/api/files/delete", HTTP_POST, deleteSdEntry)', server)
        self.assertIn('server.on("/api/files/download", HTTP_GET, downloadSdFolder)', server)
        self.assertIn('server.arg("confirm") != "1"', server)
        self.assertIn('confirm(question +', files_script)
        self.assertIn('openPlayback(item, "radio")', files_script)

    def test_radio_dac_has_separate_playback_target_from_microphone_channel(self):
        root = WEB_ROOT.parent
        recorder = (root / "src" / "recorder.cpp").read_text(encoding="utf-8")
        playback = (root / "src" / "playback.cpp").read_text(encoding="utf-8")
        display = (root / "src" / "display.cpp").read_text(encoding="utf-8")
        self.assertIn('i2s_new_channel(&channel, nullptr, &micHandle)', recorder)
        self.assertNotIn('radioHandle', recorder)
        self.assertIn('I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER)', playback)
        self.assertIn('PlaybackTarget::radio', playback)
        self.assertIn('cuePlaying.load() ? PlaybackTarget::speaker : playbackTarget', playback)
        self.assertIn('playbackStart(selectedFile, PlaybackTarget::radio)', display)
        self.assertIn('esp_err_t result = i2s_channel_write(outputHandle,', playback)
        self.assertIn('float requestedRadioGain = radioVolume.load() * radioBoost.load() / 2000.0f', playback)
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        self.assertIn('targetArg == "radio" ? PlaybackTarget::radio', server)
        self.assertIn('data.radioReady', (root / "web" / "files.js").read_text(encoding="utf-8"))

    def test_radio_wav_uses_independent_44100_philips_output_with_original_progress(self):
        playback = (WEB_ROOT.parent / "src" / "playback.cpp").read_text(encoding="utf-8")
        wav_loop = playback.split('bool radio = playbackTarget == PlaybackTarget::radio;', 1)[1].split('static bool initSpeaker()', 1)[0]
        self.assertIn('I2S_STD_CLK_DEFAULT_CONFIG(44100)', playback)
        self.assertIn('I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT', playback)
        self.assertIn('startDacOutput(', wav_loop)
        self.assertIn('stopDacOutput(', wav_loop)
        self.assertNotIn('recorderStartRadioOutput()', wav_loop)
        self.assertIn('radioOutput[index * 4] =', wav_loop)
        self.assertIn('radioOutput[index * 4 + 1] =', wav_loop)
        self.assertIn('radioOutput[index * 4 + 2] =', wav_loop)
        self.assertIn('radioOutput[index * 4 + 3] =', wav_loop)
        self.assertIn('size_t bytes = count * (radio ? 4 : 2)', wav_loop)
        self.assertIn('playbackBytesPlayed.fetch_add(count)', wav_loop)
        self.assertIn('if (radio && !speakerReady) stopDacOutput(outputHandle, enabled)', wav_loop)

    def test_radio_volume_persists_and_file_player_shows_real_progress(self):
        root = WEB_ROOT.parent
        playback = (root / "src" / "playback.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        display = (root / "src" / "display.cpp").read_text(encoding="utf-8")
        page = (WEB_ROOT / "files.html").read_text(encoding="utf-8")
        script = (WEB_ROOT / "files.js").read_text(encoding="utf-8")
        self.assertIn('radioVolume{5}', playback)
        self.assertIn('putUChar(kRadioVolumeKey, radio)', playback)
        self.assertIn('getUChar(kRadioVolumeKey', playback)
        self.assertIn('playbackBytesPlayed.store', playback)
        self.assertIn('playbackBytesTotal.store', playback)
        self.assertIn('cuePlaying.load() ? 0 : playbackBytesPlayed.load()', playback)
        self.assertIn('\\"radioVolume\\"', server)
        self.assertIn('\\"playbackBytesPlayed\\"', server)
        self.assertIn('\\"playbackBytesTotal\\"', server)
        self.assertIn('server.on("/api/play/radio-volume"', server)
        self.assertIn('"Radio volume"', display)
        self.assertIn('playbackSetRadioVolume(', display)
        self.assertIn('id="radioVolume"', page)
        self.assertIn('id="playbackSeek"', page)
        self.assertIn('id="playbackWaveform"', page)
        self.assertIn('data.playbackBytesPlayed', script)
        self.assertIn('updatePlayhead(bytesPlayed / bytesTotal', script)

    def test_radio_wav_gain_is_independent_limited_and_configurable(self):
        root = WEB_ROOT.parent
        playback = (root / "src" / "playback.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        page = (WEB_ROOT / "files.html").read_text(encoding="utf-8")
        script = (WEB_ROOT / "files.js").read_text(encoding="utf-8")
        wav_loop = playback.split('bool radio = playbackTarget == PlaybackTarget::radio;', 1)[1].split('static bool initSpeaker()', 1)[0]
        self.assertIn('radioBoost{1}', playback)
        self.assertIn('putUChar(kRadioBoostKey, radioGain)', playback)
        self.assertIn('getUChar(kRadioBoostKey', playback)
        self.assertIn('peak ? fminf(requestedRadioGain, maxOutput / peak)', wav_loop)
        self.assertIn('source * appliedRadioGain', wav_loop)
        self.assertIn('\\"radioBoost\\"', server)
        self.assertIn('server.on("/api/play/radio-boost", HTTP_POST', server)
        self.assertIn('value != "1" && value != "2" && value != "4" && value != "8" && value != "16"', server)
        self.assertIn('id="radioBoost"', page)
        self.assertIn('data.radioBoost', script)
        self.assertIn('playing && data.playbackTarget === "radio"', script)

        self.assertIn('/api/play/radio-volume?value=', script)

    def test_radio_output_100_percent_is_five_percent_of_original_digital_level(self):
        playback = (WEB_ROOT.parent / "src" / "playback.cpp").read_text(encoding="utf-8")
        server = (WEB_ROOT.parent / "src" / "web_server.cpp").read_text(encoding="utf-8")
        files_page = (WEB_ROOT / "files.html").read_text(encoding="utf-8")
        files_script = (WEB_ROOT / "files.js").read_text(encoding="utf-8")
        tone_page = (WEB_ROOT / "dac_test.html").read_text(encoding="utf-8")
        self.assertTrue('float requestedRadioGain = radioVolume.load() * radioBoost.load() / 2000.0f' in playback,
                        "Radio WAV gain must use the reduced scale")
        self.assertTrue('float maxOutput = 32767.0f * radioVolume.load() / 2000.0f' in playback,
                "Radio WAV limiter must stay at or below 5% even with boost")
        self.assertTrue('sinf(phase) * 32767.0f * settings.level / 2000.0f' in playback,
                        "Radio tone must also stay within the reduced scale")
        self.assertIn('level != "10" && level != "20" && level != "50" && level != "90" && level != "100"', server)
        self.assertIn('<option value="10" selected>10%</option>', tone_page)
        self.assertIn('<option value="100">100%</option>', tone_page)
        self.assertIn('title="100% = 5% digital output"', tone_page)
        self.assertIn('title="100% = 5% digital output"', files_page)
        self.assertIn('for="radioVolume">Radio DAC volume (max 5% digital)', files_page)
        self.assertIn('for="radioVolume">Volume (max 5% digital)', tone_page)
        self.assertIn('"Radio DAC volume (max 5% digital)"', files_script)

    def test_radio_dac_write_failure_reports_driver_result_and_progress(self):
        playback = (WEB_ROOT.parent / "src" / "playback.cpp").read_text(encoding="utf-8")
        self.assertIn('esp_err_t result = i2s_channel_write(outputHandle', playback)
        self.assertIn('esp_err_to_name(result)', playback)
        self.assertIn('written, bytes', playback)

    def test_adc_probe_reads_raw_adc1_without_changing_audio_capture(self):
        root = WEB_ROOT.parent
        recorder = (root / "src" / "recorder.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        page = render_page("test")
        self.assertIn('i2s_new_channel(&channel, nullptr, &micHandle)', recorder)
        self.assertIn('adc_continuous_io_to_channel(gpio, &unit, &channel)', recorder)
        self.assertIn('adc_continuous_config(adcHandle, &config)', recorder)
        self.assertIn('adc_continuous_config(adcHandle, &restore)', recorder)
        self.assertIn('server.on("/api/adc/raw", HTTP_GET', server)
        self.assertIn('id="adcPin"', page)
        self.assertIn('id="adcChart"', page)
        self.assertIn('id="pttToggle"', page)

    def test_radio_amplifier_and_microphone_use_separate_pins_and_serial_status(self):
        root = WEB_ROOT.parent
        recorder = (root / "src" / "recorder.cpp").read_text(encoding="utf-8")
        playback = (root / "src" / "playback.cpp").read_text(encoding="utf-8")
        main = (root / "src" / "main.cpp").read_text(encoding="utf-8")
        self.assertNotIn('radioHandle', recorder)
        self.assertNotIn('recorderRadioHandle()', playback)
        self.assertIn('kRadioBclkGpio = GPIO_NUM_18;', playback)
        self.assertIn('config.gpio_cfg.bclk = kRadioBclkGpio;', playback)
        self.assertIn('config.gpio_cfg.ws = kRadioLrcGpio;', playback)
        self.assertIn('config.gpio_cfg.dout = kRadioDataGpio;', playback)
        self.assertIn('config.gpio_cfg.din = GPIO_NUM_8;', recorder)
        self.assertIn('config.gpio_cfg.bclk = GPIO_NUM_6;', recorder)
        self.assertIn('config.gpio_cfg.ws = GPIO_NUM_7;', recorder)
        self.assertLess(recorder.index('config.gpio_cfg.dout = I2S_GPIO_UNUSED;'),
                recorder.index('i2s_channel_init_std_mode(micHandle, &config)'))
        self.assertNotIn('i2s_channel_reconfig_std_gpio', playback)
        self.assertIn('startDacOutput(outputHandle, dacConfig)', playback)
        self.assertIn('stopDacOutput(outputHandle, enabled)', playback)
        self.assertIn('Serial.printf("Radio DAC GPIO18/13/15: %s\\n"', main)
        self.assertIn('Serial.printf("I2S microphone GPIO6/7/8: %s\\n"', main)
        self.assertIn('Serial.printf("Playback error: %s\\n"', main)

    def test_serial_radio_playback_is_opt_in_and_reports_first_i2s_block(self):
        root = WEB_ROOT.parent
        main = (root / "src" / "main.cpp").read_text(encoding="utf-8")
        playback = (root / "src" / "playback.cpp").read_text(encoding="utf-8")
        script = (root / "scripts" / "test_device.py").read_text(encoding="utf-8")
        self.assertIn("if (command == 'P')", main)
        self.assertIn('safeSdPath(path)', main)
        self.assertIn('playbackStart(path, PlaybackTarget::radio)', main)
        self.assertIn("if (command == 'Z')", main)
        self.assertIn('Radio DAC first block:', playback)
        self.assertIn('parser.add_argument("--play-radio"', script)
        self.assertIn('device.write(b"P" + path.encode("utf-8") + b"\\n")', script)
        self.assertIn('device.write(b"Z")', script)
        self.assertTrue('playback stopped; PTT released; no SD write' in script)
        self.assertFalse('no SD write or PTT' in script)
        self.assertIn("if (command == 'L')", main)
        self.assertIn('Serial.printf("WAV: %s', main)
        self.assertIn('parser.add_argument("--list-wav"', script)

    def test_file_manager_explains_unavailable_radio_and_keeps_play_request_errors(self):
        script = (WEB_ROOT / "files.js").read_text(encoding="utf-8")
        self.assertIn('Radio DAC: unavailable', script)
        self.assertIn('playbackRequestError = error.message', script)
        self.assertIn('data.playbackError || playbackRequestError', script)
        self.assertIn('button.title = !data.radioReady', script)
        self.assertIn('Playback finished', script)

    def test_clock_firmware_contract(self):
        root = WEB_ROOT.parent
        control = (root / "src" / "app_control.cpp").read_text(encoding="utf-8")
        wifi = (root / "src" / "wifi_manager.cpp").read_text(encoding="utf-8")
        display = (root / "src" / "display.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        self.assertIn("CET-1CEST,M3.5.0/2,M10.5.0/3", control)
        self.assertIn('preferences.putULong64(kEpochKey', control)
        self.assertIn('preferences.getULong64(kEpochKey', control)
        self.assertIn('sntp_get_sync_status() == SNTP_SYNC_STATUS_COMPLETED', control)
        self.assertIn('if (clockDay(now) != savedDay) saveClock(now)', control)
        self.assertIn('appClockStartSync();', wifi)
        self.assertIn('appClockStopSync();', wifi)
        self.assertIn('case 12: drawText(9, y, "Timezone")', display)
        self.assertIn('if (!appClockSetLocal(value))', display)
        self.assertIn('server.on("/api/time", HTTP_POST, setClock)', server)
        self.assertIn('server.on("/api/time/auto", HTTP_POST, setPhoneClock)', server)
        self.assertIn('if (clockFromNtp || clockManual || clockFromRtc) return true;', control)
        self.assertIn('if (difference > -30 && difference < 30) return true;', control)
        self.assertIn('clockFromNtp = true;', control)
        self.assertIn('clockFromPhone ? "phone"', control)
        self.assertIn('server.on("/api/time/zone", HTTP_POST, setClockZone)', server)

    def test_rtc_boot_sync_and_diagnostics_contract(self):
        root = WEB_ROOT.parent
        control = (root / "src" / "app_control.cpp").read_text(encoding="utf-8")
        display = (root / "src" / "display.cpp").read_text(encoding="utf-8")
        main = (root / "src" / "main.cpp").read_text(encoding="utf-8")
        self.assertIn('Wire.begin(4, 5)', control)
        self.assertIn('rtcReadUtc(rtcEpoch)', control)
        self.assertIn('(status & 0x80)', control)
        self.assertIn('instant = kMinEpoch;', control)
        self.assertIn('rtcValid && (!savedValid || rtcEpoch > static_cast<time_t>(savedEpoch))', control)
        self.assertIn('rtcEpoch > static_cast<time_t>(savedEpoch)', control)
        self.assertIn('rtcWriteUtc(instant)', control)
        self.assertIn('rtcWriteUtc(now)', control)
        self.assertLess(control.index('rtcWriteUtc(now)'), control.index('clockSynced = true;', control.index('void appClockPoll()')))
        self.assertIn('clockFromRtc ? "rtc"', control)
        self.assertIn('appRtcStatus()', main)
        self.assertIn('appRtcReadUtc(rtcEpoch)', main)
        self.assertIn('if (command == \'y\')', main)
        self.assertIn('wifiManagerHasCredentials()', main)
        self.assertIn('RTC_RESTART accepted', main)
        self.assertIn('appRtcStatus()', display)
        self.assertNotIn('Wire.begin(kSdaGpio, kSclGpio)', display)
        for page in ("index.js", "files.js", "settings.js"):
            self.assertIn('rtc:', (WEB_ROOT / page).read_text(encoding="utf-8"))

    def test_microphone_firmware_capture_contract(self):
        root = WEB_ROOT.parent
        recorder = (root / "src" / "recorder.cpp").read_text(encoding="utf-8")
        control = (root / "src" / "app_control.cpp").read_text(encoding="utf-8")
        display = (root / "src" / "display.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        self.assertIn("I2S_NUM_0", recorder)
        self.assertIn("GPIO_NUM_6", recorder)
        self.assertIn("GPIO_NUM_7", recorder)
        self.assertIn("GPIO_NUM_8", recorder)
        self.assertIn("I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_STEREO", recorder)
        self.assertIn("gpio_set_pull_mode(GPIO_NUM_8, GPIO_PULLDOWN_ONLY)", recorder)
        self.assertIn("i2s_channel_read(micHandle", recorder)
        self.assertIn("put16(pcmBuffer + pcmLength, static_cast<uint16_t>(pcm))", recorder)
        self.assertIn("memcpy(&sample, dmaBuffer + offset, sizeof(sample))", recorder)
        self.assertNotIn("energy[1] > energy[0]", recorder)
        self.assertIn("addMicSignalSample(window, pcm)", recorder)
        self.assertIn("if (enabled && micSignalEnabled.load()) return;", recorder)
        self.assertIn("writeWavHeader(file, dataBytes)", recorder)
        self.assertIn("automaticRequestManual(CaptureSource::microphone)", control)
        coordinator = (root / "src" / "automatic_record.cpp").read_text(encoding="utf-8")
        self.assertIn("source == CaptureSource::microphone && liveAudioClient() >= 0", coordinator)
        self.assertIn("appStartMicRecording()", display)
        self.assertIn('server.on("/api/mic/start", HTTP_POST', server)
        self.assertIn('server.on("/api/mic/signal", HTTP_GET', server)

    def test_ptt_firmware_has_bounded_idle_first_control_path(self):
        root = WEB_ROOT.parent
        relay = (root / "src" / "ptt_test.cpp").read_text(encoding="utf-8")
        header = (root / "include" / "ptt_test.h").read_text(encoding="utf-8")
        main = (root / "src" / "main.cpp").read_text(encoding="utf-8")
        display = (root / "src" / "display.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        self.assertIn("kPttTestPulseMs = 1000", header)
        self.assertIn("kRelayGpio = 10", relay)
        self.assertIn("kRelayActiveLevel = LOW", relay)
        self.assertIn("kRelayIdleLevel = HIGH", relay)
        self.assertLess(relay.index("gpio_set_level(static_cast<gpio_num_t>(kRelayGpio), kRelayIdleLevel);"),
                relay.index("pinMode(kRelayGpio, OUTPUT);"))
        self.assertLess(relay.index("pinMode(kRelayGpio, OUTPUT);"),
                relay.index("digitalWrite(kRelayGpio, kRelayIdleLevel);"))
        self.assertIn("owner == PttOwner::test && !latched && static_cast<uint32_t>(millis() - startedAt) >= kPttTestPulseMs", relay)
        self.assertIn("if (expired) stopPttTest();", relay)
        self.assertIn("esp_timer_create(&timerArgs, &pulseTimer) == ESP_OK", relay)
        self.assertIn("esp_timer_start_once(pulseTimer, static_cast<uint64_t>(kPttTestPulseMs) * 1000)", relay)
        self.assertIn("timerArgs.dispatch_method = ESP_TIMER_TASK", relay)
        self.assertIn("if (owner == PttOwner::test) {", relay)
        self.assertIn("if (owner == PttOwner::playback) {", relay)
        self.assertIn("if (!initialized || owner != PttOwner::none)", relay)
        self.assertIn("initPttTest();", main)
        self.assertLess(main.index("initPttTest();", main.index("void setup()")),
                main.index("Serial.begin(115200);", main.index("void setup()")))
        self.assertIn("if (!initialized || owner != PttOwner::none) { portEXIT_CRITICAL(&relayMux); return false; }\n  latched = true;", relay)
        self.assertIn("pollPttTest();", main)
        self.assertIn("if (pttTestActive()) stopPttTest();", display)
        self.assertIn("else if (!latchPttTest())", display)
        self.assertIn('server.on("/api/ptt-test/on", HTTP_POST', server)
        self.assertIn('server.on("/api/ptt-test/latch", HTTP_POST', server)
        self.assertIn('server.on("/api/ptt-test/off", HTTP_POST', server)
        test_page = (WEB_ROOT / "test.html").read_text(encoding="utf-8")
        test_script = (WEB_ROOT / "test.js").read_text(encoding="utf-8")
        self.assertIn('id="pttToggle" type="button" aria-pressed="false"', test_page)
        self.assertIn('pttActive ? "/api/ptt-test/off" : "/api/ptt-test/latch"', test_script)
        self.assertIn('pttToggle.setAttribute("aria-pressed", String(state.active))', test_script)

    def test_platformio_hook_generates_header_without_building_firmware(self):
        class FakeEnvironment:
            def __init__(self, project):
                self.project = project
                self.include_paths = []

            def subst(self, value):
                self.assert_variable = value
                return str(self.project)

            def Append(self, CPPPATH):
                self.include_paths.extend(CPPPATH)

        with tempfile.TemporaryDirectory() as directory:
            environment = FakeEnvironment(Path(directory))
            hook = WEB_ROOT.parent / "scripts" / "embed_web.py"
            runpy.run_path(str(hook), init_globals={"Import": lambda name: None, "env": environment})
            header = Path(directory) / ".pio/generated/web_pages.generated.h"
            self.assertTrue(header.is_file())
            self.assertEqual(environment.include_paths, [str(header.parent)])
            self.assertIn("kSettingsPage", header.read_text(encoding="utf-8"))

    def test_all_pages_bundle_their_actual_assets(self):
        for name in PAGES:
            with self.subTest(page=name):
                document = render_page(name)
                parser = AssetReferences()
                parser.feed((WEB_ROOT / (name + ".html")).read_text(encoding="utf-8"))
                for kind, _, reference in parser.references:
                    asset = WEB_ROOT / reference.lstrip("/")
                    if kind == "svg":
                        self.assertIn("data:image/svg+xml;base64," + base64.b64encode(asset.read_bytes()).decode("ascii"), document)
                    else:
                        self.assertIn(asset.read_text(encoding="utf-8"), document)
                self.assertNotIn('<script src=', document)
                self.assertNotIn('rel="stylesheet"', document)
                self.assertNotIn("/preview/live", document)

    def test_header_preserves_public_symbols_and_skips_identical_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = generate_header(Path(directory) / "web_pages.generated.h")
            initial_time = path.stat().st_mtime_ns
            header = path.read_text(encoding="utf-8")
            for name, symbol in PAGES.items():
                self.assertIn('const char ' + symbol + '[] PROGMEM', header)
                self.assertIn(render_page(name), header)
            generate_header(path)
            self.assertEqual(path.stat().st_mtime_ns, initial_time)

    def test_asset_path_cannot_escape_source_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.html").write_text('<link rel="stylesheet" href="../secret.css">', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "escapes"):
                render_page("index", root)


class PreviewHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = PreviewServer(("127.0.0.1", 0))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.server.device = PreviewDevice()

    def test_raw_adc_probe_validates_gpio_and_audio_busy_without_sd_writes(self):
        initial_files = dict(self.server.device.files)
        self.assertEqual(self.request('/api/adc/raw?gpio=4')[0], 400)
        self.assertEqual(self.request('/api/adc/raw?gpio=abc')[0], 400)
        for gpio in (1, 2, 3, 9):
            code, payload, _ = self.request('/api/adc/raw?gpio=' + str(gpio))
            self.assertEqual(code, 200)
            result = json.loads(payload)
            self.assertEqual(result['gpio'], gpio)
            self.assertEqual(len(result['samples']), 128)
            self.assertTrue(all(0 <= sample <= 4095 for sample in result['samples']))
        self.assertEqual(self.server.device.files, initial_files)
        self.server.device.recording = True
        self.assertEqual(self.request('/api/adc/raw?gpio=1')[0], 409)
        self.server.device.recording = False
        self.server.device.signal_enabled = True
        self.assertEqual(self.request('/api/adc/raw?gpio=1')[0], 409)
        self.server.device.signal_enabled = False
        self.server.device.playing = '/REC00001.wav'
        self.server.device.play_until = time.monotonic() + 2
        self.assertEqual(self.request('/api/adc/raw?gpio=1')[0], 409)

    def test_dac_tone_is_timed_stoppable_and_rejects_bad_or_busy_requests(self):
        settings = {"frequency": "1000", "rate": "44100", "bits": "16", "format": "philips", "level": "50", "duration": "10"}
        self.assertEqual(self.request("/api/dac-tone", "POST", {**settings, "rate": "96000"})[0], 400)
        self.assertEqual(self.request("/api/dac-tone", "POST", {**settings, "duration": "11"})[0], 400)
        self.assertEqual(self.request("/api/dac-tone", "POST", settings)[0], 202)
        self.assertEqual(self.request("/api/dac-tone", "POST", settings)[0], 409)
        status, data, _ = self.request("/api/status")
        playback = json.loads(data)
        self.assertEqual(status, 200)
        self.assertEqual(playback["playbackTarget"], "radio")
        self.assertEqual(playback["playbackBytesTotal"], 44100 * 10 * 4)
        self.assertFalse(self.server.device.ptt_latched)
        self.server.device.play_until -= 5
        self.assertGreater(json.loads(self.request("/api/status")[1])["playbackBytesPlayed"], 0)
        self.assertEqual(self.request("/api/play/stop", "POST")[0], 200)
        self.assertEqual(json.loads(self.request("/api/status")[1])["playback"], "idle")
        for level in ("10", "100"):
            self.assertEqual(self.request("/api/dac-tone", "POST", {**settings, "level": level})[0], 202)
            self.assertEqual(self.request("/api/play/stop", "POST")[0], 200)
        self.server.device.recording = True
        self.assertEqual(self.request("/api/dac-tone", "POST", settings)[0], 409)
        self.server.device.recording = False
        for duration in (30, 60, 0):
            self.assertEqual(self.request("/api/dac-tone", "POST", {**settings, "duration": str(duration)})[0], 202)
            playback = json.loads(self.request("/api/status")[1])
            self.assertEqual(playback["playbackBytesTotal"], 44100 * duration * 4)
            if duration == 0:
                self.assertEqual(self.server.device.play_until, 0)
                self.server.device.tone_started_at -= 2
                self.assertGreater(json.loads(self.request("/api/status")[1])["playbackBytesPlayed"], 0)
                self.assertEqual(json.loads(self.request("/api/status")[1])["playback"], "playing")
            self.assertEqual(self.request("/api/play/stop", "POST")[0], 200)

    def test_removed_diagnostics_are_not_available_in_preview(self):
        self.assertEqual(self.request("/api/dac-demo", "POST")[0], 404)
        self.assertEqual(self.request("/api/wifi-test", "POST")[0], 404)
        self.assertFalse(self.server.device.recording)

    def test_wifi_noise_test_is_absent_but_regular_wifi_remains(self):
        root = WEB_ROOT.parent
        control = (root / "src" / "app_control.cpp").read_text(encoding="utf-8")
        server = (root / "src" / "web_server.cpp").read_text(encoding="utf-8")
        page = render_page("index")
        self.assertNotIn("appPollWifiTest", control)
        self.assertNotIn('server.on("/api/wifi-test"', server)
        self.assertNotIn('id="wifiTest"', page)
        self.assertIn('server.on("/api/wifi/connect"', server)

    def test_radio_volume_and_playback_progress(self):
        status, _, _ = self.request("/api/play/radio-volume?value=23", "POST")
        self.assertEqual(status, 200)
        status, _, _ = self.request("/api/play/radio-volume?value=101", "POST")
        self.assertEqual(status, 400)
        status, _, _ = self.request("/api/play?path=%2FREC00001.wav&target=radio", "POST")
        self.assertEqual(status, 200)
        status, peaks, _ = self.request("/api/play/waveform?path=%2FREC00001.wav")
        self.assertEqual(status, 200)
        self.assertGreater(max(json.loads(peaks)["peaks"]), 0)
        self.server.device.play_until -= 0.5
        status, body, _ = self.request("/api/status")
        playback = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(playback["radioVolume"], 23)
        self.assertGreater(playback["playbackBytesPlayed"], 0)
        self.assertLess(playback["playbackBytesPlayed"], playback["playbackBytesTotal"])

    def test_radio_boost_accepts_only_supported_values_and_is_independent(self):
        self.assertEqual(json.loads(self.request("/api/status")[1])["radioBoost"], 1)
        self.assertEqual(self.request("/api/play/radio-boost?value=16", "POST")[0], 200)
        for value in ("0", "3", "32", "-1", "wat"):
            self.assertEqual(self.request(f"/api/play/radio-boost?value={value}", "POST")[0], 400)
        status = json.loads(self.request("/api/status")[1])
        self.assertEqual(status["radioBoost"], 16)
        self.assertEqual(status["speakerBoost"], 1)

    def test_radio_dac_playback_reports_ptt_and_releases_on_pause_stop(self):
        status, _, _ = self.request("/api/play?path=%2FREC00001.wav&target=invalid", "POST")
        self.assertEqual(status, 400)
        status, _, _ = self.request("/api/play?path=%2FREC00001.wav&target=radio", "POST")
        self.assertEqual(status, 200)
        status, data, _ = self.request("/api/status")
        self.assertEqual(status, 200)
        playback = json.loads(data)
        self.assertTrue(playback["radioReady"])
        self.assertEqual(playback["playbackTarget"], "radio")
        self.assertEqual(playback["playback"], "playing")
        self.assertTrue(playback["radioPttActive"])
        self.assertFalse(self.server.device.ptt_latched)
        self.assertEqual(self.request("/api/play/pause?paused=1", "POST")[0], 200)
        self.assertFalse(json.loads(self.request("/api/status")[1])["radioPttActive"])
        status, _, _ = self.request("/api/play/stop", "POST")
        self.assertEqual(status, 200)
        status, data, _ = self.request("/api/status")
        self.assertEqual(json.loads(data)["playback"], "idle")
        self.assertFalse(json.loads(data)["radioPttActive"])

    def test_async_recording_pages_are_revision_pinned_bounded_and_preemptible(self):
        device = self.server.device
        device.files = {f"/Record{index:04d}.wav": device.wav for index in range(1005)}
        first_status, body, _ = self.request('/api/recordings?offset=0')
        self.assertEqual(first_status, 202)
        self.assertTrue(json.loads(body)["scanning"])
        status, body, _ = self.ready_recordings('?offset=0')
        self.assertEqual(status, 200)
        first = json.loads(body)
        self.assertEqual(first["total"], 1005)
        self.assertEqual([item["name"] for item in first["files"]], [f"Record{index:04d}.wav" for index in range(1004, 984, -1)])
        revision = first["revision"]
        self.assertIsNotNone(first["after"])
        query = '?' + urlencode({"offset": 20, "revision": revision, "after": first["after"]})
        self.assertEqual(self.request('/api/recordings' + query)[0], 202)
        self.assertEqual(self.request('/api/recordings?offset=0')[0], 200)
        status, body, _ = self.ready_recordings(query)
        second = json.loads(body)
        self.assertEqual(second["revision"], revision)
        self.assertEqual(second["next"], 40)
        self.assertFalse({item["path"] for item in first["files"]} & {item["path"] for item in second["files"]})
        self.assertLessEqual(len(device.recording_page_cache), 2)
        device.files["/New.wav"] = device.wav
        self.assertEqual(self.request('/api/recordings' + query)[0], 409)
        device.playing = "/New.wav"
        status, body, _ = self.request('/api/recordings')
        self.assertEqual(status, 202)
        self.assertTrue(json.loads(body)["busy"])
        self.assertIsNone(device.recording_page_pending)
        device.playing = ""
        status, body, _ = self.ready_recordings()
        self.assertEqual((status, json.loads(body)["total"]), (200, 1006))
        self.assertNotEqual(json.loads(body)["revision"], revision)
        self.assertEqual(self.request('/api/recordings?offset=-1')[0], 400)
        self.assertEqual(self.request('/api/recordings?offset=20&after=bad')[0], 400)

    def test_async_recording_archive_uses_recorded_time_not_insertion_order(self):
        device = self.server.device
        newest = "/2026-12-18/RadioMan261218_170000.wav"
        oldest = "/2026-11-01/RadioMan261101_230000.wav"
        middle = "/2026-12-17/RadioMan261217_230000.wav"
        device.files = {newest: device.wav, oldest: device.wav, middle: device.wav}
        device.file_manager.modified[oldest] = 2000000000
        status, content, _ = self.ready_recordings()
        self.assertEqual(status, 200)
        self.assertEqual([item["path"] for item in json.loads(content)["files"]], [newest, middle, oldest])

    def ready_recordings(self, query=""):
        for _ in range(10):
            result = self.request('/api/recordings' + query)
            if result[0] != 202:
                return result
        self.fail("Recording scan did not finish within bounded preview steps")

    def request(self, path, method="GET", params=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        body = urlencode(params) if params is not None else None
        connection.request(method, path, body=body,
                           headers=headers or ({"Content-Type": "application/x-www-form-urlencoded"} if body else {}))
        response = connection.getresponse()
        data = response.read()
        status, response_headers = response.status, dict(response.getheaders())
        connection.close()
        return status, data, response_headers

    def test_pages_navigation_and_assets_are_available(self):
        for path, name in (("/", "index"), ("/files", "files"), ("/settings", "settings"), ("/test", "test"), ("/radio", "radio"), ("/dac-test", "dac_test"), ("/automatic-replay", "automatic_replay")):
            with self.subTest(path=path):
                status, page, _ = self.request(path)
                self.assertEqual(status, 200)
                self.assertIn(b"[Offline]", page)
                self.assertIn(b"/preview/live", page)
                for asset_name in (("settings.css", "test.js", "live_audio.js") if name == "test" else (name + ".css", name + ".js")):
                    status, asset, _ = self.request('/' + asset_name)
                    self.assertEqual(status, 200)
                    self.assertGreater(len(asset), 100)
        self.assertEqual(self.request('/../platformio.ini')[0], 404)
        self.assertEqual(self.request('/test.css')[0], 404)

    def test_radio_read_requires_confirmation_and_interlocks_ptt(self):
        status, content, _ = self.request('/radio_channels.js')
        self.assertEqual(status, 200)
        self.assertIn(b'function channelRowChanges', content)
        self.assertEqual(json.loads(self.request('/api/radio')[1])["state"], "idle")
        self.assertEqual(self.request('/api/radio/image')[0], 409)
        self.assertEqual(self.request('/api/radio/read', 'GET')[0], 404)
        self.assertEqual(self.request('/api/radio/read', 'POST')[0], 400)
        self.assertEqual(self.request('/api/ptt-test/latch', 'POST')[0], 200)
        self.assertEqual(self.request('/api/radio/read', 'POST', {"confirm": "1"})[0], 409)
        self.request('/api/ptt-test/off', 'POST')
        self.assertEqual(self.request('/api/radio/read', 'POST', {"confirm": "1"})[0], 202)
        self.assertEqual(self.request('/api/radio/read', 'POST', {"confirm": "1"})[0], 409)
        self.assertEqual(self.request('/api/ptt-test/on', 'POST')[0], 409)
        self.assertEqual(self.request('/api/ptt-test/latch', 'POST')[0], 409)
        self.assertEqual(self.request('/api/radio/image')[0], 409)
        self.server.device.radio_started -= 3
        state = json.loads(self.request('/api/radio')[1])
        self.assertEqual(state["state"], "done")
        self.assertEqual(state["channels"][0]["rxHz"], 145500000)
        status, payload, headers = self.request('/api/radio/image')
        self.assertEqual(status, 200)
        self.assertIn(b'PREVIEW ONLY', payload)
        self.assertIn('preview-only.bin', headers['Content-Disposition'])
        self.assertEqual(self.request('/api/radio/write', 'POST')[0], 400)

    def test_radio_connection_check_requires_confirmation_and_preserves_snapshot(self):
        self.assertEqual(self.request('/api/radio/check', 'GET')[0], 404)
        self.assertEqual(self.request('/api/radio/check', 'POST')[0], 400)
        self.assertEqual(self.request('/api/ptt-test/latch', 'POST')[0], 200)
        self.assertEqual(self.request('/api/radio/check', 'POST', {"confirm": "1"})[0], 409)
        self.request('/api/ptt-test/off', 'POST')
        self.server.device.radio_started = time.monotonic() - 3
        before = json.loads(self.request('/api/radio')[1])
        self.assertEqual(self.request('/api/radio/check', 'POST', {"confirm": "1"})[0], 202)
        self.assertEqual(json.loads(self.request('/api/radio')[1])["state"], "checking")
        self.assertEqual(self.request('/api/radio/check', 'POST', {"confirm": "1"})[0], 409)
        self.assertEqual(self.request('/api/radio/read', 'POST', {"confirm": "1"})[0], 409)
        self.assertEqual(self.request('/api/ptt-test/on', 'POST')[0], 409)
        self.assertEqual(self.request('/api/radio/image')[0], 409)
        self.server.device.radio_check_started -= 1
        after = json.loads(self.request('/api/radio')[1])
        self.assertEqual(after["connectionState"], "connected")
        self.assertEqual(after["revision"], before["revision"])
        self.assertEqual(after["settings"], before["settings"])
        self.assertEqual(self.request('/api/radio/image')[0], 200)

    def test_radio_write_is_revision_bound_and_requires_explicit_confirmation(self):
        device = self.server.device
        self.assertEqual(device.api("POST", "/api/radio/write", {})[0], 400)
        device.radio_started = time.monotonic() - 3
        revision = device.api("GET", "/api/radio", {})[1]["revision"]
        patch = {"revision": revision, "changes": [{"group": "settings", "field": "squelch", "value": 7}]}
        self.assertEqual(device.api("POST", "/api/radio/write", {"confirm": "WRITE UV5R", "patch": json.dumps(patch)})[0], 202)
        self.assertEqual(device.api("POST", "/api/ptt-test/on", {})[0], 409)
        device.radio_started -= 3
        state = device.api("GET", "/api/radio", {})[1]
        self.assertTrue(state["writeVerified"])
        self.assertEqual(state["settings"]["squelch"], 7)
        self.assertNotEqual(state["revision"], revision)
        self.assertEqual(device.api("POST", "/api/radio/write", {"confirm": "WRITE UV5R", "patch": json.dumps(patch)})[0], 409)

    def test_radio_write_check_options_are_explicit_and_unverified_result_requires_read(self):
        for skip in (False, True):
            for verify in (False, True):
                with self.subTest(skipPreflight=skip, verifyAfterWrite=verify):
                    device = PreviewDevice()
                    device.radio_started = time.monotonic() - 3
                    revision = device.api("GET", "/api/radio", {})[1]["revision"]
                    change = {"group": "settings", "field": "squelch", "value": 7}
                    patch = {"revision": revision, "changes": [change],
                             "skipPreflight": skip, "verifyAfterWrite": verify}
                    status, state = device.api("POST", "/api/radio/write", {"confirm": "WRITE UV5R", "patch": json.dumps(patch)})
                    self.assertEqual(status, 202)
                    self.assertEqual(state["stage"], "write" if skip else "preflight")
                    self.assertEqual(state["preflightSkipped"], skip)
                    self.assertEqual(state["verificationEnabled"], verify)
                    device.radio_started -= 3
                    state = device.api("GET", "/api/radio", {})[1]
                    self.assertEqual(state["state"], "done" if verify else "unverified")
                    self.assertEqual(state["writeVerified"], verify)
                    if not verify:
                        self.assertEqual(state["revision"], "")
                        self.assertFalse(state["writeSupported"])
                        self.assertEqual(device.api("GET", "/api/radio/image", {})[0], 409)
                        self.assertEqual(device.api("POST", "/api/radio/write", {"confirm": "WRITE UV5R", "patch": json.dumps(patch)})[0], 409)
                        self.assertEqual(device.api("POST", "/api/radio/read", {"confirm": "1"})[0], 202)
                        device.radio_started -= 3
                        self.assertEqual(device.api("GET", "/api/radio", {})[1]["settings"]["squelch"], 7)
        device = PreviewDevice()
        device.radio_started = time.monotonic() - 3
        revision = device.api("GET", "/api/radio", {})[1]["revision"]
        for key in ("skipPreflight", "verifyAfterWrite"):
            patch = {"revision": revision, "changes": [{"group": "settings", "field": "squelch", "value": 7}], key: 1}
            self.assertEqual(device.api("POST", "/api/radio/write", {"confirm": "WRITE UV5R", "patch": json.dumps(patch)})[0], 409)
            self.assertEqual(device.radio_revision, 1)
        token = "0123456789abcdef"
        stage = {"confirm": "WRITE UV5R", "action": "begin", "token": token, "revision": revision,
                 "skipPreflight": True, "verifyAfterWrite": True}
        self.assertEqual(device.api("POST", "/api/radio/stage", stage)[0], 200)
        self.assertEqual(device.radio_write_sessions, 0)
        self.assertEqual(device.api("POST", "/api/radio/stage", {**stage, "token": "fedcba9876543210"})[0], 409)
        changes = json.loads((WEB_ROOT.parent / "configurations" / "radio-defaults.json").read_text(encoding="utf-8"))["changes"]
        for sequence, start in enumerate(range(0, len(changes), 32)):
            chunk = {"confirm": "WRITE UV5R", "action": "append", "token": token, "revision": revision,
                     "sequence": sequence, "changes": changes[start:start + 32]}
            self.assertEqual(device.api("POST", "/api/radio/stage", {**chunk, "sequence": sequence + 1})[0], 409)
            self.assertEqual(device.api("POST", "/api/radio/stage", chunk)[0], 200)
            self.assertEqual(device.radio_write_sessions, 0)
        commit = {"confirm": "WRITE UV5R", "action": "commit", "token": token, "revision": revision,
                  "sequence": (len(changes) + 31) // 32}
        self.assertEqual(device.api("POST", "/api/radio/stage", commit)[0], 202)
        self.assertEqual(device.radio_write_sessions, 1)
        device.radio_started -= 3
        result = device.api("GET", "/api/radio", {})[1]
        self.assertTrue(result["writeVerified"])
        self.assertEqual(next(channel for channel in result["channels"] if channel["number"] == 16)["name"], "PMR16")
        device = PreviewDevice()
        device.radio_started = time.monotonic() - 3
        revision = device.api("GET", "/api/radio", {})[1]["revision"]
        self.assertEqual(device.api("POST", "/api/radio/stage", {**stage, "revision": revision, "verifyAfterWrite": False})[0], 200)
        self.assertEqual(device.api("POST", "/api/radio/stage", {"confirm": "WRITE UV5R", "action": "append", "token": token,
                 "revision": revision, "sequence": 0, "changes": changes[:32]})[0], 200)
        self.assertEqual(device.api("POST", "/api/radio/stage", {"confirm": "WRITE UV5R", "action": "commit", "token": token,
                 "revision": revision, "sequence": 1})[0], 202)
        device.radio_started -= 3
        result = device.api("GET", "/api/radio", {})[1]
        self.assertEqual(result["state"], "unverified")
        self.assertFalse(result["writeVerified"])
        self.assertEqual(device.api("GET", "/api/radio/image", {})[0], 409)

    def test_radio_realtime_supports_multiple_fields_and_requires_block_verification(self):
        device = PreviewDevice()
        device.radio_started = time.monotonic() - 3
        state = device.api("GET", "/api/radio", {})[1]
        self.assertEqual(state["readElapsedMs"], 2000)
        change = {"group": "settings", "field": "squelch", "value": 7}
        patch = {"revision": state["revision"], "changes": [change, {"group": "settings", "field": "vox", "value": 2}], "skipPreflight": True,
                 "verifyAfterWrite": True, "verifyChangedOnly": True}
        for invalid in ({**patch, "verifyAfterWrite": False},
                        {**patch, "verifyChangedOnly": 1}):
            self.assertEqual(device.api("POST", "/api/radio/write", {"confirm": "WRITE UV5R", "patch": json.dumps(invalid)})[0], 409)
        self.assertEqual(device.api("POST", "/api/radio/write", {"confirm": "WRITE UV5R", "patch": json.dumps(patch)})[0], 202)
        device.radio_started -= 3
        state = device.api("GET", "/api/radio", {})[1]
        self.assertEqual(state["verificationScope"], "changed-blocks")
        self.assertTrue(state["writeVerified"])
        self.assertEqual(state["settings"]["squelch"], 7)
        self.assertEqual(state["settings"]["vox"], 2)

    def test_radio_startup_messages_are_editable_and_adjacent_fields_protected(self):
        device = PreviewDevice()
        device.radio_started = time.monotonic() - 3
        def write(changes):
            state = device.api("GET", "/api/radio", {})[1]
            patch = {"revision": state["revision"], "changes": changes, "verifyChangedOnly": True}
            return device.api("POST", "/api/radio/write", {"confirm": "WRITE UV5R", "patch": json.dumps(patch)})[0]
        for field, value in (("line1", "TOO-LONG"), ("line1", "BAD\n"), ("alternateLine1", "NO")):
            self.assertEqual(write([{"group": "startup", "field": field, "value": value}]), 400)
        before = device.api("GET", "/api/radio", {})[1]["startup"].copy()
        self.assertEqual(write([{"group": "startup", "field": "line1", "value": "KISLAC "},
                                {"group": "startup", "field": "line2", "value": ""}]), 202)
        device.radio_started -= 3
        state = device.api("GET", "/api/radio", {})[1]
        self.assertTrue(state["writeVerified"])
        self.assertEqual((state["startup"]["line1"], state["startup"]["line2"]), ("KISLAC", ""))
        self.assertEqual(state["startup"]["alternateLine1"], before["alternateLine1"])
        self.assertEqual(state["firmware"], "N5R2407BFB297")

    def test_radio_channel_creation_and_deletion_are_revision_bound(self):
        device = PreviewDevice()
        device.radio_started = time.monotonic() - 3
        def write(changes):
            state = device.api("GET", "/api/radio", {})[1]
            patch = {"revision": state["revision"], "changes": changes, "verifyChangedOnly": True}
            return device.api("POST", "/api/radio/write", {"confirm": "WRITE UV5R", "patch": json.dumps(patch)})[0]
        def change(field, value=1):
            return {"group": "channel", "index": 127, "field": field, "value": value}
        self.assertEqual(write([change("name", "NEW")]), 400)
        self.assertEqual(write([change("create"), change("rxHz", 446006250), change("name", "New")]), 202)
        device.radio_started -= 3
        state = device.api("GET", "/api/radio", {})[1]
        channel = next(item for item in state["channels"] if item["number"] == 127)
        self.assertEqual((channel["name"], channel["rxHz"], channel["txHz"], channel["powerRaw"]), ("NEW", 446006250, None, 1))
        self.assertEqual(write([change("create")]), 400)
        self.assertEqual(write([change("delete")]), 202)
        device.radio_started -= 3
        self.assertNotIn(127, [item["number"] for item in device.api("GET", "/api/radio", {})[1]["channels"]])
        self.assertEqual(write([change("delete")]), 400)

    def test_radio_default_backup_is_available_and_visible_from_root(self):
        device = PreviewDevice()
        self.assertIn("/baofeng_uv-5r_configurations/Default-PMR446.json", device.files)
        self.assertIn("baofeng_uv-5r_configurations", [entry["name"] for entry in device.api("GET", "/api/files", {})[1]["items"]])
        self.assertEqual({item["name"] for item in device.api("GET", "/api/files", {"dir": "/baofeng_uv-5r_configurations"})[1]["items"]},
                 {"Default-PMR446.json", "Kislac_WithPMR446.json"})
        self.assertNotIn("/baofeng_uv-5r_configurations/Default-PMR446.json", PreviewDevice("missing-sd").files)

    def test_record_stop_and_audio_range(self):
        status, name, _ = self.request('/api/start', 'POST')
        self.assertEqual(status, 200)
        self.assertEqual(self.request('/api/files')[0], 409)
        self.assertEqual(self.request('/api/start', 'POST')[0], 409)
        self.assertEqual(self.request('/api/stop', 'POST')[0], 200)
        files = json.loads(self.ready_recordings()[1])["files"]
        self.assertEqual(files[0]["path"], name.decode())
        self.assertRegex(name.decode(), r'^/2000-01-01/RadioMan000101_\d{6}\.wav$')
        status, audio, headers = self.request('/file?path=' + name.decode(), headers={"Range": "bytes=0-43"})
        self.assertEqual(status, 206)
        self.assertEqual(len(audio), 44)
        self.assertEqual(audio[:4], b'RIFF')
        self.assertIn('Content-Range', headers)
        self.assertEqual(self.request('/file?path=' + name.decode(), headers={"Range": "bytes=999999-"})[0], 416)

    def test_microphone_recording_uses_same_wav_and_excludes_adc(self):
        self.assertTrue(json.loads(self.request('/api/status')[1])["micReady"])
        status, name, _ = self.request('/api/mic/start', 'POST')
        self.assertEqual(status, 200)
        state = json.loads(self.request('/api/status')[1])
        self.assertEqual((state["state"], state["recordSource"]), ("recording", "microphone"))
        self.assertEqual(self.request('/api/start', 'POST')[0], 409)
        self.assertEqual(self.request('/api/mic/start', 'POST')[0], 409)
        self.assertEqual(self.request('/api/stop', 'POST')[0], 200)
        self.assertRegex(name.decode(), r'^/2000-01-01/MicMan000101_\d{6}\.wav$')
        self.assertEqual(json.loads(self.ready_recordings()[1])["files"][0]["path"], name.decode())
        self.assertEqual(self.request('/file?path=' + name.decode())[1][:4], b'RIFF')
        self.server.device = PreviewDevice("missing-sd")
        self.assertFalse(json.loads(self.request('/api/status')[1])["micReady"])
        self.assertEqual(self.request('/api/mic/start', 'POST')[0], 409)

    def test_dated_folder_zip_and_confirmed_delete(self):
        self.assertEqual(self.request('/api/time')[0], 200)
        for endpoint in ('/api/start', '/api/mic/start'):
            name = self.request(endpoint, 'POST')[1].decode()
            self.assertEqual(self.request('/api/stop', 'POST')[0], 200)
            self.assertIn(name, self.server.device.files)
        items = json.loads(self.request('/api/files')[1])['items']
        self.assertIn('/2000-01-01', [item['path'] for item in items if item['directory']])
        folder = json.loads(self.request('/api/files?dir=/2000-01-01')[1])['items']
        self.assertEqual({item['path'] for item in folder}, {item for item in self.server.device.files
                                                      if item.startswith('/2000-01-01/')})
        status, archive, headers = self.request('/api/files/download?path=/2000-01-01')
        self.assertEqual((status, headers['Content-Type']), (200, 'application/zip'))
        with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
            self.assertEqual(set(zipped.namelist()), {'2000-01-01/' + item['name'] for item in folder})
            self.assertTrue(all(zipped.read(item).startswith(b'RIFF') for item in zipped.namelist()))
        self.assertEqual(self.request('/api/files/delete', 'POST', {'path': '/2000-01-01'})[0], 400)
        self.assertEqual(self.request('/api/files/delete', 'POST', {'path': '/', 'confirm': '1'})[0], 400)
        self.assertEqual(self.request('/api/files/delete', 'POST', {'path': '/../Archive', 'confirm': '1'})[0], 400)
        self.assertEqual(self.request('/api/files/delete', 'POST', {'path': '/2000-01-01', 'confirm': '1'})[0], 200)
        self.assertEqual(self.request('/api/files?dir=/2000-01-01')[0], 404)
        self.assertEqual(self.request('/api/files/download?path=/2000-01-01')[0], 400)
        self.assertEqual(self.ready_recordings()[0], 200)

    def test_folders_precede_files_across_page_boundaries(self):
        device = self.server.device
        for number in range(22):
            device.directories.add(f'/Folder{number:02d}')
        for number in range(25):
            device.files[f'/Sample{number:02d}.wav'] = device.wav
        pages = [json.loads(self.request('/api/files')[1])]
        while pages[-1]['next']:
            query = urlencode({'after': pages[-1]['next'], 'revision': pages[-1]['revision']})
            pages.append(json.loads(self.request('/api/files?' + query)[1]))
        self.assertEqual(pages[-1]['next'], None)
        self.assertEqual([len(page['items']) for page in pages], [20, 20, 12])
        items = [item for page in pages for item in page['items']]
        self.assertTrue(all(item['directory'] for item in items[:25]))
        self.assertTrue(all(not item['directory'] for item in items[25:]))
        self.assertIn('/performance-logs', [item['path'] for item in items])
        self.assertIn('/baofeng_uv-5r_configurations', [item['path'] for item in items])
        self.assertEqual(len({item['path'] for item in items}), 52)

    def test_same_second_names_do_not_overwrite_and_busy_delete_is_rejected(self):
        self.assertEqual(self.request('/api/time', 'POST', {'local': '2026-10-28T23:25'})[0], 200)
        first = self.request('/api/start', 'POST')[1].decode()
        self.assertEqual(self.request('/api/files/delete', 'POST',
                                      {'path': '/2026-10-28', 'confirm': '1'})[0], 409)
        self.assertEqual(self.request('/api/stop', 'POST')[0], 200)
        second = self.request('/api/start', 'POST')[1].decode()
        self.assertEqual(self.request('/api/stop', 'POST')[0], 200)
        self.assertEqual(second, first[:-4] + '_01.wav')
        self.assertEqual(self.request('/api/files/delete', 'POST', {'path': first, 'confirm': '1'})[0], 200)
        self.assertNotIn(first, self.server.device.files)
        self.assertIn(second, self.server.device.files)

    def test_microphone_meter_idle_recording_and_shutdown(self):
        files_before = dict(self.server.device.files)
        self.assertEqual(self.request('/api/mic/signal/on', 'POST')[0], 200)
        meter = json.loads(self.request('/api/mic/signal')[1])
        self.assertTrue(meter['enabled'] and meter['active'])
        self.assertGreater(meter['peak'], meter['rms'])
        self.assertEqual(self.server.device.files, files_before)
        self.assertEqual(self.request('/api/signal/on', 'POST')[0], 409)
        self.assertEqual(self.request('/api/mic/start', 'POST')[0], 200)
        self.assertTrue(json.loads(self.request('/api/mic/signal')[1])['active'])
        self.assertEqual(self.request('/api/mic/signal/off', 'POST')[0], 200)
        self.assertFalse(json.loads(self.request('/api/mic/signal')[1])['enabled'])
        self.assertEqual(self.request('/api/stop', 'POST')[0], 200)
        self.assertEqual(self.request('/api/mic/signal/on', 'POST')[0], 200)
        self.server.device.mic_signal_polled_at -= 5
        self.assertFalse(json.loads(self.request('/api/mic/signal')[1])['enabled'])
        self.assertEqual(self.request('/api/signal/on', 'POST')[0], 200)
        self.assertEqual(self.request('/api/mic/signal/on', 'POST')[0], 409)
        self.server.device = PreviewDevice('missing-sd')
        self.assertEqual(self.request('/api/mic/signal/on', 'POST')[0], 503)

    def test_settings_validate_before_mutation(self):
        self.assertEqual(self.request('/api/settings', 'POST', {"screenOffMinutes": "0", "wifiAutoOffMinutes": "999"})[0], 200)
        status, _, _ = self.request('/api/settings', 'POST', {"screenOffMinutes": "5", "wifiAutoOffMinutes": "1000"})
        self.assertEqual(status, 400)
        settings = json.loads(self.request('/api/settings')[1])
        self.assertEqual(settings["screenOffMinutes"], 0)
        self.assertEqual(settings["wifiAutoOffMinutes"], 999)

    def test_radio_tot_settings_validate_and_retain_saved_value(self):
        self.assertEqual(json.loads(self.request('/api/settings')[1])['radioTotSeconds'], 60)
        self.assertEqual(self.request('/api/settings', 'POST',
                        {'screenOffMinutes': '5', 'radioTotSeconds': '90'})[0], 200)
        for value in ('0', '9', '601', 'abc', '-1'):
            with self.subTest(value=value):
                self.assertEqual(self.request('/api/settings', 'POST',
                                 {'screenOffMinutes': '6', 'radioTotSeconds': value})[0], 400)
        settings = json.loads(self.request('/api/settings')[1])
        self.assertEqual(settings['radioTotSeconds'], 90)
        self.assertEqual(settings['screenOffMinutes'], 5)

    def test_language_setting_validates_and_restores_saved_selection(self):
        for path in ('/', '/files', '/settings', '/test', '/radio', '/dac-test'):
            status, content, _ = self.request(path)
            self.assertEqual(status, 200)
            self.assertIn(b'window.RR_LANGUAGES', content)
            self.assertIn(b'window.RR_I18N', content)
        self.assertEqual(json.loads(self.request('/api/settings')[1])["language"], "hu")
        self.assertEqual(self.request('/api/language', 'POST', {"language": "en"})[0], 200)
        self.assertEqual(json.loads(self.request('/api/settings')[1])["language"], "en")
        for language in ("", "invalid", "EN", "../en"):
            with self.subTest(language=language):
                self.assertEqual(self.request('/api/language', 'POST', {"language": language})[0], 400)
                self.assertEqual(json.loads(self.request('/api/settings')[1])["language"], "en")
        self.server.device = PreviewDevice(saved_language="en")
        self.assertEqual(json.loads(self.request('/api/settings')[1])["language"], "en")
        self.assertEqual(self.request('/api/language', 'POST', {"language": "hu"})[0], 200)
        self.assertEqual(json.loads(self.request('/api/settings')[1])["language"], "hu")

    def test_clock_manual_timezone_dst_and_restored_date(self):
        clock = lambda: json.loads(self.request('/api/time')[1])
        self.assertEqual((clock()['source'], clock()['local'][:10]), ('default', '2000-01-01'))
        self.assertEqual(clock()['zone'], 0)
        self.assertEqual(self.request('/api/time', 'POST', {'local': '2026-02-29T12:00'})[0], 400)
        self.assertEqual(self.request('/api/time', 'POST', {'local': '2026-03-29T02:30'})[0], 400)
        self.assertEqual(self.request('/api/time/zone', 'POST', {'zone': '29'})[0], 400)
        self.assertEqual(self.request('/api/time', 'POST', {'local': '2026-07-01T12:34'})[0], 200)
        self.assertEqual((clock()['local'][:16], clock()['source']), ('2026-07-01T12:34', 'manual'))
        self.assertEqual(self.request('/api/time/zone', 'POST', {'zone': '1'})[0], 200)
        self.assertEqual(clock()['local'][:16], '2026-07-01T10:34')
        self.assertEqual(self.request('/api/time/zone', 'POST', {'zone': '17'})[0], 200)
        self.assertEqual(clock()['local'][:16], '2026-07-01T13:34')
        saved = self.server.device.saved_epoch, self.server.device.clock_zone
        self.server.device = PreviewDevice(saved_clock=saved)
        self.assertEqual((clock()['source'], clock()['zone'], clock()['local'][:16]),
                         ('saved', 17, '2026-07-01T13:34'))
        self.assertEqual(self.request('/api/time', 'POST', {'local': '2026-07-02T23:59'})[0], 200)
        self.server.device.clock_started_at -= 120
        self.assertEqual(clock()['local'][:10], '2026-07-03')
        self.assertEqual(self.server.device.saved_day.isoformat(), '2026-07-03')

    def test_clock_reports_sync_only_after_wifi_success(self):
        clock = lambda: json.loads(self.request('/api/time')[1])
        self.assertEqual(self.request('/api/wifi/connect', 'POST',
                                      {'ssid': 'Workshop WiFi', 'password': 'dummy', 'keepApHost': '1'})[0], 202)
        self.assertEqual(clock()['source'], 'default')
        deadline, ssid, keep = self.server.device.pending_network
        self.server.device.pending_network = (deadline - 2, ssid, keep)
        self.assertEqual(clock()['source'], 'internet')
        self.assertEqual(self.request('/api/time', 'POST', {'local': '2026-01-02T12:00'})[0], 200)
        self.assertEqual(clock()['source'], 'manual')
        self.assertEqual(self.request('/api/wifi/forget', 'POST')[0], 200)
        self.assertEqual(clock()['source'], 'manual')

    def test_phone_clock_sync_threshold_and_source_priority(self):
        clock = lambda: json.loads(self.request('/api/time')[1])
        phone_epoch = 1793690000
        sync = lambda epoch: self.request('/api/time/auto', 'POST', {'epoch': str(epoch)})
        for invalid in ('', '0', '-1', '1793690000.5', 'not-a-date', '4102444800'):
            self.assertEqual(sync(invalid)[0], 400)
        self.assertEqual(sync(phone_epoch)[0], 200)
        self.assertEqual(clock()['source'], 'phone')
        self.assertLessEqual(abs(clock()['epoch'] - phone_epoch), 2)
        saved = self.server.device.saved_epoch
        self.assertEqual(sync(phone_epoch + 29)[0], 200)
        self.assertEqual(self.server.device.saved_epoch, saved)
        self.assertEqual(sync(phone_epoch + 31)[0], 200)
        self.assertEqual(self.server.device.saved_epoch, phone_epoch + 31)
        self.assertEqual(self.request('/api/time', 'POST', {'local': '2026-11-03T12:00'})[0], 200)
        self.assertEqual(sync(phone_epoch + 3600)[0], 200)
        self.assertEqual(clock()['source'], 'manual')
        self.server.device.clock_source = 'rtc'
        self.assertEqual(sync(phone_epoch + 7200)[0], 200)
        self.assertEqual(clock()['source'], 'rtc')
        self.server.device.clock_source = 'internet'
        self.assertEqual(sync(phone_epoch + 10800)[0], 200)
        self.assertEqual(clock()['source'], 'internet')

    def test_sta_without_ntp_accepts_phone_time(self):
        self.server.device = PreviewDevice('wifi-no-ntp')
        self.assertEqual(self.request('/api/wifi/connect', 'POST',
                                      {'ssid': 'Offline LAN', 'password': 'dummy'})[0], 202)
        deadline, ssid, keep = self.server.device.pending_network
        self.server.device.pending_network = (deadline - 2, ssid, keep)
        self.assertEqual(json.loads(self.request('/api/status')[1])['wifi']['mode'], 'STA')
        self.assertEqual(json.loads(self.request('/api/time')[1])['source'], 'default')
        self.assertEqual(self.request('/api/time/auto', 'POST', {'epoch': '1793690000'})[0], 200)
        self.assertEqual(json.loads(self.request('/api/time')[1])['source'], 'phone')

    def test_ptt_test_requires_explicit_pulse_and_expires_without_extension(self):
        status = lambda: json.loads(self.request('/api/ptt-test')[1])
        self.assertEqual(status(), {"active": False, "pulseMs": 1000})
        self.assertEqual(self.request('/api/ptt-test/on')[0], 404)
        self.assertEqual(self.request('/api/ptt-test/on', 'POST')[0], 200)
        deadline = self.server.device.ptt_until
        self.assertTrue(status()["active"])
        self.assertEqual(self.request('/api/ptt-test/on', 'POST')[0], 409)
        self.assertEqual(self.server.device.ptt_until, deadline)
        self.server.device.ptt_until = time.monotonic() - 0.01
        self.assertFalse(status()["active"])
        self.assertEqual(self.request('/api/ptt-test/on', 'POST')[0], 200)
        self.assertEqual(self.request('/api/ptt-test/off', 'POST')[0], 200)
        self.assertFalse(status()["active"])

    def test_ptt_latch_stays_on_until_explicitly_switched_off(self):
        status = lambda: json.loads(self.request('/api/ptt-test')[1])
        self.assertEqual(self.request('/api/ptt-test/latch')[0], 404)
        self.assertEqual(self.request('/api/ptt-test/on', 'POST')[0], 200)
        self.assertEqual(self.request('/api/ptt-test/latch', 'POST')[0], 409)
        self.assertEqual(self.request('/api/ptt-test/off', 'POST')[0], 200)
        self.assertEqual(self.request('/api/ptt-test/latch', 'POST')[0], 200)
        self.assertTrue(status()['active'])
        self.assertEqual(self.request('/api/ptt-test/latch', 'POST')[0], 409)
        self.assertEqual(self.request('/api/ptt-test/on', 'POST')[0], 409)
        self.server.device.ptt_until = time.monotonic() - 2
        self.assertTrue(status()['active'])
        self.assertEqual(self.request('/api/ptt-test/off', 'POST')[0], 200)
        self.assertFalse(status()['active'])
        self.assertEqual(self.request('/api/ptt-test/off', 'POST')[0], 200)

    def test_signal_and_network_operations(self):
        self.assertEqual(self.request('/api/signal/on', 'POST')[0], 200)
        signal = json.loads(self.request('/api/signal')[1])
        self.assertTrue(signal["active"])
        self.assertGreater(signal["peak"], signal["rms"])
        self.assertEqual(self.request('/api/wifi/scan', 'POST')[0], 202)
        self.server.device.scan_started -= 1
        self.assertEqual(len(json.loads(self.request('/api/wifi/scan')[1])["networks"]), 2)
        self.assertEqual(self.request('/api/wifi/connect', 'POST', {"ssid": "Workshop WiFi", "password": "dummy", "keepApHost": "1"})[0], 202)
        deadline, ssid, keep = self.server.device.pending_network
        self.server.device.pending_network = (deadline - 2, ssid, keep)
        wifi = json.loads(self.request('/api/wifi/status')[1])
        self.assertEqual(wifi["mode"], "AP+STA")
        self.assertNotIn("password", wifi)
        self.assertEqual(self.request('/api/wifi/forget', 'POST')[0], 200)
        self.assertFalse(json.loads(self.request('/api/wifi/status')[1])["hasSavedNetwork"])

    def test_missing_sd_scenario(self):
        self.server.device = PreviewDevice("missing-sd")
        self.assertFalse(json.loads(self.request('/api/status')[1])["ready"])
        self.assertEqual(self.request('/api/start', 'POST')[0], 409)

    def test_failed_connection_scenario_does_not_save_network(self):
        device = PreviewDevice("wifi-failure")
        self.server.device = device
        self.request('/api/wifi/connect', 'POST', {"ssid": "Unavailable network"})
        deadline, ssid, keep = device.pending_network
        device.pending_network = (deadline - 2, ssid, keep)
        wifi = json.loads(self.request('/api/wifi/status')[1])
        self.assertEqual(wifi["mode"], "AP")
        self.assertFalse(wifi["hasSavedNetwork"])


if __name__ == "__main__":
    unittest.main()