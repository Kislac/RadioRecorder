#include "performance.h"
#include "display.h"

#include <Arduino.h>
#include <SD_MMC.h>
#include <WiFi.h>
#include <Wire.h>
#include <U8g2lib.h>
#include "startup_image.h"
#include "app_control.h"
#include "language.h"
#include "file_manager.h"
#include "automatic_record.h"
#include "automatic_replay.h"
#include "playback.h"
#include "recorder.h"
#include "web_server.h"
#include "wifi_manager.h"
#include "ptt_test.h"
#include "wav.h"

#ifndef RADIORECORDER_OLED_ENABLED
#define RADIORECORDER_OLED_ENABLED 0
#endif

namespace {
constexpr int kSdaGpio = 4;
constexpr int kSclGpio = 5;
constexpr uint8_t kTileCount = 12;
constexpr uint8_t kSettingsCount = 25;
constexpr uint8_t kBrowseRows = 5;
constexpr uint8_t kSettingsRows = 5;
constexpr uint8_t kFileTile = 4;
constexpr uint8_t kRadioSignalTile = 5;
constexpr uint8_t kMicSignalTile = 6;
constexpr uint8_t kDiagnosticsTile = 7;
constexpr uint8_t kPttTile = 8;
constexpr uint8_t kWifiTile = 9;
constexpr uint8_t kTimeTile = 10;
constexpr uint8_t kSettingsTile = kTileCount - 1;
const char *const kTileNames[kTileCount] = {"Manual radio record", "Manual mic record", "Auto radio record",
                                            "Auto mic record", "File manager", "Radio signal", "Microphone signal",
                                            "Diagnostics", "PTT control", "Wi-Fi", "Time", "Settings"};

U8G2_SH1106_128X64_NONAME_F_HW_I2C oled(U8G2_R0, U8X8_PIN_NONE, kSclGpio, kSdaGpio);
bool ready = false;
uint8_t tile = 0;
uint8_t setting = 0;
uint8_t spinner = 0;
uint32_t lastBodyAt = 0;
uint32_t lastSpinnerAt = 0;
uint32_t lastActivityAt = 0;
uint32_t lastSecond = UINT32_MAX;
bool inSettings = false;
bool editing = false;
bool messagePending = false;
bool screenSleeping = false;
bool showingAutomaticPlayback = false;
bool automaticPlaybackWasActive = false;
bool restoreSleepAfterAutomaticPlayback = false;
bool browsingFiles = false;
bool choosingPlayback = false;
bool confirmingDelete = false;
bool graphMode = false;
bool wifiDetails = false;
bool wifiConfirm = false;
uint8_t wifiPage = 0;
bool ownsRadioSignal = false;
bool ownsMicSignal = false;
uint16_t graphSamples[120] = {};
constexpr uint8_t kGraphSamples = sizeof(graphSamples) / sizeof(graphSamples[0]);
constexpr uint32_t kSignalSettlingMs = 2000;
uint8_t graphCount = 0;
uint8_t graphNext = 0;
uint32_t lastGraphSampleAt = 0;
uint32_t signalActiveAt = 0;
uint16_t graphMaxRms = 0;
String browsePath = "/";
String selectedFile;
uint32_t browseSelected = 0;
uint32_t browseTotal = 0;
uint8_t playbackChoice = 0;
struct BrowseRow {
  String name;
  String path;
  bool directory = false;
};
BrowseRow browseRows[kBrowseRows];
tm clockEdit = {};
uint8_t zoneEdit = 0;
uint16_t totEdit = 60;
AutoRecordConfig automaticEdit[2];
std::array<RecordingMode, 4> priorityEdit;
char message[26] = {};

void drawText(int16_t x, int16_t y, const char *text) {
  oled.drawUTF8(x, y, appText(text));
}

void setMessage(const char *text) {
  snprintf(message, sizeof(message), "%s", appText(text));
  messagePending = true;
}

bool isSignalTile(uint8_t selectedTile) {
  return selectedTile == kRadioSignalTile || selectedTile == kMicSignalTile;
}

SignalStatus selectedSignal() {
  return tile == kMicSignalTile ? recorderMicSignalStatus() : recorderSignalStatus();
}

void startDisplaySignal() {
  graphMode = false;
  graphCount = graphNext = 0;
  graphMaxRms = 0;
  signalActiveAt = 0;
  lastGraphSampleAt = millis();
  if (tile == kRadioSignalTile && !recorderSignalStatus().enabled && recorderAdcReady() && recorderTaskReady()) {
    recorderSetSignal(true);
    ownsRadioSignal = recorderSignalStatus().enabled;
  } else if (tile == kMicSignalTile && !recorderMicSignalStatus().enabled) {
    ownsMicSignal = recorderSetMicSignal(true);
  }
}

void stopDisplaySignal() {
  if (ownsRadioSignal) recorderSetSignal(false);
  if (ownsMicSignal) recorderSetMicSignal(false);
  ownsRadioSignal = ownsMicSignal = false;
  graphMode = false;
}

void sampleDisplaySignal(uint32_t now) {
  if (!isSignalTile(tile)) return;
  SignalStatus signal = selectedSignal();
  if (!signal.enabled || !signal.active) { signalActiveAt = 0; return; }
  if (!signalActiveAt) { signalActiveAt = now; lastGraphSampleAt = now; }
  if (static_cast<uint32_t>(now - signalActiveAt) < kSignalSettlingMs) return;
  if (signal.rms > graphMaxRms) graphMaxRms = signal.rms;
  if (static_cast<uint32_t>(now - lastGraphSampleAt) < 1000) return;
  lastGraphSampleAt = now;
  graphSamples[graphNext] = signal.rms;
  graphNext = (graphNext + 1) % kGraphSamples;
  if (graphCount < kGraphSamples) ++graphCount;
}

void drawSignal() {
  SignalStatus signal = selectedSignal();
  if (!signal.enabled) { drawText(0, 36, "Signal unavailable"); return; }
  if (!signal.active) { drawText(0, 36, "Starting measurement..."); return; }
  char meter[27];
  snprintf(meter, sizeof(meter), graphMode ? "RMS %u  Max %u" : appText("RMS %u  Peak %u"), signal.rms,
           graphMode ? graphMaxRms : signal.peak);
  drawText(0, 33, meter);
  if (!graphMode) {
    snprintf(meter, sizeof(meter), "Max RMS %u", graphMaxRms);
    drawText(0, 45, meter);
    drawText(0, 53, "Press: graph");
    return;
  }
  oled.drawHLine(0, 62, 128);
  for (uint8_t index = 0; index < graphCount; ++index) {
    uint16_t sample = graphSamples[(graphNext + kGraphSamples - graphCount + index) % kGraphSamples];
    uint8_t height = graphMaxRms ? static_cast<uint32_t>(sample) * 24 / graphMaxRms : 0;
    oled.drawVLine(8 + index, 61 - height, height + 1);
  }
}

void drawRecordingName(const char *path) {
  String name(path);
  if (name.length() <= 24) { oled.drawStr(0, 47, name.c_str()); return; }
  oled.drawStr(0, 47, name.substring(0, 24).c_str());
  oled.drawStr(0, 55, name.substring(24, 48).c_str());
}

void drawRecordingTime(uint8_t y, uint64_t elapsed) {
  uint64_t seconds = elapsed / 1000;
  char text[26];
  snprintf(text, sizeof(text), appText("Time: %02llu:%02llu:%02llu"), static_cast<unsigned long long>(seconds / 3600),
           static_cast<unsigned long long>((seconds / 60) % 60), static_cast<unsigned long long>(seconds % 60));
  drawText(0, y, text);
}

String shortBrowseName(const String &name);

void drawAutomatic(bool microphone) {
  auto status = automaticStatus(microphone);
  drawText(0, 31, status.armed ? "Auto: ON" : "Auto: OFF");
  char rms[12];
  bool measuring = microphone ? recorderMicSignalStatus().active : recorderSignalStatus().active;
  if (measuring && status.blocked.isEmpty()) snprintf(rms, sizeof(rms), "RMS:%u", status.rms);
  else snprintf(rms, sizeof(rms), "RMS:--");
  drawText(128 - oled.getStrWidth(rms), 31, rms);
  char settings[26]; snprintf(settings, sizeof(settings), appText("RMS:%u Quiet:%us"), status.config.threshold, status.config.silenceSeconds);
  drawText(0, 39, settings);
  drawText(0, 47, status.recording ? "Recording: YES" : !status.error.isEmpty() ? "Recording: ERROR" :
           !status.blocked.isEmpty() && status.armed ? "Waiting: busy" : "Recording: NO");
  if (status.recording) drawRecordingTime(55, status.elapsedMs);
  else if (!status.lastFile.isEmpty()) oled.drawStr(0, 55, shortBrowseName(status.lastFile.substring(status.lastFile.lastIndexOf('/') + 1)).c_str());
  else drawRecordingTime(55, 0);
}

void drawBuildDate() {
  static const char *const months[] = {"Jan", "Feb", "Mar", "Apr", "May", "Jun",
                                       "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"};
  char month[4] = {};
  int day = 0;
  int year = 0;
  sscanf(__DATE__, "%3s %d %d", month, &day, &year);
  uint8_t monthNumber = 0;
  for (uint8_t index = 0; index < 12; ++index) {
    if (strcmp(month, months[index]) == 0) monthNumber = index + 1;
  }
  char date[24];
  snprintf(date, sizeof(date), "%04d.%02u.%02d %s", year, monthNumber, day, __TIME__);
  drawText(0, 55, date);
}

void drawWifi() {
  oled.setFont(u8g2_font_5x8_tf);
  if (wifiDetails && wifiPage != 0) {
    if (wifiConfirm) {
      drawText(0, 30, wifiPage == 1 ? "Clear AP password?" : "Forget STA network?");
      drawText(0, 42, "Press: confirm");
      drawText(0, 54, "Hold: cancel");
    } else if (wifiPage == 1) {
      drawText(0, 30, "AP password:");
      String password = wifiManagerApPassword();
      if (password.isEmpty()) drawText(0, 42, "Open network");
      else {
        if (password.length() > 25) {
          uint32_t offset = (millis() / 400) % (password.length() + 4);
          password = (password + "    " + password).substring(offset, offset + 25);
        }
        oled.drawStr(0, 42, password.c_str());
      }
      drawText(0, 54, "Press: clear AP password");
    } else if (wifiPage == 2) {
      drawText(0, 30, "Public Internet IP:");
      String address = wifiManagerPublicIp();
      if (!address.isEmpty()) oled.drawStr(0, 42, address.c_str());
      else drawText(0, 42, wifiManagerPublicIpState() == "checking" ? "Checking Internet..." : "Unavailable");
      drawText(0, 54, "Hold: back");
    } else if (wifiPage == 3) {
      drawText(0, 30, "Forget STA network?");
      String ssid = wifiManagerSavedSSID();
      oled.drawStr(0, 42, ssid.substring(0, 25).c_str());
      drawText(0, 54, "Press: select");
    }
    return;
  }
  String mode = wifiManagerModeName();
  drawText(128 - oled.getStrWidth(mode.c_str()), 22, mode.c_str());
  bool station = WiFi.status() == WL_CONNECTED;
  wifi_mode_t wifiMode = WiFi.getMode();
  bool ap = wifiMode == WIFI_MODE_AP || wifiMode == WIFI_MODE_APSTA;
  String ssid = station ? WiFi.SSID() : mode == "CONNECTING" ? wifiManagerSSID() : "-";
  drawText(0, 30, "STA SSID:");
  if (ssid.length() > 15) {
    uint32_t offset = (millis() / 400) % (ssid.length() + 4);
    ssid = (ssid + "    " + ssid).substring(offset, offset + 15);
  }
  oled.drawStr(48, 30, ssid.c_str());
  String staIp = station ? WiFi.localIP().toString() : "-";
  drawText(0, 38, "STA IP:");
  drawText(40, 38, staIp.c_str());
  drawText(0, 46, "AP SSID:");
  oled.drawStr(45, 46, ap ? WiFi.softAPSSID().c_str() : "-");
  String apIp = ap ? WiFi.softAPIP().toString() : "-";
  drawText(0, 54, "AP IP:");
  drawText(40, 54, apIp.c_str());
}

void refreshBrowseRows() {
  for (auto &row : browseRows) row = {};
  browseTotal = 0;
  if (!appSdReady() || recorderState() != CaptureState::idle) return;
  bool hasParent = browsePath != "/";
  uint32_t first = (browseSelected / kBrowseRows) * kBrowseRows;
  uint8_t parentRow = hasParent && first == 0 ? 1 : 0;
  ManagedFilePage page;
  if (!fileManagerListOffset(browsePath, first ? first - (hasParent ? 1 : 0) : 0, kBrowseRows - parentRow, page)) return;
  browseTotal = page.total + (hasParent ? 1 : 0);
  if (browseTotal && browseSelected >= browseTotal) {
    browseSelected = browseTotal - 1; refreshBrowseRows(); return;
  }
  if (hasParent && first == 0) {
    int separator = browsePath.lastIndexOf('/');
    browseRows[0] = {"..", separator == 0 ? "/" : browsePath.substring(0, separator), true};
  }
  uint8_t row = parentRow;
  for (const auto &item : page.items) {
    String name = item.name.c_str();
    browseRows[row++] = {name, browsePath == "/" ? "/" + name : browsePath + "/" + name, item.directory};
  }
}

String shortBrowseName(const String &name) {
  if (name.length() <= 22) return name;
  return name.substring(0, 8) + ".." + name.substring(name.length() - 12);
}

void browseParent() {
  if (browsePath == "/") { browsingFiles = false; return; }
  int separator = browsePath.lastIndexOf('/');
  browsePath = separator == 0 ? "/" : browsePath.substring(0, separator);
  browseSelected = 0;
  refreshBrowseRows();
}

void pressBrowse() {
  if (choosingPlayback) {
    if (confirmingDelete) {
      if (playbackChoice == 1) {
        String error;
        if (!fileManagerDeleteFile(selectedFile, error)) { setMessage("Cannot delete file"); return; }
        confirmingDelete = choosingPlayback = false; refreshBrowseRows(); setMessage("File deleted");
      } else { confirmingDelete = false; playbackChoice = 2; }
      return;
    }
    if (playbackChoice == 3) { choosingPlayback = false; return; }
    if (playbackChoice == 2) { confirmingDelete = true; playbackChoice = 0; return; }
    PlaybackTarget target = playbackChoice == 1 ? PlaybackTarget::radio : PlaybackTarget::speaker;
    PlaybackStatus status = playbackStatus();
    if (!appSdReady() || (target == PlaybackTarget::radio ? !status.radioReady : !status.ready)) {
      setMessage("SD/audio output missing"); return;
    }
    if (!appCanStartPlayback()) { setMessage("Cannot start playback"); return; }
    if (selectedFile.length() > 220) { setMessage("Filename too long"); return; }
    File file = SD_MMC.open(selectedFile, FILE_READ);
    uint32_t remaining = 0;
    bool supported = file && !file.isDirectory() && findPcmData(file, remaining);
    if (file) file.close();
    if (!supported) { setMessage("Unsupported WAV"); return; }
    if (target == PlaybackTarget::radio) playbackStart(selectedFile, PlaybackTarget::radio);
    else playbackStart(selectedFile);
    choosingPlayback = false;
    browsingFiles = false;
    return;
  }
  refreshBrowseRows();
  if (!appSdReady()) { setMessage("SD unavailable"); return; }
  if (recorderState() != CaptureState::idle) { setMessage("Recording in progress"); return; }
  if (!browseTotal) return;
  const BrowseRow &item = browseRows[browseSelected % kBrowseRows];
  if (item.path.isEmpty()) return;
  if (item.directory) {
    if (item.name == "..") { browseParent(); return; }
    if (item.path.length() > 220) { setMessage("Path too long"); return; }
    browsePath = item.path;
    browseSelected = 0;
    refreshBrowseRows();
  } else {
    selectedFile = item.path;
    confirmingDelete = false;
    playbackChoice = 0;
    choosingPlayback = true;
  }
}

void drawBrowse() {
  oled.setFont(u8g2_font_5x8_tf);
  if (choosingPlayback) {
    oled.drawStr(0, 30, shortBrowseName(selectedFile.substring(selectedFile.lastIndexOf('/') + 1)).c_str());
    if (confirmingDelete) {
      drawText(0, 38, "Delete file?");
      drawText(0, 46, playbackChoice == 0 ? "> Cancel" : "  Cancel");
      drawText(0, 54, playbackChoice == 1 ? "> Confirm" : "  Confirm");
      return;
    }
    drawText(0, 38, playbackChoice == 0 ? "> Speaker" : "  Speaker");
    drawText(0, 46, playbackChoice == 1 ? "> Radio DAC" : "  Radio DAC");
    drawText(0, 54, playbackChoice == 2 ? "> Delete" : "  Delete");
    drawText(0, 62, playbackChoice == 3 ? "> Back" : "  Back");
    return;
  }
  if (!browsingFiles) {
    PlaybackStatus playback = playbackStatus();
    drawText(0, 35, playback.state == PlaybackState::idle ? "Press: SD files" : "Playback in progress");
    drawText(0, 48, playback.state == PlaybackState::idle ? "" : "Press = stop");
    return;
  }
  if (!appSdReady()) { drawText(0, 36, "SD unavailable"); return; }
  if (recorderState() != CaptureState::idle) { drawText(0, 36, "Recording in progress"); return; }
  if (!browseTotal) { drawText(0, 36, "No files or folders"); return; }
  uint32_t first = (browseSelected / kBrowseRows) * kBrowseRows;
  for (uint8_t row = 0; row < kBrowseRows && first + row < browseTotal; ++row) {
    const BrowseRow &item = browseRows[row];
    uint8_t y = 30 + row * 8;
    drawText(0, y, first + row == browseSelected ? ">" : " ");
    String label = shortBrowseName(item.name);
    if (item.directory) label += "/";
    oled.drawStr(9, y, label.c_str());
  }
}

void drawStatus() {
  static const uint8_t arcMask[] = {0x2, 0x6, 0x4, 0xc, 0x8, 0x9, 0x1, 0x3};
  oled.setDrawColor(0);
  oled.drawBox(0, 0, 128, 10);
  oled.setDrawColor(1);
  uint8_t arcs = arcMask[spinner];
  if (arcs & 0x1) oled.drawCircle(4, 4, 3, U8G2_DRAW_UPPER_RIGHT);
  if (arcs & 0x2) oled.drawCircle(4, 4, 3, U8G2_DRAW_UPPER_LEFT);
  if (arcs & 0x4) oled.drawCircle(4, 4, 3, U8G2_DRAW_LOWER_LEFT);
  if (arcs & 0x8) oled.drawCircle(4, 4, 3, U8G2_DRAW_LOWER_RIGHT);
  oled.drawCircle(17, 8, 5, U8G2_DRAW_UPPER_LEFT | U8G2_DRAW_UPPER_RIGHT);
  oled.drawCircle(17, 8, 3, U8G2_DRAW_UPPER_LEFT | U8G2_DRAW_UPPER_RIGHT);
  oled.drawDisc(17, 8, 1);
  if (!webReady()) oled.drawLine(12, 1, 22, 9);
  oled.setFont(u8g2_font_5x8_tf);
  if (recorderState() != CaptureState::idle) drawText(26, 8, "REC");
  tm local = {};
  char clockText[24];
  if (!appClockLocal(local)) snprintf(clockText, sizeof(clockText), "------ --:--:--");
  else strftime(clockText, sizeof(clockText), "%y%m%d %H:%M:%S", &local);
  drawText(128 - oled.getStrWidth(clockText), 8, clockText);
  oled.drawHLine(0, 10, 128);
}

void drawTime() {
  tm local = {};
  char dateTime[24];
  if (appClockLocal(local)) strftime(dateTime, sizeof(dateTime), "%Y.%m.%d %H:%M:%S", &local);
  else snprintf(dateTime, sizeof(dateTime), "Time unknown");
  drawText(0, 31, dateTime);
  char source[26];
  snprintf(source, sizeof(source), appText("Source: %s"), appText(appClockSourceLabel()));
  drawText(0, 39, source);
  drawText(0, 47, "Runtime");
  drawText(0, 55, appUptimeText().c_str());
}

void drawSettingValue(uint8_t y, const char *value) {
  drawText(127 - oled.getStrWidth(appText(value)), y, value);
}

void drawSettings() {
  oled.setFont(u8g2_font_5x8_tf);
  tm local = {};
  if (!appClockLocal(local)) { local.tm_year = 126; local.tm_mday = 1; }
  for (uint8_t index = 0; index < kSettingsCount; ++index) {
    uint8_t row = (setting / kSettingsRows) * kSettingsRows;
    if (index < row || index >= row + kSettingsRows) continue;
    uint8_t y = 30 + (index - row) * 8;
    drawText(0, y, setting == index ? (editing ? "*" : ">") : " ");
    switch (index) {
      case 0: drawText(9, y, "Wi-Fi"); drawSettingValue(y, webReady() ? "ON" : "OFF"); break;
      case 1: drawText(9, y, "Serial RMS"); drawSettingValue(y, recorderSerialMeterEnabled() ? "ON" : "OFF"); break;
      case 2: drawText(9, y, "Volume"); {
        char value[5];
        snprintf(value, sizeof(value), "%u%%", playbackStatus().volume);
        drawSettingValue(y, value);
        break;
      }
      case 3: drawText(9, y, "Boost"); {
        char value[5];
        snprintf(value, sizeof(value), "%ux", playbackStatus().boost);
        drawSettingValue(y, value);
        break;
      }
      case 4: drawText(9, y, "Low-pass"); drawSettingValue(y, recorderLowpass() ? "ON" : "OFF"); break;
      case 5: drawText(9, y, "Display timeout"); {
        char value[10];
        uint16_t minutes = appScreenOffMinutes();
        if (minutes == 0) snprintf(value, sizeof(value), "0 min");
        else snprintf(value, sizeof(value), "%u min", minutes);
        drawSettingValue(y, value);
        break;
      }
      case 6: drawText(9, y, "Wi-Fi timeout"); {
        char value[10];
        uint16_t minutes = wifiManagerAutoOffMinutes();
        if (minutes == 0) snprintf(value, sizeof(value), "0 min");
        else snprintf(value, sizeof(value), "%u min", minutes);
        drawSettingValue(y, value);
        break;
      }
      case 7: drawText(9, y, "Year"); {
        char value[16];
        snprintf(value, sizeof(value), "%d", (editing && setting == index ? clockEdit : local).tm_year + 1900);
        drawSettingValue(y, value);
        break;
      }
      case 8: drawText(9, y, "Month"); {
        char value[16];
        snprintf(value, sizeof(value), "%02d", (editing && setting == index ? clockEdit : local).tm_mon + 1);
        drawSettingValue(y, value);
        break;
      }
      case 9: drawText(9, y, "Day"); {
        char value[16];
        snprintf(value, sizeof(value), "%02d", (editing && setting == index ? clockEdit : local).tm_mday);
        drawSettingValue(y, value);
        break;
      }
      case 10: drawText(9, y, "Hour"); {
        char value[16];
        snprintf(value, sizeof(value), "%02d", (editing && setting == index ? clockEdit : local).tm_hour);
        drawSettingValue(y, value);
        break;
      }
      case 11: drawText(9, y, "Minute"); {
        char value[16];
        snprintf(value, sizeof(value), "%02d", (editing && setting == index ? clockEdit : local).tm_min);
        drawSettingValue(y, value);
        break;
      }
      case 12: drawText(9, y, "Timezone"); {
        uint8_t zone = editing && setting == index ? zoneEdit : appClockTimezone();
        char value[12];
        if (zone == 0) snprintf(value, sizeof(value), "Budapest");
        else if (zone == 1) snprintf(value, sizeof(value), "UTC");
        else snprintf(value, sizeof(value), "UTC%+d", static_cast<int>(zone) - 14);
        drawSettingValue(y, value);
        break;
      }
      case 13: drawText(9, y, "Radio volume"); {
        char value[5];
        snprintf(value, sizeof(value), "%u%%", playbackStatus().radioVolume);
        drawSettingValue(y, value);
        break;
      }
      case 14: drawText(9, y, "Language"); drawSettingValue(y, appLanguageName()); break;
      case 15: case 16: case 17: case 18: {
        bool microphone = index >= 17;
        bool threshold = index == 15 || index == 17;
        auto config = editing && setting == index ? automaticEdit[microphone ? 1 : 0] : automaticStatus(microphone).config;
        drawText(9, y, index == 15 ? "Radio RMS" : index == 16 ? "Radio quiet" : index == 17 ? "Mic RMS" : "Mic quiet");
        char value[12]; snprintf(value, sizeof(value), threshold ? "%u" : "%us", threshold ? config.threshold : config.silenceSeconds);
        drawSettingValue(y, value); break;
      }
      case 19: case 20: case 21: case 22: {
        char label[16]; snprintf(label, sizeof(label), "Priority %u", index - 18);
        drawText(9, y, label);
        auto order = editing && setting >= 19 && setting <= 22 ? priorityEdit : automaticPriorities();
        drawSettingValue(y, recordingModeLabel(order[index - 19])); break;
      }
      case 23: {
        drawText(9, y, "Radio TOT");
        char value[8]; snprintf(value, sizeof(value), "%us", editing && setting == index ? totEdit : playbackRadioTotSeconds());
        drawSettingValue(y, value); break;
      }
      default: drawText(9, y, "Back"); break;
    }
  }
}

void drawBody(bool fullUpdate = true) {
  uint32_t startedUs = performanceEnabled() ? micros() : 0;
  PlaybackStatus automaticPlayback = playbackStatus();
  showingAutomaticPlayback = automaticPlayback.automatic;
  automaticSetPreviewSource(!screenSleeping && !showingAutomaticPlayback && !inSettings &&
                            (tile == 2 || tile == 3) ? static_cast<int8_t>(tile - 2) : -1);
  oled.clearBuffer();
  drawStatus();
  oled.setFont(u8g2_font_6x10_tf);
  bool replayArmPending = automaticReplayArmPending();
  String heading = showingAutomaticPlayback ? "Automatic replay" : replayArmPending ? "Replay arm request" : inSettings ? "Settings" : tile == kFileTile && browsingFiles ?
                   (choosingPlayback ? "Playback" : browsePath == "/" ? "microSD" :
                    browsePath.substring(browsePath.lastIndexOf('/') + 1, browsePath.lastIndexOf('/') + 19)) : kTileNames[tile];
  if (!inSettings && tile == kFileTile && browsingFiles) oled.drawStr(0, 22, heading.c_str());
  else drawText(0, 22, heading.c_str());
  oled.setFont(u8g2_font_5x8_tf);
  if (showingAutomaticPlayback) {
    String filename = automaticPlayback.path.substring(automaticPlayback.path.lastIndexOf('/') + 1);
    oled.drawStr(0, 32, filename.substring(0, 25).c_str());
    char progress[32];
    uint32_t remaining = automaticPlayback.bytesTotal > automaticPlayback.bytesPlayed ?
                         (automaticPlayback.bytesTotal - automaticPlayback.bytesPlayed) / (22050UL * 2) : 0;
    snprintf(progress, sizeof(progress), "%lu%%  left %02lu:%02lu", static_cast<unsigned long>(
             automaticPlayback.bytesTotal ? static_cast<uint64_t>(automaticPlayback.bytesPlayed) * 100 /
             automaticPlayback.bytesTotal : 0), static_cast<unsigned long>(remaining / 60),
             static_cast<unsigned long>(remaining % 60));
    oled.drawStr(0, 42, progress);
    drawText(0, 51, playbackPttActive() ? "PTT commanded ON" : "PTT commanded OFF");
  } else if (replayArmPending) {
    drawText(0, 35, "Check radio and TOT");
    drawText(0, 47, "Hold to confirm");
  } else if (inSettings) {
    drawSettings();
  } else if (tile == 0) {
    CaptureState state = recorderState();
    bool adcRecording = state != CaptureState::idle && automaticCurrentMode() == RecordingMode::manualRadio;
    drawText(0, 31, state == CaptureState::idle ? "ADC: press = start" :
           !adcRecording ? "Press: request manual" : recorderStopping() ? "Finishing..." :
                 state == CaptureState::starting ? "Starting..." : "ADC REC: press = stop");
    drawRecordingTime(39, adcRecording || (state == CaptureState::idle && recorderSource() == CaptureSource::adc && !recorderAutomaticFile()) ? recorderElapsedMs() : 0);
    if (adcRecording) drawRecordingName(recorderName());
  } else if (tile == kFileTile) {
    drawBrowse();
  } else if (isSignalTile(tile)) {
    drawSignal();
  } else if (tile == kDiagnosticsTile) {
    char firmware[24];
    snprintf(firmware, sizeof(firmware), "FW: v%s", appFirmwareVersion().c_str());
    drawText(0, 32, strcmp(appRtcStatus(), "ready") == 0 ? "RTC: OK" :
                 strcmp(appRtcStatus(), "unavailable") == 0 ? "RTC: missing" : "RTC: invalid time");
    drawText(0, 40, appSdReady() ? (recorderAdcReady() ? "SD: OK   ADC: OK" : "SD: OK   ADC: error") :
                 (recorderAdcReady() ? "SD: none ADC: OK" : "SD: none ADC: error"));
    drawText(0, 48, firmware);
    drawBuildDate();
  } else if (tile == kWifiTile) {
    drawWifi();
  } else if (tile == kTimeTile) {
    drawTime();
  } else if (tile == kSettingsTile) {
    drawText(0, 37, "Press = settings");
  } else if (tile == 1) {
    CaptureState state = recorderState();
    bool micRecording = state != CaptureState::idle && automaticCurrentMode() == RecordingMode::manualMic;
    drawText(0, 31, !recorderMicReady() ? "I2S unavailable" :
                 micRecording ? (recorderStopping() ? "Finishing..." : "MIC REC: press = stop") :
           state != CaptureState::idle ? "Press: request manual" : "Press = record MIC");
    drawRecordingTime(39, micRecording || (state == CaptureState::idle && recorderSource() == CaptureSource::microphone && !recorderAutomaticFile()) ? recorderElapsedMs() : 0);
    if (micRecording) drawRecordingName(recorderName());
  } else if (tile == kPttTile) {
    drawText(0, 36, "PTT test / GPIO10");
    drawText(0, 48, pttTestActive() ? "ACTIVE - press: OFF" : "Press = ON");
  } else if (tile == 2) {
    drawAutomatic(false);
  } else if (tile == 3) {
    drawAutomatic(true);
  } else {
    drawText(0, 38, "Unavailable");
  }
  bool inMenu = !showingAutomaticPlayback && !replayArmPending && (inSettings || (tile == kWifiTile && wifiDetails) || (tile == kFileTile && browsingFiles) || (isSignalTile(tile) && graphMode));
  if (!inMenu) oled.drawHLine(0, 56, 128);
  if (messagePending) {
    if (inMenu) { oled.setDrawColor(0); oled.drawBox(0, 55, 128, 9); oled.setDrawColor(1); }
    drawText(0, 63, message);
    messagePending = false;
  } else if (showingAutomaticPlayback || replayArmPending) {
    drawText(0, 63, "Press = stop");
  } else if (!inMenu) {
    char footer[12];
    snprintf(footer, sizeof(footer), "< %u/%u >", tile + 1, kTileCount);
    drawText(0, 63, footer);
  }
  if (fullUpdate) oled.sendBuffer();
  else oled.updateDisplayArea(0, 2, 16, 6);
  if (startedUs) performanceDisplaySample(micros() - startedUs);
  lastBodyAt = millis();
}

void onPress() {
  if (inSettings) {
    if (editing) {
      if (setting >= 15 && setting <= 22) {
        if (!automaticSaveSettings(automaticEdit[0], automaticEdit[1], priorityEdit)) setMessage("NVS save failed");
      } else if (setting == 12) {
        if (!appClockSetTimezone(zoneEdit)) setMessage("Timezone save failed");
      } else if (setting == 23) {
        if (!playbackSetRadioTotSeconds(totEdit)) setMessage("NVS save failed");
      } else if (setting >= 7 && setting <= 11) {
        char value[64];
        snprintf(value, sizeof(value), "%04d-%02d-%02dT%02d:%02d", clockEdit.tm_year + 1900,
                 clockEdit.tm_mon + 1, clockEdit.tm_mday, clockEdit.tm_hour, clockEdit.tm_min);
        if (!appClockSetLocal(value)) setMessage("Invalid time/NVS error");
      }
      editing = false;
      return;
    }
    if (setting == 24) { inSettings = false; return; }
    if (setting == 14) {
      if (!appSetLanguage(appNextLanguage())) setMessage("NVS save failed");
      return;
    }
    if (setting == 0) { if (!wifiManagerToggle()) setMessage("Wi-Fi toggle failed"); return; }
    if (setting == 1) { if (!recorderSetSerialMeter(!recorderSerialMeterEnabled())) setMessage("ADC unavailable"); return; }
    if (setting == 4) { recorderSetLowpass(!recorderLowpass()); return; }
    if (setting == 5) { editing = true; return; }
    if (setting == 6) { editing = true; return; }
    if (setting >= 7 && setting <= 11) {
      clockEdit = {};
      if (!appClockLocal(clockEdit)) { clockEdit.tm_year = 126; clockEdit.tm_mday = 1; }
    }
    if (setting == 12) zoneEdit = appClockTimezone();
    if (setting == 23) totEdit = playbackRadioTotSeconds();
    if (setting >= 15 && setting <= 22) {
      automaticEdit[0] = automaticStatus(false).config; automaticEdit[1] = automaticStatus(true).config;
      priorityEdit = automaticPriorities();
    }
    editing = true;
  } else if (tile == 0) {
    if (automaticCurrentMode() != RecordingMode::manualRadio || recorderState() == CaptureState::idle) {
      if (!appStartRecording()) setMessage("Cannot start recording");
    } else if (!recorderStopping()) appStopRecording();
  } else if (tile == kFileTile) {
    if (browsingFiles) pressBrowse();
    else if (playbackGetState() != PlaybackState::idle) playbackStop();
    else {
      browsingFiles = true;
      browsePath = "/";
      browseSelected = 0;
      refreshBrowseRows();
    }
  } else if (tile == 1) {
    if (automaticCurrentMode() != RecordingMode::manualMic || recorderState() == CaptureState::idle) {
      if (!appStartMicRecording()) setMessage("Cannot start MIC");
    } else if (!recorderStopping()) appStopRecording();
  } else if (tile == 2 || tile == 3) {
    bool microphone = tile == 3;
    if (!automaticSetArmed(microphone, !automaticStatus(microphone).armed)) setMessage("Cannot arm automatic");
  } else if (isSignalTile(tile)) {
    if (!selectedSignal().enabled) setMessage("Signal unavailable");
    else graphMode = !graphMode;
  } else if (tile == kSettingsTile) {
    inSettings = true;
    setting = 0;
  } else if (tile == kWifiTile) {
    if (!wifiDetails) {
      wifiDetails = true;
      wifiPage = 1;
      wifiConfirm = false;
    } else if (wifiPage == 1 || wifiPage == 3) {
      if (!wifiConfirm) wifiConfirm = true;
      else {
        wifiConfirm = false;
        if (wifiPage == 1) {
          if (!wifiManagerSetApPassword("")) setMessage("AP password reset failed");
          else setMessage("AP password cleared");
        } else if (wifiManagerHasCredentials()) {
          if (!wifiManagerForget()) setMessage("Cannot forget Wi-Fi");
        } else setMessage("No saved Wi-Fi");
      }
    }
  } else if (tile == kPttTile) {
    if (playbackPttActive()) playbackStop();
    else if (pttTestActive()) stopPttTest();
    else if (!latchPttTest()) setMessage("Cannot activate PTT");
  }
}
}

