// HardwareMCP reference firmware for ESP32 / ESP32-S3.
//
// Speaks the HardwareMCP protocol (docs/PROTOCOL.md): one JSON object per line
// over USB serial.
//
//   -> {"id":1,"op":"describe"}
//   <- {"id":1,"ok":true,"protocol":1,"channels":[...]}
//   -> {"id":2,"op":"write","channel":"relay1","value":1}
//   <- {"id":2,"ok":true,"value":1}
//
// To add a channel: add an entry to CHANNELS[] and handle it in readChannel()
// and writeChannel(). Keep Serial output JSON-only after setup(): the host
// ignores non-JSON lines, but stray prints slow it down.

#include <Arduino.h>
#include <ArduinoJson.h>

#ifndef HMCP_BAUD
#define HMCP_BAUD 115200
#endif
// Onboard LED. Boards whose onboard LED is an addressable RGB LED (WS2812),
// such as the ESP32-S3-DevKitC-1, set LED_RGB_PIN instead; LED_PIN is then unused.
#ifndef LED_PIN
#define LED_PIN 2
#endif
#ifndef RELAY_PIN
#define RELAY_PIN 26
#endif
// Most 5 V relay modules with an optocoupler switch ON when IN is pulled LOW
// ("low-level trigger"), so that is the default. Set -DRELAY_ACTIVE_LOW=0 for
// a high-level-trigger module, or a transistor/MOSFET driver. Either way,
// `relay1` = 0 means the relay is released (off), and it is off at boot.
#ifndef RELAY_ACTIVE_LOW
#define RELAY_ACTIVE_LOW 1
#endif
#ifndef BUTTON_PIN
#define BUTTON_PIN 0
#endif

static const int PROTOCOL_VERSION = 1;
static const size_t MAX_LINE = 512;

struct ChannelInfo {
  const char* name;
  const char* kind;  // "sensor" | "actuator"
  bool writable;
  const char* unit;  // nullptr if none
  const char* description;
};

static const ChannelInfo CHANNELS[] = {
    {"chip_temp", "sensor", false, "C", "ESP32 internal temperature (approximate)"},
    {"button", "sensor", false, nullptr, "BOOT button, 1 = pressed"},
    {"uptime", "sensor", false, "s", "Seconds since boot"},
    {"led", "actuator", true, nullptr, "Onboard LED (0/1)"},
    {"relay1", "actuator", true, nullptr, "Relay output (0/1)"},
};
static const size_t NUM_CHANNELS = sizeof(CHANNELS) / sizeof(CHANNELS[0]);

static int ledState = 0;
static int relayState = 0;

// Pin level that puts the relay in the given logical state (1 = energized).
static int relayLevel(int on) { return (on != 0) != (RELAY_ACTIVE_LOW != 0) ? HIGH : LOW; }

// Switch the onboard LED. An RGB LED shows dim white when on.
static void setLed(int on) {
#ifdef LED_RGB_PIN
  const uint8_t level = on ? 32 : 0;
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  rgbLedWrite(LED_RGB_PIN, level, level, level);
#else
  neopixelWrite(LED_RGB_PIN, level, level, level);  // Arduino-ESP32 2.x
#endif
#else
  digitalWrite(LED_PIN, on ? HIGH : LOW);
#endif
}

static const ChannelInfo* findChannel(const char* name) {
  if (!name) return nullptr;
  for (size_t i = 0; i < NUM_CHANNELS; i++) {
    if (strcmp(CHANNELS[i].name, name) == 0) return &CHANNELS[i];
  }
  return nullptr;
}

// Accepts 0/1, true/false, "on"/"off".  Returns -1 if not a switch value.
static int toSwitch(JsonVariantConst v) {
  if (v.is<bool>()) return v.as<bool>() ? 1 : 0;
  if (v.is<int>()) {
    int i = v.as<int>();
    return (i == 0 || i == 1) ? i : -1;
  }
  if (v.is<const char*>()) {
    String s = v.as<const char*>();
    s.toLowerCase();
    if (s == "1" || s == "on" || s == "true" || s == "high") return 1;
    if (s == "0" || s == "off" || s == "false" || s == "low") return 0;
  }
  return -1;
}

static bool readChannel(const char* name, JsonDocument& res) {
  if (strcmp(name, "chip_temp") == 0) {
    res["value"] = roundf(temperatureRead() * 10.0f) / 10.0f;
  } else if (strcmp(name, "button") == 0) {
    res["value"] = digitalRead(BUTTON_PIN) == LOW ? 1 : 0;  // active-low
  } else if (strcmp(name, "uptime") == 0) {
    res["value"] = millis() / 1000;
  } else if (strcmp(name, "led") == 0) {
    res["value"] = ledState;
  } else if (strcmp(name, "relay1") == 0) {
    res["value"] = relayState;
  } else {
    return false;
  }
  return true;
}

