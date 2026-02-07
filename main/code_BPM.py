import serial
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from collections import deque
import numpy as np
import time
from scipy.signal import butter, filtfilt, find_peaks

# --- CẤU HÌNH ---
SERIAL_PORT = 'COM3'
BAUD_RATE = 912600
MAX_SAMPLES = 2000
FS = 683.0          # Tần số lấy mẫu thực tế (Check lại trên tiêu đề đồ thị)

# --- CẤU HÌNH GHI FILE ---
LOG_FILE = "bpm_log.txt"
log_file_handle = None

# Mở file để ghi
try:
    log_file_handle = open(LOG_FILE, "w")
    # Ghi tiêu đề cột
    log_file_handle.write("Time_Elapsed(s), BPM, SpO2(%)\n")
    print(f"Đã tạo file log: {LOG_FILE}")
except Exception as e:
    print(f"Không thể tạo file log: {e}")

# Khởi tạo Deque
raw_ecg = deque(maxlen=MAX_SAMPLES)
raw_ppg_ir = deque(maxlen=MAX_SAMPLES)
raw_ppg_red = deque(maxlen=MAX_SAMPLES)
raw_pcg = deque(maxlen=MAX_SAMPLES)

# --- BIẾN TOÀN CỤC ---
packet_count = 0
program_start_time = time.time() # Thời điểm bắt đầu chạy chương trình
last_log_time = 0 # Để giới hạn tốc độ ghi file (tránh ghi quá nhiều dòng trùng lặp)

current_fs_str = "Calculating..."
ppg_bpm_str = "BPM: --" 
spo2_str = "SpO2: --%"

# --- HÀM BỘ LỌC ---
def butter_bandpass_filter(data, lowcut, highcut, fs, order=2):
    nyq = 0.5 * fs
    low = lowcut / nyq
    high = highcut / nyq
    b, a = butter(order, [low, high], btype='band')
    y = filtfilt(b, a, data)
    return y

# --- HÀM TÍNH SPO2 ---
def calculate_spo2(red_data, ir_data):
    if len(red_data) < 100 or len(ir_data) < 100: return 0
    np_red = np.array(red_data)
    np_ir = np.array(ir_data)
    
    dc_red = np.mean(np_red)
    dc_ir = np.mean(np_ir)
    ac_red = np.std(np_red)
    ac_ir = np.std(np_ir)
    
    if dc_red == 0 or dc_ir == 0 or ac_ir == 0: return 0
    
    R = (ac_red / dc_red) / (ac_ir / dc_ir)
    spo2 = 110 - 25 * R
    if spo2 > 100: spo2 = 99.9
    if spo2 < 50: spo2 = 0 
    return spo2

# --- GIAO DIỆN ---
fig, (ax_ecg, ax_ppg, ax_pcg) = plt.subplots(3, 1, figsize=(12, 10))
plt.subplots_adjust(hspace=0.5)

try:
    ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.01)
    ser.reset_input_buffer()
except Exception as e:
    print(f"Lỗi kết nối Serial: {e}")
    if log_file_handle: log_file_handle.close()
    exit()

