// A small gear motor with an encoder, for tests without a board.
#pragma once

#include <math.h>
#include <stdint.h>

constexpr float FULL = 5000.0f;  // Encoder counts per second at full power

// Friction holds the motor still at low power, and its speed follows the power
// with a delay.
struct Motor {
  float gain = 1.0f;       // 0.75 is a nearly empty battery
  float friction = 0.12f;  // Share of full power lost to friction
  int direction = 1;       // -1: encoder wires swapped, 0: unplugged
  bool blocked = false;
  float speed = 0.0f;
  float position = 0.0f;

  void run(int duty, float dt) {
    const float power = duty / 255.0f * gain;
    float goal = 0.0f;
    if (fabsf(power) > friction) {
      goal = (power - copysignf(friction, power)) * FULL;
    }
    speed = blocked ? 0.0f : speed + (goal - speed) * dt / 0.08f;
    position += speed * dt;
  }
  int32_t count() const { return static_cast<int32_t>(direction * position); }
};
