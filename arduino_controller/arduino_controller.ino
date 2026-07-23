#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <SoftwareSerial.h>

// PIN CONFIGURATION
#define RELAY_PIN 7
#define BUZZER_PIN 8

// LOGIC CONFIGURATION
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
#define RELAY_ON (RELAY_ACTIVE_LOW ? LOW : HIGH)
#define RELAY_OFF (RELAY_ACTIVE_LOW ? HIGH : LOW)
#define BUZZER_ON (BUZZER_ACTIVE_HIGH ? HIGH : LOW)
#define BUZZER_OFF (BUZZER_ACTIVE_HIGH ? LOW : HIGH)

// STATES
enum SystemState {
  IDLE,
  ACTIVE
};

SystemState currentState = IDLE;

// STORE CAMERA IP
String currentCameraIP = "Menunggu IP...";

// TIMING VARIABLES
unsigned long activeStartTime = 0;
unsigned long activeDuration = 0;

void setup() {
  Serial.begin(115200);
  
  pinMode(RELAY_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  
  // Default OFF
  digitalWrite(RELAY_PIN, RELAY_OFF);
  digitalWrite(BUZZER_PIN, BUZZER_OFF);
  
  // Init LCD
  lcd.init();
  lcd.backlight();
  displayIdle();
  
  // Init ESP Serial
  espSerial.begin(9600);
}

void loop() {
  // Check Serial commands (From PC / Python)
  if (Serial.available() > 0) {
    String cmdLine = Serial.readStringUntil('\n');
    cmdLine.trim();
    if (cmdLine.length() > 0) {
      handleCommand(cmdLine);
    }
  }
  
  // Check commands from ESP32
  if (espSerial.available() > 0) {
    String espCmd = espSerial.readStringUntil('\n');
    espCmd.trim();
    if (espCmd.startsWith("IP,")) {
      String newIP = espCmd.substring(3);
      if (currentCameraIP != newIP) {
        currentCameraIP = newIP;
        if (currentState == IDLE) displayIdle();
      }
    }
  }
  
  // Check timing if ACTIVE
  if (currentState == ACTIVE) {
    if (millis() - activeStartTime >= activeDuration) {
      // Time is up, return to IDLE
      turnOffAll();
      displayIdle();
      currentState = IDLE;
      Serial.println("ACTION_DONE");
      Serial.println("STATUS,IDLE");
    }
  }
}

void handleCommand(String cmdLine) {
  // Parse command and arguments
  int commaIdx = cmdLine.indexOf(',');
  String cmd = cmdLine;
  String arg = "";
  
  if (commaIdx != -1) {
    cmd = cmdLine.substring(0, commaIdx);
    arg = cmdLine.substring(commaIdx + 1);
  }
  
  if (cmd == "PING") {
    Serial.println("PONG");
  } 
  else if (cmd == "STATUS") {
    if (currentState == IDLE) Serial.println("STATUS,IDLE");
    else Serial.println("STATUS,ACTIVE");
  }
  else if (cmd == "ALL_OFF") {
    Serial.println("ACK,ALL_OFF");
    turnOffAll();
    displayIdle();
    currentState = IDLE;
    Serial.println("STATUS,IDLE");
  }
  else if (cmd == "DETECT") {
    long duration = arg.toInt();
    // Clamp duration
    if (duration < 1000) duration = 1000;
    if (duration > 10000) duration = 10000;
    
    Serial.println("ACK,DETECT");
    
    digitalWrite(RELAY_PIN, RELAY_ON);
    digitalWrite(BUZZER_PIN, BUZZER_ON);
    
    // Tunggu sebentar (50ms) agar lonjakan listrik/EMI dari dinamo pompa berlalu
    delay(50); 
    
    // Re-inisialisasi LCD agar pulih dari gangguan magnetik (nge-blank) saat pompa baru menyala
    lcd.init();
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print("Lalat");
    lcd.setCursor(0, 1);
    lcd.print("Terdeteksi!");
    
    currentState = ACTIVE;
    activeStartTime = millis();
    activeDuration = duration;
    
    Serial.println("STATUS,ACTIVE");
  }
  else if (cmd == "PUMP_ON") {
    digitalWrite(RELAY_PIN, RELAY_ON);
    Serial.println("ACK,PUMP_ON");
  }
  else if (cmd == "PUMP_OFF") {
    digitalWrite(RELAY_PIN, RELAY_OFF);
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
  else if (cmd == "LCD") {
    lcd.clear();
    lcd.setCursor(0, 0);
    lcd.print(arg);
    Serial.println("ACK,LCD");
  }
  else {
    Serial.print("ERROR,Unknown command: ");
    Serial.println(cmd);
  }
}

void turnOffAll() {
  digitalWrite(RELAY_PIN, RELAY_OFF);
  digitalWrite(BUZZER_PIN, BUZZER_OFF);
}

void displayIdle() {
  // Re-inisialisasi LCD sebagai solusi software untuk mengatasi layar "nge-blank" atau huruf acak akibat induksi magnetik pompa
  lcd.init();
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Stream IP:");
  lcd.setCursor(0, 1);
  lcd.print(currentCameraIP);
}
