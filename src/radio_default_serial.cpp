#include "radio_default_serial.h"
#include "app_control.h"
#include "automatic_record.h"
#include "file_manager.h"
#include "live_audio.h"
#include "playback.h"
#include "ptt_test.h"
#include "radio_defaults.h"
#include "radio_programming.h"
#include "recorder.h"
#include <SD_MMC.h>

bool radioDefaultReadChunk(uint32_t offset, uint32_t count, uint8_t *buffer, size_t &total, size_t &received, String &error) {
  if (!appSdReady() || recorderState() != CaptureState::idle || playbackGetState() != PlaybackState::idle ||
      automaticAnyArmed() || fileManagerBusy() || radioProgrammingBusy() || pttTestActive() || liveAudioClient() >= 0) {
    error = "SD unavailable or device busy";
    return false;
  }
  RadioDefaults::ReadStatus status = RadioDefaults::readChunk(SD_MMC, offset, buffer, count, total, received);
  if (status == RadioDefaults::ReadStatus::ok) return true;
  error = status == RadioDefaults::ReadStatus::missing ? "Default backup not found" :
          status == RadioDefaults::ReadStatus::invalidRange ? "Invalid default backup range" : "Default backup read failed";
  return false;
}