void initDisplay() {
#if RADIORECORDER_OLED_ENABLED
  uint8_t address = 0;
  for (uint8_t candidate : {0x3c, 0x3d}) {
    Wire.beginTransmission(candidate);
    uint8_t result = Wire.endTransmission();
    Serial.printf("OLED: I2C address 0x%02X probe result %u\n", candidate, result);
    if (result == 0) { address = candidate; break; }
  }
  if (!address) {
    Serial.println("OLED: no SH1106 ACK at 0x3C or 0x3D");
    return;
  }
  Serial.printf("OLED: found at I2C address 0x%02X\n", address);
  oled.setI2CAddress(address << 1);
  oled.setBusClock(100000);
  oled.begin();
  ready = true;
  lastActivityAt = millis();
  oled.clearBuffer();
  oled.drawXBM(0, 0, 128, 64, kStartupImageBits);
  oled.sendBuffer();
#endif
}

void displayShowHome() {
  if (ready) drawBody();
}

bool displayReady() { return ready; }

void displaySleep() {
  if (!ready) return;
  automaticSetPreviewSource(-1);
  if (isSignalTile(tile)) stopDisplaySignal();
  oled.setPowerSave(1);
  screenSleeping = true;
}

void displayWake() {
  if (!ready) return;
  lastActivityAt = millis();
  if (screenSleeping) {
    oled.setPowerSave(0);
    screenSleeping = false;
    if (isSignalTile(tile) && !playbackStatus().automatic) startDisplaySignal();
  }
  drawBody();
}

