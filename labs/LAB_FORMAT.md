# Định dạng Bài Lab — CyberRange

## Quy trình tổng quan

```
Giảng viên soạn file .yml  →  Chạy import_lab.py  →  Sinh viên thấy lab trên web
```

---

## Cấu trúc file YAML

```yaml
# ── Bắt buộc ──────────────────────────────────────
title:       "Tên bài lab"
difficulty:  medium          # easy | medium | hard
category:    Reconnaissance  # xem danh mục bên dưới
flags:
  - description: "Mô tả flag"
    value: "FLAG{...}"
    points: 50

# ── Khuyến nghị ───────────────────────────────────
description:        "Mô tả ngắn hiển thị trên card"
objectives:         ["Mục tiêu 1", "Mục tiêu 2"]
hints:              ["Gợi ý 1", "Gợi ý 2"]
instructions:       "## Hướng dẫn Markdown..."
max_score:          100   # phải = tổng points của flags
time_limit_minutes: 60
order_index:        10    # thứ tự hiển thị
is_active:          true
```

---

## Quy tắc quan trọng

| Quy tắc | Chi tiết |
|---------|----------|
| **Tổng điểm** | `max_score` phải bằng tổng `points` của tất cả flags |
| **Flag format** | Nên dùng `FLAG{nội_dung_rõ_ràng}` để tránh nhầm lẫn |
| **Markdown** | `instructions` hỗ trợ `## Tiêu đề`, `` `code` ``, ` ```bash ``` ` |
| **Thứ tự** | `order_index` nhỏ hơn → hiển thị trước trong danh sách |
| **Ẩn lab** | `is_active: false` → sinh viên không thấy, giảng viên vẫn thấy |

---

## Danh mục hợp lệ (category)

| Category | Nội dung |
|----------|----------|
| `Reconnaissance` | Thu thập thông tin, OSINT |
| `Scanning & Enumeration` | Nmap, banner grabbing, port scan |
| `Exploitation` | Khai thác lỗ hổng, Metasploit |
| `Post-Exploitation` | Thu thập thông tin sau khi compromise |
| `Privilege Escalation` | Leo thang đặc quyền |
| `Password Cracking` | John, Hashcat, wordlist |
| `Network Analysis` | Wireshark, tcpdump |
| `Web Security` | SQLi, XSS, CSRF, LFI/RFI |
| `Forensics` | Phân tích file, memory dump |
| `Cryptography` | Mã hóa, hash, giải mã |

---

## Cách import lab

### Cách 1: Dùng script (khuyến nghị)

```bash
# Cài dependency (1 lần)
pip install pyyaml

# Import 1 lab
python import_lab.py labs/my_lab.yml

# Import cả thư mục labs/
python import_lab.py labs/

# Cập nhật lab đã có (id = 3)
python import_lab.py labs/my_lab.yml --update 3

# Import lên server khác
python import_lab.py labs/my_lab.yml --server http://192.168.1.50:8000

# Tùy chỉnh tài khoản
python import_lab.py labs/my_lab.yml --user gv01 --password gv123
```

### Cách 2: Giao diện web (Instructor Panel)

Truy cập `http://localhost:8000/instructor.html` → **Bài Lab** → **Tạo Lab mới**

### Cách 3: API trực tiếp

```bash
# Lấy token
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Tạo lab
curl -X POST http://localhost:8000/api/labs \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d @my_lab.json
```

---

## Ví dụ nhanh (copy & paste)

```yaml
title: "Bài thực hành: Nmap Scanning"
description: "Quét mạng cơ bản với Nmap"
difficulty: easy
category: Scanning & Enumeration
max_score: 60
time_limit_minutes: 30
order_index: 1
is_active: true

objectives:
  - "Thực hiện TCP port scan"
  - "Phát hiện phiên bản dịch vụ"

hints:
  - "Thử: nmap -sV localhost"

instructions: |
  ## Hướng dẫn

  Quét port localhost và tìm flag:

  ```bash
  nmap -sV localhost
  echo FLAG{nmap_scan_done}
  ```

flags:
  - description: "Hoàn thành quét port"
    value: "FLAG{nmap_scan_done}"
    points: 60
```

---

## Cấu trúc thư mục labs/

```
cyberrange/
├── labs/
│   ├── LAB_FORMAT.md          ← file này
│   ├── template.yml           ← template trống để sao chép
│   ├── example_web_sqli.yml   ← ví dụ đầy đủ
│   ├── lab_01_nmap.yml        ← lab của bạn
│   ├── lab_02_metasploit.yml
│   └── ...
└── import_lab.py              ← script import
```
