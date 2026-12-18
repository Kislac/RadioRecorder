import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]

ARDUINO = r"""
#pragma once
#include <cstdint>
#include <cstring>
#include <string>
#include <cstdarg>
#include <cstdio>
using String = std::string;
struct SerialMock {
  std::string output;
  void printf(const char *format, ...) {
    char text[512]; va_list arguments; va_start(arguments, format);
    vsnprintf(text, sizeof(text), format, arguments); va_end(arguments); output += text;
  }
  void println(const String &value) { output += value + "\n"; }
  void print(const String &value) { output += value; }
};
static SerialMock Serial;
extern uint32_t testNow;
inline uint32_t millis() { return testNow; }
#define SERIAL_8N1 0
"""

UART = r"""
#pragma once
#include <deque>
#include <vector>
#include <cassert>
class HardwareSerial {
public:
  bool enabled = false;
  std::deque<uint8_t> incoming;
  std::vector<std::vector<uint8_t>> transmissions;
  explicit HardwareSerial(int port) { assert(port == 1); }
  void begin(int baud, int, int rx, int tx) {
    assert(baud == 9600 && rx == 16 && tx == 17);
    enabled = true;
  }
  void end() { enabled = false; }
  int available() { return static_cast<int>(incoming.size()); }
  int read() { int value = incoming.front(); incoming.pop_front(); return value; }
  void write(uint8_t value) { write(&value, 1); }
  void write(const uint8_t *bytes, size_t length) {
    assert(enabled);
    transmissions.emplace_back(bytes, bytes + length);
    if (length > 1) assert((length == 4 && bytes[0] == 0x53) || (length == 20 && bytes[0] == 0x58));
  }
};
"""

JSON = r"""
#pragma once
#include <map>
#include <cstdlib>
struct cJSON {
  std::string path;
  int type = 0;
  double valuedouble = 0;
  char *valuestring = nullptr;
  char *string = nullptr;
  cJSON *child = nullptr;
  cJSON *next = nullptr;
  explicit cJSON(std::string prefix = "") : path(prefix) {}
};
static cJSON *parsedRequest = nullptr;
inline cJSON *cJSON_ParseWithOpts(const char *, const char **, bool) { cJSON *result = parsedRequest; parsedRequest = nullptr; return result; }
inline bool cJSON_IsObject(cJSON *item) { return item && item->type == 0; }
inline bool cJSON_IsNumber(cJSON *item) { return item && item->type == 1; }
inline bool cJSON_IsString(cJSON *item) { return item && item->type == 2; }
inline bool cJSON_IsArray(cJSON *item) { return item && item->type == 3; }
inline bool cJSON_IsNull(cJSON *item) { return item && item->type == 4; }
inline bool cJSON_IsTrue(cJSON *item) { return item && item->type == 5; }
inline bool cJSON_IsBool(cJSON *item) { return item && (item->type == 5 || item->type == 6); }
inline cJSON *cJSON_GetObjectItemCaseSensitive(cJSON *object, const char *name) {
  for (cJSON *item = object ? object->child : nullptr; item; item = item->next)
    if (item->string && !strcmp(item->string, name)) return item;
  return nullptr;
}
inline int cJSON_GetArraySize(cJSON *array) { int count = 0; for (cJSON *item = array ? array->child : nullptr; item; item = item->next) ++count; return count; }
inline cJSON *number(double value) { cJSON *item = new cJSON; item->type = 1; item->valuedouble = value; return item; }
inline cJSON *text(const char *value) { cJSON *item = new cJSON; item->type = 2; item->valuestring = strdup(value); return item; }
inline void attach(cJSON *parent, const char *key, cJSON *item) {
  if (key) item->string = strdup(key);
  cJSON **tail = &parent->child; while (*tail) tail = &(*tail)->next; *tail = item;
}
inline cJSON *change(const char *group, const char *field, cJSON *value) {
  cJSON *item = new cJSON; attach(item, "group", text(group)); attach(item, "field", text(field)); attach(item, "value", value); return item;
}
static std::map<std::string, double> numbers;
static std::map<std::string, std::string> strings;
inline cJSON *cJSON_CreateObject() { return new cJSON; }
inline cJSON *cJSON_AddObjectToObject(cJSON *parent, const char *name) { return new cJSON{parent->path + name + "."}; }
inline cJSON *cJSON_AddArrayToObject(cJSON *parent, const char *name) { return new cJSON{parent->path + name + "."}; }
inline void cJSON_AddNumberToObject(cJSON *parent, const char *name, double value) {
  numbers[name] = value;
  numbers[parent->path + name] = value;
}
inline void cJSON_AddStringToObject(cJSON *parent, const char *name, const char *value) { strings[parent->path + name] = value; }
inline void cJSON_AddNullToObject(cJSON *, const char *) {}
inline void cJSON_AddBoolToObject(cJSON *, const char *, bool) {}
inline void cJSON_AddItemToArray(cJSON *parent, cJSON *item) { ++numbers[parent->path + "count"]; delete item; }
inline char *cJSON_PrintUnformatted(cJSON *) { return strdup("{}"); }
inline void cJSON_free(void *memory) { free(memory); }
inline void cJSON_Delete(cJSON *item) { delete item; }
"""

