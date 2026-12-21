#pragma once

#include <stddef.h>
#include <stdint.h>
#include <string.h>

inline bool validApPassword(const char *password, size_t length) {
  if (length == 0) return true;
  if (length < 8 || length > 63) return false;
  for (size_t index = 0; index < length; ++index) {
    if (static_cast<uint8_t>(password[index]) < 32 || static_cast<uint8_t>(password[index]) > 126) return false;
  }
  return true;
}

inline bool validPublicIpv4(const char *text) {
  uint16_t octets[4] = {};
  for (size_t part = 0; part < 4; ++part) {
    size_t digits = 0;
    while (*text >= '0' && *text <= '9') {
      octets[part] = octets[part] * 10 + (*text++ - '0');
      if (++digits > 3 || octets[part] > 255) return false;
    }
    if (!digits || (part < 3 ? *text++ != '.' : *text != '\0')) return false;
  }
  return octets[0] != 0 && octets[0] != 10 && octets[0] != 127 && octets[0] < 224 &&
         !(octets[0] == 169 && octets[1] == 254) &&
         !(octets[0] == 172 && octets[1] >= 16 && octets[1] <= 31) &&
         !(octets[0] == 192 && octets[1] == 168) &&
         !(octets[0] == 100 && octets[1] >= 64 && octets[1] <= 127);
}

struct PublicIpCache {
  uint32_t generation = 0;
  uint32_t connection = 0;
  uint32_t lastAttempt = 0;
  bool attempted = false;
  bool pending = false;
  char address[16] = {};

  void updateConnection(uint32_t value) {
    if (connection == value) return;
    connection = value;
    ++generation;
    attempted = pending = false;
    address[0] = '\0';
  }

  bool due(uint32_t now) const {
    return connection && !pending && (!attempted || now - lastAttempt >= (address[0] ? 900000UL : 60000UL));
  }

  uint32_t start(uint32_t now) {
    attempted = pending = true;
    lastAttempt = now;
    return generation;
  }

  void finish(uint32_t token, const char *value) {
    if (token != generation || !pending) return;
    pending = false;
    address[0] = '\0';
    if (validPublicIpv4(value)) memcpy(address, value, strlen(value) + 1);
  }

  const char *state() const {
    return !connection ? "offline" : pending ? "checking" : address[0] ? "available" : "unavailable";
  }
};