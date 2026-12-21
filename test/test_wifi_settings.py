import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scripts.preview_web import PreviewDevice
from scripts.web_assets import load_languages

ROOT = Path(__file__).resolve().parents[1]


BROWSER_TEST = r'''
const assert = require('node:assert/strict'), fs = require('node:fs'), vm = require('node:vm');
const source = fs.readFileSync('web/settings.js', 'utf8');
const nodes = new Map(), pending = [], calls = [];
let hold = false, accepted = true, state = {apPasswordSet:false,publicIpState:'offline'};
const context = vm.createContext({URLSearchParams,AbortSignal,wifiStatus:{},wifiSummary:()=>'',setInterval(){},
    confirm:()=>accepted,
    document:{querySelector(id){if(!nodes.has(id))nodes.set(id,{value:'',addEventListener(){},reportValidity:()=>true});return nodes.get(id)}},
    fetch(url,options){calls.push([url,options]);return hold ? new Promise(resolve=>pending.push(resolve)) :
        Promise.resolve({ok:true,json:async()=>state})}});
vm.runInContext(source.slice(source.indexOf('const apPasswordForm'),source.indexOf('const clockForm')),context);
const run = code=>vm.runInContext(code,context);
(async()=>{
    nodes.get('#apPassword').value = 'unsaved secret';
    run('showWifiDetails({apPasswordSet:true,publicIp:"85.66.52.153",publicIpState:"available"})');
    assert.equal(nodes.get('#apPassword').value,'unsaved secret');
    assert.equal(nodes.get('#publicIpValue').textContent,'85.66.52.153');
    for(const [status,label] of [['offline','No STA connection'],['checking','Checking Internet...'],['unavailable','Unavailable']]){
        run(`showWifiDetails({publicIpState:'${status}'})`);assert.equal(nodes.get('#publicIpState').textContent,label);
    }
    state = {apPasswordSet:true,apRestartPending:true};
    await run('saveApPassword("a &+=?<>b")');
    assert.equal(calls[0][0],'/api/wifi/ap-password');
    assert.equal(calls[0][1].method,'POST');
    assert.equal(calls[0][1].body.get('password'),'a &+=?<>b');
    assert.equal(nodes.get('#apPassword').value,'');
    assert.match(nodes.get('#apPasswordResult').textContent,/Reconnect/);
    accepted = false;let count = calls.length;
    await run('saveApPassword("")');assert.equal(calls.length,count);
    accepted = true;await run('saveApPassword("")');
    assert.equal(calls[count][1].body.get('password'),'');
    await new Promise(resolve=>setImmediate(resolve));
    hold = true;count = calls.length;
    const first = run('refreshWifiDetails()');await run('refreshWifiDetails()');
    assert.equal(calls.length,count+1);
    pending[0]({ok:false});await first;assert.equal(run('wifiStatusPending'),false);
})().catch(error=>{console.error(error);process.exitCode=1});
'''


