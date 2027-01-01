// Speed control and safety rules of the motor board.
//
// This file does not use Arduino, so the same code is tested on a computer.
// Speeds are in encoder counts per second. All text lines end with *XX, where
// XX is the XOR of every character before the star, in hexadecimal.
//
//   computer -> board:  M,<left speed>,<right speed>*XX
//   board -> computer:  S,<milliseconds>,<left count>,<right count>,<fault>*XX
#pragma once

#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace motor_control {

constexpr uint32_t COMMAND_TIMEOUT_MS = 500;  // Stop when commands go missing
constexpr uint32_t FAULT_TIME_MS = 500;       // Power without movement
constexpr int MAX_DUTY = 255;
constexpr int FAULT_DUTY = 100;               // Enough to turn a free wheel
constexpr float RAMP_TIME_S = 0.5f;           // From standstill to full speed

inline uint8_t checksum(const char *text, size_t length) {
  uint8_t sum = 0;
  for (size_t i = 0; i < length; i++) sum ^= static_cast<uint8_t>(text[i]);
  return sum;
}

// Reads a command line. Returns false when anything about it is wrong.
inline bool parse_command(const char *line, float *left, float *right) {
  const char *star = strrchr(line, '*');
  if (star == nullptr || strlen(star) != 3 || strncmp(line, "M,", 2) != 0) {
    return false;
  }
  char *end;
  const unsigned long sum = strtoul(star + 1, &end, 16);
  if (*end != '\0' || sum != checksum(line, star - line)) return false;
  const float l = strtof(line + 2, &end);
  if (end == line + 2 || *end != ',') return false;
  const char *second = end + 1;
  const float r = strtof(second, &end);
  if (end == second || end != star || !isfinite(l) || !isfinite(r)) {
    return false;
  }
  *left = l;
  *right = r;
  return true;
}

// Keeps one wheel at the wanted speed.
class Wheel {
 public:
  explicit Wheel(float full_speed) : full_speed_(full_speed) {}

  // Call at a steady rate. Returns the motor power from -255 to 255.
  int update(float wanted, int32_t count, uint32_t elapsed_ms, bool halted) {
    const float dt = elapsed_ms / 1000.0f;
    // Unsigned subtraction stays right when the counter wraps around.
    const int32_t moved = static_cast<int32_t>(
        static_cast<uint32_t>(count) - static_cast<uint32_t>(last_count_));
    last_count_ = count;
    if (wanted == 0.0f || halted || elapsed_ms == 0) {
      stop();
      return 0;
    }

    wanted = clamp(wanted, full_speed_);
    const float step = full_speed_ * dt / RAMP_TIME_S;
    target_ += clamp(wanted - target_, step);

    // Mostly the power that should give this speed, plus a correction. Scaled
    // so that 1.0 is full power and full speed.
    const float error = (target_ - moved / dt) / full_speed_;
    const float correction = integral_ + 3.0f * error * dt;
    const float power = target_ / full_speed_ + 0.5f * error + correction;
    if (fabsf(power) < 1.0f) integral_ = correction;  // No wind-up
    duty_ = static_cast<int>(lroundf(clamp(power, 1.0f) * MAX_DUTY));

    // Power on but the wheel stands still or counts the wrong way: it is
    // blocked, or the encoder is unplugged or connected backwards. Without
    // this check the motor would go to full speed.
    const bool wrong = (duty_ >= FAULT_DUTY && moved <= 0) ||
                       (duty_ <= -FAULT_DUTY && moved >= 0);
    wrong_ms_ = wrong ? wrong_ms_ + elapsed_ms : 0;
    if (wrong_ms_ >= FAULT_TIME_MS) {
      fault_ = true;
      stop();
    }
    return duty_;
  }

  bool fault() const { return fault_; }
  void clear_fault() { fault_ = false; }

 private:
  static float clamp(float value, float limit) {
    return fmaxf(-limit, fminf(limit, value));
  }

  void stop() {
    target_ = integral_ = 0.0f;
    duty_ = 0;
    wrong_ms_ = 0;
  }

  const float full_speed_;
  float target_ = 0.0f;
  float integral_ = 0.0f;
  int32_t last_count_ = 0;
  uint32_t wrong_ms_ = 0;
  int duty_ = 0;
  bool fault_ = false;
};

class Controller {
 public:
  explicit Controller(float full_speed) : left_(full_speed), right_(full_speed) {}

  void receive(const char *line, uint32_t now_ms) {
    float left, right;
    if (!parse_command(line, &left, &right)) return;
    wanted_left_ = left;
    wanted_right_ = right;
    command_ms_ = now_ms;
    has_command_ = true;
  }

  void update(uint32_t now_ms, int32_t left_count, int32_t right_count) {
    // The first call only notes the time and the counts.
    const uint32_t elapsed = started_ ? now_ms - update_ms_ : 0;
    started_ = true;
    update_ms_ = now_ms;
    left_count_ = left_count;
    right_count_ = right_count;
    if (!has_command_ || now_ms - command_ms_ > COMMAND_TIMEOUT_MS) {
      has_command_ = false;
      wanted_left_ = wanted_right_ = 0.0f;
    }
    // A fault lasts until the robot is told to stop.
    if (wanted_left_ == 0.0f && wanted_right_ == 0.0f) {
      left_.clear_fault();
      right_.clear_fault();
    }
    // One wheel alone would spin the robot around, so a fault stops both.
    const bool halted = fault() != 0;
    left_duty = left_.update(wanted_left_, left_count, elapsed, halted);
    right_duty = right_.update(wanted_right_, right_count, elapsed, halted);
    if (fault() != 0) left_duty = right_duty = 0;
  }

  // 0: fine, 1: left wheel, 2: right wheel, 3: both.
  int fault() const { return left_.fault() + 2 * right_.fault(); }

  void report(char *line, size_t size) const {
    const int length = snprintf(
        line, size, "S,%lu,%ld,%ld,%d", static_cast<unsigned long>(update_ms_),
        static_cast<long>(left_count_), static_cast<long>(right_count_),
        fault());
    snprintf(line + length, size - length, "*%02X", checksum(line, length));
  }

  int left_duty = 0;
  int right_duty = 0;

 private:
  Wheel left_, right_;
  float wanted_left_ = 0.0f, wanted_right_ = 0.0f;
  int32_t left_count_ = 0, right_count_ = 0;
  uint32_t command_ms_ = 0, update_ms_ = 0;
  bool has_command_ = false;
  bool started_ = false;
};

}  // namespace motor_control
