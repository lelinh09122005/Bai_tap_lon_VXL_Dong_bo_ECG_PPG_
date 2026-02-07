/* mic.h */
#ifndef MIC_H
#define MIC_H

#include "freertos/FreeRTOS.h"

// Cấu hình Pin I2S
#define I2S_BCK_IO      14
#define I2S_WS_IO       15
#define I2S_DO_IO       32 

void task_mic(void *pvParameters);

#endif