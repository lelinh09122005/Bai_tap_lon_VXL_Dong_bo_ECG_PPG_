#ifndef ECG_H
#define ECG_H

#include <stdint.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// Thư viện ADC thế hệ mới (ESP-IDF v5.x)
#include "esp_adc/adc_oneshot.h" 
#include "hal/adc_types.h" // Cần thiết để nhận diện ADC_CHANNEL_6

// --- CẤU HÌNH CHÂN (PIN MAPPING) ---

// 1. Chân tín hiệu Analog (Output của AD8232)
// Trên ESP32: GPIO 34 tương ứng với ADC1_CHANNEL_6
#define ADC_ECG_CHANNEL     ADC_CHANNEL_6  

// 2. Chân phát hiện tuột điện cực (Lead-off Detection)
// Khớp với logic trong ecg.c: LO+ và LO-
#define ECG_PIN_LO_PLUS     18 
#define ECG_PIN_LO_MINUS    19

// Prototype hàm task (Để main.c có thể gọi)
void task_ecg(void *pvParameters);

#endif