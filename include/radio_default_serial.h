#pragma once

#include <Arduino.h>

bool radioDefaultReadChunk(uint32_t offset, uint32_t count, uint8_t *buffer, size_t &total, size_t &received, String &error);