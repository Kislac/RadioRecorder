#pragma once

#include "file_rules.h"
#include <array>
#include <utility>
#include <cstdio>
#include <ctime>

using RecordingChangeCallback = void (*)();
inline RecordingChangeCallback &recordingChangeCallback() { static RecordingChangeCallback callback = nullptr; return callback; }
inline void recordingFilesChanged() { if (recordingChangeCallback()) recordingChangeCallback()(); }

template <typename Filesystem>
class IncrementalRecordingScan {
 public:
  void start() {
    cancel();
    depth_ = 0;
    frames_[0].path = "/";
    active_ = true;
  }
  void cancel() {
    for (auto &frame : frames_) { frame.directory.close(); frame.path.clear(); }
    depth_ = -1;
    active_ = complete_ = failed_ = false;
    visited_ = 0;
  }
  bool active() const { return active_; }
  bool complete() const { return complete_; }
  bool failed() const { return failed_; }
  uint32_t visited() const { return visited_; }

  template <typename Visit>
  void step(Filesystem &filesystem, size_t budget, Visit &visit) {
    while (active_ && budget--) {
      Frame &frame = frames_[depth_];
      if (!frame.directory) {
        frame.directory = filesystem.open(frame.path.c_str(), "r");
        if (!frame.directory || !frame.directory.isDirectory()) { finish(false); break; }
      }
      bool nested = false;
      auto nextName = frame.directory.getNextFileName(&nested);
      if (!nextName.length()) {
        frame.directory.close(); frame.path.clear();
        if (--depth_ < 0) finish(true);
        continue;
      }
      ++visited_;
      std::string name = nextName.c_str();
      name = name.substr(name.find_last_of('/') + 1);
      std::string path = frame.path == "/" ? "/" + name : frame.path + "/" + name;
      if (!managedPathValid(path, false)) continue;
      if (nested) {
        if (depth_ == static_cast<int>(frames_.size()) - 1) { finish(false); break; }
        frames_[++depth_].path = path;
      } else {
        name = fileFold(name);
        if (name.size() < 4 || name.compare(name.size() - 4, 4, ".wav") != 0) continue;
        auto entry = filesystem.open(path.c_str(), "r");
        if (!entry) { finish(false); break; }
        size_t bytes = entry.size();
        int64_t modified = entry.getLastWrite(); entry.close();
        if (bytes >= 44 && !visit(path, bytes, modified)) finish(true);
      }
    }
  }

 private:
  using FileType = decltype(std::declval<Filesystem &>().open("/", "r"));
  struct Frame { FileType directory; std::string path; };
  void finish(bool valid) {
    for (auto &frame : frames_) { frame.directory.close(); frame.path.clear(); }
    depth_ = -1; active_ = false; complete_ = valid; failed_ = !valid;
  }
  std::array<Frame, 17> frames_;
  int depth_ = -1;
  bool active_ = false, complete_ = false, failed_ = false;
  uint32_t visited_ = 0;
};

struct RecordingEntry {
  std::string path;
  size_t bytes = 0;
  int64_t modified = 0;
};

inline int64_t recordingTimestamp(const std::string &path, int64_t stored) {
  std::string name = path.substr(path.find_last_of('/') + 1);
  size_t separator = name.find('_');
  int year = 0, month = 0, day = 0, hour = 0, minute = 0, second = 0;
  if (separator >= 6 && separator != std::string::npos &&
      std::sscanf(name.c_str() + separator - 6, "%2d%2d%2d_%2d%2d%2d", &year, &month, &day, &hour, &minute, &second) == 6 &&
      month >= 1 && month <= 12 && day >= 1 && day <= 31 && hour < 24 && minute < 60 && second < 60) {
    std::tm local = {}; local.tm_year = year + 100; local.tm_mon = month - 1; local.tm_mday = day;
    local.tm_hour = hour; local.tm_min = minute; local.tm_sec = second; local.tm_isdst = -1;
    std::time_t value = std::mktime(&local);
    if (value >= 0) return value;
  }
  return stored >= 946684800 ? stored : 0;
}
inline bool recordingBefore(const RecordingEntry &first, const RecordingEntry &second) {
  if (first.modified != second.modified) return first.modified > second.modified;
  return first.path > second.path;
}
template <size_t Capacity>
class RecordingPageWindow {
 public:
  void push(const char *path, size_t bytes, int64_t modified) {
    RecordingEntry entry; entry.path = path; entry.bytes = bytes; entry.modified = modified;
    auto position = std::lower_bound(entries_.begin(), entries_.end(), entry, recordingBefore);
    if (entries_.size() == Capacity && position == entries_.end()) return;
    entries_.insert(position, std::move(entry));
    if (entries_.size() > Capacity) entries_.pop_back();
  }
  size_t size() const { return entries_.size(); }
  const RecordingEntry &newest(size_t index) const { return entries_[index]; }
 private:
  std::vector<RecordingEntry> entries_;
};

template <size_t Capacity>
class RecordingTail {
 public:
  static_assert(Capacity > 0, "Recording tail must have capacity");
  void push(const char *path, size_t bytes) {
    RecordingEntry &entry = entries_[total_ % Capacity];
    entry.path = path;
    entry.bytes = bytes;
    ++total_;
  }
  size_t size() const { return std::min(static_cast<size_t>(total_), Capacity); }
  const RecordingEntry &newest(size_t index) const { return entries_[(total_ - 1 - index) % Capacity]; }

 private:
  std::array<RecordingEntry, Capacity> entries_;
  uint32_t total_ = 0;
};

template <typename Filesystem, typename Visit, typename Tick>
bool visitRecordingTree(Filesystem &filesystem, const std::string &folder, Visit &visit, Tick &tick,
                        bool &continuing, uint8_t depth = 0) {
  if (depth > 16) return false;
  auto directory = filesystem.open(folder.c_str(), "r");
  if (!directory || !directory.isDirectory()) { directory.close(); return false; }
  bool valid = true;
  while (continuing) {
    bool nested = false;
    auto nextName = directory.getNextFileName(&nested);
    if (!nextName.length()) break;
    std::string name = nextName.c_str();
    name = name.substr(name.find_last_of('/') + 1);
    std::string path = folder == "/" ? "/" + name : folder + "/" + name;
    tick();
    if (!managedPathValid(path, false)) continue;
    if (nested) {
      valid = visitRecordingTree(filesystem, path, visit, tick, continuing, depth + 1);
      if (!valid) break;
    } else {
      name = fileFold(name);
      if (name.size() < 4 || name.compare(name.size() - 4, 4, ".wav") != 0) continue;
      auto entry = filesystem.open(path.c_str(), "r");
      if (!entry) { valid = false; break; }
      size_t size = entry.size();
      entry.close();
      if (size >= 44) continuing = visit(path, size);
    }
  }
  directory.close();
  return valid;
}