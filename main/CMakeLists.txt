# main/CMakeLists.txt

idf_component_register(SRCS "main.c" "ecg.c" "mic.c" "ppg.c"
                    INCLUDE_DIRS ".")