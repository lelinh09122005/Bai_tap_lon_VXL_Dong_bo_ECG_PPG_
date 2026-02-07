/* mic.c */
#include "mic.h"
#include "common.h"
#include "driver/i2s_std.h"
#include "esp_timer.h"
#include "esp_log.h"

static const char *TAG = "MIC";

void task_mic(void *pvParameters) {
    QueueHandle_t data_queue = (QueueHandle_t)pvParameters;

    // --- Init I2S ---
    i2s_chan_handle_t rx_handle;
    
    // 1. Tạo channel
    i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    ESP_ERROR_CHECK(i2s_new_channel(&chan_cfg, NULL, &rx_handle));

    // 2. Cấu hình Standard Mode cho INMP411
    i2s_std_config_t std_cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(16000), // Sample rate gốc 16kHz
        
        // --- THAY ĐỔI QUAN TRỌNG Ở ĐÂY ---
        // INMP411 dùng chuẩn Philips (I2S), không phải MSB.
        // Dữ liệu 24-bit nhưng gói trong khung 32-bit.
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
        
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = I2S_BCK_IO,
            .ws = I2S_WS_IO,
            .dout = I2S_GPIO_UNUSED,
            .din = I2S_DO_IO,
            .invert_flags = { .bclk_inv = false, .ws_inv = false }
        }
    };

    // Tùy chọn: Nếu mic chỉ nối chân L/R xuống GND (Left channel)
    // std_cfg.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT; 

    ESP_ERROR_CHECK(i2s_channel_init_std_mode(rx_handle, &std_cfg));
    ESP_ERROR_CHECK(i2s_channel_enable(rx_handle));

    size_t bytes_read = 0;
    int32_t i2s_buffer[64]; // Buffer đọc thô
    sensor_data_t data;
    data.type = SENSOR_MIC;

    ESP_LOGI(TAG, "Mic Task Started (INMP411 - I2S Philips Mode)");

    // Biến cho thuật toán trung bình cộng (Averaging)
    int64_t sum_samples = 0; 
    int samples_accumulated = 0;

    while (1) {
        // Đọc dữ liệu từ I2S
        if (i2s_channel_read(rx_handle, i2s_buffer, sizeof(i2s_buffer), &bytes_read, 1000) == ESP_OK) {
            
            // Số lượng mẫu (samples) nhận được (mỗi mẫu 4 bytes do 32-bit)
            int samples_in_buffer = bytes_read / 4;

            for (int i = 0; i < samples_in_buffer; i++) {
                
                // Cộng dồn
                sum_samples += i2s_buffer[i];
                samples_accumulated++;

                // Khi đủ 16 mẫu (Downsampling 16kHz -> 1kHz)
                if (samples_accumulated >= 16) {
                    
                    // Bước 1: Tính trung bình
                    int32_t averaged_val = sum_samples / 16;

                    // Bước 2: Xử lý Gain/Bitshift
                    // INMP411 data 24-bit nằm trong khung 32-bit (thường bị dịch trái).
                    // >> 11 là con số thực nghiệm tốt để đưa về range hiển thị biểu đồ.
                    // Nếu sóng quá bé: giảm xuống >> 10 hoặc >> 9
                    // Nếu sóng bị cắt đầu (clipping): tăng lên >> 12 hoặc >> 14
                    data.value = averaged_val >> 11; 

                    data.timestamp = (uint32_t)esp_timer_get_time();
                    
                    // Gửi vào Queue
                    // Dùng xQueueSend thay vì SendToBack để tường minh, wait = 0 để không block
                    xQueueSend(data_queue, &data, 0);

                    // Reset
                    sum_samples = 0;
                    samples_accumulated = 0;
                }
            }
        }
    }
}
