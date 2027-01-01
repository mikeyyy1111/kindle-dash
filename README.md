# Kindle Dash – Kindle Paperwhite 1 (EY21 / Serial B01B, FW 5.6.1.1, 758×1024)

## 1. Thử ngay qua Wi-Fi (KHÔNG cần cắm cáp, KHÔNG cần Jailbreak)
1. Trên máy tính: mở cổng tường lửa 8080 bằng PowerShell (**Run as Administrator**):
   ```powershell
   powershell -ExecutionPolicy Bypass -File C:\Users\ADMIN\.gemini\antigravity\scratch\kindle-dash\setup_windows.ps1
   ```
2. Trên Kindle (ở màn hình chính Home), bấm biểu tượng kính lúp **Search**, gõ lần lượt 3 lệnh (mỗi lệnh bấm Enter, màn hình không báo gì là bình thường):
   - `;debugOn`
   - `~ds` *(lệnh tắt khóa màn hình / screensaver)*
   - `;debugOff`
3. Trên Kindle: bấm nút Menu `≡` → **Experimental Browser** → nhập địa chỉ:
   ```
   http://192.168.36.100:8080/kindle
   ```
   - Chạm nhẹ vào ảnh 1 lần nếu muốn xoay chiều ngang 90° / 270° / 0°.
   - Trang sẽ tự làm mới mỗi 15 phút qua Wi-Fi.

## 2. Chế độ tràn viền 100% không thanh địa chỉ (Cần cắm cáp USB 1 lần để Jailbreak)
Máy của bạn là **Kindle Paperwhite 1 (PW1, Serial B01B)** chạy firmware **5.6.1.1** (bản cuối cùng của dòng này, không sợ Amazon tự cập nhật). Để jailbreak bản 5.6.1.1:
1. Bật **Airplane Mode** trên Kindle, cắm cáp USB vào máy tính.
2. Hạ firmware tạm xuống **5.4.4**: chép `update_kindle_5.4.4.bin` (của PW1) vào thư mục gốc Kindle, **không eject**, giữ nút nguồn Kindle ~20 giây cho máy tự khởi động lại và hạ cấp.
3. Chép gói **K5 JailBreak** vào Kindle → vào *Settings → Menu → Update Your Kindle* (hiện chữ `**** JAILBREAK ****` ở cuối màn hình là thành công).
4. Chép `update_kindle_5.6.1.1.bin` để nâng lại 5.6.1.1, sau đó cài ngay **JailBreak Hotfix**, **MRPI** và **KUAL (coplate/legacy)**.
5. Chép thư mục `kindle\extensions\kindle-dash` vào thư mục `extensions\` trên Kindle → rút cáp USB.
6. Mở **KUAL → Kindle Dash → Start dashboard**. Từ lúc này mọi thứ tự cập nhật 100% qua Wi-Fi mỗi 15 phút.

## 3. Tự cập nhật qua Wi-Fi kể cả khi TẮT máy tính (Chế độ Cloud 24/7)
- Đưa `server.py` lên một host miễn phí (Render.com / Fly.io / VPS) với biến môi trường `CLOUD_MODE=1` và `PUSH_TOKEN=<mật-khẩu-của-bạn>`.
- Lưu ý: Kindle 5.6.1.1 dùng chuẩn SSL cũ (2015), nên khi trỏ URL trên Kindle hãy dùng `http://` (ví dụ qua Cloudflare bật HTTP hoặc VPS HTTP).
- Trên máy tính Windows: chạy `pc_push.py` (đặt `CLOUD_URL=https://<domain>/api/pc`) để mỗi 3 phút đẩy `CPU/GPU/RAM/Net + Antigravity usage` lên Cloud.
- Khi bạn **tắt máy tính**, Cloud vẫn tự lấy giá **BTC, Vàng, VN-Index, Lịch kinh tế** mới nhất mỗi 15 phút cho Kindle qua Wi-Fi, còn mục Máy tính sẽ hiện *"Máy tính đang tắt / ngoại tuyến"*.
