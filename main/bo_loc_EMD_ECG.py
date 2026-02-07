import serial
import numpy as np
import matplotlib.pyplot as plt
from collections import deque
import threading
import sys
from PyEMD import EMD  # Thư viện EMD
from matplotlib.animation import FuncAnimation

# --- CẤU HÌNH ---
SERIAL_PORT = 'COM3'    # Thay bằng cổng COM của bạn
BAUD_RATE = 912600      # Khớp với ESP32
WINDOW_SIZE = 512       # GIẢM XUỐNG 512 (thay vì 1024) để EMD chạy nhanh hơn

# --- HÀM XỬ LÝ EMD ---
def emd_process_ecg(signal):
    """
    Lọc ECG bằng EMD:
    1. Tách tín hiệu thành các IMF.
    2. Loại bỏ IMF đầu (nhiễu tần số cao).
    3. Loại bỏ IMF cuối/Residue (trôi đường nền).
    4. Cộng các IMF ở giữa lại -> Tín hiệu sạch.
    """
    # Khởi tạo bộ phân tách EMD
    emd = EMD()
    
    # Thực hiện phân tách (Decomposition)
    # Trả về mảng imfs có kích thước [Số lượng IMF, Độ dài tín hiệu]
    imfs = emd.emd(signal)
    num_imfs = imfs.shape[0]

    # --- CHIẾN LƯỢC LỌC ---
    # Nếu tín hiệu quá đơn giản (ít IMF), trả về nguyên gốc để tránh lỗi
    if num_imfs < 3:
        return signal

    # 1. Loại bỏ Nhiễu cao tần (Noise): Thường nằm ở IMF 0 (IMF đầu tiên)
    # -> Ta sẽ bắt đầu lấy từ IMF 1
    start_index = 1 

    # 2. Loại bỏ Trôi đường nền (Baseline): Thường nằm ở IMF cuối cùng và Residue
    # -> Ta sẽ bỏ qua 1 hoặc 2 IMF cuối cùng
    end_index = num_imfs - 1 
    
    # Cộng gộp các IMF sạch (Reconstruction)
    # Axis=0 nghĩa là cộng dọc theo chiều các IMF
    clean_signal = np.sum(imfs[start_index:end_index], axis=0)
    
    return clean_signal

# --- BIẾN TOÀN CỤC ---
ecg_buffer = []               
plot_data = deque(maxlen=2000) 

# --- LUỒNG ĐỌC SERIAL ---
def serial_reader():
    global ecg_buffer
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        print(f"--- Đã kết nối {SERIAL_PORT}. Đang chạy EMD (sẽ chậm hơn DWT)... ---")
    except Exception as e:
        print(f"Lỗi mở cổng: {e}")
        sys.exit()

    while True:
        try:
            line = ser.readline().decode('utf-8', errors='ignore').strip()
            if not line: continue
            
            parts = line.split(',')
            
            # Chỉ bắt gói tin 'E'
            if len(parts) == 3 and parts[0] == 'E':
                try:
                    val = float(parts[2])
                    ecg_buffer.append(val)

                    # Khi đủ gói dữ liệu
                    if len(ecg_buffer) >= WINDOW_SIZE:
                        raw_chunk = np.array(ecg_buffer)
                        
                        # --- GỌI HÀM EMD ---
                        # In ra console để bạn thấy nó đang chạy (vì nó chậm)
                        print(".", end="", flush=True) 
                        clean_chunk = emd_process_ecg(raw_chunk)
                        
                        plot_data.extend(clean_chunk)
                        ecg_buffer = [] # Xóa buffer
                        
                except ValueError:
                    continue
        except Exception as e:
            print(f"Lỗi: {e}")
            break

# --- VẼ ĐỒ THỊ ---
if __name__ == "__main__":
    t = threading.Thread(target=serial_reader)
    t.daemon = True
    t.start()

    fig, ax = plt.subplots(figsize=(12, 6))
    line, = ax.plot([], [], 'b', linewidth=1.5, label='ECG (EMD Filtered)')
    
    ax.set_title(f"ECG Filtered by Empirical Mode Decomposition (Window: {WINDOW_SIZE})")
    ax.set_xlabel("Samples")
    ax.set_ylabel("Amplitude")
    ax.grid(True, linestyle='--', alpha=0.6)
    ax.legend()

    def animate(i):
        if len(plot_data) > 0:
            data = list(plot_data)
            line.set_data(range(len(data)), data)
            
            ax.set_xlim(0, len(data))
            curr_min = min(data)
            curr_max = max(data)
            margin = (curr_max - curr_min) * 0.1
            if margin == 0: margin = 100
            ax.set_ylim(curr_min - margin, curr_max + margin)
        return line,

    # Interval cao hơn (200ms) để nhường CPU cho EMD tính toán
    ani = FuncAnimation(fig, animate, interval=200, blit=False)
    plt.show()