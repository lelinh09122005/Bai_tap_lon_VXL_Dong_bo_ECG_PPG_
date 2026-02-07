/* ppg.c - Cấu hình tối ưu lấy tín hiệu IR */
#include "ppg.h"
#include "common.h"
#include "esp_log.h"
#include "esp_timer.h"

static const char *TAG = "PPG";
#define MAX30102_ADDR 0x57

// Registers definition
#define REG_FIFO_WR_PTR     0x04
#define REG_OVF_COUNTER     0x05
#define REG_FIFO_RD_PTR     0x06
#define REG_FIFO_DATA       0x07
#define REG_FIFO_CONFIG     0x08
#define REG_MODE_CONFIG     0x09
#define REG_SPO2_CONFIG     0x0A
#define REG_LED1_PA         0x0C
#define REG_LED2_PA         0x0D // Đã sửa từ 0x24 thành 0x0D

static esp_err_t max30102_write_reg(uint8_t reg, uint8_t data) {
    i2c_cmd_handle_t cmd = i2c_cmd_link_create();
    i2c_master_start(cmd);
    i2c_master_write_byte(cmd, (MAX30102_ADDR << 1) | I2C_MASTER_WRITE, true);
    i2c_master_write_byte(cmd, reg, true);
    i2c_master_write_byte(cmd, data, true);
    i2c_master_stop(cmd);
    esp_err_t ret = i2c_master_cmd_begin(I2C_MASTER_NUM, cmd, pdMS_TO_TICKS(100));
    i2c_cmd_link_delete(cmd);
    return ret;
}

static esp_err_t max30102_read_fifo_ir_only(uint32_t *ir_val) {
    uint8_t buffer[6]; 
    i2c_cmd_handle_t cmd = i2c_cmd_link_create();
    i2c_master_start(cmd);
    i2c_master_write_byte(cmd, (MAX30102_ADDR << 1) | I2C_MASTER_WRITE, true);
    i2c_master_write_byte(cmd, REG_FIFO_DATA, true);
    i2c_master_start(cmd);
    i2c_master_write_byte(cmd, (MAX30102_ADDR << 1) | I2C_MASTER_READ, true);
    i2c_master_read(cmd, buffer, 6, I2C_MASTER_LAST_NACK);
    i2c_master_stop(cmd);
    esp_err_t ret = i2c_master_cmd_begin(I2C_MASTER_NUM, cmd, pdMS_TO_TICKS(100));
    i2c_cmd_link_delete(cmd);

    if (ret == ESP_OK) {
        // Lấy 3 byte cuối (Dữ liệu IR)
        *ir_val = ((uint32_t)(buffer[3] & 0x03) << 16) | ((uint32_t)buffer[4] << 8) | buffer[5];
    }
    return ret;
}

static void max30102_init_sequence() {
    max30102_write_reg(REG_MODE_CONFIG, 0x40); // Reset
    vTaskDelay(pdMS_TO_TICKS(100));
    max30102_write_reg(REG_FIFO_CONFIG, 0x0F); // SMP_AVE = 4 (Avg 4) cho tín hiệu mượt
    max30102_write_reg(REG_MODE_CONFIG, 0x03); // SpO2 Mode
    max30102_write_reg(REG_SPO2_CONFIG, 0x43); // 800Hz, 411us
    max30102_write_reg(REG_LED1_PA, 0x24);     
    max30102_write_reg(REG_LED2_PA, 0x24); // Giảm dòng IR xuống mức thấp hơn (khoảng 6.4mA)    
    max30102_write_reg(REG_FIFO_WR_PTR, 0x00);
    max30102_write_reg(REG_OVF_COUNTER, 0x00);
    max30102_write_reg(REG_FIFO_RD_PTR, 0x00);
}

void task_ppg(void *pvParameters) {
    QueueHandle_t data_queue = (QueueHandle_t)pvParameters;

    i2c_config_t conf = {
        .mode = I2C_MODE_MASTER,
        .sda_io_num = I2C_SDA_IO,
        .scl_io_num = I2C_SCL_IO,
        .sda_pullup_en = GPIO_PULLUP_ENABLE,
        .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = I2C_FREQ_HZ,
    };
    
    if (i2c_param_config(I2C_MASTER_NUM, &conf) != ESP_OK ||
        i2c_driver_install(I2C_MASTER_NUM, conf.mode, 0, 0, 0) != ESP_OK) {
        ESP_LOGE(TAG, "I2C Driver Init Failed!");
        vTaskDelete(NULL);
        return;
    }

    max30102_init_sequence();
    ESP_LOGI(TAG, "PPG IR Task Started");

    sensor_data_t data;
    data.type = SENSOR_PPG;
    uint32_t ir_val;

    while (1) {
        if (max30102_read_fifo_ir_only(&ir_val) == ESP_OK) {
            if (ir_val > 50000) {
                data.value = (int32_t)ir_val;
                data.timestamp = (uint32_t)esp_timer_get_time();
                xQueueSend(data_queue, &data, 0);
            }
        }
        vTaskDelay(pdMS_TO_TICKS(2)); 
    }
}