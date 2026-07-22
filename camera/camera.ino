/*
  ESP32-CAM Lightweight MJPEG Server
  Board: AI Thinker ESP32-CAM
  Camera: OV2640

  URL:
  http://IP_ESP32/
  http://IP_ESP32/stream
  http://IP_ESP32/capture
  http://IP_ESP32/status
*/

#include <Arduino.h>
#include "esp_camera.h"
#include <WiFi.h>
#include "esp_http_server.h"

const char* WIFI_SSID = "wifi-iot";
const char* WIFI_PASSWORD = "password-iot";

static const framesize_t CAMERA_FRAME_SIZE = FRAMESIZE_VGA;
static const int JPEG_QUALITY = 12;

#define PWDN_GPIO_NUM   32
#define RESET_GPIO_NUM  -1
#define XCLK_GPIO_NUM    0
#define SIOD_GPIO_NUM   26
#define SIOC_GPIO_NUM   27
#define Y9_GPIO_NUM     35
#define Y8_GPIO_NUM     34
#define Y7_GPIO_NUM     39
#define Y6_GPIO_NUM     36
#define Y5_GPIO_NUM     21
#define Y4_GPIO_NUM     19
#define Y3_GPIO_NUM     18
#define Y2_GPIO_NUM      5
#define VSYNC_GPIO_NUM  25
#define HREF_GPIO_NUM   23
#define PCLK_GPIO_NUM   22
#define FLASH_GPIO_NUM   4

static httpd_handle_t server = nullptr;

static const char* STREAM_TYPE =
    "multipart/x-mixed-replace;boundary=frame";
static const char* STREAM_BOUNDARY =
    "\r\n--frame\r\n";
static const char* STREAM_HEADER =
    "Content-Type: image/jpeg\r\n"
    "Content-Length: %u\r\n\r\n";

static const char INDEX_HTML[] PROGMEM = R"HTML(
<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ESP32-CAM</title>
<style>
body{margin:0;background:#111;color:#eee;font-family:Arial;text-align:center}
h2{font-size:18px;margin:14px}
img{width:min(100%,800px);height:auto;background:#000}
p{font-size:13px;color:#bbb}
</style>
</head>
<body>
<h2>ESP32-CAM Live Stream</h2>
<img src="/stream">
<p>Stream URL: /stream</p>
</body>
</html>
)HTML";

static esp_err_t index_handler(httpd_req_t* req) {
  httpd_resp_set_type(req, "text/html");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  return httpd_resp_send(req, INDEX_HTML, HTTPD_RESP_USE_STRLEN);
}

static esp_err_t status_handler(httpd_req_t* req) {
  char json[180];
  IPAddress ip = WiFi.localIP();

  snprintf(
      json,
      sizeof(json),
      "{\"camera\":true,\"wifi\":%s,\"rssi\":%d,"
      "\"ip\":\"%u.%u.%u.%u\",\"free_heap\":%u}",
      WiFi.status() == WL_CONNECTED ? "true" : "false",
      WiFi.RSSI(),
      ip[0], ip[1], ip[2], ip[3],
      ESP.getFreeHeap()
  );

  httpd_resp_set_type(req, "application/json");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  return httpd_resp_send(req, json, HTTPD_RESP_USE_STRLEN);
}

static esp_err_t capture_handler(httpd_req_t* req) {
  // 1. Nyalakan Flash (DIMATIKAN SEMENTARA AGAR TIDAK CRASH KARENA KURANG DAYA)
  // digitalWrite(FLASH_GPIO_NUM, HIGH);
  
  // 2. Buang frame lama yang ada di buffer
  camera_fb_t* fb = esp_camera_fb_get();
  if (fb) esp_camera_fb_return(fb);
  
  fb = esp_camera_fb_get();
  if (fb) esp_camera_fb_return(fb);

  // 3. Tunggu sebentar agar auto-exposure dan white-balance kamera stabil
  delay(300); 
  
  // 4. Ambil frame asli
  fb = esp_camera_fb_get();
  
  // 5. Matikan Flash
  // digitalWrite(FLASH_GPIO_NUM, LOW);

  if (fb == nullptr) {
    httpd_resp_send_err(
        req,
        HTTPD_500_INTERNAL_SERVER_ERROR,
        "Camera capture failed"
    );
    return ESP_FAIL;
  }

  httpd_resp_set_type(req, "image/jpeg");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");

  esp_err_t result = httpd_resp_send(
      req,
      reinterpret_cast<const char*>(fb->buf),
      fb->len
  );

  esp_camera_fb_return(fb);
  return result;
}

static esp_err_t stream_handler(httpd_req_t* req) {
  esp_err_t result = httpd_resp_set_type(req, STREAM_TYPE);
  if (result != ESP_OK) {
    return result;
  }

  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  httpd_resp_set_hdr(
      req,
      "Cache-Control",
      "no-store, no-cache, must-revalidate"
  );
  httpd_resp_set_hdr(req, "Pragma", "no-cache");

  char header[64];

  while (true) {
    camera_fb_t* fb = esp_camera_fb_get();

    if (fb == nullptr) {
      Serial.println("Gagal mengambil frame");
      return ESP_FAIL;
    }

    if (fb->format != PIXFORMAT_JPEG) {
      esp_camera_fb_return(fb);
      Serial.println("Frame bukan JPEG");
      return ESP_FAIL;
    }

    size_t header_len = snprintf(
        header,
        sizeof(header),
        STREAM_HEADER,
        static_cast<unsigned int>(fb->len)
    );

    result = httpd_resp_send_chunk(
        req,
        STREAM_BOUNDARY,
        strlen(STREAM_BOUNDARY)
    );

    if (result == ESP_OK) {
      result = httpd_resp_send_chunk(req, header, header_len);
    }

    if (result == ESP_OK) {
      result = httpd_resp_send_chunk(
          req,
          reinterpret_cast<const char*>(fb->buf),
          fb->len
      );
    }

    esp_camera_fb_return(fb);

    if (result != ESP_OK) {
      break;
    }

    delay(1);
  }

  return result;
}

bool init_camera() {
  camera_config_t config = {};

  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;

  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;

  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;

  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = CAMERA_FRAME_SIZE;
  config.jpeg_quality = JPEG_QUALITY;

  if (psramFound()) {
    config.fb_count = 2;
    config.fb_location = CAMERA_FB_IN_PSRAM;
    config.grab_mode = CAMERA_GRAB_LATEST;
  } else {
    config.frame_size = FRAMESIZE_QVGA;
    config.fb_count = 1;
    config.fb_location = CAMERA_FB_IN_DRAM;
    config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  }

  esp_err_t error = esp_camera_init(&config);
  if (error != ESP_OK) {
    Serial.printf("Camera init gagal: 0x%x\n", error);
    return false;
  }

  sensor_t* sensor = esp_camera_sensor_get();
  if (sensor != nullptr) {
    sensor->set_framesize(sensor, config.frame_size);
    sensor->set_quality(sensor, JPEG_QUALITY);
    sensor->set_brightness(sensor, 0);
    sensor->set_contrast(sensor, 0);
    sensor->set_saturation(sensor, 0);
    sensor->set_vflip(sensor, 0);
    sensor->set_hmirror(sensor, 0);
  }

  return true;
}

bool connect_wifi() {
  WiFi.mode(WIFI_STA);
  WiFi.setHostname("esp32cam-fly");
  WiFi.setSleep(false);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  Serial.printf("Menghubungkan ke %s", WIFI_SSID);

  uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED &&
         millis() - start < 20000) {
    delay(400);
    Serial.print(".");
  }

  Serial.println();

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Wi-Fi gagal terhubung");
    return false;
  }

  Serial.print("IP ESP32-CAM: ");
  Serial.println(WiFi.localIP());
  
  // Send IP to Arduino via Serial1
  Serial1.println("IP," + WiFi.localIP().toString());
  
  return true;
}