class WifiSettingsTests(unittest.TestCase):
    def test_browser_password_submission_and_status_backpressure(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for Wi-Fi browser regression")
        result = subprocess.run([node, "-"], input=BROWSER_TEST, cwd=ROOT, capture_output=True,
                                text=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_wifi_labels_have_matching_translations(self):
        catalogs = load_languages()
        for area, labels in {"oled": ("AP password:", "Open network", "Clear AP password?", "Public Internet IP:",
                                     "Forget STA network?", "Checking Internet...", "AP password cleared"),
                             "web": ("AP password (optional)", "Save AP password", "Clear AP password", "Password protected",
                                     "AP change pending...", "Public Internet IP:", "Checking Internet...", "No STA connection",
                                     "Invalid AP password or Wi-Fi change unavailable")}.items():
            for label in labels:
                self.assertIn(label, catalogs["en"][area])
                self.assertIn(label, catalogs["hu"][area])
                self.assertNotEqual(catalogs["en"][area][label], catalogs["hu"][area][label])

    def test_preview_ap_password_and_public_ip_states(self):
        device = PreviewDevice()
        self.assertFalse(device.wifi["apPasswordSet"])
        self.assertEqual(device.wifi["publicIpState"], "offline")
        for password in (None, "short", "x" * 64, "bad\npassword", "bad\0password", "nonascii\u00e9"):
            params = {} if password is None else {"password": password}
            self.assertEqual(device.api("POST", "/api/wifi/ap-password", params)[0], 400)
        for password in ("12345678", "x" * 63, "a &+=?<>b"):
            code, status = device.api("POST", "/api/wifi/ap-password", {"password": password})
            self.assertEqual(code, 202)
            self.assertTrue(status["apPasswordSet"])
            self.assertNotIn(password, str(status))
            self.assertEqual(device.ap_password, password)
        device.api("POST", "/api/wifi/connect", {"ssid": "Home", "keepApHost": "1"})
        self.assertEqual(device.api("POST", "/api/wifi/ap-password", {"password": ""})[0], 400)
        device.pending_network = (0, "Home", True)
        device.tick()
        self.assertEqual(device.wifi["publicIpState"], "available")
        self.assertEqual(device.wifi["publicIp"], "203.0.113.42")
        device.api("POST", "/api/wifi/forget", {})
        self.assertTrue(device.wifi["apPasswordSet"])
        self.assertEqual(device.wifi["publicIp"], "")
        self.assertEqual(device.api("POST", "/api/wifi/ap-password", {"password": ""})[0], 202)
        self.assertFalse(device.wifi["apPasswordSet"])
        failed = PreviewDevice("wifi-no-ntp")
        failed.pending_network = (0, "No Internet", False)
        failed.tick()
        self.assertEqual(failed.wifi["publicIpState"], "unavailable")

    def test_oled_wifi_secret_and_reset_have_separate_confirmed_navigation(self):
        source = (ROOT / "src/display.cpp").read_text(encoding="utf-8")
        drawing = source.split('void drawWifi()', 1)[1].split('void refreshBrowseRows()', 1)[0]
        for marker in ('wifiManagerApPassword()', 'wifiManagerPublicIp()', '"AP password:"',
                       '"Public Internet IP:"', 'substring(offset, offset + 25)', 'if (wifiConfirm)'):
            self.assertIn(marker, drawing)
        press = source.split('void onPress()', 1)[1].split('} else if (tile == kWifiTile) {', 1)[1].split('} else if (tile == kPttTile)', 1)[0]
        self.assertIn('if (!wifiConfirm) wifiConfirm = true;', press)
        self.assertIn('wifiManagerSetApPassword("")', press)
        self.assertIn('wifiManagerForget()', press)
        self.assertIn('wifiPage = (wifiPage + (steps % 4) + 4) % 4', source)

    def test_firmware_ap_persistence_and_background_lookup_contract(self):
        source = (ROOT / "src/wifi_manager.cpp").read_text(encoding="utf-8")
        self.assertIn('getString(kApPasswordKey, "")', source)
        self.assertIn('putString(kApPasswordKey, password)', source)
        self.assertIn('preferences.remove(kApPasswordKey)', source)
        self.assertNotIn('WiFi.softAP(kApSsid)', source)
        status = source.split('String wifiManagerStatusJson()', 1)[1].split('String wifiManagerModeName()', 1)[0]
        self.assertIn('"apPasswordSet"', status)
        self.assertNotIn('apPassword.c_str()', status)
        poll = source.split('void wifiManagerPoll()', 1)[1].split('void wifiManagerNotifyActivity()', 1)[0]
        self.assertNotIn('esp_http_client_perform', poll)
        self.assertIn('pollPublicIp(now, stationConnected, busy)', poll)
        self.assertIn('xQueueReceive(publicIpResults, &result, 0)', source)
        self.assertIn('xTaskCreate(publicIpWorker', source)
        self.assertIn('config.disable_auto_redirect = true', source)
        self.assertIn('result.length + event->data_len >= sizeof(result.address)', source)
        server = (ROOT / "src/web_server.cpp").read_text(encoding="utf-8")
        route = server.split('server.on("/api/wifi/ap-password"', 1)[1].split('server.on(', 1)[0]
        self.assertIn('server.hasArg("password")', route)
        self.assertIn('server.arg("password")', route)

    def test_native_ap_password_and_public_ip_cache(self):
        compiler = shutil.which("g++")
        fallback = Path.home() / ".platformio/packages/toolchain-gccmingw32/bin/g++.exe"
        if compiler is None and fallback.is_file():
            compiler = str(fallback)
        if compiler is None:
            self.skipTest("Host g++ required for Wi-Fi rules")
        setter = (ROOT / "src/wifi_manager.cpp").read_text(encoding="utf-8").split(
            'bool wifiManagerSetApPassword(const String &password)', 1)[1].split('String wifiManagerPublicIp()', 1)[0]
        source = r'''
#include "wifi_rules.h"
#include <assert.h>
#include <string>
struct String : std::string {
    using std::string::string;
    bool isEmpty() const { return empty(); }
};
enum class Mode { ap, connecting };
enum class CaptureState { idle, active };
enum class PlaybackState { idle, active };
Mode mode = Mode::ap;
bool capturing = false, playing = false, scanning = false;
bool scanRunning = false, apRestartPending = false, apActive = true;
bool canOpen = true, canWrite = true, hasKey = false;
int liveClient = -1;
String apPassword, storedPassword;
uint32_t apRestartAt = 0;
const char *kApPasswordKey = "apPassword", *kNamespace = "radio-recorder";
CaptureState recorderState() { return capturing ? CaptureState::active : CaptureState::idle; }
PlaybackState playbackGetState() { return playing ? PlaybackState::active : PlaybackState::idle; }
int liveAudioClient() { return liveClient; }
bool hasApInterface() { return apActive; }
uint32_t millis() { return 100; }
void wifiManagerNotifyActivity() {}
struct Preferences {
    bool begin(const char *, bool) { return canOpen; }
    bool isKey(const char *) { return hasKey; }
    bool remove(const char *) { if (!canWrite) return false; hasKey = false; storedPassword = ""; return true; }
    size_t putString(const char *, const String &value) {
        if (!canWrite) return 0;
        hasKey = true; storedPassword = value; return value.length();
    }
    void end() {}
};
bool wifiManagerSetApPassword(const String &password)
''' + setter + r'''
int main() {
    assert(wifiManagerSetApPassword("12345678"));
    assert(hasKey && storedPassword == "12345678" && apPassword == storedPassword);
    assert(apRestartPending && apRestartAt == 2100);
    canWrite = false;
    assert(!wifiManagerSetApPassword("abcdefgh")); assert(apPassword == "12345678");
    assert(!wifiManagerSetApPassword("")); assert(hasKey && apPassword == "12345678");
    canWrite = true; canOpen = false;
    assert(!wifiManagerSetApPassword("abcdefgh")); assert(apPassword == "12345678");
    canOpen = true; capturing = true;
    assert(!wifiManagerSetApPassword("abcdefgh")); capturing = false;
    playing = true; assert(!wifiManagerSetApPassword("abcdefgh")); playing = false;
    liveClient = 0; assert(!wifiManagerSetApPassword("abcdefgh")); liveClient = -1;
    scanRunning = true; assert(!wifiManagerSetApPassword("abcdefgh")); scanRunning = false;
    mode = Mode::connecting; assert(!wifiManagerSetApPassword("abcdefgh")); mode = Mode::ap;
    assert(apPassword == "12345678");
    assert(wifiManagerSetApPassword("")); assert(!hasKey && apPassword.empty());
    assert(wifiManagerSetApPassword(""));
    apActive = false; assert(wifiManagerSetApPassword("abcdefgh")); assert(!apRestartPending);
  assert(validApPassword("", 0));
  assert(!validApPassword("1234567", 7));
  assert(validApPassword("12345678", 8));
  char password[65]; memset(password, 'x', sizeof(password));
  assert(validApPassword(password, 63));
  assert(!validApPassword(password, 64));
  password[3] = '\n'; assert(!validApPassword(password, 8));
  password[3] = '\0'; assert(!validApPassword(password, 8));
  password[3] = '\x80'; assert(!validApPassword(password, 8));
  assert(validPublicIpv4("85.66.52.153"));
  for (const char *bad : {"", "garbage", "1.2.3", "1.2.3.4x", "256.1.1.1", "0000.1.1.1",
       "192.168.0.1", "10.1.2.3", "127.0.0.1", "169.254.1.1", "172.16.0.1", "100.64.1.2", "224.0.0.1"}) {
    assert(!validPublicIpv4(bad));
  }
  PublicIpCache cache;
  assert(!cache.due(0)); assert(strcmp(cache.state(), "offline") == 0);
  cache.updateConnection(123); assert(cache.due(0));
  uint32_t old = cache.start(0);
  assert(!cache.due(900001)); assert(strcmp(cache.state(), "checking") == 0);
  cache.finish(old, "85.66.52.153");
  assert(strcmp(cache.address, "85.66.52.153") == 0);
  assert(!cache.due(899999)); assert(cache.due(900000));
  cache.start(900000); cache.finish(old, "bad");
  assert(cache.address[0] == 0); assert(!cache.due(959999)); assert(cache.due(960000));
  old = cache.start(960000);
  cache.updateConnection(0); cache.finish(old, "8.8.8.8");
  assert(cache.address[0] == 0); assert(strcmp(cache.state(), "offline") == 0);
  cache.updateConnection(456); uint32_t current = cache.start(0xfffffff0);
  cache.finish(old, "1.1.1.1"); assert(cache.pending);
  cache.finish(current, ""); assert(cache.due(60000));
  cache.start(60000); cache.finish(current, "1.1.1.1");
  cache.updateConnection(789); assert(cache.address[0] == 0); assert(cache.due(0));
}
'''
        environment = os.environ.copy()
        environment["PATH"] = str(Path(compiler).parent) + os.pathsep + environment.get("PATH", "")
        with TemporaryDirectory() as folder:
            source_path = Path(folder) / "wifi.cpp"
            source_path.write_text("#include <initializer_list>\n" + source, encoding="utf-8")
            executable = Path(folder) / "wifi.exe"
            compiled = subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror", "-I",
                                       str(ROOT / "include"), str(source_path), "-o", str(executable)],
                                      capture_output=True, text=True, env=environment)
            self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)
            result = subprocess.run([str(executable)], capture_output=True, text=True, env=environment)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)