HARNESS = r"""
#include <iostream>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <algorithm>
#include <deque>
#include <vector>
uint32_t testNow = 0;
bool pttActive = false;
bool pttTestActive() { return pttActive; }
#include "radio_programming.cpp"
#include "radio_patch.cpp"
#include "radio_serial.cpp"

int main(int argc, char **argv) {
  assert(argc == 2 || argc == 3);
  std::string scenario = argv[1];
  if (scenario == "stage" || scenario == "stage-ptt" || scenario == "stage-expired" || scenario == "stage-invalid") {
    memset(image, 0xA5, sizeof(image));
    memcpy(image + 0x1838, "N5R2407BFB297", 13);
    phase = Phase::done; auxiliary = true;
    String revision = radioProgrammingRevision(), error;
    bool started = false;
    auto root = [&](const char *action) {
      cJSON *request = new cJSON;
      attach(request, "action", text(action)); attach(request, "token", text("0123456789abcdef"));
      return request;
    };
    parsedRequest = root("begin");
    attach(parsedRequest, "revision", text(revision.c_str()));
    cJSON *skip = new cJSON; skip->type = 5; attach(parsedRequest, "skipPreflight", skip);
    cJSON *verify = new cJSON; verify->type = 5; attach(parsedRequest, "verifyAfterWrite", verify);
    assert(radioProgrammingStageJson("{}", error, started) && !started && radioSerial.transmissions.empty());
    assert(!radioProgrammingWriteJson("{}", error) && stageActive);
    if (scenario == "stage-invalid") {
      uint8_t before[sizeof(image)]; memcpy(before, image, sizeof(image));
      parsedRequest = root("append"); attach(parsedRequest, "revision", text(revision.c_str()));
      attach(parsedRequest, "sequence", number(0));
      cJSON *badItems = new cJSON; badItems->type = 3; attach(parsedRequest, "changes", badItems);
      attach(badItems, nullptr, change("settings", "squelch", number(7)));
      attach(badItems, nullptr, change("settings", "calibration", number(1)));
      assert(!radioProgrammingStageJson("{}", error, started) && !stageActive && !started);
      assert(!memcmp(image, before, sizeof(image)) && radioSerial.transmissions.empty());
      parsedRequest = root("commit"); attach(parsedRequest, "revision", text(revision.c_str()));
      attach(parsedRequest, "sequence", number(1));
      assert(!radioProgrammingStageJson("{}", error, started) && !started && radioSerial.transmissions.empty());
      std::cout << "PASS " << scenario << std::endl;
      return 0;
    }
    if (scenario == "stage-expired") {
      testNow += 120001;
      parsedRequest = root("append"); attach(parsedRequest, "revision", text(revision.c_str()));
      attach(parsedRequest, "sequence", number(0));
      cJSON *expiredItems = new cJSON; expiredItems->type = 3; attach(parsedRequest, "changes", expiredItems);
      attach(expiredItems, nullptr, change("settings", "squelch", number(7)));
      assert(!radioProgrammingStageJson("{}", error, started) && !stageActive && radioSerial.transmissions.empty());
      std::cout << "PASS " << scenario << std::endl;
      return 0;
    }
    parsedRequest = root("append"); attach(parsedRequest, "revision", text(revision.c_str()));
    attach(parsedRequest, "sequence", number(1));
    cJSON *outOfOrder = new cJSON; outOfOrder->type = 3; attach(parsedRequest, "changes", outOfOrder);
    attach(outOfOrder, nullptr, change("settings", "squelch", number(7)));
    assert(!radioProgrammingStageJson("{}", error, started) && stageActive && radioSerial.transmissions.empty());
    for (unsigned chunk = 0; chunk < 2; ++chunk) {
      parsedRequest = root("append"); attach(parsedRequest, "revision", text(revision.c_str()));
      attach(parsedRequest, "sequence", number(chunk));
      cJSON *items = new cJSON; items->type = 3; attach(parsedRequest, "changes", items);
      attach(items, nullptr, change("settings", chunk ? "vox" : "squelch", number(chunk ? 2 : 7)));
      assert(radioProgrammingStageJson("{}", error, started) && !started && radioSerial.transmissions.empty());
    }
    parsedRequest = root("commit"); attach(parsedRequest, "revision", text(revision.c_str()));
    attach(parsedRequest, "sequence", number(2));
    if (scenario == "stage-ptt") {
      pttActive = true;
      assert(!radioProgrammingStageJson("{}", error, started) && !stageActive && radioSerial.transmissions.empty());
      std::cout << "PASS " << scenario << std::endl;
      return 0;
    }
    assert(radioProgrammingStageJson("{}", error, started) && started);
    assert(desiredImage[0xE28] == 7 && desiredImage[0xE2C] == 2 && writeStage == WriteStage::preparing);
    assert(radioSerial.transmissions.empty());
    std::cout << "PASS stage" << std::endl;
    return 0;
  }
  if (scenario == "default-fields" || scenario == "kislac-fields") {
    memset(image, 0xFF, sizeof(image));
    for (unsigned index = 0; index <= 16; ++index) image[8 + index * 16] = 0;
    std::string group, field, value;
    int index;
    std::string changeLine;
    while (std::getline(std::cin, changeLine)) {
      std::istringstream input(changeLine);
      assert(input >> group >> index >> field);
      std::getline(input, value);
      if (!value.empty() && value.front() == ' ') value.erase(0, 1);
      cJSON *item = change(group.c_str(), field.c_str(), field == "name" || group == "startup" ? text(value.c_str()) : number(std::stoul(value)));
      if (group == "channel") attach(item, "index", number(index));
      if (!encodeChange(image, item)) { std::cerr << "Unsupported default: " << group << " " << field << std::endl; return 1; }
    }
    if (scenario == "kislac-fields") {
      uint32_t zeroRx = 0, zeroTx = 0;
      assert(frequency(image + 8, zeroRx) && frequency(image + 12, zeroTx));
      assert(zeroRx == 420420000U && zeroTx == zeroRx && !(image[8 + 15] & 0x40));
      assert(image[0xE2E] == 0 && image[0xE45] == 0 && image[0xE46] == 0 && image[0xE47] == 0);
    } else {
      assert(image[8] == 0);
      for (size_t offset = 1; offset < 16; ++offset) assert(image[8 + offset] == 255);
      for (size_t offset = 0; offset < 16; ++offset) assert(image[0x1008 + offset] == 255);
    }
    assert(image[0xE4E] == 1 && image[0xE40] == 1);
    assert(!memcmp(image + 0x1828, scenario == "kislac-fields" ? "CLR SKY" : "Welcome", 7));
    assert(!memcmp(image + 0x182F, "PMR446", 6));
    for (unsigned channel = 1; channel <= 16; ++channel) {
      size_t offset = 8 + channel * 16;
      uint32_t rx = 0, tx = 0;
      assert(frequency(image + offset, rx) && frequency(image + offset + 4, tx));
      assert(rx == 446006250U + (channel - 1) * 12500U && tx == rx);
      assert((image[offset + 14] & 3) == 0 && !(image[offset + 15] & 0x40));
      assert(image[offset + 8] == 0 && image[offset + 9] == 0 && image[offset + 10] == 0 && image[offset + 11] == 0);
    }
    std::cout << "PASS " << scenario << std::endl;
    return 0;
  }
  if (scenario == "connection" || scenario == "connection-idle" || scenario == "connection-failure" || scenario == "connection-refused") {
    memset(image, 0xA5, sizeof(image));
    phase = scenario == "connection-idle" ? Phase::idle : Phase::done;
    auxiliary = true;
    String previous = radioProgrammingRevision();
    pttActive = true;
    assert(!radioProgrammingCheck());
    pttActive = false;
    assert(radioProgrammingCheck());
    assert(!radioProgrammingCheck() && !radioProgrammingStart());
    size_t serviced = 0;
    std::deque<uint8_t> responses;
    for (int tick = 0; tick < 1000 && radioProgrammingBusy(); ++tick) {
      while (!responses.empty()) { radioSerial.incoming.push_back(responses.front()); responses.pop_front(); }
      radioProgrammingPoll();
      if (serviced != radioSerial.transmissions.size()) {
        serviced = radioSerial.transmissions.size();
        const auto &packet = radioSerial.transmissions.back();
        assert(packet.size() == 1);
        if (phase == Phase::magicAck && scenario != "connection-failure") responses.push_back(0x06);
        else if (phase == Phase::ident) {
          uint8_t ident[] = {0x50, 0xBB, 0xFF, 0, 0, 0, 0, 0xDD};
          responses.insert(responses.end(), ident, ident + 8);
        } else if (phase == Phase::identAck) responses.push_back(scenario == "connection-refused" ? 0x00 : 0x06);
      }
      testNow += 10;
    }
    assert(!radioProgrammingBusy() && !radioSerial.enabled && phase == (scenario == "connection-idle" ? Phase::idle : Phase::done));
    assert(radioProgrammingRevision() == previous);
    bool connected = scenario == "connection" || scenario == "connection-idle";
    assert(std::string(connectionState) == (connected ? "connected" : "error"));
    assert(connected || connectionError[0]);
    std::cout << "PASS " << scenario << std::endl;
    return 0;
  }
  if (scenario == "patch" || scenario == "patch-options" || scenario == "patch-targeted") {
    memset(image, 0xA5, sizeof(image));
    memcpy(image + 0x1838, "N5R2407BFB297", 13);
    image[8] = 0;
    phase = Phase::done;
    auxiliary = true;
    assert(encodeChange(image, change("settings", "scanResumeRaw", number(2))));
    assert(image[0xE3A] == 0xA6);
    assert(!encodeChange(image, change("settings", "squelch", number(99))));
    assert(!encodeChange(image, change("settings", "squelch", number(1.5))));
    assert(!encodeChange(image, change("settings", "calibration", number(1))));
    assert(encodeChange(image, change("vfoA", "frequencyHz", number(145500000))));
    assert(!(image[0xF22] & 1) && image[0xF10] == 1 && image[0xF17] == 0);
    assert(!encodeChange(image, change("vfoB", "frequencyHz", number(200000000))));
    assert(!encodeChange(image, change("vfoA", "rxToneRaw", number(211))));
    assert(encodeChange(image, change("dtmf", "code1", text("12*#D"))));
    assert(image[0xB0A] == 11 && image[0xB0C] == 16);
    cJSON *channelChange = change("channel", "txHz", new cJSON);
    channelChange->child->next->next->type = 4;
    attach(channelChange, "index", number(0));
    assert(encodeChange(image, channelChange));
    assert(image[12] == 255 && image[15] == 255);
    uint8_t lifecycle[sizeof(image)]; memcpy(lifecycle, image, sizeof(image));
    auto channelEdit = [&](const char *field, uint32_t index, cJSON *value) {
      cJSON *item = change("channel", field, value); attach(item, "index", number(index));
      return encodeChange(lifecycle, item);
    };
    assert(channelEdit("delete", 127, number(1)));
    for (size_t offset = 0; offset < 16; ++offset) {
      assert(lifecycle[8 + 127 * 16 + offset] == 255);
      assert(lifecycle[0x1008 + 127 * 16 + offset] == 255);
    }
    assert(!channelEdit("rxHz", 127, number(446006250)));
    assert(!channelEdit("create", 128, number(1)));
    assert(!channelEdit("create", 127, number(0)));
    assert(channelEdit("create", 127, number(1)));
    assert(!channelEdit("create", 127, number(1)));
    assert(lifecycle[8 + 127 * 16 + 4] == 255 && lifecycle[8 + 127 * 16 + 14] == 1);
    assert(channelEdit("rxHz", 127, number(446006250)));
    assert(channelEdit("name", 127, text("Test")));
    assert(!memcmp(lifecycle + 0x1008 + 127 * 16, "TEST", 4));
    assert(!memcmp(lifecycle + 0x1808, image + 0x1808, sizeof(image) - 0x1808));
    assert(channelEdit("delete", 127, number(1)));
    assert(!channelEdit("delete", 127, number(1)));
    assert(!memcmp(lifecycle, image, 8) && radioSerial.transmissions.empty());
    uint8_t messageImage[sizeof(image)]; memcpy(messageImage, image, sizeof(image));
    assert(encodeChange(messageImage, change("startup", "line1", text("KISLAC"))));
    assert(encodeChange(messageImage, change("startup", "line2", text("PMR446"))));
    assert(!memcmp(messageImage + 0x1828, "KISLAC", 6) && messageImage[0x182E] == 255);
    assert(!memcmp(messageImage + 0x182F, "PMR446", 6) && messageImage[0x1835] == 255);
    assert(!memcmp(messageImage, image, 0x1828) && !memcmp(messageImage + 0x1836, image + 0x1836, sizeof(image) - 0x1836));
    assert(!encodeChange(messageImage, change("startup", "line1", text("TOO-LONG"))));
    assert(!encodeChange(messageImage, change("startup", "line1", text("BAD\n"))));
    assert(!encodeChange(messageImage, change("startup", "line1", text("\xC3\x81"))));
    assert(!encodeChange(messageImage, change("startup", "alternateLine1", text("NO"))));
    auto prepare = [&](const char *field) {
      cJSON *root = new cJSON; attach(root, "revision", text(radioProgrammingRevision().c_str()));
      cJSON *items = new cJSON; items->type = 3; attach(root, "changes", items);
      attach(items, nullptr, change("settings", "squelch", number(7)));
      if (field) attach(items, nullptr, change("settings", field, number(1)));
      parsedRequest = root;
    };
    String error;
    uint8_t before[sizeof(image)]; memcpy(before, image, sizeof(image));
    prepare("calibration");
    assert(!radioProgrammingWriteJson("{}", error));
    assert(!memcmp(image, before, sizeof(image)) && radioSerial.transmissions.empty());
    prepare(nullptr);
    attach(parsedRequest, "skipPreflight", number(1));
    assert(!radioProgrammingWriteJson("{}", error));
    assert(!memcmp(image, before, sizeof(image)) && radioSerial.transmissions.empty());
    prepare(nullptr);
    cJSON *invalidTargeted = new cJSON; invalidTargeted->type = 5; attach(parsedRequest, "verifyChangedOnly", invalidTargeted);
    cJSON *noVerify = new cJSON; noVerify->type = 6; attach(parsedRequest, "verifyAfterWrite", noVerify);
    assert(!radioProgrammingWriteJson("{}", error));
    prepare(nullptr);
    if (scenario == "patch-options") {
      cJSON *skip = new cJSON; skip->type = 5; attach(parsedRequest, "skipPreflight", skip);
      cJSON *verify = new cJSON; verify->type = 6; attach(parsedRequest, "verifyAfterWrite", verify);
    }
    if (scenario == "patch-targeted") {
      attach(cJSON_GetObjectItemCaseSensitive(parsedRequest, "changes"), nullptr, change("settings", "vox", number(2)));
      cJSON *targeted = new cJSON; targeted->type = 5; attach(parsedRequest, "verifyChangedOnly", targeted);
    }
    assert(radioProgrammingWriteJson("{}", error));
    assert(desiredImage[0xE28] == 7 && !memcmp(baselineImage, before, sizeof(image)));
    assert(preflightSkipped == (scenario == "patch-options"));
    assert(verificationEnabled == (scenario != "patch-options"));
    assert(changedOnlyVerification == (scenario == "patch-targeted"));
    assert(writeStage == (scenario == "patch-options" ? WriteStage::preparing : WriteStage::preflight));
    std::cout << "PASS " << scenario << std::endl;
    return 0;
  }
  if (scenario == "serial") {
    assert(!radioSerialConsume('i'));
    assert(radioSerialConsume('@'));
    for (char value : std::string("RR {\"data\":\"wrx\"}")) assert(radioSerialConsume(value));
    testNow += 5001; radioSerialPoll();
    assert(radioSerialConsume('w') && radioSerialReceiving());
    assert(radioSerialConsume('\n') && !radioSerialReceiving());
    assert(Serial.output.find("RR_REPLY 0") != std::string::npos);
    Serial.output.clear();
    assert(radioSerialConsume('@'));
    for (int index = 0; index < 6000; ++index) assert(radioSerialConsume('w'));
    radioSerialConsume('\n');
    assert(Serial.output.find("RR_REPLY 0") != std::string::npos);
    parsedRequest = new cJSON;
    attach(parsedRequest, "id", number(42)); attach(parsedRequest, "command", text("hello"));
    for (char value : std::string("@RR {}\n")) assert(radioSerialConsume(value));
    assert(Serial.output.find("RR_REPLY 42 {\"protocol\":1}") != std::string::npos);
    parsedRequest = new cJSON;
    attach(parsedRequest, "id", number(43)); attach(parsedRequest, "command", text("default-backup"));
    attach(parsedRequest, "offset", number(1)); attach(parsedRequest, "count", number(3));
    for (char value : std::string("@RR {}\n")) assert(radioSerialConsume(value));
    assert(numbers["offset"] == 1 && numbers["total"] == 6 && strings["data"] == "414D50");
    parsedRequest = new cJSON;
    attach(parsedRequest, "id", number(44)); attach(parsedRequest, "command", text("default-backup"));
    attach(parsedRequest, "offset", number(0)); attach(parsedRequest, "count", number(129));
    for (char value : std::string("@RR {}\n")) assert(radioSerialConsume(value));
    assert(strings["error"] == "Invalid default backup range");
    std::cout << "PASS serial" << std::endl;
    return 0;
  }
  if (scenario == "capture") {
    assert(argc == 3);
    std::ifstream saved(argv[2], std::ios::binary);
    saved.read(reinterpret_cast<char *>(image), sizeof(image));
    assert(saved.gcount() == sizeof(image));
    auxiliary = true;
    completed = sizeof(image) - 8;
    phase = Phase::done;
    radioProgrammingJson();
    std::cout << std::setprecision(12);
    for (const auto &entry : numbers) std::cout << entry.first << "=" << entry.second << "\n";
    for (const auto &entry : strings) std::cout << entry.first << "=" << entry.second << "\n";
    return 0;
  }
  assert(!radioProgrammingBusy() && !radioSerial.enabled);
  assert(radioSerial.transmissions.empty());
  size_t length = 123;
  assert(!radioProgrammingImage(length) && length == 0);
  pttActive = true;
  assert(!radioProgrammingStart() && !radioSerial.enabled);
  pttActive = false;
  if (scenario == "wrap") testNow = 0xFFFFF000;
  assert(radioProgrammingStart());
  assert(!radioProgrammingStart());
  std::vector<uint8_t> memory(0x2000, 0xFF);
  uint8_t channel[] = {0x00,0x00,0x55,0x14,0x00,0x00,0x55,0x14,0,0,0x75,0x03,0,0,1,0x44};
  std::copy(channel, channel + 16, memory.begin());
  const char name[] = "TEST";
  std::copy(name, name + 4, memory.begin() + 0x1000);
  const char *firmware = scenario.find("write") == 0 ? "N5R2407BFB297 " : "BFB297 TEST1234";
  std::copy(firmware, firmware + 14, memory.begin() + 0x1EF0);
  memory[0x1FCF] = scenario == "dropped" ? 0xFF : 0x42;
  memory[0xE20] = 3;
  memory[0xE76] = 7;
  memory[0xE2E] = 2;
  memory[0xE30] = 3;
  memory[0xE32] = 2;
  memory[0xE35] = 1;
  memory[0xE44] = 1;
  memory[0xE45] = 5;
  memory[0xE47] = 1;
  uint8_t vfo[] = {1,4,5,5,0,0,0,0};
  std::copy(vfo, vfo + 8, memory.begin() + 0xF08);
  uint8_t offset[] = {0,0,0,6,0,0};
  std::copy(offset, offset + 6, memory.begin() + 0xF10);
  memory[0xF16] = 0x75;
  memory[0xF17] = 3;
  memory[0xF18] = 1;
  memory[0xF19] = 0;
  memory[0xF1A] = 1;
  memory[0xF1C] = 0x24;
  memory[0xF1E] = 0x50;
  memory[0xF1F] = 0xC0;
  uint8_t dtmfCode[] = {1,2,11,12,16};
  std::copy(dtmfCode, dtmfCode + 5, memory.begin() + 0xB00);
  std::copy(dtmfCode, dtmfCode + 5, memory.begin() + 0xCAA);
  memory[0xCAF] = 2;
  memory[0xCB2] = 3;
  memory[0xCB3] = 11;
  std::deque<uint8_t> pending;
  size_t serviced = 0;
  std::vector<uint16_t> addresses;
  std::vector<uint8_t> sizes;
  unsigned writes = 0;
  unsigned identSessions = 0;
  bool radioFirstRead = true;
  bool previousCommandWasWrite = false;
  auto pump = [&]() {
  for (uint32_t tick = 0; tick < 7000 && radioProgrammingBusy(); ++tick) {
    size_t chunk = scenario == "fragmented" || scenario == "write-no-readack-fragmented" ? 3 : 80;
    while (chunk-- && !pending.empty()) {
      radioSerial.incoming.push_back(pending.front());
      pending.pop_front();
    }
    Phase previousPhase = phase;
    radioProgrammingPoll();
    if (previousPhase == Phase::block && phase == Phase::pause) assert(deadline - testNow == 40);
    if (previousPhase == Phase::writeAck && phase == Phase::writePause) assert(deadline - testNow == 50);
    if (serviced != radioSerial.transmissions.size()) {
      serviced = radioSerial.transmissions.size();
      if (phase == Phase::magicAck) {
        ++identSessions;
        if (scenario != "silent" && !(scenario == "legacy" && magicIndex == 0)) pending.push_back(0x06);
      } else if (phase == Phase::ident) {
        std::vector<uint8_t> ident = {0xAA,0x01,0x02,0x03,0x04,0x05,0x06,0xDD};
        if (scenario == "write-skip-ident-mismatch" && writeStage == WriteStage::preparing) ident[3] ^= 1;
        if (scenario == "ident12") ident = {0xAA,1,1,2,1,3,1,4,5,6,7,0xDD};
        if (scenario == "badident") ident = {1,2,3,0xDD};
        pending.insert(pending.end(), ident.begin(), ident.end());
      } else if (phase == Phase::identAck) {
        radioFirstRead = true;
        pending.push_back(scenario == "refused" ? 0 : 0x06);
      } else if (phase == Phase::writeAck) {
        const auto &packet = radioSerial.transmissions.back();
        assert(packet.size() == 20 && packet[0] == 0x58 && writeStage == WriteStage::writing);
        uint16_t target = packet[1] * 256 + packet[2];
        assert(target == 0xE20 || ((scenario == "write-multiple" || scenario == "write-targeted-multiple" || scenario == "write-staged") && target == 0xE30) || (scenario.find("message") != std::string::npos && target == 0x1EE0));
        if (scenario != "write-verifybad" && scenario != "write-targeted-bad") std::copy(packet.begin() + 4, packet.end(), memory.begin() + target);
        ++writes;
        previousCommandWasWrite = true;
        if (scenario != "write-silent") pending.push_back(scenario == "write-badack" ? 0 : 0x06);
      } else if (phase == Phase::block) {
        addresses.push_back(address);
        sizes.push_back(blockSize);
        bool verificationShort = scenario == "write-verify-short" && previousCommandWasWrite;
        bool omitReadAck = (scenario.find("write-no-readack") == 0 || scenario == "write-targeted-no-readack" || verificationShort) && previousCommandWasWrite;
        if (!radioFirstRead && !omitReadAck) pending.push_back(scenario == "badack" ? 0 : 0x06);
        radioFirstRead = false;
        previousCommandWasWrite = false;
        pending.push_back(scenario == "badheader" ? 0x59 : 0x58);
        pending.push_back(address >> 8);
        pending.push_back(address & 255);
        pending.push_back(scenario == "badsize" ? 16 : blockSize);
        for (size_t index = 0; index < blockSize; ++index) {
          bool radioDropsByte = scenario == "write-skip-dropped" && address == 0x1FC0 && blockSize == 64 && index == 15;
          pending.push_back(radioDropsByte ? 0xFF : memory[address + index]);
        }
        if (scenario == "short" || verificationShort) pending.pop_back();
      }
    }
    testNow += 10;
  }
  };
  pump();
  assert(!radioProgrammingBusy() && !radioSerial.enabled);
  const uint8_t *dump = radioProgrammingImage(length);
  bool expectedFailure = scenario == "silent" || scenario == "badident" || scenario == "refused" ||
                         scenario == "badheader" || scenario == "badsize" || scenario == "badack" || scenario == "short";
  if (expectedFailure) {
    assert(phase == Phase::failed && failure[0]);
    assert(!dump && length == 0);
  } else {
    assert(phase == Phase::done && dump);
    assert(length == (scenario == "legacy" ? 0x1808 : 0x1948));
    assert(std::equal(memory.begin(), memory.begin() + 0x1800, dump + 8));
    if (scenario != "legacy") {
      assert(addresses[0] == 0x1E80 && addresses[1] == 0x1EC0 && addresses[2] == 0x1FC0 && addresses[3] == 0);
      assert(std::equal(memory.begin() + 0x1EC0, memory.end(), dump + 0x1808));
      assert(addresses.back() == (scenario == "dropped" || scenario == "write-skip-dropped" ? 0x1FF0 : 0x1FC0));
      assert(sizes.back() == (scenario == "dropped" || scenario == "write-skip-dropped" ? 16 : 64));
    } else assert(addresses.front() == 0 && addresses.back() == 0x17C0);
    uint32_t hz = 0;
    assert(frequency(dump + 8, hz) && hz == 145500000);
    uint8_t invalid[] = {0xFA,0,0,0};
    assert(!frequency(invalid, hz));
    radioProgrammingJson();
    int savedReadElapsed = numbers["readElapsedMs"];
    assert(savedReadElapsed > 0);
    testNow += 1000;
    radioProgrammingJson();
    assert(numbers["readElapsedMs"] == savedReadElapsed);
    assert(numbers["rxHz"] == 145500000 && numbers["txHz"] == 145500000);
    assert(numbers["txToneRaw"] == 885 && numbers["powerRaw"] == 1);
    assert(numbers["squelch"] == 3 && numbers["channelA"] == 7);
    assert(numbers.count("voiceRaw") && numbers["voiceRaw"] == 2);
    assert(numbers.count("dtmfSidetoneRaw") && numbers["dtmfSidetoneRaw"] == 3);
    assert(numbers.count("scanResumeRaw") && numbers["scanResumeRaw"] == 2);
    assert(numbers.count("displayARaw") && numbers["displayARaw"] == 1);
    assert(numbers.count("repeaterTailRaw") && numbers["repeaterTailRaw"] == 1);
    assert(numbers.count("repeaterDelayRaw") && numbers["repeaterDelayRaw"] == 5);
    assert(numbers.count("rogerRaw") && numbers["rogerRaw"] == 1);
    assert(numbers["vfoAHz"] == 145500000);
    assert(numbers["vfoA.frequencyHz"] == 145500000);
    assert(numbers["vfoA.offsetHz"] == 600000);
    assert(numbers["vfoA.rxToneRaw"] == 885 && numbers["vfoA.txToneRaw"] == 1);
    assert(numbers["vfoA.shiftRaw"] == 2 && numbers["vfoA.signalCodeRaw"] == 4);
    assert(numbers["vfoA.stepRaw"] == 5 && numbers["vfoA.powerRaw"] == 1);
    assert(numbers["vfoA.bandwidthRaw"] == 1 && numbers["vfoA.bandRaw"] == 1);
    assert(strings["dtmf.code1"] == "12*#D" && strings["dtmf.aniCode"] == "12*#D");
    assert(numbers["dtmf.aniModeRaw"] == 2);
    assert(numbers["dtmf.toneOnRaw"] == 3 && numbers["dtmf.toneOffRaw"] == 11);
    assert((strings.count("startup.line1") != 0) == (scenario != "legacy"));
    assert(numbers["bytesRead"] == (scenario == "legacy" ? 6144 : 6464));
  }
  if (scenario.find("write") == 0) {
    assert(radioProgrammingCanWrite());
    uint8_t desired[sizeof(image)];
    memcpy(desired, image, sizeof(image));
    bool messageOnly = scenario.find("message-only") != std::string::npos;
    desired[0xE28] = messageOnly ? image[0xE28] : 7;
    bool messageWrite = scenario.find("message") != std::string::npos;
    if (messageWrite) {
      assert(encodeChange(desired, change("startup", "line1", text("KISLAC"))));
      assert(encodeChange(desired, change("startup", "line2", text("PMR446"))));
    }
    if (scenario == "write-multiple" || scenario == "write-targeted-multiple" || scenario == "write-staged") desired[0xE38] = 2;
    String revision = radioProgrammingRevision();
    String error;
    assert(!radioProgrammingWriteImage(desired, sizeof(desired), "stale", error));
    desired[0x1908] ^= 1;
    assert(!radioProgrammingWriteImage(desired, sizeof(desired), revision.c_str(), error));
    desired[0x1908] ^= 1;
    desired[0xCF8] ^= 1;
    assert(!radioProgrammingWriteImage(desired, sizeof(desired), revision.c_str(), error));
    desired[0xCF8] ^= 1;
    for (size_t protectedOffset : {0x1808, 0x1818, 0x1827, 0x1836, 0x1838, 0xDF8}) {
      desired[protectedOffset] ^= 1;
      assert(!radioProgrammingWriteImage(desired, sizeof(desired), revision.c_str(), error));
      desired[protectedOffset] ^= 1;
    }
    if (scenario == "write-changed") memory[0x100] ^= 1;
    bool targeted = scenario.find("write-targeted") == 0;
    bool skipPreflight = scenario == "write-skip-preflight" || scenario == "write-skip-both" || scenario == "write-skip-ident-mismatch" || scenario == "write-skip-dropped" || scenario == "write-staged" || (targeted && scenario != "write-targeted-preflight");
    bool verifyAfterWrite = scenario != "write-skip-verification" && scenario != "write-skip-both";
    addresses.clear();
    unsigned sessionsBeforeWrite = identSessions;
    if (scenario == "write-staged") {
      auto stageRoot = [&](const char *action) {
        cJSON *request = new cJSON; attach(request, "action", text(action));
        attach(request, "token", text("0123456789abcdef")); attach(request, "revision", text(revision.c_str()));
        return request;
      };
      bool started = false;
      parsedRequest = stageRoot("begin");
      cJSON *skip = new cJSON; skip->type = 5; attach(parsedRequest, "skipPreflight", skip);
      cJSON *verify = new cJSON; verify->type = 5; attach(parsedRequest, "verifyAfterWrite", verify);
      assert(radioProgrammingStageJson("{}", error, started) && !started);
      for (unsigned chunk = 0; chunk < 2; ++chunk) {
        parsedRequest = stageRoot("append"); attach(parsedRequest, "sequence", number(chunk));
        cJSON *items = new cJSON; items->type = 3; attach(parsedRequest, "changes", items);
        for (unsigned item = 0; item < (chunk ? 1U : 32U); ++item)
          attach(items, nullptr, change("settings", chunk ? "dtmfSidetoneRaw" : "squelch", number(chunk ? 2 : 7)));
        assert(radioProgrammingStageJson("{}", error, started) && !started);
      }
      parsedRequest = stageRoot("commit"); attach(parsedRequest, "sequence", number(2));
      assert(radioProgrammingStageJson("{}", error, started) && started);
    } else assert(radioProgrammingWriteImage(desired, sizeof(desired), revision.c_str(), error, skipPreflight, verifyAfterWrite, targeted));
    assert(!radioProgrammingStart());
    pump();
    assert(!radioProgrammingBusy() && !radioSerial.enabled);
    if (scenario == "write-staged") assert(identSessions == sessionsBeforeWrite + 1);
    if (scenario == "write-skip-verification" || scenario == "write-skip-both") {
      assert(phase == Phase::unverified && !writeVerified && writes == 1 && bytesWritten == 16);
      assert(!radioProgrammingImage(length) && length == 0);
      assert(addresses.size() == (skipPreflight ? 0U : 104U));
      radioProgrammingJson(false);
      assert(strings["state"] == "unverified");
    } else if (scenario == "write" || scenario == "write-message" || scenario == "write-multiple" || scenario == "write-staged" || scenario == "write-skip-preflight" || scenario == "write-skip-dropped" || (targeted && scenario != "write-targeted-bad") || scenario.find("write-no-readack") == 0) {
      unsigned expected = messageOnly ? 1 : messageWrite || scenario == "write-multiple" || scenario == "write-targeted-multiple" || scenario == "write-staged" ? 2 : 1;
      assert(writeVerified && phase == Phase::done && writes == expected && bytesWritten == expected * 16);
      assert(!memcmp(image, desired, sizeof(image)));
      if (targeted) {
        assert(addresses.size() == expected + (skipPreflight ? 0U : 104U) && addresses.back() == (messageWrite ? 0x1EE0 : scenario == "write-targeted-multiple" ? 0xE30 : 0xE20) && sizes.back() == 16);
        radioProgrammingJson(false);
        assert(strings["verificationScope"] == "changed-blocks");
      } else if (skipPreflight) assert(addresses.size() == (scenario == "write-skip-dropped" ? 104U : 101U) && addresses.front() == 0);
    } else {
      assert(phase == Phase::failed && !writeVerified);
      assert(writes == (scenario == "write-changed" || scenario == "write-skip-ident-mismatch" ? 0U : 1U));
      assert(!radioProgrammingImage(length));
      if (scenario == "write-verify-short") {
        assert(bytesWritten == 16 && strstr(failure, "Verification read incomplete") && strstr(failure, "67/68 bytes"));
      }
    }
  }
  assert(radioProgrammingStart());
  assert(!radioProgrammingImage(length) && length == 0);
  std::cout << "PASS " << scenario << std::endl;
}
"""


class RadioProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("g++")
        fallback = Path.home() / ".platformio/packages/toolchain-gccmingw32/bin/g++.exe"
        if compiler is None and fallback.is_file():
            compiler = str(fallback)
        if compiler is None:
            raise unittest.SkipTest("Host g++ required: pio pkg install -g -t platformio/toolchain-gccmingw32")
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        directory = Path(cls.directory.name)
        (directory / "driver").mkdir()
        for name, content in {"Arduino.h": ARDUINO, "HardwareSerial.h": UART, "cJSON.h": JSON,
                              "app_control.h": "#pragma once\n",
                              "radio_default_serial.h": "#pragma once\ninline bool radioDefaultReadChunk(uint32_t offset, uint32_t count, uint8_t *buffer, size_t &total, size_t &received, String &error) { const char value[] = \"SAMPLE\"; total = 6; if (offset >= total || !count || count > 128) { error = \"range\"; return false; } received = count < total - offset ? count : total - offset; memcpy(buffer, value + offset, received); return true; }\n",
                              "driver/gpio.h": "#pragma once\n#define GPIO_NUM_16 16\n#define GPIO_NUM_17 17\ninline void gpio_reset_pin(int) {}\n",
                              "harness.cpp": '#include "Arduino.h"\n' + HARNESS}.items():
            (directory / name).write_text(content, encoding="utf-8")
        cls.executable = directory / ("radio-test.exe" if os.name == "nt" else "radio-test")
        cls.environment = dict(os.environ)
        cls.environment["PATH"] = str(Path(compiler).parent) + os.pathsep + cls.environment.get("PATH", "")
        subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror", "-I", str(directory),
                        "-I", str(ROOT / "include"), "-I", str(ROOT / "src"),
                        str(directory / "harness.cpp"), "-o", str(cls.executable)],
                       check=True, capture_output=True, text=True, env=cls.environment)

    def test_actual_firmware_uart_state_machine(self):
        for scenario in ("modern", "legacy", "ident12", "fragmented", "dropped", "wrap", "silent",
                         "badident", "refused", "badheader", "badsize", "badack", "short",
                         "write", "write-message", "write-targeted-message", "write-targeted-message-only", "write-multiple", "write-staged", "write-skip-preflight", "write-skip-dropped", "write-targeted", "write-targeted-preflight", "write-targeted-no-readack", "write-targeted-multiple", "write-targeted-bad", "write-skip-verification", "write-skip-both", "write-skip-ident-mismatch", "write-no-readack", "write-no-readack-fragmented", "write-verify-short",
                         "write-changed", "write-verifybad", "write-badack", "write-silent"):
            with self.subTest(scenario=scenario):
                result = subprocess.run([str(self.executable), scenario], capture_output=True, text=True,
                                        timeout=5, env=self.environment)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("PASS " + scenario, result.stdout)

    def test_patch_encoder_and_serial_quarantine(self):
      for scenario in ("patch", "patch-options", "patch-targeted", "stage", "stage-ptt", "stage-expired", "stage-invalid", "serial", "connection", "connection-idle", "connection-failure", "connection-refused"):
            with self.subTest(scenario=scenario):
                result = subprocess.run([str(self.executable), scenario], capture_output=True, text=True,
                                        timeout=5, env=self.environment)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("PASS " + scenario, result.stdout)
      defaults = json.loads((ROOT / "configurations" / "radio-defaults.json").read_text(encoding="utf-8"))
      lines = ["{} {} {} {}".format(entry["group"], entry.get("index", -1), entry["field"], entry["value"]) for entry in defaults["changes"]]
      result = subprocess.run([str(self.executable), "default-fields"], input="\n".join(lines), capture_output=True,
                              text=True, timeout=5, env=self.environment)
      self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
      self.assertIn("PASS default-fields", result.stdout)
      variant = json.loads((ROOT / "configurations" / "Kislac_WithPMR446.json").read_text(encoding="utf-8"))
      lines = ["{} {} {} {}".format(entry["group"], entry.get("index", -1), entry["field"], entry["value"]) for entry in variant["changes"]]
      result = subprocess.run([str(self.executable), "kislac-fields"], input="\n".join(lines), capture_output=True,
              text=True, timeout=5, env=self.environment)
      self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
      self.assertIn("PASS kislac-fields", result.stdout)

    def test_captured_image_decodes_menu_settings_without_uart(self):
        capture = ROOT / "docs" / "uv5r-readonly.img"
        baseline = ROOT / "docs" / "uv5r-settings.json"
        if not baseline.is_file():
            baseline = ROOT / "docs" / "uv5r-settings (1).json"
        if not capture.is_file() or not baseline.is_file():
            self.skipTest("Optional user-provided UV-5R capture is not present")
        result = subprocess.run([str(self.executable), "capture", str(capture)], capture_output=True,
                                text=True, timeout=5, env=self.environment)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        decoded = dict(line.split("=", 1) for line in result.stdout.splitlines())
        previous = json.loads(baseline.read_text(encoding="utf-8"))
        self.assertEqual(decoded["firmware"].strip(), "N5R2407BFB297")
        for name, value in previous["settings"].items():
            self.assertEqual(float(decoded["settings." + name]), value, name)
        self.assertEqual(int(decoded["channels.count"]), len(previous["channels"]))
        for name, value in {"voiceRaw": 0, "dtmfSidetoneRaw": 3, "scanResumeRaw": 0,
                            "displayARaw": 2, "displayBRaw": 2, "repeaterTailRaw": 5,
                            "tailEliminateRaw": 1, "rogerRaw": 0}.items():
            self.assertEqual(int(decoded["settings." + name]), value, name)
        self.assertEqual(int(decoded["vfoA.frequencyHz"]), 420420000)
        self.assertEqual(int(decoded["vfoB.frequencyHz"]), 446031250)
        self.assertEqual(decoded["startup.line1"], "WELCOME")


