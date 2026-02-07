import serial
import numpy as np
import pywt
import matplotlib.pyplot as plt
from collections import deque
import threading
import sys

# --- CẤU HÌNH ---
SERIAL_PORT = 'COM3'   # Thay bằng cổng COM thực tế của bạn
BAUD_RATE = 912600     # Phải khớp với ESP32
WINDOW_SIZE = 1024     # Gom đủ 1024 mẫu (~2 giây) mới lọc một lần

# --- CÁC HÀM LỌC DWT (GIỮ NGUYÊN) ---
def dwt_process_ecg(signal, wavelet='db4', level_denoise=4, level_baseline=8):
    """
    Kết hợp cả khử nhiễu và khử trôi đường nền trong 1 hàm
    """
    # 1. Khử nhiễu tần số cao (Soft Thresholding)
    coeffs = pywt.wavedec(signal, wavelet, level=level_denoise)
    sigma = np.median(np.abs(coeffs[-1])) / 0.6745
    threshold = sigma * np.sqrt(2 * np.log(len(signal)))
    
    new_coeffs = [coeffs[0]]
    for i in range(1, len(coeffs)):
        new_coeffs.append(pywt.threshold(coeffs[i], threshold, mode='soft'))
    
    denoised_signal = pywt.waverec(new_coeffs, wavelet)[:len(signal)]

    # 2. Khử trôi đường nền (Baseline Removal)
    # Phân tách sâu hơn để lấy xu hướng chậm
    coeffs_base = pywt.wavedec(denoised_signal, wavelet, level=level_baseline)
    coeffs_base[0] = np.zeros_like(coeffs_base[0]) # Xóa thành phần xấp xỉ
    
    clean_signal = pywt.waverec(coeffs_base, wavelet)[:len(signal)]
    
    return clean_signal

# --- BIẾN TOÀN CỤC ---
ecg_buffer = []               # Kho chứa dữ liệu thô tạm thời
plot_data = deque(maxlen=2000) # Kho chứa dữ liệu SẠCH để vẽ (Lưu 4-5 giây)

# --- LUỒNG ĐỌC SERIAL ---
def serial_reader():
    global ecg_buffer
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        print(f"--- Đã kết nối {SERIAL_PORT}. Đang đợi dữ liệu ECG... ---")
    except Exception as e:
        print(f"Lỗi mở cổng: {e}")
        sys.exit()

    while True:
        try:
            line = ser.readline().decode('utf-8', errors='ignore').strip()
            if not line: continue
            
            parts = line.split(',')
            
            # Chỉ xử lý nếu dòng bắt đầu bằng 'E' (ECG)
            # Các dòng 'P' (PPG) hay 'A' (Mic) sẽ bị bỏ qua ở đây
            if len(parts) == 3 and parts[0] == 'E':
                try:
                    val = float(parts[2])
                    ecg_buffer.append(val)

                    # Khi gom đủ 1 gói dữ liệu (WINDOW_SIZE)
                    if len(ecg_buffer) >= WINDOW_SIZE:
                        # 1. Chuyển thành numpy array
                        raw_chunk = np.array(ecg_buffer)
                        
                        # 2. Áp dụng bộ lọc DWT
                        clean_chunk = dwt_process_ecg(raw_chunk)
                        
                        # 3. Đẩy dữ liệu sạch vào hàng đợi vẽ
                        plot_data.extend(clean_chunk)
                        
                        # 4. Xóa buffer để gom gói mới
                        ecg_buffer = [] 
                        
                except ValueError:
                    continue
                    
        except Exception as e:
            print(f"Lỗi đọc: {e}")
            break

# --- VẼ ĐỒ THỊ ---
if __name__ == "__main__":
    # Chạy luồng đọc dữ liệu nền
    t = threading.Thread(target=serial_reader)
    t.daemon = True
    t.start()

    # Cấu hình đồ thị
    fig, ax = plt.subplots(figsize=(12, 6))
    line, = ax.plot([], [], 'r', linewidth=1.5, label='ECG (Filtered DWT)')
    
    ax.set_title(f"ECG Real-time DWT Filter (Window: {WINDOW_SIZE} samples)")
    ax.set_xlabel("Samples")
    ax.set_ylabel("Amplitude (ADC)")
    ax.grid(True, which='both', linestyle='--', alpha=0.7)
    ax.legend()

    def animate(i):
        if len(plot_data) > 0:
            data = list(plot_data)
            line.set_data(range(len(data)), data)
            
            # Tự động scale trục
            ax.set_xlim(0, len(data))
            curr_min = min(data)
            curr_max = max(data)
            margin = (curr_max - curr_min) * 0.1 # Thêm 10% lề trên dưới
            if margin == 0: margin = 100
            ax.set_ylim(curr_min - margin, curr_max + margin)
            
        return line,

    from matplotlib.animation import FuncAnimation
    # interval=100ms: Cập nhật đồ thị chậm lại một chút để đỡ tốn CPU
    ani = FuncAnimation(fig, animate, interval=100, blit=False)
    
    plt.show()