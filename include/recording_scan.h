#pragma once

#include "file_rules.h"
#include <array>

struct RecordingEntry {
  std::string path;
  size_t bytes = 0;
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