static const char* writeChannel(const char* name, JsonVariantConst value, JsonDocument& res) {
  int on = toSwitch(value);
  if (on < 0) return "expected on/off (0/1)";
  if (strcmp(name, "led") == 0) {
    ledState = on;
    setLed(ledState);
  } else if (strcmp(name, "relay1") == 0) {
    relayState = on;
    digitalWrite(RELAY_PIN, relayLevel(relayState));
  } else {
    return "channel is read-only";
  }
  res["value"] = on;
  return nullptr;
}

static void sendError(JsonVariantConst id, const char* msg) {
  JsonDocument res;
  res["id"] = id;
  res["ok"] = false;
  res["error"] = msg;
  serializeJson(res, Serial);
  Serial.print('\n');
}

// A line longer than MAX_LINE can't be parsed, but the host is still waiting
// for a reply to its id. The host sends "id" first, so recover it from the
// start of the truncated line and reply with an error instead of staying silent.
static void sendLineTooLong(const char* truncated) {
  JsonDocument res;
  res["id"] = nullptr;
  const char* p = strstr(truncated, "\"id\":");
  if (p) {
    p += 5;
    while (*p == ' ') p++;
    char* end = nullptr;
    long id = strtol(p, &end, 10);
    if (end != p) res["id"] = id;
  }
  char msg[48];
  snprintf(msg, sizeof(msg), "line too long (max %u bytes)", (unsigned)(MAX_LINE - 1));
  res["ok"] = false;
  res["error"] = msg;
  serializeJson(res, Serial);
  Serial.print('\n');
}

static void handleLine(const char* line) {
  JsonDocument req;
  DeserializationError err = deserializeJson(req, line);
  if (err) return;  // not JSON: ignore, like the host does

  JsonVariantConst id = req["id"];
  const char* op = req["op"] | "";
  JsonDocument res;
  res["id"] = id;

  if (strcmp(op, "ping") == 0) {
    res["ok"] = true;
    res["value"] = "pong";
    res["protocol"] = PROTOCOL_VERSION;
  } else if (strcmp(op, "describe") == 0) {
    res["ok"] = true;
    res["protocol"] = PROTOCOL_VERSION;
    JsonArray arr = res["channels"].to<JsonArray>();
    for (size_t i = 0; i < NUM_CHANNELS; i++) {
      JsonObject c = arr.add<JsonObject>();
      c["name"] = CHANNELS[i].name;
      c["kind"] = CHANNELS[i].kind;
      c["writable"] = CHANNELS[i].writable;
      if (CHANNELS[i].unit) c["unit"] = CHANNELS[i].unit;
      c["description"] = CHANNELS[i].description;
    }
  } else if (strcmp(op, "read") == 0 || strcmp(op, "write") == 0) {
    const char* name = req["channel"] | "";
    const ChannelInfo* ch = findChannel(name);
    if (!ch) {
      String msg = String("unknown channel '") + name + "'";
      sendError(id, msg.c_str());
      return;
    }
    if (strcmp(op, "read") == 0) {
      readChannel(name, res);
    } else {
      if (req["value"].isNull()) {
        sendError(id, "write requires 'value'");
        return;
      }
      if (!ch->writable) {
        sendError(id, "channel is read-only");
        return;
      }
      const char* werr = writeChannel(name, req["value"], res);
      if (werr) {
        sendError(id, werr);
        return;
      }
    }
    res["ok"] = true;
  } else {
    String msg = String("unknown op '") + op + "'";
    sendError(id, msg.c_str());
    return;
  }

  serializeJson(res, Serial);
  Serial.print('\n');
}

void setup() {
  Serial.begin(HMCP_BAUD);
#ifndef LED_RGB_PIN
  pinMode(LED_PIN, OUTPUT);
#endif
  pinMode(RELAY_PIN, OUTPUT);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  setLed(0);
  digitalWrite(RELAY_PIN, relayLevel(0));  // fail safe: everything off at boot
  delay(200);
  Serial.println("HardwareMCP firmware ready");  // non-JSON banner; host ignores it
}

void loop() {
  static char buf[MAX_LINE];
  static size_t len = 0;
  static bool overflow = false;

  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      buf[len] = '\0';
      if (overflow) {
        sendLineTooLong(buf);
      } else if (len > 0) {
        handleLine(buf);
      }
      len = 0;
      overflow = false;
    } else if (len < MAX_LINE - 1) {
      buf[len++] = c;
    } else {
      overflow = true;  // drop oversized lines
    }
  }
}