void printDisplayState() {
  if (!ready) {
    Serial.println("OLED_ERROR unavailable");
    return;
  }
  Serial.printf("OLED_STATE %u %u %u %u %u\n", tile, setting, inSettings, editing, screenSleeping);
}

void printDisplayFrame() {
  if (!ready) {
    Serial.println("OLED_ERROR unavailable");
    return;
  }
  static const char digits[] = "0123456789ABCDEF";
  const uint8_t *buffer = oled.getBufferPtr();
  Serial.print("OLED_FRAME 128 64 ");
  for (size_t offset = 0; offset < 1024; offset += 32) {
    char hex[64];
    for (size_t index = 0; index < 32; ++index) {
      uint8_t value = buffer[offset + index];
      hex[index * 2] = digits[value >> 4];
      hex[index * 2 + 1] = digits[value & 15];
    }
    Serial.write(reinterpret_cast<const uint8_t *>(hex), sizeof(hex));
  }
  Serial.println();
}

void pollDisplay(int32_t steps, ButtonEvent button) {
  PlaybackStatus automaticPlayback = playbackStatus();
  if (ready && automaticPlayback.automatic && !automaticPlaybackWasActive) {
    restoreSleepAfterAutomaticPlayback = screenSleeping;
    automaticPlaybackWasActive = true;
    if (screenSleeping) displayWake();
  } else if (ready && !automaticPlayback.automatic && automaticPlaybackWasActive) {
    automaticPlaybackWasActive = false;
    if (restoreSleepAfterAutomaticPlayback) {
      restoreSleepAfterAutomaticPlayback = false;
      displaySleep();
      return;
    }
    restoreSleepAfterAutomaticPlayback = false;
  }
  if ((automaticPlayback.automatic || automaticReplayArmed()) && button == ButtonEvent::shortPress) {
    automaticReplayStop();
    button = ButtonEvent::none;
  }
  if (automaticReplayArmPending() && button == ButtonEvent::longPress) {
    automaticReplayConfirmArm();
    button = ButtonEvent::none;
  }
  if (!ready) return;
  uint32_t now = millis();
  bool activity = steps != 0 || button != ButtonEvent::none;
  if (activity) lastActivityAt = now;
  if (screenSleeping) {
    if (!activity && !automaticPlayback.automatic && !automaticReplayArmPending()) return;
    oled.setPowerSave(0);
    screenSleeping = false;
    if (isSignalTile(tile) && !automaticPlayback.automatic) startDisplaySignal();
    drawBody();
    return;
  }
  if (automaticPlayback.automatic || automaticReplayArmPending()) {
    if (!showingAutomaticPlayback || now - lastBodyAt >= 500 || activity) drawBody();
    lastActivityAt = now;
    return;
  }
  if (showingAutomaticPlayback) drawBody();
  bool redraw = false;
  if (button == ButtonEvent::longPress) {
    if (tile == kWifiTile && wifiDetails) {
      if (wifiConfirm) wifiConfirm = false;
      else wifiDetails = false;
    } else if (editing) editing = false;
    else if (choosingPlayback) choosingPlayback = false;
    else if (browsingFiles) browseParent();
    else inSettings = false;
    redraw = true;
  } else if (button == ButtonEvent::shortPress) {
    onPress();
    redraw = true;
  }
  if (steps) {
    if (tile == kWifiTile && wifiDetails && !inSettings) {
      wifiConfirm = false;
      wifiPage = (wifiPage + (steps % 4) + 4) % 4;
    } else if (choosingPlayback) {
      int choices = confirmingDelete ? 2 : 4;
      playbackChoice = (playbackChoice + (steps % choices) + choices) % choices;
    } else if (browsingFiles) {
      refreshBrowseRows();
      if (browseTotal) {
        int64_t next = static_cast<int64_t>(browseSelected) + steps;
        browseSelected = static_cast<uint32_t>(constrain(next, 0LL, static_cast<int64_t>(browseTotal - 1)));
        refreshBrowseRows();
      }
    } else if (inSettings) {
      if (editing && setting >= 15 && setting <= 18) {
        bool microphone = setting >= 17;
        auto &config = automaticEdit[microphone ? 1 : 0];
        if (setting == 15 || setting == 17) config.threshold = constrain(static_cast<int32_t>(config.threshold) + steps * 10, 1L, microphone ? 32768L : 4095L);
        else config.silenceSeconds = constrain(static_cast<int32_t>(config.silenceSeconds) + steps, 1L, 60L);
      } else if (editing && setting >= 19 && setting <= 22) {
        uint8_t rank = setting - 19;
        RecordingMode replacement = static_cast<RecordingMode>((static_cast<int>(priorityEdit[rank]) + steps % 4 + 4) % 4);
        for (uint8_t index = 0; index < 4; ++index) if (priorityEdit[index] == replacement) { priorityEdit[index] = priorityEdit[rank]; break; }
        priorityEdit[rank] = replacement;
      } else if (editing && setting == 23) {
        totEdit = constrain(static_cast<int32_t>(totEdit) + steps, 10L, 600L);
      } else if (editing && setting == 2) {
        int32_t volume = playbackStatus().volume + steps * 5;
        playbackSetVolume(constrain(volume, 0L, 100L));
      } else if (editing && setting == 13) {
        int32_t volume = playbackStatus().radioVolume + steps * 5;
        playbackSetRadioVolume(constrain(volume, 0L, 100L));
      } else if (editing && setting == 3) {
        uint8_t boost = playbackStatus().boost;
        while (steps > 0) { boost = boost == 1 ? 2 : 4; --steps; }
        while (steps < 0) { boost = boost == 4 ? 2 : 1; ++steps; }
        playbackSetBoost(boost);
      } else if (editing && setting == 5) {
        int32_t minutes = static_cast<int32_t>(appScreenOffMinutes()) + steps;
        minutes = constrain(minutes, 0L, 999L);
        if (!appSetScreenOffMinutes(static_cast<uint16_t>(minutes))) setMessage("NVS save failed");
      } else if (editing && setting == 6) {
        int32_t minutes = static_cast<int32_t>(wifiManagerAutoOffMinutes()) + steps;
        minutes = constrain(minutes, 0L, 999L);
        if (!wifiManagerSetAutoOffMinutes(static_cast<uint16_t>(minutes))) setMessage("NVS save failed");
      } else if (editing && setting >= 7 && setting <= 11) {
        int *field = setting == 7 ? &clockEdit.tm_year : setting == 8 ? &clockEdit.tm_mon :
                         setting == 9 ? &clockEdit.tm_mday : setting == 10 ? &clockEdit.tm_hour : &clockEdit.tm_min;
        int32_t minimum = setting == 7 ? 120 : setting == 9 ? 1 : 0;
        int32_t maximum = setting == 7 ? 199 : setting == 8 ? 11 : setting == 9 ? 31 : setting == 10 ? 23 : 59;
        *field = constrain(*field + steps, minimum, maximum);
      } else if (editing && setting == 12) {
        zoneEdit = constrain(static_cast<int32_t>(zoneEdit) + steps, 0L, 28L);
      } else {
        setting = (setting + (steps % kSettingsCount) + kSettingsCount) % kSettingsCount;
      }
    } else {
      uint8_t previousTile = tile;
      tile = (tile + (steps % kTileCount) + kTileCount) % kTileCount;
      if (tile != previousTile) {
        if (isSignalTile(previousTile)) stopDisplaySignal();
        if (isSignalTile(tile)) startDisplaySignal();
      }
    }
    redraw = true;
  }
  sampleDisplaySignal(now);
  uint32_t second = appDemoTimeSeconds();
  uint32_t elapsed = now - lastSpinnerAt;
  bool spinnerTick = elapsed >= 100;
  if (spinnerTick) {
    uint32_t frames = elapsed / 100;
    spinner = (spinner + frames) % 8;
    lastSpinnerAt += frames * 100;
  }
  if (redraw) {
    lastSecond = second;
    drawBody();
  } else if (!inSettings && (tile == 0 || tile == 1 || tile == 2 || tile == 3 || isSignalTile(tile) ||
                              tile == kPttTile || tile == kWifiTile || tile == kTimeTile) && now - lastBodyAt >= 500) {
    bool secondChanged = second != lastSecond;
    lastSecond = second;
    drawBody(false);
    if (secondChanged) oled.updateDisplayArea(0, 0, 16, 2);
    else if (spinnerTick) oled.updateDisplayArea(0, 0, 1, 1);
  } else if (second != lastSecond) {
    lastSecond = second;
    if (inSettings || tile == kFileTile || tile == kDiagnosticsTile) {
      drawBody(false);
      oled.updateDisplayArea(0, 0, 16, 2);
    } else {
      drawStatus();
      oled.updateDisplayArea(0, 0, 16, 2);
    }
  } else if (spinnerTick) {
    drawStatus();
    oled.updateDisplayArea(0, 0, 1, 1);
  }
  uint16_t timeoutMinutes = appScreenOffMinutes();
  if (timeoutMinutes > 0 && now - lastActivityAt >= static_cast<uint32_t>(timeoutMinutes) * 60000UL) {
    displaySleep();
  }
}