#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <SoftwareSerial.h>

// PIN CONFIGURATION
#define RELAY_PIN 7
#define BUZZER_PIN 8

// LOGIC CONFIGURATION
// Ubah RELAY_ACTIVE_LOW ke false jika modul relay Anda bertipe Active-HIGH
#define RELAY_ACTIVE_LOW true
#define BUZZER_ACTIVE_HIGH true

// LCD CONFIGURATION
#define LCD_ADDRESS 0x27
LiquidCrystal_I2C lcd(LCD_ADDRESS, 16, 2);

// ESP32 SERIAL CONFIGURATION
#define ESP_RX_PIN 2 // Connect to ESP32 TX (GPIO 12)
#define ESP_TX_PIN 3 // Connect to ESP32 RX (GPIO 13)
SoftwareSerial espSerial(ESP_RX_PIN, ESP_TX_PIN);

// MACROS FOR ACTUATOR LOGIC
#define RELAY_ON  (RELAY_ACTIVE_LOW ? LOW : HIGH)
#define RELAY_OFF (RELAY_ACTIVE_LOW ? HIGH : LOW)
#define BUZZER_ON  (BUZZER_ACTIVE_HIGH ? HIGH : LOW)
#define BUZZER_OFF (BUZZER_ACTIVE_HIGH ? LOW : HIGH)

// DURATION LIMITS (ms)
#define MIN_DURATION_MS 500UL
#define MAX_DURATION_MS 15000UL

// STATES
enum SystemState {
  IDLE,
  ACTIVE
};

SystemState currentState = IDLE;

// STORE CAMERA IP / MODE & LAST LABEL
String currentCameraStatus = "Siaga Webcam/ESP";
String activePestLabel = "Hama";

// TIMING VARIABLES
unsigned long activeStartTime = 0;
unsigned long activeDuration = 0;

// NON-BLOCKING SERIAL LINE BUFFERS
String pcBuffer = "";
String espBuffer = "";

void printLcdLine(uint8_t row, const String &text) {
  String padded = text;
  if (padded.length() > 16) {
    padded = padded.substring(0, 16);
  }
  while (padded.length() < 16) {
    padded += ' ';
  }
  lcd.setCursor(0, row);
  lcd.print(padded);
}

void turnOffAll() {
  digitalWrite(RELAY_PIN, RELAY_OFF);
  digitalWrite(BUZZER_PIN, BUZZER_OFF);
  digitalWrite(LED_BUILTIN, LOW);
}

void displayIdle() {
  // Re-inisialisasi LCD untuk memulihkan gangguan EMI saat relay pompa mati/nyala
  lcd.init();
  lcd.backlight();
  printLcdLine(0, "Siaga: Fly & Rat");
  printLcdLine(1, currentCameraStatus);
}

