/* ecg.c */
#include "ecg.h"
#include "common.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_timer.h"
#include "esp_log.h"
#include "driver/gpio.h" // <--- BẮT BUỘC PHẢI CÓ DÒNG NÀY

static const char *TAG = "ECG";

void task_ecg(void *pvParameters) {
    QueueHandle_t data_queue = (QueueHandle_t)pvParameters;

    // --- 1. Cấu hình GPIO cho Lead-off Detection ---
    // Bây giờ trình biên dịch đã hiểu gpio_config_t nhờ thư viện driver/gpio.h
    gpio_config_t lo_cfg = {
        .pin_bit_mask = (1ULL << ECG_PIN_LO_PLUS) | (1ULL << ECG_PIN_LO_MINUS),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&lo_cfg);

    // --- 2. Init ADC OneShot ---
    adc_oneshot_unit_handle_t adc_handle;
    adc_oneshot_unit_init_cfg_t init_config1 = {
        .unit_id = ADC_UNIT_1,
    };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&init_config1, &adc_handle));

    adc_oneshot_chan_cfg_t config = {
        .bitwidth = ADC_BITWIDTH_DEFAULT,
        .atten = ADC_ATTEN_DB_12, 
    };
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc_handle, ADC_ECG_CHANNEL, &config));

    // --- 3. Loop Variables ---
    const TickType_t xFrequency = pdMS_TO_TICKS(2); // 2ms = 500Hz
    TickType_t xLastWakeTime = xTaskGetTickCount();
    
    sensor_data_t data;
    data.type = SENSOR_ECG;
    int adc_raw;

    ESP_LOGI(TAG, "ECG Task Started (500Hz Sync)");

    while (1) {
        // Đợi chính xác đến thời điểm tiếp theo
        vTaskDelayUntil(&xLastWakeTime, xFrequency);

        // Kiểm tra xem điện cực có đang tiếp xúc tốt không
        int lo_plus = gpio_get_level(ECG_PIN_LO_PLUS);
        int lo_minus = gpio_get_level(ECG_PIN_LO_MINUS);

        if (lo_plus == 0 && lo_minus == 0) {
            // Điện cực tiếp xúc tốt -> Đọc dữ liệu
            if (adc_oneshot_read(adc_handle, ADC_ECG_CHANNEL, &adc_raw) == ESP_OK) {
                data.value = (float)adc_raw;
                data.timestamp = (uint32_t)esp_timer_get_time();
                xQueueSend(data_queue, &data, 0);
            }
        } else {
            // Điện cực bị hở (Lead-off) -> Gửi giá trị 0
            data.value = 0; 
            data.timestamp = (uint32_t)esp_timer_get_time();
            xQueueSend(data_queue, &data, 0);
        }
    }
}