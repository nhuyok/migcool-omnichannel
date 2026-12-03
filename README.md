# Migcool Omnichannel — Hệ thống Chăm sóc Khách hàng Đa kênh Tích hợp AI

**Migcool Omnichannel** là hệ thống quản lý hội thoại và phiếu hỗ trợ khách hàng đa kênh được xây dựng cho thương hiệu thời trang **Migcool**, vận hành trực tuyến tại `https://migcool.duckdns.org`.

---

## Tính năng cốt lõi

1. **Hợp nhất hội thoại đa kênh hai chiều:** Tiếp nhận và phản hồi trực tiếp tin nhắn từ **Facebook Messenger**, **Instagram**, **Shopee** (qua đối tác chính thức Pancake) và **Telegram** trên một màn hình tập trung.
2. **Trợ lý AI Google Gemini:** Tự động nhận diện ý định (*Khiếu nại*, *Tư vấn*, *Tra cứu đơn*), đánh giá cảm xúc phiên chỉ từ tin nhắn của khách hàng, tóm tắt tiêu đề phiếu hỗ trợ và gợi ý 3 câu trả lời phù hợp ngữ cảnh.
3. **Bảng điều khiển lọc chéo trực quan:** Theo dõi lưu lượng tin nhắn, tỷ lệ theo kênh, khung giờ cao điểm, diễn biến cảm xúc khách hàng và thời gian phản hồi trung bình (SLA); hỗ trợ chuyển đổi chế độ **Sáng / Tối**.
4. **Hồ sơ khách hàng 360° & quản lý phiếu yêu cầu:** Liên kết định danh khách hàng đa kênh, tìm kiếm trực tiếp và chuyển nhanh tới đúng cuộc hội thoại.
5. **Phân quyền theo vai trò (RBAC):** Tách biệt quyền giữa **Quản trị viên** và **Nhân viên CSKH** đồng bộ từ giao diện đến tầng máy chủ API.

---

## Kiến trúc công nghệ

| Thành phần | Công nghệ sử dụng |
| :--- | :--- |
| **Backend API** | Python, Django, Django REST Framework, Gunicorn |
| **Frontend SPA** | React 19, Vite 8, Chart.js, Lucide Icons |
| **Trí tuệ nhân tạo** | Google Gemini API + bộ phân tích quán tính cảm xúc |
| **Tích hợp kênh** | Meta Webhooks (Facebook & Instagram), Telegram Bot API, Pancake Public API v2 (Shopee) |
| **Cơ sở dữ liệu** | SQLite (hỗ trợ mở rộng PostgreSQL) |
| **Hạ tầng vận hành** | Ubuntu 24.04 VPS, Nginx, Let's Encrypt HTTPS, `systemd` |

---

## Cấu trúc thư mục

```text
migcool-omnichannel/
├── manage.py
├── requirements.txt
├── migcool_api/            # Cấu hình lõi Django (settings, urls, wsgi, asgi)
├── tickets/                # Nghiệp vụ đa kênh, phiếu hỗ trợ, khách hàng, dịch vụ AI & webhook
│   ├── management/commands/# Tiến trình chạy nền (Telegram, Shopee Pancake, dọn dữ liệu)
│   └── services/           # Module kết nối Facebook, Instagram, Pancake/Shopee, Gemini AI
├── users/                  # Xác thực Token & phân quyền Quản trị viên / Nhân viên CSKH
├── migcool-frontend/       # Giao diện React + Vite cho nhân viên & quản trị viên
└── deploy/                 # Kịch bản cài đặt và cập nhật tự động lên VPS
```

---

## Hướng dẫn chạy cục bộ

### 1. Khởi chạy Backend (Django)
```powershell
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```
*API Base URL:* `http://127.0.0.1:8000/api/`

### 2. Khởi chạy Frontend (React + Vite)
```powershell
cd migcool-frontend
npm install
npm run dev
```
*Frontend URL:* `http://127.0.0.1:5173`

### 3. Đẩy bản cập nhật lên VPS
```powershell
powershell -ExecutionPolicy Bypass -File .\deploy\push_to_vps.ps1
```