class RadioMenuWebTests(unittest.TestCase):
    def test_pmr_default_loads_against_supported_radio_schema(self):
        from scripts.preview_web import radio_schema
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for browser backup regression")
        script = r"""
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const backup=JSON.parse(fs.readFileSync('configurations/radio-defaults.json','utf8'));
const schema=JSON.parse(process.argv[1]).fields;
const state={firmware:'N5R2407BFB297',settings:{},vfoA:{},vfoB:{},startup:{},channels:[]};
for(let index=0;index<=16;index++)state.channels.push({number:index});
for(const change of backup.changes){
  const target=change.group==='channel'?state.channels.find(item=>item.number===change.index):state[change.group];
  if(change.field==='bandwidthRaw'&&change.group==='channel')target.bandwidth=change.value?'Wide':'Narrow';
  else target[change.field]=change.group==='channel'&&change.field==='name'?change.value.toUpperCase():change.value;
}
const context=vm.createContext({backup,state,schema,menuToneValues:[]});
vm.runInContext(fs.readFileSync('web/radio_backup.js','utf8'),context);
assert.equal(vm.runInContext('radioBackupChanges(backup,state,schema).length',context),0);
vm.runInContext('state.channels.push({number:32})',context);
assert.deepEqual(Array.from(vm.runInContext('radioBackupChanges(backup,state,schema,true).filter(change=>change.field==="delete").map(change=>change.index)',context)),[0,32]);
vm.runInContext('state.channels.pop()',context);
vm.runInContext('state.settings.squelch=3',context);
assert.equal(vm.runInContext('radioBackupChanges(backup,state,schema).length',context),1);
vm.runInContext('state.channels.pop()',context);
assert.throws(()=>vm.runInContext('radioBackupChanges(backup,state,schema)',context),/All channel fields/);
"""
        result = subprocess.run([node, "-e", script, json.dumps(radio_schema())], cwd=ROOT, capture_output=True,
                                text=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_radio_backup_categories_and_validation(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for browser backup regression")
        script = r"""
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context=vm.createContext({});
vm.runInContext(fs.readFileSync('web/radio_backup.js','utf8'),context);
const run=code=>vm.runInContext(code,context);
assert.equal(run("radioBackupFilename('  My radio  ', new Date(2026,11,17,8,9,10,123))"),'My radio.json');
assert.equal(run("radioBackupFilename('', new Date(2026,11,17,8,9,10,123))"),'2026-12-17_08-09-10-123.json');
assert.throws(()=>run("radioBackupFilename('../bad')"),/Invalid/);
run(`globalThis.schema=[{group:'settings',field:'squelch',kind:'number',max:9},
  {group:'channel',field:'scanRaw',kind:'number',max:1},
  {group:'channel',field:'name',kind:'text',max:7}];
  globalThis.state={firmware:'N5R2407BFB297',settings:{squelch:3},channels:[{number:0,scan:true,name:'RADIO'}]};`);
assert.equal(run("radioBackupData(state,'settings',schema).changes.length"),1);
assert.equal(run("radioBackupData(state,'channels',schema).changes.length"),2);
assert.equal(run("radioBackupData(state,'both',schema).changes.length"),3);
run("globalThis.same=radioBackupData(state,'both',schema); state.channels[0].name='RADIO   '");
assert.equal(run("radioBackupChanges(same,state,schema).length"),0);
run("state.channels[0].name='RADIO'");
run("globalThis.saved=radioBackupData(state,'both',schema); state.settings.squelch=4; state.channels[0].name='OTHER'");
assert.equal(run("radioBackupChanges(saved,state,schema).length"),2);
run(`globalThis.queuedChanges=[]; globalThis.snapshot=state; globalThis.fieldSchema=schema;
  globalThis.realtimeEnabled={checked:true}; globalThis.editError={};
  globalThis.backupElements=new Map(); globalThis.busy=false;
  globalThis.document={querySelectorAll(){return []},getElementById(id){if(!backupElements.has(id))backupElements.set(id,{hidden:false,textContent:'',value:'/file.json'});return backupElements.get(id)}}; globalThis.renderQueued=()=>{};
  snapshot.writeSupported=true; stageRadioBackup(saved);`);
assert.equal(run("queuedChanges.length"),2);
assert.equal(run("realtimeEnabled.checked"),false);
run("radioBackupAction='save'; radioBackupBusy=true; radioBackupUpdate({})");
assert.equal(run("backupElements.get('radioBackupProgress').hidden"),false);
assert.equal(run("backupElements.get('radioBackupProgressText').textContent"),'Saving backup...');
run("radioBackupAction='load'; radioBackupBusy=false; pendingRadioBackup={}; radioBackupUpdate({state:'reading'})");
assert.equal(run("backupElements.get('radioBackupProgress').hidden"),false);
assert.equal(run("backupElements.get('radioBackupProgressText').textContent"),'Loading backup...');
run("pendingRadioBackup=null; radioBackupUpdate({})");
assert.equal(run("backupElements.get('radioBackupProgress').hidden"),true);
run("saved.changes.push({...saved.changes[0]})");
assert.throws(()=>run("radioBackupChanges(saved,state,schema)"),/duplicate/);
run("saved.changes.pop(); saved.changes[0].group='vfo'");
assert.throws(()=>run("radioBackupChanges(saved,state,schema)"),/group/);
run("saved.changes[0].group='settings'; saved.changes.find(item=>item.field==='name').value='Basic'");
assert.equal(run("radioBackupChanges(saved,state,schema).find(item=>item.field==='name').value"),'BASIC');
assert.equal(run("saved.changes.find(item=>item.field==='name').value"),'Basic');
run(`globalThis.full=radioBackupData(state,'channels',schema); state.channels.push({number:32,name:'EXTRA',scan:false});`);
assert.equal(run("radioBackupChanges(full,state,schema).some(item=>item.field==='delete')"),false);
assert.equal(run("radioBackupChanges(full,state,schema,true).find(item=>item.field==='delete').index"),32);
run("state.channels=[]");
assert.equal(run("radioBackupChanges(full,state,schema)[0].field"),'create');
run("full.changes.pop()");
assert.throws(()=>run("radioBackupChanges(full,state,schema)"),/All channel fields/);
assert.throws(()=>run("radioBackupChanges({format:'RadioRecorder radio backup',version:1,category:'settings',firmware:state.firmware,changes:[]},state,schema,true)"),/channels backup/);
run(`globalThis.messageSchema=[{group:'startup',field:'line1',kind:'text',max:7}];
globalThis.messageState={firmware:state.firmware,channels:[],startup:{line1:'KISLAC'}};
globalThis.messageBackup={format:'RadioRecorder radio backup',version:1,category:'settings',firmware:state.firmware,
changes:[{group:'startup',field:'line1',value:'KISLAC '}]};`);
assert.equal(run('radioBackupChanges(messageBackup,messageState,messageSchema).length'),0);
run("messageBackup.changes[0].value=''");
assert.equal(run('radioBackupChanges(messageBackup,messageState,messageSchema)[0].value'),'');
run("messageBackup.changes[0].value='TOO-LONG'");
assert.throws(()=>run('radioBackupChanges(messageBackup,messageState,messageSchema)'),/Invalid/);
run("messageBackup.changes[0].value='\\u00c1'");
assert.throws(()=>run('radioBackupChanges(messageBackup,messageState,messageSchema)'),/Invalid/);
console.log('PASS backup categories and validation');
"""
        result = subprocess.run([node, "-"], input=script, cwd=ROOT, capture_output=True, text=True,
                                encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_channel_row_validates_all_fields_creation_and_slot_moves(self):
      from scripts.preview_web import radio_schema
      node = shutil.which("node")
      if not node:
        self.skipTest("Node.js required for channel editor regression")
      script = r"""
  const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
  const context=vm.createContext({menuToneValues:[885]});
  vm.runInContext(fs.readFileSync('web/radio_backup.js','utf8'),context);
  context.document={getElementById(){return {addEventListener(){}}}};
  vm.runInContext(fs.readFileSync('web/radio_channels.js','utf8'),context);
  context.schema=JSON.parse(process.argv[1]).fields;
  vm.runInContext(`globalThis.values={name:'Local',rxHz:145500000,txHz:null,rxToneRaw:0,txToneRaw:885,
  bandwidthRaw:0,powerRaw:1,scanRaw:1,busyLockRaw:1,pttIdRaw:0,signalCodeRaw:14};
  globalThis.state={firmware:'N5R2407BFB297',channels:[]};`,context);
  const run=code=>vm.runInContext(code,context);
  assert.equal(run('channelRowChanges(values,null,127,state,schema)[0].field'),'create');
  assert.equal(run('channelRowChanges(values,null,127,state,schema).find(item=>item.field==="name").value'),'LOCAL');
  assert.equal(run('channelRowChanges(values,null,127,state,schema).find(item=>item.field==="txHz").value'),null);
  assert.throws(()=>run('channelRowChanges(values,null,128,state,schema)'),/0 and 127/);
  run('state.channels=[{number:0}, {number:1}]');
  assert.throws(()=>run('channelRowChanges(values,0,1,state,schema)'),/already in use/);
  assert.equal(run('channelRowChanges(values,0,2,state,schema).at(-1).field'),'delete');
  assert.equal(run('channelRowChanges(values,0,2,state,schema).at(-1).index'),0);
  assert.throws(()=>run('channelRowChanges({...values,rxHz:200000000},0,0,state,schema)'),/Invalid/);
  assert.throws(()=>run('channelRowChanges({...values,name:"TOO-LONG"},0,0,state,schema)'),/Invalid/);
  run(`globalThis.queuedChanges=[{group:'channel',index:0,field:'delete',value:1},
  {group:'channel',index:2,field:'create',value:1},{group:'channel',index:2,field:'name',value:'NEW'},
  {group:'settings',field:'squelch',value:3}];channelMoves.set(2,0);`);
  assert.equal(run("removeChannelTransaction({group:'channel',index:2})"),true);
  assert.equal(run('queuedChanges.length'),1);
  assert.equal(run('queuedChanges[0].group'),'settings');
  """
      result = subprocess.run([node, "-e", script, json.dumps(radio_schema())], cwd=ROOT, capture_output=True,
                  text=True, encoding="utf-8", timeout=10)
      self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_save_dialog_requires_choice_cancel_is_read_only_and_saves_selected_scope(self):
      node = shutil.which("node")
      if not node:
        self.skipTest("Node.js required for save dialog regression")
      script = r"""
  const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
  const elements=new Map(),written=[],errors=[],successes=[];
  function element(id){return {id,value:'',checked:false,disabled:false,options:[],events:{},
  addEventListener(type,fn){this.events[type]=fn},replaceChildren(){this.options=[]},
  showModal(){this.open=true},close(){this.open=false;this.events.close?.()}}}
  const saveChoices=['settings','channels','both'].map(value=>Object.assign(element(value),{value}));
  const loadChoices=['settings','channels','both'].map(value=>Object.assign(element(value),{value}));
  const document={getElementById(id){if(!elements.has(id))elements.set(id,element(id));return elements.get(id)},
  querySelectorAll(query){return query.includes('radioSaveCategory')?saveChoices:loadChoices},
  querySelector(query){return this.querySelectorAll(query).find(input=>input.checked)}};
  const context=vm.createContext({document,window:{addEventListener(){}},URLSearchParams,AbortSignal,Blob,
  busy:false,wiring:{checked:true},queuedChanges:[],
  snapshot:{state:'done',revision:'r1',firmware:'N5R2407BFB297',settings:{squelch:3},channels:[{number:0,name:'LOCAL'}]},
  fieldSchema:[{group:'settings',field:'squelch',kind:'number',max:9},{group:'channel',field:'name',kind:'text',max:7}],
  radioNotifyError(error){errors.push(error.message||error)},
  radioNotifySuccess(message){successes.push(message)},
  addOption(select,value,label){select.options.push({value,label})},
  async fetch(path,options){if(options?.method==='POST')written.push(JSON.parse(await options.body.text()));
  return {ok:true,status:200,json:async()=>({items:[],next:null,revision:'files'})}}});
  vm.runInContext(fs.readFileSync('web/radio_backup.js','utf8'),context);
  const click=id=>elements.get(id).events.click();
  const choose=value=>{saveChoices.forEach(input=>input.checked=input.value===value);saveChoices.find(input=>input.value===value).events.change()};
  (async()=>{
  await vm.runInContext('refreshRadioBackups()',context);
  click('radioBackupSave');assert.equal(elements.get('radioSaveDialog').open,true);
  assert.equal(elements.get('radioSaveApply').disabled,true);assert.equal(written.length,0);
  await click('radioSaveApply');assert.equal(written.length,0);
  choose('channels');click('radioSaveCancel');assert.equal(written.length,0);
  click('radioBackupSave');assert.equal(elements.get('radioSaveApply').disabled,true);
  assert.ok(saveChoices.every(input=>!input.checked));choose('settings');
  context.snapshot.revision='r2';await click('radioSaveApply');assert.equal(written.length,0);
  assert.match(errors.at(-1),/state or pending/);click('radioSaveCancel');
  for(const category of ['settings','channels','both']){
  click('radioBackupSave');choose(category);assert.equal(elements.get('radioSaveApply').disabled,false);
  await click('radioSaveApply');const saved=written.at(-1);assert.equal(saved.category,category);
  assert.equal(saved.changes.length,category==='both'?2:1);
  assert.ok(saved.changes.every(change=>category==='both'||(change.group==='channel')===(category==='channels')));
  assert.equal(elements.get('radioSaveDialog').open,false);
  }
  assert.equal(written.length,3);
  assert.deepEqual(successes,Array(3).fill('Backup saved to SD.'));
  })().catch(error=>{console.error(error);process.exitCode=1});
  """
      result = subprocess.run([node, "-"], input=script, cwd=ROOT, capture_output=True, text=True,
                  encoding="utf-8", timeout=10)
      self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_load_selection_filters_contents_without_mutating_backup(self):
      node = shutil.which("node")
      if not node:
        self.skipTest("Node.js required for load selection regression")
      script = r"""
  const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
  const context=vm.createContext({});
  vm.runInContext(fs.readFileSync('web/radio_backup.js','utf8'),context);
  vm.runInContext(`globalThis.backup={format:'RadioRecorder radio backup',version:1,category:'both',firmware:'N5R2407BFB297',changes:[
  {group:'settings',field:'squelch',value:4},{group:'vfoA',field:'powerRaw',value:1},
  {group:'dtmf',field:'aniCode',value:'123'}, {group:'channel',index:0,field:'name',value:'LOCAL'}]}`,context);
  const run=code=>vm.runInContext(code,context);
  assert.equal(run("selectRadioBackupContents(backup,'settings').changes.length"),3);
  assert.equal(run("selectRadioBackupContents(backup,'channels',true).changes.length"),1);
  assert.equal(run("selectRadioBackupContents(backup,'both').changes.length"),4);
  assert.equal(run("backup.category"),'both'); assert.equal(run("backup.changes.length"),4);
  assert.throws(()=>run("selectRadioBackupContents(backup,'settings',true)"),/channels backup/);
  assert.throws(()=>run("selectRadioBackupContents({...backup,category:'settings'},'channels')"),/selected contents/);
  assert.throws(()=>run("selectRadioBackupContents({...backup,category:'channels'},'both')"),/selected contents/);
  assert.throws(()=>run("selectRadioBackupContents(backup,undefined)"),/selected contents/);
  """
      result = subprocess.run([node, "-"], input=script, cwd=ROOT, capture_output=True, text=True,
                  encoding="utf-8", timeout=10)
      self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_radio_error_toast_translation_dismissal_and_poll_deduplication(self):
      node = shutil.which("node")
      if not node:
        self.skipTest("Node.js required for toast regression")
      script = r"""
  const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
  const nodes=new Map(),timers=[];
  const document={getElementById(id){if(!nodes.has(id))nodes.set(id,{hidden:true,textContent:'',open:false,dataset:{},setAttribute(key,value){this[key]=value},
  events:{},addEventListener(type,fn){this.events[type]=fn},matches(){return this.open},showPopover(){this.open=true},hidePopover(){this.open=false}});return nodes.get(id)}};
  const context=vm.createContext({document,window:{RR_I18N:{translate:text=>'HU '+text}},
  setTimeout(fn){timers.push(fn);return timers.length},clearTimeout(){}});
  const source=fs.readFileSync('web/radio.js','utf8');
  vm.runInContext(source.slice(source.indexOf('let toastTimer;'),source.indexOf('const mhz =')),context);
  const run=code=>vm.runInContext(code,context);
  run("radioNotifyError('Pending changes',true)");
  assert.equal(nodes.get('radioToastText').textContent,'HU Pending changes');
  assert.equal(nodes.get('radioToast').hidden,false);assert.equal(nodes.get('radioToast').open,true);
  run("radioNotifyError('Pending changes',true)");assert.equal(timers.length,1);
  nodes.get('radioToastClose').events.click();assert.equal(nodes.get('radioToast').hidden,true);
  run("radioNotifyError('Pending changes',true)");assert.equal(timers.length,1);
  run("radioNotifyError('Pending changes')");assert.equal(timers.length,2);
  timers.at(-1)();assert.equal(nodes.get('radioToast').hidden,true);
  run("lastAutomaticError='';radioNotifyError('Pending changes',true)");assert.equal(timers.length,3);
  run("radioNotifySuccess('Backup saved to SD.')");
  assert.equal(nodes.get('radioToast').dataset.kind,'success');assert.equal(nodes.get('radioToast').role,'status');
  assert.equal(nodes.get('radioToastText').textContent,'HU Backup saved to SD.');
  """
      result = subprocess.run([node, "-"], input=script, cwd=ROOT, capture_output=True, text=True,
                  encoding="utf-8", timeout=10)
      self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_backup_refresh_ignores_outdated_responses(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for browser backup regression")
        script = r"""
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context=vm.createContext({URLSearchParams,AbortSignal});
vm.runInContext(fs.readFileSync('web/radio_backup.js','utf8'),context);
vm.runInContext(`globalThis.requests=[];
  globalThis.select={value:'',options:[],replaceChildren(){this.options=[]}};
  globalThis.loadButton={};
  globalThis.document={getElementById(id){return id==='radioBackupFile'?select:loadButton}};
  globalThis.addOption=(select,value,label)=>select.options.push({value,label});
  globalThis.fetch=()=>new Promise(resolve=>requests.push(resolve));`,context);
(async()=>{
  const first=vm.runInContext('refreshRadioBackups()',context);
  const second=vm.runInContext('refreshRadioBackups()',context);
  const response=name=>({ok:true,status:200,json:async()=>({items:[{name,path:'/baofeng_uv-5r_configurations/'+name}],next:null})});
  context.requests[1](response('new.json')); await second;
  context.requests[0](response('old.json')); await first;
  assert.deepEqual(Array.from(context.select.options,item=>item.value),['/baofeng_uv-5r_configurations/new.json']);
})().catch(error=>{console.error(error);process.exitCode=1});
"""
        result = subprocess.run([node, "-"], input=script, cwd=ROOT, capture_output=True, text=True,
                                encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_write_and_discard_confirmation_guards(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for browser confirmation regression")
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const elements = new Map();
function element(tag) {
  return {tag, children:[], events:{}, dataset:{}, checked:false, disabled:false, hidden:false, textContent:'', value:'',
    classList:{toggle(){},add(){}},
    append(...items){this.children.push(...items);}, replaceChildren(){this.children=[];},
    addEventListener(name,fn){this.events[name]=fn;}, setAttribute(){},
    showModal(){this.open=true;}, close(){this.open=false;this.events.close?.();},
    reportValidity(){return true;}};
}
const document={getElementById(id){if(!elements.has(id))elements.set(id,element(id));return elements.get(id);},
  createElement:element,createTextNode:text=>({textContent:text})};
const calls=[], errors=[];
const wiring=element('wiring');wiring.checked=true;
const context=vm.createContext({document,wiring,busy:false,snapshot:null,timer:0,requireRadioRead:false,recoveryReadStarted:false,partialBulkWrite:false,readRadio:element('readRadio'),checkRadio:element('checkRadio'),
  clearTimeout(){},setTimeout(){return 1;},poll(){},render(){},dtcs:[],radioNotifyError(error){errors.push(error.message||error);},
  request(path,options){if(path==='/api/radio/schema')return new Promise(()=>{});calls.push({path,options});return Promise.resolve({state:'writing'});}});
vm.runInContext(fs.readFileSync('web/radio_edit.js','utf8'),context);
const evaluate=code=>vm.runInContext(code,context);
const dialog=elements.get('radioConfirmDialog');
const apply=elements.get('radioConfirmApply');
const cancel=elements.get('radioConfirmCancel');
const write=elements.get('writeRadio');
const discard=elements.get('discardChanges');
const preflightEnabled=elements.get('preflightEnabled');
const verifyAfterWrite=elements.get('verifyAfterWrite');
verifyAfterWrite.checked=true;
evaluate("fieldSchema=[{group:'channel',field:'rxHz',kind:'frequency'},{group:'vfo',field:'offsetHz',kind:'frequency'}]");
assert.equal(evaluate("formatQueuedValue({group:'channel',field:'rxHz',value:446006250})"),'446.00625');
assert.equal(evaluate("formatQueuedValue({group:'vfoA',field:'offsetHz',value:600000})"),'0.600');
assert.equal(evaluate("makeWriteBatch(Array.from({length:40},(_,index)=>({group:'settings',field:'field'+index,value:index})),'abc12345',true,true).length"),32);
const grouped=evaluate("makeWriteBatch([...Array.from({length:30},(_,index)=>({group:'settings',field:'field'+index,value:index})),{group:'channel',index:5,field:'rxHz',value:1},{group:'channel',index:6,field:'rxHz',value:2},{group:'channel',index:5,field:'txHz',value:1},{group:'channel',index:6,field:'txHz',value:2}],'abc12345',true,true)");
assert.equal(grouped.length,32);
assert.deepEqual(Array.from(grouped.slice(-2), item=>item.index),[5,5]);
evaluate("editorRevision='abc12345'; editor.hidden=false; queueMenuChange({group:'settings',field:'squelch',value:4})");
assert.equal(write.disabled,false);
discard.events.click();
assert.equal(dialog.open,true);
assert.equal(elements.get('radioConfirmTitle').textContent,'Discard all changes?');
cancel.events.click();
assert.equal(evaluate('queuedChanges.length'),1);
discard.events.click();
apply.events.click();
assert.equal(evaluate('queuedChanges.length'),0);
assert.equal(calls.length,0);
evaluate("queueMenuChange({group:'settings',field:'squelch',value:4})");
write.events.click();
assert.equal(dialog.open,true);
assert.equal(elements.get('radioConfirmList').children.length,1);
assert.equal(elements.get('radioConfirmWarning').hidden,false);
let escapePrevented=false;
dialog.events.keydown({key:'Escape',preventDefault(){escapePrevented=true;}});
assert.equal(escapePrevented,true);
assert.equal(dialog.open,false);
assert.equal(calls.length,0);
write.events.click();
wiring.checked=false;
apply.events.click();
assert.equal(calls.length,0);
assert.match(errors.at(-1),/changed/);
wiring.checked=true;
write.events.click();
evaluate("editorRevision='changed'");
apply.events.click();
assert.equal(calls.length,0);
evaluate("editorRevision='abc12345'");
write.events.click();
evaluate("queuedChanges.push({group:'settings',field:'vox',value:0})");
apply.events.click();
assert.equal(calls.length,0);
evaluate("queuedChanges.pop()");
write.events.click();
preflightEnabled.checked=true;
apply.events.click();
assert.equal(calls.length,0);
preflightEnabled.checked=false;
write.events.click();
assert.match(elements.get('radioConfirmRisk').textContent,/stale snapshot/);
verifyAfterWrite.checked=false;
apply.events.click();
assert.equal(calls.length,0);
write.events.click();
assert.match(elements.get('radioConfirmRisk').textContent,/not be verified/);
apply.events.click();
assert.equal(calls.length,1);
assert.equal(calls[0].path,'/api/radio/write?confirm=WRITE%20UV5R');
assert.equal(calls[0].options.method,'POST');
assert.deepEqual(JSON.parse(calls[0].options.body),{revision:'abc12345',changes:[{group:'settings',field:'squelch',value:4}],skipPreflight:true,verifyAfterWrite:false});
evaluate("radioEditorUpdate({state:'unverified'})");
assert.equal(evaluate('queuedChanges.length'),0);
assert.equal(preflightEnabled.checked,false);
assert.equal(verifyAfterWrite.checked,true);
evaluate("busy=false; editor.hidden=false; editorRevision='abc12345'; realtimeEnabled.checked=true; queueMenuChange({group:'settings',field:'squelch',value:5})");
assert.equal(calls.length,2);
assert.deepEqual(JSON.parse(calls[1].options.body),{revision:'abc12345',changes:[{group:'settings',field:'squelch',value:5}],skipPreflight:true,verifyAfterWrite:true,verifyChangedOnly:true});
(async()=>{
evaluate("busy=false; editorRevision='abc12345'; bulkWrite={remaining:[...Array.from({length:30},(_,index)=>({group:'settings',field:'field'+index,value:index})),{group:'channel',index:5,field:'rxHz',value:1},{group:'channel',index:6,field:'rxHz',value:2},{group:'channel',index:5,field:'txHz',value:1},{group:'channel',index:6,field:'txHz',value:2}],skipPreflight:true,verifyAfterWrite:true,revision:'abc12345',batchNumber:0,phase:'staging',token:'0123456789abcdef'}; bulkWrite.current=bulkWrite.remaining.slice()");
await evaluate("sendNextBulkBatch()");
const staged=calls.slice(2).map(call=>({path:call.path,...JSON.parse(call.options.body)}));
assert.deepEqual(staged.map(item=>item.action),['begin','append','append','commit']);
assert.equal(staged[0].verifyAfterWrite,true);
assert.ok(staged.every(item=>item.path==='/api/radio/stage?confirm=WRITE%20UV5R'));
assert.deepEqual(staged[1].changes.slice(-2).map(item=>item.index),[5,5]);
assert.deepEqual(staged[2].changes.map(item=>item.index),[6,6]);
assert.equal(evaluate('bulkWrite.phase'),'writing');
context.backupValue=()=>undefined;
let mismatch=null;
context.render=state=>{mismatch=state;};
evaluate("advanceBulkWrite({state:'done',operation:'write',writeVerified:true,revision:'changed'})");
assert.match(mismatch.error,/do not match/);
assert.equal(calls.length,6);
let resolveBegin;
const cancelledActions=[];
context.request=(path,options)=>{
  const action=JSON.parse(options.body).action;
  cancelledActions.push(action);
  return action==='begin' ? new Promise(resolve=>{resolveBegin=resolve;}) : Promise.resolve({ok:true});
};
evaluate("bulkWrite={remaining:[{group:'settings',field:'squelch',value:4}],current:[],skipPreflight:true,verifyAfterWrite:true,revision:'abc12345',batchNumber:0,phase:'staging',token:'0123456789abcdef'}");
const cancelling=evaluate('sendNextBulkBatch()');
evaluate('bulkWrite=null');
resolveBegin({ok:true});
await cancelling;
assert.deepEqual(cancelledActions,['begin','cancel']);
evaluate("bulkWrite={verifyAfterWrite:false}; requireRadioRead=false; partialBulkWrite=true; advanceBulkWrite({state:'unverified'})");
assert.equal(evaluate('requireRadioRead'),true);
assert.equal(evaluate('partialBulkWrite'),false);
assert.match(elements.get('radioBatchStatus').textContent,/without verification/);
const recoveryElements=new Map();
const recoveryDocument={getElementById(id){if(!recoveryElements.has(id))recoveryElements.set(id,element(id));return recoveryElements.get(id);},createElement:element};
const timeouts=[];
let clock=0;
const recovery=vm.createContext({document:recoveryDocument,window:{},performance:{now(){return clock;}},fetch(){return new Promise(()=>{});},AbortSignal:{timeout(value){timeouts.push(value);}},setTimeout(){},setInterval(){},clearTimeout(){}});
vm.runInContext(fs.readFileSync('web/radio.js','utf8'),recovery);
const recover=code=>vm.runInContext(code,recovery);
recover("request('/api/radio/write?confirm=WRITE%20UV5R',{method:'POST'})");
assert.deepEqual(timeouts,[10000,15000]);
recover("wiring.checked=true; requireRadioRead=true; render({state:'done',operation:'write',firmware:'X',channels:[],bytesRead:0,totalBytes:0})");
assert.equal(recover('snapshot'),null);
assert.equal(recover('readRadio.disabled'),false);
recover("recoveryReadStarted=true; render({state:'done',operation:'read',firmware:'X',channels:[],bytesRead:1,totalBytes:1})");
assert.equal(recover('requireRadioRead'),false);
assert.notEqual(recover('snapshot'),null);
recover("render({state:'reading',operation:'read',stage:'read',bytesRead:128,totalBytes:6464,readElapsedMs:1200})");
clock=1300;
recover('renderReadElapsed()');
assert.equal(recoveryElements.get('radioReadDuration').textContent,' · Read time: 2.5 s');
recover("render({state:'done',operation:'read',firmware:'X',channels:[],bytesRead:6464,totalBytes:6464,readElapsedMs:2600})");
clock=9000;
recover('renderReadElapsed()');
assert.equal(recoveryElements.get('radioReadDuration').textContent,' · Read time: 2.6 s');
console.log('PASS dialog cancellation, stale guards and confirmed write');
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        result = subprocess.run([node, "-"], input=script, cwd=ROOT, capture_output=True, text=True,
                                encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS dialog", result.stdout)

    def test_numbered_menu_values_vfos_and_unknown_values(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js required for browser formatter regression")
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const elements = new Map();
function element(tag) { return {tag, children:[], dataset:{}, value:'', classList:{add(){}}, events:{}, replaceChildren(){this.children=[];}, append(...items){this.children.push(...items);}, addEventListener(name,fn){this.events[name]=fn;}, setAttribute(){}, reportValidity(){return true;}}; }
const document = {getElementById(id){if(!elements.has(id))elements.set(id,element('tbody'));return elements.get(id);},createElement:element};
const context = vm.createContext({document, busy:false, fieldSchema:[{group:'settings',field:'squelch',max:9,kind:'number'},{group:'vfo',field:'stepRaw',max:7,kind:'number'},{group:'vfo',field:'rxToneRaw',max:65535,kind:'tone'}],queuedChanges:[],dtcs:[23], mhz:value=>value==null?'—':(value/1000000).toFixed(5),raw:value=>value==null?'Not exported':`Raw: ${value}`,option:(value,choices)=>Number.isInteger(value)&&value>=0&&value<choices.length?choices[value]:`Raw: ${value}`,onOff:value=>value?'On':'Off',bounded:(value,max,format)=>value>=0&&value<=max?format(value):'Not exported',tone:value=>value===1?'D023N':`${(value/10).toFixed(1)} Hz`, queueMenuChange(change){context.queuedChanges.push(change);context.syncMenuChanges();return true;},clearMenuChange(group,field){context.queuedChanges=context.queuedChanges.filter(item=>item.group!==group||item.field!==field);context.syncMenuChanges();}});
vm.runInContext(fs.readFileSync('web/radio_table.js','utf8'),context);
context.state={revision:'12345678',writeSupported:true,firmware:'N5R2407BFB297',settings:{squelch:5},vfoA:{stepRaw:5,rxToneRaw:1},vfoB:{stepRaw:4,rxToneRaw:885}};
vm.runInContext('renderRadioMenu(state)',context);
const rows=elements.get('settingsTable').children;
assert.equal(rows.length,58);
rows.slice(0,41).forEach((row,index)=>assert.equal(row.dataset.menu,index));
assert.equal(rows[41].dataset.menu,'—');
assert.equal(rows[1].children[1].textContent,'STEP');
assert.equal(rows[1].children[3].children[0].textContent,'A: 20 kHz');
assert.equal(rows[1].children[3].children[1].textContent,'B: 12.5 kHz');
assert.equal(rows[27].children[4].textContent,'Not supported');
const sql=rows[0].children[4].children[0];
sql.children[0].value='4'; sql.children[0].events.change();
assert.equal(context.queuedChanges[0].value,4);
const vfoA=rows[1].children[4].children[1];
vfoA.children[0].value='2'; vfoA.children[0].events.change();
assert.equal(context.queuedChanges[1].group,'vfoA');
sql.children[1].events.click();
assert.equal(context.queuedChanges.length,1);
assert.equal(context.queuedChanges[0].group,'vfoA');
context.state.settings.squelch=255;
vm.runInContext('renderRadioMenu(state,true)',context);
assert.equal(elements.get('settingsTable').children[0].children[3].children[0].textContent,'255');
context.fieldSchema.push({group:'startup',field:'line1',max:7,kind:'text'});
context.state.startup={line1:'OLD',line2:''};
vm.runInContext('renderRadioMenu(state,true)',context);
const message=elements.get('settingsTable').children[41].children[4].children[0].children[0];
assert.equal(message.maxLength,7);assert.equal(message.pattern,'[ -~]*');
message.value='KISLAC';message.events.change();
assert.equal(context.queuedChanges.at(-1).group,'startup');
message.value='';message.events.change();assert.equal(context.queuedChanges.at(-1).value,'');
console.log('PASS unified menu');
        """
        result = subprocess.run([node, "-"], input=script, cwd=ROOT, capture_output=True, text=True,
                                encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()