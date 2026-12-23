#include "esp_camera.h"

// LEDs
// (pins 13 and 15-18 etc. are used by the camera on this board)
#define GREEN_LED 21
#define RED_LED   14

// ESP32-S3-WROOM CAM (N16R8) pinout
#define PWDN_GPIO_NUM     -1
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM     15
#define SIOD_GPIO_NUM      4
#define SIOC_GPIO_NUM      5
#define Y9_GPIO_NUM       16
#define Y8_GPIO_NUM       17
#define Y7_GPIO_NUM       18
#define Y6_GPIO_NUM       12
#define Y5_GPIO_NUM       10
#define Y4_GPIO_NUM        8
#define Y3_GPIO_NUM        9
#define Y2_GPIO_NUM       11
#define VSYNC_GPIO_NUM     6
#define HREF_GPIO_NUM      7
#define PCLK_GPIO_NUM     13

// Tuning
#define PIXEL_DIFF      25    // how much one pixel must change (0-255)
#define CHANGED_PERCENT  3    // % of pixels that must change to count as "object"
#define HOLD_MS        1000   // keep green on this long after last detection

static uint8_t *prevFrame = nullptr;
static size_t prevLen = 0;
static unsigned long lastSeen = 0;

void setLeds(bool seen) {
  digitalWrite(GREEN_LED, seen ? HIGH : LOW);
  digitalWrite(RED_LED, seen ? LOW : HIGH);
}

void setup() {
  Serial.begin(115200);
  pinMode(GREEN_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);
  setLeds(false);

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
  config.pixel_format = PIXFORMAT_GRAYSCALE;
  config.frame_size = FRAMESIZE_QQVGA;   // 160x120
  config.fb_count = 1;
  config.grab_mode = CAMERA_GRAB_LATEST;
  config.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;

  // ---- camera self-test (prints results to Serial Monitor) ----
  delay(1000);
  Serial.println("\n=== Camera test ===");
  Serial.printf("PSRAM: %s\n", psramFound() ? "found" : "NOT found");

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("CAMERA INIT FAILED: 0x%x\n", err);
    while (true) {                       // blink red = camera error
      digitalWrite(RED_LED, !digitalRead(RED_LED));
      delay(200);
    }
  }
  sensor_t *s = esp_camera_sensor_get();
  Serial.printf("Camera init OK, sensor PID: 0x%x\n", s ? s->id.PID : 0);

  camera_fb_t *test = esp_camera_fb_get();
  if (test) {
    Serial.printf("Test frame OK: %ux%u, %u bytes\n", test->width, test->height, (unsigned)test->len);
    esp_camera_fb_return(test);
  } else {
    Serial.println("Test frame capture FAILED");
  }
  Serial.println("=== Starting object detection ===");
}

void loop() {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    Serial.println("Frame capture failed");
    delay(100);
    return;
  }

  if (prevFrame == nullptr || prevLen != fb->len) {
    free(prevFrame);
    prevFrame = (uint8_t *)malloc(fb->len);
    prevLen = fb->len;
    if (prevFrame) memcpy(prevFrame, fb->buf, fb->len);
    esp_camera_fb_return(fb);
    return;
  }

  size_t changed = 0;
  for (size_t i = 0; i < fb->len; i++) {
    int d = (int)fb->buf[i] - (int)prevFrame[i];
    if (d < 0) d = -d;
    if (d > PIXEL_DIFF) changed++;
  }
  memcpy(prevFrame, fb->buf, fb->len);
  size_t total = fb->len;
  esp_camera_fb_return(fb);

  float percent = 100.0f * changed / total;
  if (percent > CHANGED_PERCENT) lastSeen = millis();

  bool seen = lastSeen != 0 && (millis() - lastSeen) < HOLD_MS;
  setLeds(seen);
  Serial.printf("changed %.1f%% -> %s\n", percent, seen ? "OBJECT -> GREEN" : "nothing -> RED");

  delay(50);
}
