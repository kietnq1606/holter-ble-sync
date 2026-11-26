# HolterSync

Ứng dụng Desktop tải dữ liệu `.bin` và đổi tên thiết bị Holter ECG qua BLE.

> **Firmware của dự án:** https://github.com/kietnq1606/dual-node-holter-fw

## 1. Cài đặt môi trường

Yêu cầu Python 3.8 trở lên. Cài đặt các thư viện cần thiết:

```powershell
pip install -r requirements.txt
```

## 2. Cấu hình file `.env`

Tạo file `.env` trong thư mục gốc của dự án với nội dung:

```env
BT_UUID_NUS_VAL=<your-nus-service-uuid>
BT_UUID_NUS_TX_VAL=<your-nus-tx-notify-uuid>
BT_UUID_NUS_RX_VAL=<your-nus-rx-write-uuid>
CMD_READ_STORAGE=<read-storage-opcode>
CMD_RENAME_DEVICE=<rename-device-opcode>
CMD_ACK=<ack-opcode>
CMD_NACK=<nack-opcode>
```

## 3. Chạy ứng dụng

```powershell
# Chạy giao diện chính
python main.py

# Chạy chế độ tải thử (không gửi END ACK xóa Flash trên thiết bị)
python main.py --keep-flash

# Chạy tự kiểm tra protocol offline
python main.py --self-test
```
