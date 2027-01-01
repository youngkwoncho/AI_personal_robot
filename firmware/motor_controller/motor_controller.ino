// Motor board of the personal robot: an ESP32 on the Waveshare "General Driver
// for Robots". Open this folder in the Arduino IDE, choose the board
// "ESP32 Dev Module" and upload. Needs version 3 of the "esp32" boards package
// by Espressif. Settings are in config.h.
#include <initializer_list>

#include "config.h"
#include "motor_control.h"

constexpr uint32_t CONTROL_PERIOD_MS = 10;
constexpr uint32_t REPORT_PERIOD_MS = 50;
constexpr uint32_t PWM_FREQUENCY_HZ = 20000;  // Too high to hear
constexpr uint8_t PWM_BITS = 8;               // Power from 0 to 255

motor_control::Controller controller(FULL_SPEED_COUNTS);
volatile int32_t left_count = 0;
volatile int32_t right_count = 0;

// Both encoder wires change four times per pulse. The new and the old level
// together tell the direction.
template <int PIN_A, int PIN_B>
int IRAM_ATTR encoder_step(volatile uint8_t &last) {
  static const int8_t STEP[16] = {0, -1, 1, 0, 1, 0, 0, -1,
                                  -1, 0, 0, 1, 0, 1, -1, 0};
  const uint8_t now = (digitalRead(PIN_A) << 1) | digitalRead(PIN_B);
  const int step = STEP[(last << 2) | now];
  last = now;
  return step;
}

void IRAM_ATTR on_left_encoder() {
  static volatile uint8_t last = 0;
  const int step = encoder_step<LEFT_ENCODER_A, LEFT_ENCODER_B>(last);
  left_count = left_count + (LEFT_ENCODER_REVERSED ? -step : step);
}

void IRAM_ATTR on_right_encoder() {
  static volatile uint8_t last = 0;
  const int step = encoder_step<RIGHT_ENCODER_A, RIGHT_ENCODER_B>(last);
  right_count = right_count + (RIGHT_ENCODER_REVERSED ? -step : step);
}

void drive(int pwm, int in1, int in2, int duty) {
  // At zero both inputs are high: the motor driver brakes the wheel.
  digitalWrite(in1, duty >= 0 ? HIGH : LOW);
  digitalWrite(in2, duty <= 0 ? HIGH : LOW);
  ledcWrite(pwm, abs(duty));
}

void setup() {
  // Stop the motors before anything else.
  for (int pin : {LEFT_PWM, LEFT_IN1, LEFT_IN2, RIGHT_PWM, RIGHT_IN1,
                  RIGHT_IN2}) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
  }
  for (int pin : {LEFT_PWM, RIGHT_PWM}) {
    ledcAttach(pin, PWM_FREQUENCY_HZ, PWM_BITS);
  }
  // Pins 34 and up cannot have a pull-up inside the chip.
  for (int pin : {LEFT_ENCODER_A, LEFT_ENCODER_B, RIGHT_ENCODER_A,
                  RIGHT_ENCODER_B}) {
    pinMode(pin, pin < 34 ? INPUT_PULLUP : INPUT);
  }
  attachInterrupt(LEFT_ENCODER_A, on_left_encoder, CHANGE);
  attachInterrupt(LEFT_ENCODER_B, on_left_encoder, CHANGE);
  attachInterrupt(RIGHT_ENCODER_A, on_right_encoder, CHANGE);
  attachInterrupt(RIGHT_ENCODER_B, on_right_encoder, CHANGE);
  Serial.begin(115200);
}

void loop() {
  static char line[64];
  static size_t length = 0;
  while (Serial.available()) {
    const char c = Serial.read();
    if (c == '\n') {
      line[length] = '\0';
      controller.receive(line, millis());
      length = 0;
    } else if (length < sizeof(line) - 1) {
      line[length++] = c;
    }
  }

  static uint32_t control_ms = 0;
  if (millis() - control_ms >= CONTROL_PERIOD_MS) {
    control_ms = millis();
    controller.update(control_ms, left_count, right_count);
    drive(LEFT_PWM, LEFT_IN1, LEFT_IN2,
          LEFT_MOTOR_REVERSED ? -controller.left_duty : controller.left_duty);
    drive(RIGHT_PWM, RIGHT_IN1, RIGHT_IN2,
          RIGHT_MOTOR_REVERSED ? -controller.right_duty
                               : controller.right_duty);
  }

  static uint32_t report_ms = 0;
  if (millis() - report_ms >= REPORT_PERIOD_MS) {
    report_ms = millis();
    char report[64];
    controller.report(report, sizeof(report));
    Serial.println(report);
  }
}
