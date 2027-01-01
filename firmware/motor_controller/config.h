// Settings of this particular robot. Change them here, then upload again.
#pragma once

// Encoder counts per second at full power. Work it out from the motor label:
//   no-load rpm / 60 * encoder pulses per turn * gear ratio * 4
// Example: 169 rpm, 11 pulses, gear ratio 34  ->  169 / 60 * 11 * 34 * 4 = 4214
constexpr float FULL_SPEED_COUNTS = 4214.0f;

// If a wheel turns the wrong way when the robot should go forward, change its
// MOTOR value. If the count then goes down instead of up, change its ENCODER
// value.
constexpr bool LEFT_MOTOR_REVERSED = false;
constexpr bool LEFT_ENCODER_REVERSED = false;
constexpr bool RIGHT_MOTOR_REVERSED = false;
constexpr bool RIGHT_ENCODER_REVERSED = false;

// Pins of the Waveshare "General Driver for Robots" board. They come from
// ugv_config.h in https://github.com/waveshareteam/ugv_base_general
constexpr int LEFT_PWM = 25, LEFT_IN1 = 21, LEFT_IN2 = 17;
constexpr int LEFT_ENCODER_A = 35, LEFT_ENCODER_B = 34;
constexpr int RIGHT_PWM = 26, RIGHT_IN1 = 22, RIGHT_IN2 = 23;
constexpr int RIGHT_ENCODER_A = 27, RIGHT_ENCODER_B = 16;
