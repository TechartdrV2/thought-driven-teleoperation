#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include "esp_camera.h"
#include "config.h"

#define CAMERA_MODEL_AI_THINKER
#include "camera_pins.h"

WebServer server(80);
WiFiServer commandServer(COMMAND_PORT);

unsigned long lastCommandAt = 0;
String currentCommand = "stop";

void motorWrite(int leftIn1, int leftIn2, int rightIn1, int rightIn2)
{
    digitalWrite(MOTOR_LEFT_IN1, leftIn1);
    digitalWrite(MOTOR_LEFT_IN2, leftIn2);
    digitalWrite(MOTOR_RIGHT_IN1, rightIn1);
    digitalWrite(MOTOR_RIGHT_IN2, rightIn2);
}

void applyCommand(const String &cmd)
{
    currentCommand = cmd;
    lastCommandAt = millis();
    if (cmd == "forward")
        motorWrite(HIGH, LOW, HIGH, LOW);
    else if (cmd == "left")
        motorWrite(LOW, HIGH, HIGH, LOW);
    else if (cmd == "right")
        motorWrite(HIGH, LOW, LOW, HIGH);
    else
        motorWrite(LOW, LOW, LOW, LOW);
}

void handleStream()
{
    WiFiClient client = server.client();
    String boundary = "frame";
    String response = "HTTP/1.1 200 OK\r\n";
    response += "Content-Type: multipart/x-mixed-replace; boundary=" + boundary + "\r\n\r\n";
    client.print(response);
    while (client.connected())
    {
        camera_fb_t *fb = esp_camera_fb_get();
        if (!fb)
            continue;
        client.print("--" + boundary + "\r\n");
        client.print("Content-Type: image/jpeg\r\n");
        client.print("Content-Length: " + String(fb->len) + "\r\n\r\n");
        client.write(fb->buf, fb->len);
        client.print("\r\n");
        esp_camera_fb_return(fb);
    }
}

void setupCamera()
{
    camera_config_t config;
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
    config.frame_size = FRAMESIZE_VGA;
    config.pixel_format = PIXFORMAT_JPEG;
    config.fb_count = 1;
    config.jpeg_quality = 12;
    esp_err_t err = esp_camera_init(&config);
    if (err != ESP_OK)
        while (true)
            delay(1000);
}

void setup()
{
    Serial.begin(115200);
    pinMode(MOTOR_LEFT_IN1, OUTPUT);
    pinMode(MOTOR_LEFT_IN2, OUTPUT);
    pinMode(MOTOR_RIGHT_IN1, OUTPUT);
    pinMode(MOTOR_RIGHT_IN2, OUTPUT);
    applyCommand("stop");

    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    while (WiFi.status() != WL_CONNECTED)
        delay(500);
    Serial.print(WiFi.localIP());

    setupCamera();
    server.on("/stream", handleStream);
    server.begin();
    commandServer.begin();
}

void loop()
{
    server.handleClient();

    WiFiClient client = commandServer.available();
    if (client)
    {
        String line = client.readStringUntil('\n');
        line.trim();
        if (line.indexOf("\"ping\"") >= 0)
        {
            int p = line.indexOf("\"ping\"");
            int c1 = line.indexOf(':', p);
            double t = line.substring(c1 + 1).toDouble();
            client.print("{\"pong\":" + String(millis()) + ",\"echo\":" + String(t, 6) + "}\n");
        }
        else if (line.indexOf("\"command\"") >= 0)
        {
            int start = line.indexOf("\"command\"") + 10;
            int q1 = line.indexOf('"', start);
            int q2 = line.indexOf('"', q1 + 1);
            if (q1 >= 0 && q2 > q1)
                applyCommand(line.substring(q1 + 1, q2));
            client.print("{\"ack\":\"" + currentCommand + "\",\"t\":" + String(millis()) + "}\n");
        }
    }

    if (millis() - lastCommandAt > WATCHDOG_TIMEOUT_MS)
        applyCommand("stop");
}
