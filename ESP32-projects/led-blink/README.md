# ESP32 LED Blink

Blinks an LED on GPIO 2 once per second and prints "LED on" / "LED off" to the Serial Monitor.

Blog post: [ESP32 Projects](https://blog.emreguzel.ca/2026/12/22/esp32-projects/)

## Upload

1. Open `main.ino` in the Arduino IDE. If the IDE asks to move it into a folder named `main`, accept.
2. Select **ESP32 Dev Module** as the board and choose the port.
3. Upload, then open the Serial Monitor at **115200 baud**.

If your board has no LED on GPIO 2, wire one with a 220 to 330 ohm resistor between GPIO 2 and GND.
