// Minimal Arduino shim so src/main.cpp compiles and runs on a desktop (Linux/macOS).
// Serial = stdin/stdout. Pin writes are logged to stderr. NOT for flashing.
#pragma once
#include <cctype>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define INPUT_PULLUP 2

extern int g_pins[64];

inline void pinMode(int, int) {}
inline void digitalWrite(int pin, int v) {
  g_pins[pin] = v;
  std::fprintf(stderr, "PIN %d=%d\n", pin, v);
}
inline int digitalRead(int pin) { return g_pins[pin] ? HIGH : LOW; }
#define ESP_ARDUINO_VERSION_MAJOR 3  // mimic a current Arduino-ESP32 core
inline void rgbLedWrite(uint8_t pin, uint8_t r, uint8_t g, uint8_t b) {
  std::fprintf(stderr, "RGB %d=%d,%d,%d\n", pin, r, g, b);
}
inline void delay(unsigned long) {}
inline unsigned long millis() {
  using namespace std::chrono;
  static auto t0 = steady_clock::now();
  return (unsigned long)duration_cast<milliseconds>(steady_clock::now() - t0).count();
}
inline float temperatureRead() { return 41.25f; }

class String {
 public:
  String(const char* s = "") : s_(s ? s : "") {}
  String(const std::string& s) : s_(s) {}
  String operator+(const char* o) const { return String(s_ + (o ? o : "")); }
  bool operator==(const char* o) const { return s_ == o; }
  void toLowerCase() {
    for (auto& c : s_) c = (char)std::tolower((unsigned char)c);
  }
  const char* c_str() const { return s_.c_str(); }

 private:
  std::string s_;
};

class HostSerial {
 public:
  void begin(unsigned long) {}
  int available() {
    if (pending_ >= 0) return 1;
    int c = std::getchar();
    if (c == EOF) {
      eof = true;
      return 0;
    }
    pending_ = c;
    return 1;
  }
  int read() {
    int c = pending_;
    pending_ = -1;
    return c;
  }
  size_t write(uint8_t c) {
    std::putchar(c);
    if (c == '\n') std::fflush(stdout);
    return 1;
  }
  size_t write(const uint8_t* s, size_t n) {
    for (size_t i = 0; i < n; i++) write(s[i]);
    return n;
  }
  void print(char c) { write((uint8_t)c); }
  void println(const char* s) {
    write((const uint8_t*)s, std::strlen(s));
    write('\n');
  }
  bool eof = false;

 private:
  int pending_ = -1;
};

extern HostSerial Serial;
