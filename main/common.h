/* common.h */
#ifndef COMMON_H
#define COMMON_H

#include <stdint.h>
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

// Định danh loại cảm biến
typedef enum {
    SENSOR_ECG,
    SENSOR_PPG,
    SENSOR_MIC
} sensor_type_t;

// Cấu trúc gói tin dữ liệu
typedef struct {
    sensor_type_t type;
    int32_t value;
    uint32_t timestamp; // Microseconds
} sensor_data_t;

#endif // COMMON_H