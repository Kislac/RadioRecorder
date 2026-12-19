import os
import http.client
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import threading
import zipfile
from types import SimpleNamespace
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from scripts.preview_web import PreviewDevice, PreviewServer
from scripts.test_support import TestRun
from scripts.test_wifi import file_transfer_opener, main as wifi_main, test_file_operations, transfer_port_available

ROOT = Path(__file__).resolve().parents[1]


class FileRulesTests(unittest.TestCase):
    def test_external_transfer_port_preflight_skips_file_writes(self):
      with patch("scripts.test_wifi.request", return_value=b'{"transferPort":82}'):
        with patch("scripts.test_wifi.file_transfer_opener") as opener:
          opener.return_value.open.side_effect = HTTPError("http://203.0.113.10:82/zip?id=0", 409, "Conflict", {}, None)
          self.assertTrue(transfer_port_available("http://203.0.113.10"))
          opener.return_value.open.side_effect = URLError("port blocked")
          self.assertFalse(transfer_port_available("http://203.0.113.10"))

      with patch("scripts.test_wifi.build_opener") as build:
        file_transfer_opener("http://192.168.4.1")
        self.assertEqual(len(build.call_args.args), 1)
        file_transfer_opener("http://8.8.8.8")
        self.assertEqual(build.call_args.args, ())

      with TemporaryDirectory() as folder:
        with patch("scripts.test_wifi.TestRun", side_effect=lambda name: TestRun(name, folder)):
          with patch.object(sys, "argv", ["test_wifi", "--base-url", "http://203.0.113.10", "--file-manager"]):
            with patch("scripts.test_wifi.test_api", return_value={"version": "0.1.103"}):
              with patch("scripts.test_wifi.transfer_port_available", return_value=False):
                with patch("scripts.test_wifi.test_file_operations") as writes:
                  with redirect_stdout(StringIO()) as console:
                    self.assertEqual(wifi_main(), 0)
                  writes.assert_not_called()
                  self.assertIn("SKIP: File manager read/write operations - transfer port unavailable", console.getvalue())

    def test_preview_sorted_cursor_pages_and_directory_revision(self):
      device = PreviewDevice()
      device.files = {f"/file{index:03d}.wav": b"x" * index for index in range(250)}
      device.directories = {"/2026-11-01", "/2026-10-31"}
      device.file_manager.modified.update({name: index for index, name in enumerate(device.files)})
      status, page = device.api("GET", "/api/files", {})
      self.assertEqual(status, 200)
      self.assertEqual([item["name"] for item in page["items"][:3]], ["2026-11-01", "2026-10-31", "file249.wav"])
      collected = list(page["items"])
      while page["next"]:
        status, page = device.api("GET", "/api/files", {"after": page["next"], "revision": page["revision"]})
        self.assertEqual(status, 200)
        collected.extend(page["items"])
      self.assertEqual(len(collected), 252)
      self.assertEqual(len({item["path"] for item in collected}), 252)
      device.files["/new.wav"] = b"new"
      self.assertEqual(device.api("GET", "/api/files", {"revision": page["revision"]})[0], 409)
      status, filtered = device.api("GET", "/api/files", {"filter": "file00", "sort": "name", "order": "asc"})
      self.assertEqual((status, filtered["total"]), (200, 10))
      device.directories.add("/baofeng_uv-5r_configurations")
      device.files["/baofeng_uv-5r_configurations/saved.json"] = b"{}"
      root = device.api("GET", "/api/files", {"filter": "baofeng_uv-5r_configurations"})[1]
      self.assertEqual([item["name"] for item in root["items"]], ["baofeng_uv-5r_configurations"])
      backups = device.api("GET", "/api/files", {"dir": "/baofeng_uv-5r_configurations"})[1]
      self.assertEqual([item["name"] for item in backups["items"]], ["saved.json"])

    def test_preview_mutations_conflicts_busy_and_cancellation(self):
      device = PreviewDevice()
      manager = device.file_manager
      self.assertEqual(device.api("POST", "/api/files/mkdir", {"path": "/Target"})[0], 200)
      self.assertEqual(device.api("POST", "/api/files/mkdir", {"path": "/target"})[0], 409)
      self.assertEqual(device.api("POST", "/api/files/rename", {"source": "/REC00001.wav", "destination": "/Target/new.wav"})[0], 200)
      self.assertIn("/Target/new.wav", device.files)
      self.assertNotIn("/REC00001.wav", device.files)
      self.assertEqual(device.api("POST", "/api/files/jobs", {"action": "copy", "source": "/Target", "destination": "/Target/child"})[0], 400)
      self.assertEqual(device.api("POST", "/api/files/jobs", {"action": "copy", "source": "/Target", "destination": "/Copied"})[0], 202)
      manager.worker.join(2)
      self.assertEqual(device.files["/Copied/new.wav"], device.files["/Target/new.wav"])
      device.files["/large.wav"] = bytes(2 * 1024 * 1024)
      status, job = device.api("POST", "/api/files/jobs", {"action": "copy", "source": "/large.wav", "destination": "/cancelled.wav"})
      self.assertEqual(status, 202)
      self.assertEqual(device.api("POST", "/api/start", {})[0], 409)
      self.assertEqual(device.api("POST", "/api/files/jobs/cancel", {"id": str(job["id"])})[0], 200)
      manager.worker.join(2)
      self.assertEqual(manager.job["state"], "cancelled")
      self.assertNotIn("/cancelled.wav", device.files)
      self.assertEqual(device.api("POST", "/api/files/jobs", {"action": "delete", "source": "/Target"})[0], 400)
      self.assertEqual(device.api("POST", "/api/files/jobs", {"action": "delete", "source": "/Target", "confirm": True})[0], 202)
      manager.worker.join(2)
      self.assertNotIn("/Target", device.directories)
      status, pending = device.api("POST", "/api/files/jobs", {"action": "zip", "source": "/Copied"})
      self.assertEqual(status, 202)
      self.assertEqual(device.api("POST", "/api/files/jobs/cancel", {"id": str(pending["id"])})[0], 200)
      self.assertFalse(manager.busy())
      manager.capacity = 65536
      self.assertEqual(device.api("POST", "/api/files/jobs", {"action": "copy", "source": "/Copied/new.wav", "destination": "/full.wav"})[0], 409)
      self.assertNotIn("/full.wav", device.files)
      manager.capacity = 8 * 1024**3
      device.files["/odd123456_123456.wav"] = device.wav
      self.assertEqual(device.api("GET", "/api/files", {})[0], 200)
      self.assertEqual(device.api("GET", "/api/recordings", {})[0], 202)
      self.assertEqual(device.api("GET", "/api/recordings", {})[0], 202)
      self.assertIn("/Copied/new.wav", [item["path"] for item in device.api("GET", "/api/recordings", {})[1]["files"]])

    def test_http_streaming_zip_and_upload_jobs(self):
      server = PreviewServer(("127.0.0.1", 0))
      thread = threading.Thread(target=server.serve_forever, daemon=True)
      thread.start()
      self.addCleanup(server.server_close)
      self.addCleanup(server.shutdown)

      def request(method, path, data=None, raw=False, headers=None):
        client = http.client.HTTPConnection(*server.server_address, timeout=5)
        body = data if raw else json.dumps(data) if data is not None else None
        client.request(method, path, body, headers or {"Content-Type": "application/octet-stream" if raw else "application/json"})
        response = client.getresponse()
        result = response.status, response.read(), dict(response.getheaders())
        client.close()
        return result

      server.device.directories.update({"/Bundle", "/Bundle/Empty"})
      for index in range(120):
        server.device.files[f"/Bundle/file{index}.wav"] = bytes(range(256)) * 4
      status, payload, _ = request("POST", "/api/files/jobs", {"action": "zip", "source": "/Bundle"})
      self.assertEqual(status, 202)
      job = json.loads(payload)
      status, content, headers = request("GET", "/transfer/zip?id=" + str(job["id"]))
      self.assertEqual(status, 200)
      self.assertEqual(int(headers["Content-Length"]), len(content))
      with zipfile.ZipFile(io.BytesIO(content)) as archive:
        self.assertIsNone(archive.testzip())
        self.assertEqual(len(archive.namelist()), 122)
        self.assertIn("Bundle/Empty/", archive.namelist())
      self.assertEqual(server.device.file_manager.job["state"], "complete")
      status, payload, _ = request("POST", "/api/files/jobs", {"action": "upload", "destination": "/uploaded.wav", "bytes": 7})
      self.assertEqual(status, 202)
      self.assertEqual(request("PUT", "/transfer/upload?id=" + str(json.loads(payload)["id"]), b"payload", True)[0], 200)
      self.assertEqual(server.device.files["/uploaded.wav"], b"payload")
      self.assertIn("exact test folder removed", test_file_operations(
        "http://127.0.0.1:" + str(server.server_address[1]), SimpleNamespace(detail=lambda message: None)))
      self.assertFalse(any(path.startswith("/FileTest-") for path in server.device.directories))
      destination = "/baofeng_uv-5r_configurations/Edited file.json"
      text_headers = {"Content-Type": "application/octet-stream", "X-RR-Confirm": "1",
              "X-RR-Path": "/baofeng_uv-5r_configurations/Edited%20file.json", "X-RR-Mode": "create"}
      content = json.dumps({"description": "x" * 15000}).encode()
      self.assertEqual(request("POST", "/api/files/text", content, True, text_headers)[0], 200)
      self.assertEqual(server.device.files[destination], content)
      self.assertEqual(request("POST", "/api/files/text", content, True, text_headers)[0], 409)
      status, actual, headers = request("GET", "/api/files/text?path=%2Fbaofeng_uv-5r_configurations%2FEdited%20file.json")
      self.assertEqual((status, actual), (200, content))
      revision = headers["X-RR-Revision"]
      replacement = b'{"description":"updated"}'
      replacement_headers = {**text_headers, "X-RR-Mode": "replace", "X-RR-Revision": revision}
      server.device.files[destination] = b'{"description":"other change"}'
      self.assertEqual(request("POST", "/api/files/text", replacement, True, replacement_headers)[0], 409)
      self.assertEqual(server.device.files[destination], b'{"description":"other change"}')
      status, _, headers = request("GET", "/api/files/text?path=%2Fbaofeng_uv-5r_configurations%2FEdited%20file.json")
      replacement_headers["X-RR-Revision"] = headers["X-RR-Revision"]
      self.assertEqual(request("POST", "/api/files/text", replacement, True, replacement_headers)[0], 200)
      self.assertEqual(server.device.files[destination], replacement)
      self.assertEqual(request("POST", "/api/files/text", replacement, True, {**text_headers, "X-RR-Path": "/file.wav"})[0], 400)

    def test_native_path_sorting_and_bounded_page_rules(self):
        compiler = shutil.which("g++")
        fallback = Path.home() / ".platformio/packages/toolchain-gccmingw32/bin/g++.exe"
        if compiler is None and fallback.is_file():
            compiler = str(fallback)
        if compiler is None:
            self.skipTest("Host g++ required for file manager rules")
        harness = r'''
#include <cassert>
#include <map>
#include <set>
#include "file_rules.h"
#include "radio_defaults.h"
#include "recording_scan.h"

struct FakeFile {
  std::string *data = nullptr;
  bool directory = false;
  bool valid = false;
  bool *failWrite = nullptr;
  unsigned *writes = nullptr;
  size_t position = 0;
  explicit operator bool() const { return valid; }
  bool isDirectory() const { return directory; }
  size_t size() const { return data ? data->size() : 0; }
  bool seek(size_t offset) { if (!data || offset > data->size()) return false; position = offset; return true; }
  size_t read(uint8_t *buffer, size_t count) {
    size_t available = data->size() - position;
    if (count > available) count = available;
    std::memcpy(buffer, data->data() + position, count); position += count; return count;
  }
  size_t write(const uint8_t *buffer, size_t count) {
    if (*failWrite) return 0;
    data->append(reinterpret_cast<const char *>(buffer), count); ++*writes; return count;
  }
  void close() {}
  void flush() {}
};

struct FakeFilesystem {
  std::map<std::string, std::string> files;
  std::set<std::string> directories = {"/"};
  bool failWrite = false;
  bool failTemporaryRename = false;
  std::string failRenameFrom;
  unsigned writes = 0;
  bool exists(const char *path) { return files.count(path) || directories.count(path); }
  bool mkdir(const char *path) { return directories.insert(path).second; }
  bool remove(const char *path) { return files.erase(path) != 0; }
  bool rename(const char *from, const char *to) {
    if ((failTemporaryRename && std::string(from) == RadioDefaults::temporary) || failRenameFrom == from) return false;
    if (directories.count(from) && !exists(to)) {
      std::map<std::string, std::string> moved;
      std::string prefix = std::string(from) + "/";
      for (auto item = files.begin(); item != files.end();) {
        if (item->first.compare(0, prefix.size(), prefix) == 0) {
          moved[std::string(to) + item->first.substr(strlen(from))] = item->second;
          item = files.erase(item);
        } else ++item;
      }
      files.insert(moved.begin(), moved.end()); directories.erase(from); directories.insert(to); return true;
    }
    if (!files.count(from) || exists(to)) return false;
    files[to] = files[from]; files.erase(from); return true;
  }
  FakeFile open(const char *path, const char *mode) {
    FakeFile file;
    if (directories.count(path)) { file.valid = file.directory = true; return file; }
    if (*mode == 'w') files[path].clear();
    if (!files.count(path)) return file;
    file.valid = true; file.data = &files[path]; file.failWrite = &failWrite; file.writes = &writes; return file;
  }
};

struct ScanNode { std::string path; bool directory; size_t bytes; };
struct ScanFile {
  std::string path;
  bool directory = false;
  size_t bytes = 0;
  const std::vector<ScanNode> *children = nullptr;
  unsigned *calls = nullptr;
  size_t position = 0;
  bool valid = false;
  explicit operator bool() const { return valid; }
  bool isDirectory() const { return directory; }
  size_t size() const { return bytes; }
  int64_t getLastWrite() const { return 0; }
  const char *name() const { return path.c_str(); }
  void close() { valid = false; }
  std::string getNextFileName(bool *nested) {
    ++*calls;
    if (!children || position == children->size()) return "";
    const ScanNode &node = (*children)[position++];
    *nested = node.directory;
    return node.path;
  }
};
struct ScanFilesystem {
  std::map<std::string, std::vector<ScanNode>> folders;
  unsigned opens = 0, calls = 0, directoryOpens = 0, fileOpens = 0;
  ScanFile open(const char *path, const char *) {
    ++opens;
    ScanFile result;
    auto found = folders.find(path);
    if (found != folders.end()) {
      ++directoryOpens;
      result.path = path; result.directory = result.valid = true; result.children = &found->second; result.calls = &calls;
      return result;
    }
    for (const auto &folder : folders) for (const ScanNode &node : folder.second) if (!node.directory && node.path == path) {
      ++fileOpens; result.path = path; result.bytes = node.bytes; result.valid = true; return result;
    }
    return result;
  }
};

int main() {
  RecordingTail<20> tail;
  RecordingPageWindow<20> ordered;
  for (unsigned index = 0; index < 1000; ++index) {
    unsigned timestamp = (index * 47) % 1000;
    std::string path = "/shuffled" + std::to_string(index) + ".wav";
    ordered.push(path.c_str(), 64, timestamp);
    assert(ordered.size() <= 20);
  }
  for (unsigned index = 0; index < 20; ++index) assert(ordered.newest(index).modified == 999 - index);
  RecordingPageWindow<20> secondPage;
  const RecordingEntry &cursor = ordered.newest(19);
  for (unsigned index = 0; index < 1000; ++index) {
    RecordingEntry entry; entry.path = "/shuffled" + std::to_string(index) + ".wav"; entry.modified = (index * 47) % 1000;
    if (recordingBefore(cursor, entry)) secondPage.push(entry.path.c_str(), 64, entry.modified);
  }
  for (unsigned index = 0; index < 20; ++index) assert(secondPage.newest(index).modified == 979 - index);
  assert(recordingTimestamp("/2026-12-18/RadioMan261218_170000.wav", 0) > recordingTimestamp("/2026-12-17/RadioMan261217_230000.wav", 2000000000));
  assert(recordingTimestamp("/renamed.wav", 1790000000) == 1790000000);
  assert(tail.size() == 0);
  for (unsigned index = 0; index < 1000; ++index) {
    std::string path = "/file" + std::to_string(index) + ".wav";
    tail.push(path.c_str(), index + 44);
    assert(tail.size() <= 20);
  }
  for (unsigned index = 0; index < 20; ++index) {
    assert(tail.newest(index).path == "/file" + std::to_string(999 - index) + ".wav");
    assert(tail.newest(index).bytes == 1043 - index);
  }
  RecordingTail<20> shortTail;
  shortTail.push("/first.wav", 50); shortTail.push("/second.wav", 60);
  assert(shortTail.size() == 2 && shortTail.newest(0).path == "/second.wav" && shortTail.newest(1).path == "/first.wav");
  ScanFilesystem tree;
  for (unsigned index = 0; index < 1000; ++index) tree.folders["/"].push_back({"/file" + std::to_string(index) + ".wav", false, 64});
  for (unsigned index = 0; index < 1000; ++index) tree.folders["/"].push_back({"/perf" + std::to_string(index) + ".txt", false, 64});
  tree.folders["/"].push_back({"/Archive", true, 0});
  tree.folders["/"].push_back({"/.rr-hidden.wav", false, 64});
  tree.folders["/Archive"] = {{"/Archive/nested.WAV", false, 64}, {"/Archive/short.wav", false, 10}, {"/Archive/config.json", false, 100}};
  unsigned visited = 0, scanTicks = 0;
  bool continuing = true;
  auto visit = [&](const std::string &, size_t size) { assert(size >= 44); ++visited; return true; };
  auto tick = [&]() { ++scanTicks; };
  assert(visitRecordingTree(tree, "/", visit, tick, continuing));
  assert(visited == 1001 && tree.directoryOpens == 2 && tree.fileOpens == 1002 && tree.calls <= 2020 && scanTicks >= visited);
  IncrementalRecordingScan<ScanFilesystem> incremental;
  incremental.start(); visited = 0;
  auto incrementalVisit = [&](const std::string &path, size_t bytes, int64_t) { return visit(path, bytes); };
  unsigned slices = 0;
  while (incremental.active()) {
    unsigned previousCalls = tree.calls;
    incremental.step(tree, 4, incrementalVisit);
    assert(tree.calls - previousCalls <= 4);
    ++slices;
  }
  assert(incremental.complete() && !incremental.failed() && visited == 1001 && slices > 500);
  assert(incremental.visited() == 2005);
  incremental.start(); incremental.step(tree, 1, incrementalVisit); incremental.cancel();
  assert(!incremental.active() && !incremental.complete() && !incremental.failed());
  static IncrementalRecordingScan<ScanFilesystem> *activeScan = &incremental;
  recordingChangeCallback() = []() { activeScan->cancel(); };
  incremental.start(); incremental.step(tree, 1, incrementalVisit); recordingFilesChanged();
  assert(!incremental.active() && incremental.visited() == 0);
  recordingChangeCallback() = nullptr;
  tree.calls = tree.opens = tree.directoryOpens = tree.fileOpens = 0; visited = 0; continuing = true;
  auto stopEarly = [&](const std::string &, size_t) { return ++visited < 3; };
  assert(visitRecordingTree(tree, "/", stopEarly, tick, continuing));
  assert(!continuing && visited == 3 && tree.calls == 3 && tree.directoryOpens == 1 && tree.fileOpens == 3);
  continuing = true;
  assert(!visitRecordingTree(tree, "/missing", visit, tick, continuing));
  assert(!visitRecordingTree(tree, "/", visit, tick, continuing, 17));
  assert(managedPathValid("/2026-11-01/record.wav"));
  std::string temporary, previous;
  assert(managedRadioTextPaths("/baofeng_uv-5r_configurations/My settings.json", temporary, previous));
  assert(temporary == "/baofeng_uv-5r_configurations/.rr-edit-new-My settings.json");
  assert(previous == "/baofeng_uv-5r_configurations/.rr-edit-old-My settings.json");
  assert(!managedRadioTextPaths("/baofeng_uv-5r_configurations/../recording.json", temporary, previous));
  assert(!managedRadioTextPaths("/baofeng_uv-5r_configurations/nested/file.json", temporary, previous));
  assert(!managedRadioTextPaths("/recording.wav", temporary, previous));
  for (const char *path : {"/../x", "/x/", "/x//y", "/x/CON.txt", "/x/name.", "/x/name ", "/.rr-private", "/x/a?b"}) assert(!managedPathValid(path));
  assert(!managedDestinationValid("/folder", "/folder/child"));
  assert(!managedDestinationValid("/folder", "/FOLDER"));
  assert(managedDestinationValid("/folder", "/other/folder"));
  std::vector<ManagedFileInfo> entries;
  for (int index=0; index<300; ++index) {
    ManagedFileInfo entry;
    entry.name = "item" + std::to_string(index);
    entry.modified = index;
    entry.directory = index % 2 == 0;
    managedPageInsert(entries, entry, 6, "date", true);
    assert(entries.size() <= 6);
  }
  assert(entries.front().name == "item298");
  ManagedFileInfo file; file.name="new.wav"; file.modified=1000;
  assert(managedFileBefore(entries.front(), file));
  assert(!managedFileBefore(file, entries.front()));
  ManagedFileInfo older=file; older.modified=999;
  assert(managedFileBefore(file, older));
  assert(managedFileBefore(older, file, "date", false));
  file.bytes=10; older.bytes=20;
  assert(managedFileBefore(older, file, "size", true));
  file.modified=older.modified=0; file.name="REC00002.wav"; older.name="REC00001.wav";
  assert(managedFileBefore(file,older,"date",true));

  FakeFilesystem card;
  card.directories.insert("/radio-backups");
  card.files["/radio-backups/Saved.json"] = "keep";
  card.failRenameFrom = "/radio-backups";
  assert(!RadioDefaults::migrateDirectory(card));
  assert(card.files["/radio-backups/Saved.json"] == "keep");
  card.failRenameFrom.clear();
  assert(RadioDefaults::migrateDirectory(card));
  assert(!card.exists("/radio-backups") && card.files["/baofeng_uv-5r_configurations/Saved.json"] == "keep");
  card.directories.insert("/radio-backups"); card.files["/radio-backups/Collision.json"] = "legacy";
  assert(RadioDefaults::migrateDirectory(card));
  assert(card.files["/radio-backups/Collision.json"] == "legacy");
  const std::string first(520, 'a'), second(520, 'b');
  unsigned ticks = 0;
  assert(RadioDefaults::synchronize(card, reinterpret_cast<const uint8_t *>(first.data()), first.size(), [&ticks]() { ++ticks; }));
  assert(ticks >= 9);
  assert(card.files[RadioDefaults::destination] == first);
  uint8_t readBuffer[128]; size_t total = 0, received = 0;
  assert(RadioDefaults::readChunk(card, 500, readBuffer, sizeof(readBuffer), total, received) == RadioDefaults::ReadStatus::ok);
  assert(total == 520 && received == 20 && readBuffer[0] == 'a' && readBuffer[19] == 'a');
  assert(RadioDefaults::readChunk(card, 520, readBuffer, sizeof(readBuffer), total, received) == RadioDefaults::ReadStatus::invalidRange);
  assert(RadioDefaults::readChunk(card, 0, readBuffer, 129, total, received) == RadioDefaults::ReadStatus::invalidRange);
  card.files["/baofeng_uv-5r_configurations/My settings.json"] = "untouched";
  unsigned initialWrites = card.writes;
  assert(RadioDefaults::synchronize(card, reinterpret_cast<const uint8_t *>(first.data()), first.size()));
  assert(card.writes == initialWrites);
  card.failWrite = true;
  assert(!RadioDefaults::synchronize(card, reinterpret_cast<const uint8_t *>(second.data()), second.size()));
  assert(card.files[RadioDefaults::destination] == first && !card.exists(RadioDefaults::temporary));
  card.failWrite = false; card.failTemporaryRename = true;
  assert(!RadioDefaults::synchronize(card, reinterpret_cast<const uint8_t *>(second.data()), second.size()));
  assert(card.files[RadioDefaults::destination] == first && !card.exists(RadioDefaults::previous));
  card.failTemporaryRename = false;
  assert(card.rename(RadioDefaults::destination, RadioDefaults::previous));
  assert(RadioDefaults::synchronize(card, reinterpret_cast<const uint8_t *>(second.data()), second.size()));
  assert(card.files[RadioDefaults::destination] == second && !card.exists(RadioDefaults::previous));
  assert(card.files["/baofeng_uv-5r_configurations/My settings.json"] == "untouched");
  auto synchronizeKislac = [&](const std::string &content) {
    return RadioDefaults::synchronize(card, reinterpret_cast<const uint8_t *>(content.data()), content.size(), RadioDefaults::Noop(),
      RadioDefaults::kislacDestination, RadioDefaults::kislacTemporary, RadioDefaults::kislacPrevious);
  };
  assert(synchronizeKislac(first));
  assert(card.files[RadioDefaults::kislacDestination] == first && card.files[RadioDefaults::destination] == second);
  card.failRenameFrom = RadioDefaults::kislacTemporary;
  assert(!synchronizeKislac(second));
  assert(card.files[RadioDefaults::kislacDestination] == first && !card.exists(RadioDefaults::kislacPrevious));
  card.failRenameFrom.clear();
  assert(synchronizeKislac(second));
  assert(card.files[RadioDefaults::kislacDestination] == second && card.files[RadioDefaults::destination] == second);
  const char *target = "/baofeng_uv-5r_configurations/edit.json", *pending = "/baofeng_uv-5r_configurations/.rr-edit-new-edit.json", *old = "/baofeng_uv-5r_configurations/.rr-edit-old-edit.json";
  card.files[target] = "original"; card.files[pending] = "changed";
  card.failRenameFrom = pending;
  assert(!managedTextCommit(card, target, pending, old, true, [&](const char *path) { return card.files[path] == "changed"; }));
  assert(card.files[target] == "original" && card.files[pending] == "changed");
  card.failRenameFrom.clear();
  assert(!managedTextCommit(card, target, pending, old, true, [&](const char *) { return false; }));
  assert(card.files[target] == "original" && !card.exists(old));
  card.files[pending] = "changed";
  assert(managedTextCommit(card, target, pending, old, true, [&](const char *path) { return card.files[path] == "changed"; }));
  assert(card.files[target] == "changed" && !card.exists(old));
}
'''
        environment = dict(os.environ)
        environment["PATH"] = str(Path(compiler).parent) + os.pathsep + environment.get("PATH", "")
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "rules.cpp").write_text(harness, encoding="utf-8")
            executable = directory / ("rules.exe" if os.name == "nt" else "rules")
            compiled = subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror", "-I", str(ROOT / "include"),
                                       str(directory / "rules.cpp"), "-o", str(executable)], capture_output=True, text=True, env=environment)
            self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)
            result = subprocess.run([str(executable)], capture_output=True, text=True, env=environment)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_native_streaming_zip_format_and_gigabyte_counters(self):
        compiler = shutil.which("g++")
        fallback = Path.home() / ".platformio/packages/toolchain-gccmingw32/bin/g++.exe"
        if compiler is None and fallback.is_file():
            compiler = str(fallback)
        if compiler is None:
            self.skipTest("Host g++ required for native ZIP regression")
        harness = r'''
#include <cassert>
#include <fstream>
#include <vector>
#include "zip_format.h"
struct Output {
  std::vector<uint8_t> bytes;
  bool word(uint16_t value) { bytes.push_back(value); bytes.push_back(value >> 8); return true; }
  bool dword(uint32_t value) { return word(value) && word(value >> 16); }
  bool text(const std::string &value) { bytes.insert(bytes.end(), value.begin(), value.end()); return true; }
};
int main(int argc, char **argv) {
  assert(argc==2);
  ManagedZipTotals large;
  assert(large.add(12, 2UL*1024*1024*1024));
  assert(large.archiveBytes > 2ULL*1024*1024*1024);
  assert(!large.add(12, 2UL*1024*1024*1024));
  ManagedZipTotals many;
  for (int index=0; index<65535; ++index) assert(many.add(1,0));
  assert(!many.add(1,0));
  Output output;
  std::vector<uint32_t> offsets, crcs;
  std::vector<std::string> names;
  const std::string payload="streamed content";
  ManagedZipTotals total;
  for (int index=0; index<121; ++index) {
    std::string name=index==0 ? "Bundle/Empty/" : "Bundle/file"+std::to_string(index)+".wav";
    uint32_t size=index==0 ? 0 : payload.size();
    assert(total.add(name.size(),size));
    names.push_back(name); offsets.push_back(output.bytes.size());
    assert(managedZipLocal(output,name));
    uint32_t crc=index==0 ? 0 : ~managedZipCrc(0xffffffffU,reinterpret_cast<const uint8_t *>(payload.data()),payload.size());
    crcs.push_back(crc);
    if (size) output.text(payload);
    assert(managedZipDescriptor(output,crc,size));
  }
  uint32_t central=output.bytes.size();
  for (size_t index=0; index<names.size(); ++index) assert(managedZipCentral(output,names[index],crcs[index],index==0 ? 0 : payload.size(),offsets[index],index==0));
  assert(managedZipEnd(output,names.size(),output.bytes.size()-central,central));
  assert(output.bytes.size()==total.archiveBytes);
  std::ofstream archive(argv[1],std::ios::binary);
  archive.write(reinterpret_cast<const char *>(output.bytes.data()),output.bytes.size());
}
'''
        environment = dict(os.environ)
        environment["PATH"] = str(Path(compiler).parent) + os.pathsep + environment.get("PATH", "")
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "zip.cpp").write_text(harness, encoding="utf-8")
            executable = directory / ("zip.exe" if os.name == "nt" else "zip")
            compiled = subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror", "-I", str(ROOT / "include"),
                                       str(directory / "zip.cpp"), "-o", str(executable)], capture_output=True, text=True, env=environment)
            self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)
            archive_path = directory / "native.zip"
            result = subprocess.run([str(executable), str(archive_path)], capture_output=True, env=environment)
            self.assertEqual(result.returncode, 0, result.stderr)
            with zipfile.ZipFile(archive_path) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(len(archive.namelist()), 121)
                self.assertEqual(archive.read("Bundle/file120.wav"), b"streamed content")