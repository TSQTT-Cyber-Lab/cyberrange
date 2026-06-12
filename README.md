# CyberRange — Hệ thống Thực hành An toàn thông tin

Web-based platform cho sinh viên thực hành an ninh mạng, lấy ý tưởng từ Armitage/Metasploit GUI.

---

## Tính năng

| Đối tượng | Chức năng |
|-----------|-----------|
| **Sinh viên** | Đăng nhập, xem danh sách lab, làm bài, submit flag, xem điểm & tiến trình |
| **Giảng viên** | Tạo/sửa/xóa lab, thêm tài khoản, xem **nhật ký tiến trình** từng sinh viên, **chấm điểm + nhận xét**, thống kê biểu đồ |
| **Hệ thống** | Terminal web (Xterm.js), đếm giờ, flag-based scoring, dashboard, **ghi log sự kiện làm bài vào DB** |

---

## Ngân hàng bài lab

| Bộ lab | Số bài | Chủ đề |
|--------|--------|--------|
| Cơ bản | 5 | Recon, Nmap, Wireshark, Metasploit, John, Post-exploit |
| OWASP Top 10 (2025) | 10 | Lỗ hổng web theo OWASP 2025 |
| Blue Team | 10 | Phòng thủ, forensics, threat hunting |
| NTU Advanced | 5 | Pivoting, MS17-010, hardening |
| **CTF Master Track (mới)** | **20** | Crypto, Web, Reverse, Pwn — phỏng theo kho `F12FLASH/CTF`, dạng self-contained chạy ngay trong terminal |

Hướng dẫn chi tiết từng bài CTF: xem `HuongDan_CTF_Master.md`.

## Theo dõi & đánh giá (mới)

Mọi sự kiện làm bài được ghi vào DB (`progress_events`): bắt đầu, nộp flag đúng/sai, xem gợi ý, hoàn thành, hết giờ. Giảng viên mở **Sinh viên → chi tiết lượt làm** để xem dòng thời gian (timeline) và nhập **điểm (0–100) + nhận xét** (`evaluations`).

---

## Khởi chạy nhanh (Docker — bắt buộc cho lab đầy đủ)

**Yêu cầu:** Docker Desktop (khuyến nghị) hoặc Docker Engine + Compose plugin

> Nếu PowerShell báo lỗi `docker-compose : The term 'docker-compose' is not recognized...`, hãy cài Docker Desktop và mở lại terminal. Trên Windows, lệnh hiện tại là `docker compose` (không cần `docker-compose` cũ).

```bash
# 1. Clone / copy thư mục cyberrange về máy
cd cyberrange

# 2. Build & start. Container tự seed dữ liệu mẫu khi khởi động
docker compose up -d --build

# 3. Truy cập
# http://localhost:8000
```

Trên Windows có thể chạy trực tiếp:

```bat
start.bat
```

**Dừng hệ thống:**
```bash
docker compose down
```

**Xem logs:**
```bash
docker compose logs -f
```

**Nếu Docker Desktop không khởi động được trên Windows:**
```powershell
wsl --status
wsl --update
optionalfeatures.exe
```

Bật các Windows features sau rồi restart máy:
- Windows Subsystem for Linux
- Virtual Machine Platform

---

## Chạy trực tiếp không Docker

Chỉ dùng để debug web/API. Không phù hợp để làm lab đầy đủ trên Windows vì terminal sẽ chạy Windows shell và nhiều lệnh Linux trong bài lab sẽ không tồn tại.

**Yêu cầu:** Python 3.10+, Linux/macOS nếu muốn terminal gần giống môi trường lab.

```bash
cd cyberrange

# Cài dependencies
pip install -r backend/requirements.txt

# Chạy backend
python backend/main.py

# (Optional) Seed dữ liệu mẫu
python seed_data.py

# Truy cập: http://localhost:8000
```

---

## Tài khoản mặc định

| Username | Password | Vai trò |
|----------|----------|---------|
| `admin`  | `admin123` | Giảng viên |
| `sv001`  | `sv123` | Sinh viên (sau khi seed) |
| `demo`   | `demo` | Sinh viên demo |

