/*
  =====================================================
   CARITA ESQUIVA - Firmware ESP32
   Pines Touch: T0(4), T2(2), T3(15), T4(13), T5(12)
   LED interno : GPIO2 (PWM según puntaje)
   Comunicación: Serial 115200 baud → Python
  =====================================================

  Protocolo Serial (JSON por línea):
    {"pin":0,"type":"single"}
    {"pin":2,"type":"double"}
    {"pin":3,"type":"hold"}
    {"pin":4,"type":"release"}
    {"pwm":128}
*/

#include <Arduino.h>

// ── Pines ──────────────────────────────────────────
const int TOUCH_PINS[]  = {4, 2, 15, 13, 12};   // T0 T2 T3 T4 T5
const int PIN_LABELS[]  = {0, 2, 3,  4,  5};     // etiqueta lógica
const int N_PINS        = 5;
const int LED_PIN       = 2;                      // LED interno ESP32

// ── Umbrales y tiempos ─────────────────────────────
const int   TOUCH_THRESHOLD   = 40;   // por debajo = tocado
const unsigned long DOUBLE_GAP = 350; // ms máx entre dos toques para doble
const unsigned long HOLD_MS    = 600; // ms para considerar "sostenido"

// ── Estado por pin ─────────────────────────────────
struct PinState {
  bool     touching       = false;
  bool     holdFired      = false;
  uint32_t pressTime      = 0;
  uint32_t lastReleaseMs  = 0;
  uint8_t  tapCount       = 0;
  bool     waitingDouble  = false;
};

PinState states[N_PINS];

// ── PWM LED ────────────────────────────────────────
int  currentPWM  = 0;
int  targetPWM   = 0;

void setLedPWM(int value) {
  value = constrain(value, 0, 255);
  ledcWrite(0, value);          // canal 0
  currentPWM = value;
}

void sendJSON(int label, const char* type) {
  Serial.printf("{\"pin\":%d,\"type\":\"%s\"}\n", label, type);
}

// ── Setup ──────────────────────────────────────────
void setup() {
  Serial.begin(115200);

  // PWM en LED interno (canal 0, 5 kHz, 8 bits)
  ledcSetup(0, 5000, 8);
  ledcAttachPin(LED_PIN, 0);
  setLedPWM(0);

  // Pequeño pulso de bienvenida
  for (int i = 0; i <= 255; i += 5) { setLedPWM(i); delay(5); }
  for (int i = 255; i >= 0; i -= 5) { setLedPWM(i); delay(5); }

  Serial.println("{\"event\":\"ready\"}");
}

// ── Loop ───────────────────────────────────────────
void loop() {
  uint32_t now = millis();

  // ── Leer comandos desde Python (para PWM) ──────
  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    line.trim();
    // Formato esperado: "PWM:128"
    if (line.startsWith("PWM:")) {
      int val = line.substring(4).toInt();
      setLedPWM(val);
    }
  }

  // ── Leer cada pin ──────────────────────────────
  for (int i = 0; i < N_PINS; i++) {
    int raw     = touchRead(TOUCH_PINS[i]);
    bool isTouching = (raw < TOUCH_THRESHOLD);
    PinState& s = states[i];
    int label   = PIN_LABELS[i];

    // ── Flanco de bajada (toque iniciado) ──────
    if (isTouching && !s.touching) {
      s.touching    = true;
      s.pressTime   = now;
      s.holdFired   = false;
    }

    // ── Mientras se mantiene tocado ────────────
    if (isTouching && s.touching && !s.holdFired) {
      if ((now - s.pressTime) >= HOLD_MS) {
        s.holdFired = true;
        sendJSON(label, "hold");
      }
    }

    // ── Flanco de subida (soltado) ─────────────
    if (!isTouching && s.touching) {
      s.touching = false;
      uint32_t dur = now - s.pressTime;

      if (!s.holdFired) {
        // Fue un toque corto → ¿doble?
        if (s.waitingDouble && (now - s.lastReleaseMs) < DOUBLE_GAP) {
          s.waitingDouble = false;
          s.tapCount      = 0;
          sendJSON(label, "double");
        } else {
          s.waitingDouble  = true;
          s.lastReleaseMs  = now;
          s.tapCount       = 1;
        }
      }
      sendJSON(label, "release");
    }

    // ── Resolver toque simple (expiró ventana de doble) ──
    if (s.waitingDouble && (now - s.lastReleaseMs) >= DOUBLE_GAP) {
      s.waitingDouble = false;
      sendJSON(label, "single");
    }
  }

  delay(10);
}
