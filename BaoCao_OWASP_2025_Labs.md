# Báo cáo CyberRange — OWASP Top 10 (2025)

**Học viên:** sv001 (Trần Thị An)
**Hệ thống:** TBD University CyberRange v1.0 — http://localhost:8000
**Phạm vi:** 10 lab OWASP (lab 6–15). Kết quả: **10/10 hoàn thành, 20/20 flags, 1000/1000 điểm.**

> Mỗi lab theo quy trình: chạy demo có lỗi để xác nhận bug → lấy flag → áp dụng bản fix.

---

## A01 — Broken Access Control (IDOR)

**Lỗi:** API tra cứu invoice chỉ theo `invoice_id`, không kiểm tra chủ sở hữu → user `bob` đọc được invoice của `alice`.

**Mã lỗi:**
```python
def get_invoice(invoice_id):
    return invoices.get(invoice_id)   # thiếu owner check
```

**Fix (deny-by-default + owner check):**
```python
def get_invoice_safe(invoice_id, current_user):
    inv = invoices.get(invoice_id)
    if not inv or inv["owner"] != current_user:
        return "403 Forbidden"
    return inv
```

**Flags:** `FLAG{a01_idor_read_foreign_invoice}`, `FLAG{a01_owner_check_required}`
**Nguyên tắc:** kiểm tra quyền per-object phía server, test authorization theo từng tài nguyên.

---

## A02 — Security Misconfiguration (Debug & Secret Exposure)

**Lỗi:** Deploy kèm `.env` (DEBUG=true, ADMIN_TOKEN) và file backup `config.php.bak` chứa mật khẩu DB → lộ secret.

**Fix / Hardening:**
- Tắt debug ở production.
- Không deploy `.env`, file backup, sample config (loại trừ qua `.gitignore`/build).
- Chặn directory listing.
- Đưa secret vào secret manager (Vault, AWS Secrets Manager…).
- Baseline cấu hình và quét định kỳ.

**Flags:** `FLAG{a02_debug_secret_exposed}`, `FLAG{a02_backup_file_discovered}`

---

## A03 — Software Supply Chain Failures (Dependency Tampering)

**Lỗi:** Package nội bộ `internal-auth-helper` có (1) checksum không khớp `expected.sha256` và (2) script `postinstall` độc hại ghi token ra file.

**Mã lỗi:**
```json
"scripts": { "postinstall": "echo FLAG{...} > /tmp/leaked_token" }
```

**Fix:** lockfile + pin version, verify checksum/signature trước khi cài, dependency review trong CI, chặn lifecycle script không cần thiet (`npm ci --ignore-scripts`).

**Flags:** `FLAG{a03_checksum_mismatch_detected}`, `FLAG{a03_malicious_postinstall_found}`

---

## A04 — Cryptographic Failures (Weak Hash & Secret Storage)

**Lỗi:** Password lưu bằng **MD5 không salt** (crack `admin123` từ wordlist) và API key lưu plaintext trong backup.

**Fix:**
- Hash mật khẩu bằng **Argon2 / bcrypt / scrypt** với salt riêng mỗi user.
- Không lưu secret trong backup/log; bật TLS; quản lý khóa qua secret manager.

**Flags:** `FLAG{a04_md5_password_cracked}`, `FLAG{a04_plaintext_secret_storage}`

---

## A05 — Injection (SQLi & Command Injection)

**Lỗi:** (1) Query SQL nối chuỗi → `' OR '1'='1` bypass; (2) `os.system("ping -c 1 " + host)` với input người dùng → command injection.

**Fix:**
```python
# SQL: parameterized query
db.execute("SELECT flag FROM users WHERE username=? AND password=?", (user, pw))

# Command: argv list, không shell
subprocess.run(["ping", "-c", "1", host], shell=False)  # + allowlist/validate host
```

**Flags:** `FLAG{a05_sqli_bypass_success}`, `FLAG{a05_command_injection_success}`

---

## A06 — Insecure Design (Missing Rate Limit)

