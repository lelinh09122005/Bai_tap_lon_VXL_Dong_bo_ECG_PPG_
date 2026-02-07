/* main.c - Optimized for 500Hz Multi-sensor Sync */
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "driver/uart.h"
#include "esp_log.h"

// Include các module
#include "common.h"
#include "ecg.h"
#include "mic.h"
#include "ppg.h"

static const char *TAG = "MAIN";
QueueHandle_t main_queue;

// --- Task UART: Gửi dữ liệu lên máy tính ---
void task_uart_sender(void *pvParameters) {
    QueueHandle_t queue = (QueueHandle_t)pvParameters;
    sensor_data_t rx_data;
    // Buffer lớn hơn một chút để an toàn
    char buffer[128]; 

    ESP_LOGI(TAG, "UART Sender Task Started");

    while (1) {
        // Chờ dữ liệu từ Queue (Block vô hạn nếu không có dữ liệu)
        if (xQueueReceive(queue, &rx_data, portMAX_DELAY)) {
            char code;
            switch(rx_data.type) {
                case SENSOR_ECG: code = 'E'; break;
                case SENSOR_PPG: code = 'P'; break;
                case SENSOR_MIC: code = 'A'; break; // A for Audio/Acoustic
                default: code = '?';
            }

            // Format: CODE,TIMESTAMP,VALUE\n
            // Ví dụ: P,12345678,70500\n
            int len = snprintf(buffer, sizeof(buffer), "%c,%lu,%ld\n", 
                               code, rx_data.timestamp, rx_data.value);
            
            // Gửi qua UART
            if (len > 0) {
                uart_write_bytes(UART_NUM_0, buffer, len);
            }
        }
    }
}

void app_main(void) {
    // 1. Cấu hình UART0 (921600 là baudrate chuẩn hơn 912600, nhưng 912600 vẫn chạy đc)
    // Khuyên dùng: 921600 hoặc 1000000 hoặc 2000000 nếu chip hỗ trợ để đẩy dữ liệu nhanh nhất
    uart_config_t uart_config = {
        .baud_rate = 912600, 
        .data_bits = UART_DATA_8_BITS,
        .parity    = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_APB,
    };
    uart_param_config(UART_NUM_0, &uart_config);
    // Tăng buffer UART Driver lên 2048 để tránh nghẽn cục bộ
    uart_driver_install(UART_NUM_0, 2048, 0, 0, NULL, 0);

    ESP_LOGI(TAG, "System Init...");

    // 2. Tạo Queue LỚN HƠN
    // 3 cảm biến x 500Hz = 1500 mẫu/giây. 
    // Queue 2048 chứa được hơn 1 giây dữ liệu đệm -> An toàn chống mất mẫu.
    main_queue = xQueueCreate(2048, sizeof(sensor_data_t));
    if (main_queue == NULL) {
        ESP_LOGE(TAG, "Failed to create main queue!");
        return;
    }

    // 3. Khởi chạy Tasks
    // Priority: Cảm biến cao hơn UART để đảm bảo tính thời gian thực (Real-time)
    
    // Mic (I2S DMA cần ưu tiên cao): Priority 5
    xTaskCreate(task_mic, "MIC", 4096, (void*)main_queue, 5, NULL);
    
    // ECG (Timer chính xác): Priority 5
    xTaskCreate(task_ecg, "ECG", 4096, (void*)main_queue, 5, NULL);
    
    // PPG (I2C Fast Mode): Priority 5
    xTaskCreate(task_ppg, "PPG", 4096, (void*)main_queue, 5, NULL);
    
    // UART (Gửi dữ liệu): Priority 4
    // Thấp hơn cảm biến một chút để cảm biến luôn được đọc trước, 
    // sau đó UART sẽ tranh thủ gửi khi cảm biến đang nghỉ (delay).
    xTaskCreate(task_uart_sender, "UART", 4096, (void*)main_queue, 4, NULL);

    ESP_LOGI(TAG, "All Tasks Started. Sync Frequency: 500Hz");
}