void displayActive(const String &pestLabel) {
  lcd.init();
  lcd.backlight();
  printLcdLine(0, "HAMA TERDETEKSI");
  printLcdLine(1, pestLabel);
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(30);

  pinMode(RELAY_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(LED_BUILTIN, OUTPUT);
  turnOffAll();

  Wire.begin();
#if defined(WIRE_HAS_TIMEOUT)
  Wire.setWireTimeout(25000, true);
#endif

  lcd.init();
  lcd.backlight();
  printLcdLine(0, "Siaga: Fly & Rat");
  printLcdLine(1, currentCameraStatus);

  espSerial.begin(9600);
  espSerial.setTimeout(30);

  pcBuffer.reserve(96);
  espBuffer.reserve(64);

  Serial.println("READY");
  Serial.println("STATUS,IDLE");
}

void handleCommand(const String &cmdLine) {
  int firstComma = cmdLine.indexOf(',');
  String cmd = (firstComma == -1) ? cmdLine : cmdLine.substring(0, firstComma);
  String rest = (firstComma == -1) ? "" : cmdLine.substring(firstComma + 1);
  cmd.trim();
  rest.trim();

  if (cmd == "PING") {
    Serial.println(currentState == IDLE ? "PONG,IDLE" : "PONG,ACTIVE");
  }
  else if (cmd == "STATUS") {
    if (currentState == IDLE) {
      Serial.println("STATUS,IDLE");
    } else {
      unsigned long elapsed = millis() - activeStartTime;
      unsigned long rem = (elapsed < activeDuration) ? (activeDuration - elapsed) : 0;
      Serial.print("STATUS,ACTIVE,");
      Serial.println(rem);
    }
  }
  else if (cmd == "ALL_OFF") {
    turnOffAll();
    currentState = IDLE;
    displayIdle();
    Serial.println("ACK,ALL_OFF");
    Serial.println("STATUS,IDLE");
  }
  else if (cmd == "DETECT") {
    int secondComma = rest.indexOf(',');
    String durStr = (secondComma == -1) ? rest : rest.substring(0, secondComma);
    String labelStr = (secondComma == -1) ? "Lalat / Tikus" : rest.substring(secondComma + 1);
    durStr.trim();
    labelStr.trim();
    if (labelStr.length() == 0) labelStr = "Hama";

    unsigned long duration = (unsigned long)durStr.toInt();
    if (duration < MIN_DURATION_MS) duration = MIN_DURATION_MS;
    if (duration > MAX_DURATION_MS) duration = MAX_DURATION_MS;

    activePestLabel = labelStr;
    digitalWrite(RELAY_PIN, RELAY_ON);
    digitalWrite(BUZZER_PIN, BUZZER_ON);
    digitalWrite(LED_BUILTIN, HIGH);

    // Tunggu sebentar agar lonjakan EMI awal pompa mereda sebelum refresh LCD
    delay(50);
    displayActive(activePestLabel);

    currentState = ACTIVE;
    activeStartTime = millis();
    activeDuration = duration;

    Serial.print("ACK,DETECT,");
    Serial.print(activePestLabel);
    Serial.print(",");
    Serial.println(activeDuration);
    Serial.println("STATUS,ACTIVE");
  }
  else if (cmd == "PUMP_ON") {
    digitalWrite(RELAY_PIN, RELAY_ON);
    digitalWrite(LED_BUILTIN, HIGH);
    Serial.println("ACK,PUMP_ON");
  }
  else if (cmd == "PUMP_OFF") {
    digitalWrite(RELAY_PIN, RELAY_OFF);
    digitalWrite(LED_BUILTIN, LOW);
    Serial.println("ACK,PUMP_OFF");
  }
  else if (cmd == "BUZZER_ON") {
    digitalWrite(BUZZER_PIN, BUZZER_ON);
    Serial.println("ACK,BUZZER_ON");
  }
  else if (cmd == "BUZZER_OFF") {
    digitalWrite(BUZZER_PIN, BUZZER_OFF);
    Serial.println("ACK,BUZZER_OFF");
  }
  else if (cmd == "MODE") {
    if (rest.length() > 0 && currentCameraStatus != rest) {
      currentCameraStatus = rest;
      if (currentState == IDLE) {
        displayIdle();
      }
    }
    Serial.print("ACK,MODE,");
    Serial.println(currentCameraStatus);
  }
  else if (cmd == "LCD") {
    int sep = rest.indexOf('|');
    lcd.init();
    lcd.backlight();
    if (sep == -1) {
      printLcdLine(0, rest);
      printLcdLine(1, "");
    } else {
      printLcdLine(0, rest.substring(0, sep));
      printLcdLine(1, rest.substring(sep + 1));
    }
    Serial.println("ACK,LCD");
  }
  else {
    Serial.print("ERROR,Unknown command: ");
    Serial.println(cmd);
  }
}

void processPcSerial() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      pcBuffer.trim();
      if (pcBuffer.length() > 0) {
        handleCommand(pcBuffer);
      }
      pcBuffer = "";
    } else if (pcBuffer.length() < 90) {
      pcBuffer += c;
    }
  }
}

void processEspSerial() {
  while (espSerial.available() > 0) {
    char c = (char)espSerial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      espBuffer.trim();
      if (espBuffer.startsWith("IP,")) {
        String newIP = espBuffer.substring(3);
        newIP.trim();
        if (newIP.length() > 0 && currentCameraStatus != newIP) {
          currentCameraStatus = newIP;
          if (currentState == IDLE) {
            displayIdle();
          }
        }
      }
      espBuffer = "";
    } else if (espBuffer.length() < 60) {
      espBuffer += c;
    }
  }
}

void loop() {
  processPcSerial();
  processEspSerial();

  if (currentState == ACTIVE) {
    if (millis() - activeStartTime >= activeDuration) {
      turnOffAll();
      currentState = IDLE;
      displayIdle();
      Serial.println("ACTION_DONE");
      Serial.println("STATUS,IDLE");
    }
  }
}