**Lỗi thiết kế:** OTP reset chỉ 3 chữ số, cho thử vô hạn → brute-force 000–999. Code chạy "đúng" nhưng thiết kế không an toàn.

**Fix (design controls):** OTP ≥ 6 chữ số, short expiry, rate limit, account lockout, alerting, risk-based auth. Đưa threat modeling vào giai đoạn design; test abuse case + business logic.

**Flags:** `FLAG{a06_otp_bruteforce_no_rate_limit}`, `FLAG{a06_secure_design_controls_defined}`

---

## A07 — Authentication Failures (JWT None & Weak Session)

**Lỗi:** (1) JWT `alg: none` (không chữ ký) vẫn được chấp nhận; (2) session ID tuần tự (`SID-1000/1001/1002`) → đoán được.

**Fix:** bắt buộc verify signature + issuer/audience/expiry, từ chối `alg=none`; session ID random đủ entropy (CSPRNG); thêm MFA và rate limit login.

**Flags:** `FLAG{a07_jwt_none_accepted}`, `FLAG{a07_predictable_session_id}`

---

## A08 — Software/Data Integrity Failures (Unsafe Deserialization)

**Lỗi:** `pickle.loads()` trên dữ liệu không tin cậy → RCE qua `__reduce__`.

**Mã lỗi:**
```python
pickle.loads(base64.b64decode(payload))  # input từ client → RCE
```

**Fix:** không deserialize format nguy hiểm từ client; dùng JSON + schema validation; ký HMAC/signature cho data cần tin tưởng; tách trust boundary.

**Flags:** `FLAG{a08_pickle_rce_triggered}`, `FLAG{a08_signed_safe_format_required}`

---

## A09 — Security Logging & Alerting Failures

**Lỗi:** 5 lần `LOGIN_FAIL` cùng IP rồi `LOGIN_OK` mà không có cảnh báo; log thiếu `request_id`, `user_agent`, không có alert destination.

**Fix (rule alert):**
```python
if Counter(fail_ips)[ip] >= 5:   # ngưỡng theo IP/thời gian
    alert("brute force", ip)
```
Log đầy đủ sự kiện auth, bảo vệ log khỏi sửa/xóa, đặt ngưỡng alert + pipeline xử lý.

**Flags:** `FLAG{a09_bruteforce_alert_created}`, `FLAG{a09_missing_alerting_pipeline}`

---

## A10 — Mishandling of Exceptional Conditions

**Lỗi:** (1) authz **fail-open** — khi service lỗi thì `return True`; (2) error leakage — stack trace lộ `DB_URL` chứa secret.

**Mã lỗi:**
```python
except Exception:
    return True   # fail open → guest can delete
```

**Fix:** **fail-closed** cho auth/payment/state-changing (deny khi lỗi); trả client lỗi generic (500), log chi tiết nội bộ và được bảo vệ.

**Flags:** `FLAG{a10_fail_open_authorization}`, `FLAG{a10_stacktrace_secret_leak}`

---

## Tổng kết

| Lab | Chủ đề | Điểm | Flags |
|-----|--------|------|-------|
| A01 | Broken Access Control | 100 | 2/2 |
| A02 | Security Misconfiguration | 100 | 2/2 |
| A03 | Supply Chain Failures | 100 | 2/2 |
| A04 | Cryptographic Failures | 100 | 2/2 |
| A05 | Injection | 100 | 2/2 |
| A06 | Insecure Design | 100 | 2/2 |
| A07 | Authentication Failures | 100 | 2/2 |
| A08 | Unsafe Deserialization | 100 | 2/2 |
| A09 | Logging & Alerting | 100 | 2/2 |
| A10 | Exceptional Conditions | 100 | 2/2 |
| **Tổng** | | **1000** | **20/20** |

**Lưu ý:** 5 lab còn lại trên hệ thống (Nmap, Wireshark, Metasploit, John the Ripper, Post-Exploitation) là bài pentest dùng công cụ/đích mạng, không thuộc nhóm "sửa lỗi lập trình" nên không nằm trong báo cáo này.