def update(frame):
    global packet_count, program_start_time, current_fs_str, ppg_bpm_str, spo2_str, last_log_time
    
    # 1. Đọc dữ liệu
    while ser.in_waiting:
        try:
            line = ser.readline().decode('utf-8', errors='ignore').strip()
            parts = line.split(',')
            if len(parts) == 3:
                code, _, val = parts[0], parts[1], float(parts[2])
                if code == 'E': raw_ecg.append(val)
                elif code == 'P': raw_ppg_ir.append(val)
                elif code == 'R': raw_ppg_red.append(val)
                elif code == 'A': raw_pcg.append(val)
                packet_count += 1
        except:
            continue

    # 2. Tính FPS (Mỗi 1 giây cập nhật 1 lần)
    elapsed_since_start = time.time() - program_start_time
    
    # Đo FPS dựa trên timer cục bộ (không dùng program_start_time cho việc reset counter)
    # Logic cũ của bạn hơi rối, mình giữ nguyên logic hiển thị nhưng thêm logic ghi file riêng

    # 3. Vẽ ECG
    if len(raw_ecg) > 0:
        ax_ecg.clear()
        ax_ecg.plot(raw_ecg, color='#cc0000', linewidth=1)
        ax_ecg.set_title(f"ECG RAW")
        ax_ecg.grid(True, alpha=0.3)
        curr_min, curr_max = min(raw_ecg), max(raw_ecg)
        ax_ecg.set_ylim(curr_min - 20, curr_max + 20)

    # 4. Vẽ PPG + BPM + SpO2 + GHI FILE
    if len(raw_ppg_ir) > 100:
        ax_ppg.clear()
        ir_data = list(raw_ppg_ir)
        red_data = list(raw_ppg_red)

        try:
            # --- XỬ LÝ BPM ---
            ppg_filtered = butter_bandpass_filter(ir_data, 0.5, 5.0, FS, order=2)
            calc_window = ppg_filtered[-1000:] 
            peaks, _ = find_peaks(calc_window, distance=int(FS * 0.4))
            
            current_bpm = 0
            current_spo2 = 0

            if len(peaks) > 1:
                avg_dist_samples = np.mean(np.diff(peaks))
                current_bpm = (FS * 60) / avg_dist_samples
                ppg_bpm_str = f"BPM: {current_bpm:.1f}"
            
            # --- XỬ LÝ SpO2 ---
            if len(red_data) > 100:
                spo2_val = calculate_spo2(red_data[-int(FS):], ir_data[-int(FS):])
                if spo2_val > 50:
                    current_spo2 = spo2_val
                    spo2_str = f"SpO2: {current_spo2:.1f}%"
                else:
                    spo2_str = "SpO2: --%"

            # --- GHI LOG RA FILE (Mỗi 0.5 giây ghi 1 lần để tránh file quá nặng) ---
            if current_bpm > 0 and (elapsed_since_start - last_log_time > 0.5):
                if log_file_handle:
                    log_line = f"{elapsed_since_start:.2f}, {current_bpm:.1f}, {current_spo2:.1f}\n"
                    log_file_handle.write(log_line)
                    log_file_handle.flush() # Lưu ngay lập tức
                    last_log_time = elapsed_since_start

            # Vẽ đồ thị
            ax_ppg.plot(ppg_filtered, color='#006600', linewidth=1.5)
            plot_offset = len(ppg_filtered) - 1000
            if plot_offset < 0: plot_offset = 0
            ax_ppg.plot(peaks + plot_offset, [calc_window[i] for i in peaks], "x", color='red')
            ax_ppg.set_title(f"PPG FILTERED - {ppg_bpm_str} | {spo2_str}")
            
            view_window = ppg_filtered[-MAX_SAMPLES:]
            p_min, p_max = np.min(view_window), np.max(view_window)
            margin = (p_max - p_min) * 0.1 if (p_max - p_min) > 0 else 10
            ax_ppg.set_ylim(p_min - margin, p_max + margin)
            
        except Exception as e:
            ax_ppg.plot(raw_ppg_ir, color='#009900', alpha=0.3)
        ax_ppg.grid(True, alpha=0.3)

    # 5. Vẽ PCG
    if len(raw_pcg) > 100:
        ax_pcg.clear()
        try:
            pcg_filtered = butter_bandpass_filter(list(raw_pcg), 25.0, 120.0, FS, order=2)
            ax_pcg.plot(pcg_filtered, color='#0066cc', linewidth=1)
            ax_pcg.set_title("PCG FILTERED (25 - 120 Hz)")
            view_window = pcg_filtered[-MAX_SAMPLES:]
            abs_max = np.max(np.abs(view_window))
            if abs_max < 10: abs_max = 10
            ax_pcg.set_ylim(-abs_max * 1.2, abs_max * 1.2)
        except:
            ax_pcg.plot(raw_pcg, color='#0066cc', alpha=0.3)
        ax_pcg.grid(True, alpha=0.3)

# Xử lý đóng file khi tắt cửa sổ
def on_close(event):
    if log_file_handle:
        log_file_handle.close()
        print(f"Đã đóng và lưu file: {LOG_FILE}")

fig.canvas.mpl_connect('close_event', on_close)

ani = FuncAnimation(fig, update, interval=40, cache_frame_data=False)
print(f"Đang chạy... Dữ liệu BPM đang được ghi vào {LOG_FILE}")
plt.show()
ser.close()