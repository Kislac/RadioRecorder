#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace RadioDefaults {
static constexpr const char *directory = "/baofeng_uv-5r_configurations";
static constexpr const char *destination = "/baofeng_uv-5r_configurations/Default-PMR446.json";
static constexpr const char *temporary = "/baofeng_uv-5r_configurations/.rr-default.tmp";
static constexpr const char *previous = "/baofeng_uv-5r_configurations/.rr-default.old";
static constexpr const char *kislacDestination = "/baofeng_uv-5r_configurations/Kislac_WithPMR446.json";
static constexpr const char *kislacTemporary = "/baofeng_uv-5r_configurations/.rr-kislac.tmp";
static constexpr const char *kislacPrevious = "/baofeng_uv-5r_configurations/.rr-kislac.old";

struct Noop { void operator()() const {} };
enum class ReadStatus { ok, missing, invalidRange, failed };

template <typename Filesystem>
bool migrateDirectory(Filesystem &filesystem) {
  if (!filesystem.exists("/radio-backups") || filesystem.exists(directory)) return true;
  auto legacy = filesystem.open("/radio-backups", "r");
  bool isDirectory = legacy && legacy.isDirectory();
  legacy.close();
  return isDirectory && filesystem.rename("/radio-backups", directory);
}

template <typename Filesystem>
ReadStatus readChunk(Filesystem &filesystem, uint32_t offset, uint8_t *buffer, size_t capacity, size_t &total, size_t &received) {
  total = received = 0;
  if (!buffer || !capacity || capacity > 128) return ReadStatus::invalidRange;
  auto file = filesystem.open(destination, "r");
  if (!file || file.isDirectory()) { file.close(); return ReadStatus::missing; }
  total = file.size();
  if (!total || total > 262144 || offset >= total) { file.close(); return ReadStatus::invalidRange; }
  size_t count = total - offset < capacity ? total - offset : capacity;
  if (!file.seek(offset) || file.read(buffer, count) != count) { file.close(); return ReadStatus::failed; }
  file.close();
  received = count;
  return ReadStatus::ok;
}

template <typename Filesystem, typename Tick>
bool matches(Filesystem &filesystem, const char *path, const uint8_t *content, size_t length, Tick &tick) {
  auto file = filesystem.open(path, "r");
  if (!file || file.isDirectory() || file.size() != length) { file.close(); return false; }
  uint8_t buffer[256];
  for (size_t offset = 0; offset < length;) {
    size_t count = length - offset < sizeof(buffer) ? length - offset : sizeof(buffer);
    if (file.read(buffer, count) != count || std::memcmp(buffer, content + offset, count)) { file.close(); return false; }
    offset += count;
    tick();
  }
  file.close();
  return true;
}

template <typename Filesystem, typename Tick = Noop>
bool synchronize(Filesystem &filesystem, const uint8_t *content, size_t length, Tick tick = Tick(),
                 const char *destinationPath = destination, const char *temporaryPath = temporary, const char *previousPath = previous) {
  if (!content || !length) return false;
  if (!filesystem.exists(directory) && !filesystem.mkdir(directory)) return false;
  auto folder = filesystem.open(directory, "r");
  if (!folder || !folder.isDirectory()) { folder.close(); return false; }
  folder.close();
  if (filesystem.exists(previousPath)) {
    if (filesystem.exists(destinationPath)) {
      if (matches(filesystem, destinationPath, content, length, tick)) {
        if (!filesystem.remove(previousPath)) return false;
      } else {
        if (!filesystem.remove(destinationPath) || !filesystem.rename(previousPath, destinationPath)) return false;
      }
    } else if (!filesystem.rename(previousPath, destinationPath)) return false;
  }
  if (matches(filesystem, destinationPath, content, length, tick)) return true;
  if (filesystem.exists(temporaryPath) && !filesystem.remove(temporaryPath)) return false;
  auto file = filesystem.open(temporaryPath, "w");
  if (!file || file.isDirectory()) { file.close(); return false; }
  for (size_t offset = 0; offset < length;) {
    size_t count = length - offset < 256 ? length - offset : 256;
    if (file.write(content + offset, count) != count) { file.close(); filesystem.remove(temporaryPath); return false; }
    offset += count;
    tick();
  }
  file.flush();
  file.close();
  if (!matches(filesystem, temporaryPath, content, length, tick)) { filesystem.remove(temporaryPath); return false; }
  bool hadPrevious = filesystem.exists(destinationPath);
  if (hadPrevious && !filesystem.rename(destinationPath, previousPath)) { filesystem.remove(temporaryPath); return false; }
  if (!filesystem.rename(temporaryPath, destinationPath)) {
    if (hadPrevious) filesystem.rename(previousPath, destinationPath);
    filesystem.remove(temporaryPath);
    return false;
  }
  if (!matches(filesystem, destinationPath, content, length, tick)) {
    filesystem.remove(destinationPath);
    if (hadPrevious) filesystem.rename(previousPath, destinationPath);
    return false;
  }
  return !hadPrevious || filesystem.remove(previousPath);
}
}