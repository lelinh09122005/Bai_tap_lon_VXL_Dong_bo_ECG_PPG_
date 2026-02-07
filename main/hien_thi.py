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

# LƯU Ý: Chạy code và quan sát FS thực tế in trên console, sau đó cập nhật số này
FS = 870.0  

raw_ecg = deque(maxlen=MAX_SAMPLES)
raw_ppg = deque(maxlen=MAX_SAMPLES)
raw_pcg = deque(maxlen=MAX_SAMPLES)

# --- BIẾN ĐO TẦN SỐ & BPM ---
packet_count = 0
start_time = time.time()
current_fs_str = "Calculating..."
ppg_bpm_str = "BPM: --"

# --- HÀM BỘ LỌC (CẢI TIẾN) ---

def butter_lowpass_filter(data, cutoff, fs, order=2):
    nyq = 0.5 * fs
    normal_cutoff = cutoff / nyq
    b, a = butter(order, normal_cutoff, btype='low', analog=False)
    y = filtfilt(b, a, data)
    return y

def butter_bandpass_filter(data, lowcut, highcut, fs, order=2):
    nyq = 0.5 * fs
    low = lowcut / nyq
    high = highcut / nyq
    # Đảm bảo các giá trị nằm trong khoảng (0, 1)
    if low <= 0: low = 0.01 / nyq 
    b, a = butter(order, [low, high], btype='band')
    y = filtfilt(b, a, data)
    return y

# --- GIAO DIỆN ---
fig, (ax_ecg, ax_ppg, ax_pcg) = plt.subplots(3, 1, figsize=(12, 10))
plt.subplots_adjust(hspace=0.5)

try:
    ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.01)
    ser.reset_input_buffer()
except Exception as e:
    print(f"Lỗi kết nối Serial: {e}")
    exit()

def update(frame):
    global packet_count, start_time, current_fs_str, ppg_bpm_str

    # 1. Đọc dữ liệu từ Serial
    while ser.in_waiting:
        try:
            line = ser.readline().decode('utf-8', errors='ignore').strip()
            parts = line.split(',')
            if len(parts) == 3:
                # Giả định định dạng: E,timestamp,value
                code, _, val = parts[0], parts[1], float(parts[2])
                
                if code == 'E': raw_ecg.append(val)
                elif code == 'P': raw_ppg.append(val)
                elif code == 'A': raw_pcg.append(val)
                
                packet_count += 1
        except:
            continue

    # 2. Tính toán FS thực tế
    elapsed = time.time() - start_time
    if elapsed >= 1.0:
        freq_per_sensor = packet_count / 3.0 # Vì có 3 kênh E, P, A
        current_fs_str = f"Packets: {packet_count}/s | FS: ~{freq_per_sensor:.1f} Hz"
        packet_count = 0
        start_time = time.time()

    # 3. Vẽ ECG (Đã thêm bộ lọc Bandpass)
    if len(raw_ecg) > 150:
        ax_ecg.clear()
        ecg_data = list(raw_ecg)
        try:
            # Lọc 0.5Hz - 40Hz: Loại bỏ trôi đường nền và nhiễu điện lưới 50Hz
            ecg_filtered = butter_bandpass_filter(ecg_data, 0.5, 40.0, FS, order=2)
            ax_ecg.plot(ecg_filtered, color='#cc0000', linewidth=1)
            ax_ecg.set_title(f"ECG FILTERED (0.5-40 Hz) - {current_fs_str}")
            
            e_min, e_max = np.min(ecg_filtered), np.max(ecg_filtered)
            ax_ecg.set_ylim(e_min - (e_max-e_min)*0.1, e_max + (e_max-e_min)*0.1)
        except:
            ax_ecg.plot(ecg_data, color='#cc0000', alpha=0.3)
        ax_ecg.grid(True, alpha=0.2)

    # 4. Vẽ PPG + TÍNH BPM
    if len(raw_ppg) > 150:
        ax_ppg.clear()
        ppg_data = list(raw_ppg)
        try:
            ppg_filtered = butter_lowpass_filter(ppg_data, 5.0, FS, order=2)
            
            # Tính BPM trên 1000 mẫu cuối
            calc_window = ppg_filtered[-1000:]
            peaks, _ = find_peaks(calc_window, distance=int(FS * 0.5)) # Cách nhau ít nhất 0.5s
            
            if len(peaks) > 1:
                avg_dist_samples = np.mean(np.diff(peaks))
                bpm_val = (FS * 60) / avg_dist_samples
                ppg_bpm_str = f"BPM: {bpm_val:.1f}"
            
            ax_ppg.plot(ppg_filtered, color='#006600', linewidth=1.5)
            
            # Vẽ điểm đỉnh
            plot_offset = len(ppg_filtered) - len(calc_window)
            ax_ppg.plot(peaks + plot_offset, [calc_window[i] for i in peaks], "x", color='red')
            ax_ppg.set_title(f"PPG FILTERED - {ppg_bpm_str}")
            
            p_min, p_max = np.min(ppg_filtered), np.max(ppg_filtered)
            ax_ppg.set_ylim(p_min - 10, p_max + 10)
        except:
            ax_ppg.plot(ppg_data, color='#009900', alpha=0.3)
        ax_ppg.grid(True, alpha=0.2)

    # 5. Vẽ PCG (Âm thanh tim)
    if len(raw_pcg) > 150:
        ax_pcg.clear()
        pcg_data = list(raw_pcg)
        try:
            # PCG cần lọc dải thông rộng hơn (thường 20-150Hz)
            pcg_filtered = butter_bandpass_filter(pcg_data, 20.0, 150.0, FS, order=2)
            ax_pcg.plot(pcg_filtered, color='#0066cc', linewidth=0.8)
            ax_pcg.set_title("PCG FILTERED (20 - 150 Hz)")
            
            abs_max = np.max(np.abs(pcg_filtered))
            ax_pcg.set_ylim(-abs_max * 1.2, abs_max * 1.2)
        except:
            ax_pcg.plot(pcg_data, color='#0066cc', alpha=0.3)
        ax_pcg.grid(True, alpha=0.2)

# Tăng interval lên một chút (50-100ms) để CPU không bị quá tải khi xử lý lọc số
ani = FuncAnimation(fig, update, interval=50, cache_frame_data=False)

print(f"Đang hiển thị... Nhấn Ctrl+C để dừng.")
plt.show()

ser.close()