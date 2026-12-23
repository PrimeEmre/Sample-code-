# ESP32-S3 Camera Motion Detector

A motion detector built with an ESP32-S3 camera board and two LEDs. The camera takes grayscale frames and compares each one to the previous frame. If enough pixels changed, the green LED turns on; otherwise the red LED is on.

Full write-up with photos: [ESP32 Projects on Emre Guzel's Coding Blog](https://blog.emreguzel.ca/2026/12/22/esp32-projects/)

![Green LED lit on the breadboard wired to the ESP32-S3 camera board](https://blog.emreguzel.ca/wp-content/uploads/2026/12/20261222_140255-1-768x1024-1.jpg)

## Hardware

- 1 medium-size breadboard
- 1 ESP32-S3 with camera (ESP32-S3-WROOM CAM, N16R8)
- 4 male-to-female jumper wires
- 4 female-to-female jumper wires
- 2 LEDs
- 2 resistors

## Wiring

1. Connect **GND** on the board to the breadboard's negative rail.
2. Connect **5V** on the board to the breadboard's positive rail.
3. Connect **GPIO 21** to the green LED.
4. Connect **GPIO 14** to the red LED (a yellow LED works too).

## Upload

1. Install the Arduino IDE and the **esp32** board package by Espressif Systems.
2. Open `main.ino`. If the IDE asks to move it into a folder named `main`, accept.
3. Select **ESP32S3 Dev Module** as the board and set **PSRAM** to **OPI PSRAM**.
4. Upload, then open the Serial Monitor at **115200 baud**.

The sketch runs a camera self-test first. If the camera fails to start, the red LED blinks and the Serial Monitor shows the error code.

## Settings

| Name | Value | Meaning |
|---|---|---|
| `PIXEL_DIFF` | 25 | How much a pixel's brightness must change to count |
| `CHANGED_PERCENT` | 3 | Percentage of pixels that must change to count as movement |
| `HOLD_MS` | 1000 | How long the green LED stays on after the last detection |

## Limitations

It detects any motion, so it cannot tell a person from a moving curtain. Something that stays perfectly still is not detected.

## Sample code

The full sketch is in [`main.ino`](main.ino).

Also available as its own repository: [esp-32-camera-](https://github.com/PrimeEmre/esp-32-camera-).
