// Stands in for the motor board: real control code, simulated motors. Talks on
// stdin and stdout, so a test can connect it to a pseudo serial port.
// Argument "blocked": the right wheel cannot turn.
#include <fcntl.h>
#include <unistd.h>

#include <chrono>
#include <thread>

#include "../motor_controller/motor_control.h"
#include "simulated_motor.h"

int main(int argc, char **argv) {
  motor_control::Controller board(FULL);
  Motor left, right;
  right.blocked = argc > 1 && strcmp(argv[1], "blocked") == 0;
  fcntl(0, F_SETFL, O_NONBLOCK);

  char line[64];
  size_t length = 0;
  auto next = std::chrono::steady_clock::now();
  for (uint32_t now = 0;; now += 10) {
    char c;
    while (read(0, &c, 1) == 1) {
      if (c == '\n') {
        line[length] = '\0';
        board.receive(line, now);
        length = 0;
      } else if (length < sizeof(line) - 1) {
        line[length++] = c;
      }
    }
    board.update(now, left.count(), right.count());
    left.run(board.left_duty, 0.01f);
    right.run(board.right_duty, 0.01f);
    if (now % 50 == 0) {
      char report[64];
      board.report(report, sizeof(report));
      if (dprintf(1, "%s\r\n", report) < 0) return 0;
    }
    next += std::chrono::milliseconds(10);
    std::this_thread::sleep_until(next);
  }
}
