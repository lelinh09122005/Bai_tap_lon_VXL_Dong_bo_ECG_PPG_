/* ppg.h */
#ifndef PPG_H
#define PPG_H

#include "freertos/FreeRTOS.h"
#include "driver/i2c.h"

// Cấu hình Pin I2C
#define I2C_SDA_IO      21
#define I2C_SCL_IO      22
#define I2C_MASTER_NUM  I2C_NUM_0
#define I2C_FREQ_HZ     400000

void task_ppg(void *pvParameters);

#endif