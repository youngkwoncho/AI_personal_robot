// Tests the motor board's rules against a simulated motor. No board needed:
//   g++ -std=c++11 -Wall -Wextra -o /tmp/test_motor firmware/test/test_motor_control.cpp && /tmp/test_motor
#include "../motor_controller/motor_control.h"
#include "simulated_motor.h"

#include <string>

using motor_control::Controller;

static int failures = 0;
#define CHECK(condition)                                        \
  do {                                                          \
    if (!(condition)) {                                         \
      printf("FAILED line %d: %s\n", __LINE__, #condition);     \
      failures++;                                               \
    }                                                           \
  } while (0)

struct Robot {
  Controller board{FULL};
  Motor left, right;
  uint32_t now = 1000;

  void send(float l, float r) {
    char text[64];
    const int n = snprintf(text, sizeof(text), "M,%.1f,%.1f", l, r);
    snprintf(text + n, sizeof(text) - n, "*%02X",
             motor_control::checksum(text, n));
    board.receive(text, now);
  }
  void step() {
    now += 10;
    board.update(now, left.count(), right.count());
    left.run(board.left_duty, 0.01f);
    right.run(board.right_duty, 0.01f);
  }
  // Drives with a command every 50 ms, like the driver on the computer.
  void drive(float l, float r, int ms) {
    for (int t = 0; t < ms; t += 10) {
      if (t % 50 == 0) send(l, r);
      step();
    }
  }
};

static bool near(float value, float wanted, float tolerance) {
  return fabsf(value - wanted) <= tolerance;
}

static void reaches_the_speed() {
  for (float gain : {1.0f, 0.75f}) {
    for (float speed : {300.0f, 1500.0f, 2500.0f, -300.0f, -2500.0f}) {
      Robot robot;
      robot.left.gain = robot.right.gain = gain;
      robot.drive(speed, -speed, 2000);
      CHECK(near(robot.left.speed, speed, 75));
      CHECK(near(robot.right.speed, -speed, 75));
      CHECK(robot.board.fault() == 0);
    }
  }
}

static void does_not_overshoot_much() {
  Robot robot;
  float fastest = 0;
  for (int i = 0; i < 40; i++) {
    robot.drive(2500, 2500, 50);
    fastest = fmaxf(fastest, robot.left.speed);
  }
  CHECK(fastest < 2500 * 1.15f);
}

static void reverses_without_a_fault() {
  Robot robot;
  robot.drive(2500, 2500, 1500);
  robot.drive(-2500, -2500, 2000);
  CHECK(near(robot.left.speed, -2500, 75));
  CHECK(robot.board.fault() == 0);
}

static void stops_when_commands_stop() {
  Robot robot;
  robot.drive(2500, 2500, 1500);
  int powered_ms = 0;
  while (robot.board.left_duty != 0 && powered_ms < 3000) {
    robot.step();
    powered_ms += 10;
  }
  CHECK(powered_ms <= 510);
  for (int i = 0; i < 50; i++) robot.step();
  CHECK(near(robot.left.speed, 0, 10));
  CHECK(robot.board.right_duty == 0);
}

static void starts_switched_off() {
  Robot robot;
  for (int i = 0; i < 100; i++) robot.step();
  CHECK(robot.board.left_duty == 0 && robot.board.right_duty == 0);
}

static void stops_when_encoder_is_wrong() {
  for (int kind = 0; kind < 3; kind++) {
    Robot robot;
    if (kind == 0) robot.right.blocked = true;     // Wheel cannot turn
    if (kind == 1) robot.right.direction = -1;     // Wires swapped
    if (kind == 2) robot.right.direction = 0;      // Encoder unplugged
    robot.drive(1500, 1500, 2500);
    CHECK(robot.board.fault() == 2);
    CHECK(robot.board.left_duty == 0 && robot.board.right_duty == 0);
    // A stop command clears the fault, so the robot can be tried again.
    robot.right = Motor();
    robot.right.position = robot.left.position;
    robot.drive(0, 0, 200);
    CHECK(robot.board.fault() == 0);
    robot.drive(1500, 1500, 2000);
    CHECK(near(robot.right.speed, 1500, 75));
  }
}

static void survives_counter_and_clock_wrap() {
  Robot robot;
  robot.now = 0xFFFFFFFFu - 1000;
  robot.drive(1500, 1500, 3000);
  CHECK(near(robot.left.speed, 1500, 75));

  motor_control::Wheel wheel(FULL);
  wheel.update(0, INT32_MAX - 5, 10, false);
  CHECK(abs(wheel.update(1000, INT32_MIN + 4, 10, false)) < 200);
}

static void ignores_damaged_lines() {
  float left = 7, right = 7;
  const std::string body = "M,120.5,-80";
  char sum[4];
  snprintf(sum, sizeof(sum), "*%02X",
           motor_control::checksum(body.data(), body.size()));
  const std::string good = body + sum;
  CHECK(motor_control::parse_command(good.c_str(), &left, &right));
  CHECK(left == 120.5f && right == -80.0f);

  left = right = 7;
  for (size_t i = 0; i < good.size(); i++) {
    std::string bad = good;
    bad[i] ^= 1;
    // Changing the case of a checksum letter would still be the same number.
    CHECK(!motor_control::parse_command(bad.c_str(), &left, &right));
    CHECK(!motor_control::parse_command(good.substr(0, i).c_str(), &left, &right));
  }
  for (const char *text : {"", "*", "M", "M,*00", "M,1*00", "M,nan,1*5A"}) {
    CHECK(!motor_control::parse_command(text, &left, &right));
  }
  CHECK(left == 7 && right == 7);
}

static void reports_counts() {
  Controller board(FULL);
  board.update(1234, -56, 789);
  char line[64];
  board.report(line, sizeof(line));
  const std::string body = "S,1234,-56,789,0";
  CHECK(std::string(line).substr(0, body.size()) == body);
  CHECK(strtoul(line + body.size() + 1, nullptr, 16) ==
        motor_control::checksum(body.data(), body.size()));
}

int main() {
  reaches_the_speed();
  does_not_overshoot_much();
  reverses_without_a_fault();
  stops_when_commands_stop();
  starts_switched_off();
  stops_when_encoder_is_wrong();
  survives_counter_and_clock_wrap();
  ignores_damaged_lines();
  reports_counts();
  if (failures == 0) printf("all motor control tests passed\n");
  return failures != 0;
}