> **Lưu ý bảo mật:** Đổi `SECRET_KEY` trong `docker-compose.yml` trước khi triển khai production.

---

## Cấu trúc project

```
cyberrange/
├── backend/
│   ├── main.py           # FastAPI app (auth, API, WebSocket terminal)
│   └── requirements.txt
├── frontend/
│   ├── index.html        # Trang đăng nhập
│   ├── student.html      # Dashboard sinh viên
│   ├── lab.html          # Không gian làm bài (terminal + flags)
│   └── instructor.html   # Bảng điều khiển giảng viên
├── seed_data.py          # Script tạo dữ liệu mẫu
├── Dockerfile
├── docker-compose.yml
└── README.md
```

---

## Quản lý bài Lab

Giảng viên truy cập `/instructor.html` → tab **Bài Lab** → **Tạo Lab mới**.

Các trường quan trọng:
- **Tiêu đề, mô tả** — hiển thị trên card
- **Độ khó** — easy / medium / hard (có thể đổi sau)
- **Danh mục** — Reconnaissance, Exploitation, Post-Exploitation...
- **Hướng dẫn** — Markdown: `## Tiêu đề`, `` `code` ``, ` ```bash ``` `
- **Flags** — danh sách đáp án, mỗi flag có điểm riêng
- **Kích hoạt/Ẩn** — ẩn lab để không cho sinh viên thấy

---

## Thêm bài Lab qua API

```bash
curl -X POST http://localhost:8000/api/labs \
  -H "Authorization: Bearer <instructor_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Bài Lab Mới",
    "difficulty": "medium",
    "category": "Web Security",
    "max_score": 100,
    "time_limit_minutes": 60,
    "objectives": ["Mục tiêu 1", "Mục tiêu 2"],
    "hints": ["Gợi ý 1"],
    "instructions": "## Hướng dẫn\n\nNội dung markdown...",
    "flags": [
      {"description": "Flag 1", "flag_value": "FLAG{example}", "points": 50}
    ]
  }'
```

---

## Tích hợp Metasploit (tùy chọn)

Terminal WebSocket kết nối trực tiếp đến bash shell bên trong container. Nếu image có Metasploit, sinh viên có thể gõ trực tiếp:

```bash
msfconsole
```

Mặc định Metasploit **không được cài** vì build rất nặng và tải nhiều gói. Bật khi build Docker:

PowerShell:
```powershell
$env:INSTALL_METASPLOIT="1"
docker compose up -d --build
```

CMD:
```bat
set INSTALL_METASPLOIT=1
docker compose up -d --build
```

Kiểm tra trong container:
```bash
docker compose exec cyberrange msfconsole -v
```

Nếu muốn API integration sau này, có thể chạy `msfrpcd` trong container và thêm endpoint backend riêng để gọi RPC.

---

## API Reference

| Method | Endpoint | Auth | Mô tả |
|--------|----------|------|-------|
| POST | `/api/auth/login` | – | Đăng nhập |
| GET | `/api/auth/me` | ✓ | Thông tin user hiện tại |
| POST | `/api/auth/register` | Instructor | Tạo tài khoản |
| GET | `/api/labs` | ✓ | Danh sách lab |
| POST | `/api/labs` | Instructor | Tạo lab mới |
| PUT | `/api/labs/{id}` | Instructor | Cập nhật lab |
| DELETE | `/api/labs/{id}` | Instructor | Xóa lab |
| POST | `/api/labs/{id}/attempt` | Student | Bắt đầu/tiếp tục lab |
| POST | `/api/attempts/{id}/submit-flag` | Student | Nộp flag |
| GET | `/api/instructor/students` | Instructor | Danh sách sinh viên |
| WS | `/ws/terminal/{attempt_id}?token=` | ✓ | WebSocket terminal |

---

## Tech Stack

- **Backend:** FastAPI + SQLAlchemy + SQLite + JWT (python-jose)
- **Frontend:** Bootstrap 5 + Font Awesome + Xterm.js + Chart.js (CDN, không cần build)
- **Terminal:** WebSocket → PTY (Linux pty module)
- **Deploy:** Docker Compose single-service