bool start_server() {
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.server_port = 80;
  config.max_uri_handlers = 4;
  config.lru_purge_enable = true;

  if (httpd_start(&server, &config) != ESP_OK) {
    return false;
  }

  httpd_uri_t index_uri = {
    .uri = "/",
    .method = HTTP_GET,
    .handler = index_handler,
    .user_ctx = nullptr
  };

  httpd_uri_t stream_uri = {
    .uri = "/stream",
    .method = HTTP_GET,
    .handler = stream_handler,
    .user_ctx = nullptr
  };

  httpd_uri_t capture_uri = {
    .uri = "/capture",
    .method = HTTP_GET,
    .handler = capture_handler,
    .user_ctx = nullptr
  };

  httpd_uri_t status_uri = {
    .uri = "/status",
    .method = HTTP_GET,
    .handler = status_handler,
    .user_ctx = nullptr
  };

  httpd_register_uri_handler(server, &index_uri);
  httpd_register_uri_handler(server, &stream_uri);
  httpd_register_uri_handler(server, &capture_uri);
  httpd_register_uri_handler(server, &status_uri);

  return true;
}

void setup() {
  Serial.begin(115200);
  // Initialize Serial1 for Arduino communication (RX=13, TX=12)
  Serial1.begin(9600, SERIAL_8N1, 13, 12);
  
  Serial.setDebugOutput(false);
  delay(500);

  Serial.println();
  Serial.println("ESP32-CAM Lightweight MJPEG Server");

  pinMode(FLASH_GPIO_NUM, OUTPUT);
  digitalWrite(FLASH_GPIO_NUM, LOW);

  if (!init_camera()) {
    delay(5000);
    ESP.restart();
  }

  if (!connect_wifi()) {
    delay(5000);
    ESP.restart();
  }

  if (!start_server()) {
    Serial.println("HTTP server gagal dimulai");
    delay(5000);
    ESP.restart();
  }

  String base = "http://" + WiFi.localIP().toString();

  Serial.println("Preview : " + base + "/");
  Serial.println("Stream  : " + base + "/stream");
  Serial.println("Capture : " + base + "/capture");
  Serial.println("Status  : " + base + "/status");
}

void loop() {
  static uint32_t last_reconnect = 0;
  static uint32_t last_ip_broadcast = 0;

  if (WiFi.status() != WL_CONNECTED &&
      millis() - last_reconnect >= 5000) {
    last_reconnect = millis();
    WiFi.reconnect();
  }
  
  // Terus pancarkan IP tiap 3 detik agar Arduino yang baru nyala bisa menangkapnya
  if (WiFi.status() == WL_CONNECTED && millis() - last_ip_broadcast >= 3000) {
    last_ip_broadcast = millis();
    Serial1.println("IP," + WiFi.localIP().toString());
  }

  delay(100);
}