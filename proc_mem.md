# proc_mem.md — Nhật ký tiến độ CyberRange

> Mục đích: ghi lại trạng thái công việc để phiên sau tiếp tục từ đây.
> Cập nhật lần cuối: 2026-06-01. Tài khoản test: sv001 / sv123. App: http://localhost:8000

---

## 0. TRẠNG THÁI HIỆN TẠI (bắt đầu phiên sau từ đây)
- Hệ thống đang chạy 30 lab: 5 pentest (id 1-5) + 10 OWASP (6-15) + 10 Blue Team (16-25) + 5 NTU mở rộng (id 26-30).
- (2026-06-02) Đã nghiên cứu folder "23 NTU Lecture S2" (thao trường pentest đa máy: Kali 10.0.2.4 / Win7 .7 MS17-010 / DBA PC Win8 .6 / DB CentOS .5 MariaDB / CyberAegis). Build 5 lab EX1-EX5 bám chuỗi tấn công, import live OK (id 26-30, không trùng), verify EX2 end-to-end 100/100. File: labs/ntu_advanced_tracks/*.yml, đã nối seed.
- Đã làm xong: 10 lab OWASP full điểm; test 5 lab pentest; build+import+verify 10 lab Blue Team mới.
- Đã sửa trong repo (chưa nhất thiết áp vào DB đang chạy): hướng dẫn lab 1/2/3/4 trong seed_data.py, Dockerfile (+openssl), seed nạp blue_team_tracks.
- Việc nên làm tiếp: xem Mục 3 (CÒN TỒN ĐỌNG). Ưu tiên: (a) áp patch chống rò rỉ PTY vào backend/main.py; (b) reset DB để áp hướng dẫn lab 1-4 đã sửa.
- File tham chiếu: FLAGS_answer_key.txt (52 flag), BaoCao_OWASP_2025_Labs.md, labs/blue_team_tracks/*.yml.

---

## 1. Bối cảnh hệ thống

- App = 1 container Docker (`docker-compose.yml`), uvicorn (FastAPI) phục vụ cả frontend + WebSocket terminal trên cổng 8000.
- Backend: `backend/main.py` (1002 dòng) — JWT auth, SQLite, WS terminal (PTY).
- Seed: `seed_data.py` tạo user + 5 lab pentest, rồi gọi `import_yaml_lab_bank("labs/owasp_top10_2025")` nạp 10 lab OWASP.
- Tổng 15 lab. Flag chấm điểm lưu trong DB (bảng lab_flags).

## 2. Đã hoàn thành

### 2.1 Làm 10 lab OWASP (lab 6-15)
- Hoàn thành 100% cả 10 lab, 20/20 flag, 1000/1000 điểm (tài khoản sv001).
- Báo cáo lỗi + cách fix: `BaoCao_OWASP_2025_Labs.md`.

### 2.2 Phát hiện & xử lý lỗi terminal toàn cục
- Triệu chứng: terminal kẹt "Đang kết nối terminal...", WS đóng (1006), xảy ra cho MỌI lab.
- Nguyên nhân gốc (code): `terminal_ws` trong `backend/main.py` rò rỉ PTY/bash — khi WS ngắt chỉ `read_task.cancel()`, KHÔNG kill bash con, KHÔNG close master_fd, KHÔNG xóa khỏi `active_terminals`. Sau nhiều lần mở/chuyển lab → cạn fd/process → hỏng toàn cục.
- Khắc phục tạm: `docker compose restart cyberrange` (đã làm, terminal sống lại).
- Đề xuất fix vĩnh viễn (CHƯA áp vào main.py): thêm `_kill_session(attempt_id)` (close fd + SIGKILL + waitpid) gọi trong khối `finally` của `terminal_ws`; cân nhắc giới hạn số terminal đồng thời và tránh double-reader khi reconnect.

### 2.3 Test 5 lab pentest (lab 1-5) sau restart
| Lab | Terminal | Công cụ | Chấm điểm | Trạng thái |
|-----|----------|---------|-----------|-----------|
| 1 Nmap | OK | nmap 7.95 OK | OK | 60/60 hoàn thành |
| 2 tcpdump | OK | tcpdump+curl OK | OK | 80/80 hoàn thành |
| 3 Metasploit | OK | msfconsole CHƯA cài | - | chưa hoàn thành được |
| 4 John | OK | john core thiếu raw-md5 | OK | 80/80 (bước crack lỗi) |
| 5 Post-Exploit | OK | lệnh hệ thống OK | OK | 120/120 hoàn thành |

### 2.4 Đã sửa nội dung (trong repo)
- `seed_data.py`:
  - Lab 1: bước "Lấy flag" giờ echo đúng `FLAG{nmap_recon_basic}` + `FLAG{service_enumeration_done}` (bỏ flag động sai `$(hostname)`).
  - Lab 2: echo đúng `FLAG{packet_analysis_skill}` + `FLAG{tcp_handshake_understood}` (bỏ `$(date)`).
  - Lab 3: bổ sung echo cả 3 flag + ghi chú cần INSTALL_METASPLOIT=1.
  - Lab 4: đổi demo sang md5crypt (`openssl passwd -1`) mà john core hỗ trợ; thêm echo flag 2; ghi chú raw-md5 cần bản jumbo.
- `Dockerfile`: thêm `openssl` vào apt install (phục vụ md5crypt lab 4).

### 2.5 File bàn giao
- `BaoCao_OWASP_2025_Labs.md` — báo cáo 10 bug OWASP + fix.
- `FLAGS_answer_key.txt` — đáp án toàn bộ 15 lab (32 flag).
- `proc_mem.md` — file này.

## 2.6 Xây dựng & import 10 lab Blue Team mới (từ 5 tài liệu Tập 1-5)
- Nguồn: 5 docx (OSINT/SOC/DFIR, AD/SOC, DFIR/Malware, Cloud/AI, ICS/OT) — 50 lab phòng thủ.
- Chọn 2 lab/tập (10 lab), chuyển thể sang mô hình terminal+flag: mỗi lab tự sinh dataset vào /tmp rồi phân tích bằng grep/awk/python, 2 flag/lab.
- File: `labs/blue_team_tracks/bt01..bt10.yml` (đã validate YAML, điểm khớp).
- Đã nối vào seed: thêm `import_yaml_lab_bank("labs/blue_team_tracks")` trong seed_data.py.
- Import live qua API instructor (admin) trong browser → 10 lab tạo OK (id 16-25).
  - LƯU Ý: lần đầu bị tạo trùng 1 bộ (id 26-35) do retry; đã DELETE 26-35. Hiện 25 lab tổng, 10 BT duy nhất.
- Verify: logic 3 lab (BT01/04/09) chạy ra flag đúng trong sandbox; end-to-end BT01 (lab id 16) trên UI đạt 100/100, 2 flag được chấp nhận.
- Flag mới: xem FLAGS_answer_key.txt mục Blue Team (bt01..bt10, 20 flag).

## 3. CÒN TỒN ĐỌNG (việc cho phiên sau)

1. **Áp seed mới vào DB.** `create_lab()` BỎ QUA lab đã tồn tại → chạy lại `seed_data.py` KHÔNG cập nhật instructions cũ. Cần một trong hai:
   - Reset DB: `docker compose down -v` (xóa volume db_data) rồi `up -d --build`; HOẶC
   - Viết script UPDATE cột `instructions` cho lab 1-4 trên DB hiện có.
2. **Áp fix rò rỉ PTY** vào `backend/main.py` (mục 2.2) — hiện mới đề xuất, chưa sửa code.
3. **Lab 3 Metasploit**: build với `INSTALL_METASPLOIT=1 docker compose up -d --build` (nặng) nếu muốn msfconsole chạy thật.
4. **Lab 4 John**: nếu muốn giữ bài raw-md5 đúng nguyên bản, cài `john` bản jumbo thay vì core; nếu không, demo md5crypt mới đã chạy được.
5. **Verify lại** lab 1-4 sau khi reset DB: làm theo hướng dẫn mới và xác nhận flag khớp.

## 4. Lệnh hữu ích
```bash
docker compose restart cyberrange          # khởi động lại nhanh
docker compose down -v && docker compose up -d --build   # reset DB + rebuild
INSTALL_METASPLOIT=1 docker compose up -d --build        # kèm Metasploit
docker logs cyberrange --tail 50           # xem log seed/khởi động
```
