"""
Seed mẫu: tạo tài khoản demo + 5 bài lab mẫu
Chạy: python seed_data.py
"""
import sys, os, json
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

# Đặt DATABASE_URL trước khi import main
if "DATABASE_URL" not in os.environ:
    db_dir = os.path.join(os.path.dirname(__file__), 'data')
    os.makedirs(db_dir, exist_ok=True)
    os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(db_dir, 'cyberrange.db')}"

from main import SessionLocal, User, Lab, LabFlag, hash_password, Base, engine
Base.metadata.create_all(bind=engine)
db = SessionLocal()

def upsert_user(username, password, full_name, student_id="", role="student"):
    if not db.query(User).filter(User.username == username).first():
        db.add(User(username=username, password_hash=hash_password(password),
                    full_name=full_name, student_id=student_id, role=role))
        print(f"  ✓ User: {username} ({role})")

def create_lab(title, description, difficulty, category, max_score,
               time_limit, objectives, hints, instructions, flags, order=0):
    if db.query(Lab).filter(Lab.title == title).first():
        print(f"  - Lab '{title}' đã tồn tại, bỏ qua")
        return
    lab = Lab(
        title=title, description=description, difficulty=difficulty,
        category=category, max_score=max_score, time_limit_minutes=time_limit,
        objectives=json.dumps(objectives, ensure_ascii=False),
        hints=json.dumps(hints, ensure_ascii=False),
        instructions=instructions, is_active=True, order_index=order,
    )
    db.add(lab)
    db.flush()
    for i, f in enumerate(flags):
        db.add(LabFlag(lab_id=lab.id, description=f['desc'],
                       flag_value=f['val'], points=f['pts'], order_index=i))
    print(f"  ✓ Lab: [{difficulty.upper()}] {title} ({len(flags)} flags)")


def import_yaml_lab_bank(relative_dir: str):
    try:
        import yaml
    except ImportError:
        print("  - Bỏ qua lab bank YAML: thiếu PyYAML")
        return

    lab_dir = Path(__file__).parent / relative_dir
    if not lab_dir.exists():
        print(f"  - Không tìm thấy lab bank: {lab_dir}")
        return

    files = sorted(lab_dir.glob("*.yml"))
    if not files:
        print(f"  - Không có file .yml trong {lab_dir}")
        return

    print(f"\n[3] Import lab bank: {relative_dir} ({len(files)} labs)...")
    for path in files:
        with path.open(encoding="utf-8") as f:
            lab = yaml.safe_load(f)

        flags = [
            {
                "desc": flag.get("description", ""),
                "val": flag["value"],
                "pts": int(flag.get("points", 20)),
            }
            for flag in lab.get("flags", [])
        ]
        create_lab(
            title=lab["title"],
            description=lab.get("description", ""),
            difficulty=lab.get("difficulty", "medium"),
            category=lab.get("category", "Web Security"),
            max_score=int(lab.get("max_score", sum(f["pts"] for f in flags))),
            time_limit=int(lab.get("time_limit_minutes", 60)),
            objectives=lab.get("objectives", []),
            hints=lab.get("hints", []),
            instructions=lab.get("instructions", ""),
            flags=flags,
            order=int(lab.get("order_index", 100)),
        )

# ── Users ──────────────────────────────────────────────────────────────────
print("\n[1] Tạo tài khoản...")
upsert_user("admin",    "admin123",   "Administrator",   role="instructor")
upsert_user("gv01",     "gv123",      "Nguyễn Văn Giảng","", "instructor")
upsert_user("sv001",    "sv123",      "Trần Thị An",      "20001")
upsert_user("sv002",    "sv123",      "Lê Văn Bình",      "20002")
upsert_user("sv003",    "sv123",      "Phạm Thị Cúc",     "20003")
upsert_user("demo",     "demo",       "Sinh viên Demo",   "99999")

# ── Labs ───────────────────────────────────────────────────────────────────
print("\n[2] Tạo bài lab...")

create_lab(
    title="Bài 1: Quét mạng cơ bản với Nmap",
    description="Học cách sử dụng Nmap để khám phá hosts và dịch vụ trên mạng mục tiêu.",
    difficulty="easy", category="Reconnaissance",
    max_score=60, time_limit=45, order=1,
    objectives=[
        "Sử dụng nmap quét dải mạng 127.0.0.0/24",
        "Xác định OS của target",
        "Tìm ít nhất 3 dịch vụ đang chạy",
    ],
    hints=[
        "Dùng lệnh: nmap -sV 127.0.0.1",
        "Thêm -O để detect OS",
        "Dùng -A để lấy thêm thông tin",
    ],
    instructions="""# Bài 1: Quét mạng cơ bản với Nmap

## Mục tiêu
Làm quen với công cụ Nmap - công cụ quét mạng phổ biến nhất trong an ninh mạng.

## Lý thuyết
**Nmap** (Network Mapper) là công cụ mã nguồn mở dùng để:
- Khám phá hosts trong mạng
- Phát hiện dịch vụ đang chạy
- Xác định hệ điều hành
- Phát hiện lỗ hổng bảo mật

## Thực hành

### Bước 1: Quét cơ bản
```
nmap 127.0.0.1
```

### Bước 2: Quét dịch vụ và phiên bản
```
nmap -sV 127.0.0.1
```

### Bước 3: Quét toàn diện
```
nmap -A 127.0.0.1
```

### Bước 4: Lấy flag
Hoàn thành bước quét cơ bản, sau đó lấy flag thứ nhất:
```
echo FLAG{nmap_recon_basic}
```
Sau khi `nmap -sV` liệt kê được dịch vụ/phiên bản, lấy flag thứ hai:
```
echo FLAG{service_enumeration_done}
```

## Lưu ý
- Chỉ quét các hệ thống bạn có quyền
- Lưu kết quả bằng: `nmap -oN result.txt target`
""",
    flags=[
        {'desc': 'Flag hoàn thành bước quét', 'val': 'FLAG{nmap_recon_basic}', 'pts': 30},
        {'desc': 'Flag phát hiện dịch vụ', 'val': 'FLAG{service_enumeration_done}', 'pts': 30},
    ]
)

create_lab(
    title="Bài 2: Phân tích gói tin với Wireshark/tcpdump",
    description="Bắt và phân tích traffic mạng để hiểu cách dữ liệu truyền qua mạng.",
    difficulty="easy", category="Network Analysis",
    max_score=80, time_limit=60, order=2,
    objectives=[
        "Bắt gói tin HTTP bằng tcpdump",
        "Phân tích TCP handshake",
        "Trích xuất thông tin từ gói tin",
    ],
    hints=[
        "Dùng tcpdump -i lo port 80",
        "Lọc theo protocol: tcpdump -i any tcp",
        "Đọc file pcap: tcpdump -r capture.pcap",
    ],
    instructions="""# Bài 2: Phân tích gói tin mạng

## Công cụ sử dụng
- **tcpdump**: CLI packet analyzer
- **strings**: trích xuất chuỗi văn bản

## Thực hành

### Bước 1: Bắt gói tin trên loopback
```
tcpdump -i lo -w /tmp/capture.pcap &
```

### Bước 2: Sinh traffic
```
curl http://localhost:8000/api/auth/login -d '{"username":"test"}' -H "Content-Type: application/json"
```

### Bước 3: Đọc capture
```
tcpdump -r /tmp/capture.pcap -A | grep -i "flag"
```

### Lấy flag
Sau khi trích xuất được nội dung gói tin từ capture, lấy flag thứ nhất:
```
echo FLAG{packet_analysis_skill}
```
Sau khi quan sát quá trình bắt tay TCP (SYN, SYN-ACK, ACK) trong capture, lấy flag thứ hai:
```
echo FLAG{tcp_handshake_understood}
```
""",
    flags=[
        {'desc': 'Flag từ packet capture', 'val': 'FLAG{packet_analysis_skill}', 'pts': 40},
        {'desc': 'Flag phân tích TCP', 'val': 'FLAG{tcp_handshake_understood}', 'pts': 40},
    ]
)

create_lab(
    title="Bài 3: Khai thác lỗ hổng với Metasploit",
    description="Sử dụng Metasploit Framework để thực hiện pentest cơ bản trên môi trường lab.",
    difficulty="medium", category="Exploitation",
    max_score=100, time_limit=90, order=3,
    objectives=[
        "Khởi động Metasploit console (msfconsole)",
        "Tìm và sử dụng exploit module",
        "Mở session Meterpreter",
        "Thu thập thông tin hệ thống",
    ],
    hints=[
        "Gõ msfconsole để khởi động Metasploit",
        "Dùng search để tìm exploit: search vsftpd",
        "use exploit/unix/ftp/vsftpd_234_backdoor",
        "set RHOSTS <target_ip>",
    ],
    instructions="""# Bài 3: Metasploit Framework cơ bản

## Giới thiệu
Metasploit là framework pentest mạnh nhất. Trong bài này bạn sẽ:
1. Làm quen với msfconsole
2. Tìm module exploit
3. Cấu hình và chạy exploit

## Bước 1: Khởi động Metasploit
```
msfconsole -q
```

## Bước 2: Tìm kiếm module
```
msf6 > search type:exploit platform:linux
msf6 > search vsftpd
```

## Bước 3: Sử dụng module
```
msf6 > use exploit/unix/ftp/vsftpd_234_backdoor
msf6 exploit(vsftpd_234_backdoor) > show options
msf6 exploit(vsftpd_234_backdoor) > set RHOSTS 127.0.0.1
msf6 exploit(vsftpd_234_backdoor) > run
```

## Bước 4: Thu thập thông tin
Sau khi có session:
```
meterpreter > sysinfo
meterpreter > getuid
meterpreter > pwd
```

## Lấy flag
Lưu ý: `msfconsole` chỉ có khi build image với `INSTALL_METASPLOIT=1`.
Khởi động được msfconsole, lấy flag thứ nhất:
```
echo FLAG{metasploit_basics_done}
```
Sau khi tìm/`use` được exploit module (vd vsftpd_234_backdoor), lấy flag thứ hai:
```
echo FLAG{exploit_module_found}
```
Sau khi mở được session Meterpreter, lấy flag thứ ba:
```
echo FLAG{meterpreter_session_opened}
```
""",
    flags=[
        {'desc': 'Flag khởi động MSF thành công', 'val': 'FLAG{metasploit_basics_done}', 'pts': 30},
        {'desc': 'Flag tìm thấy exploit', 'val': 'FLAG{exploit_module_found}', 'pts': 30},
        {'desc': 'Flag session mở thành công', 'val': 'FLAG{meterpreter_session_opened}', 'pts': 40},
    ]
)

create_lab(
    title="Bài 4: Tấn công mật khẩu với John the Ripper",
    description="Học cách crack password hash bằng dictionary attack và brute force.",
    difficulty="medium", category="Password Cracking",
    max_score=80, time_limit=75, order=4,
    objectives=[
        "Tạo file hash mật khẩu",
        "Crack hash bằng wordlist",
        "Hiểu sự khác biệt MD5/SHA1/bcrypt",
    ],
    hints=[
        "Tạo hash: echo -n 'password' | md5sum",
        "Dùng John: john --wordlist=/usr/share/wordlists/rockyou.txt hash.txt",
        "Xem kết quả: john --show hash.txt",
    ],
    instructions="""# Bài 4: Password Cracking

## Công cụ
- **John the Ripper**: crack password
- **hashcat**: GPU-accelerated cracking
- **hash-identifier**: xác định loại hash

## Bước 1: Tạo test hash
Bản `john` core trong image không có format `raw-md5` (đó là format của bản *jumbo*).
Dùng hash md5crypt ($1$) mà `john` core nhận diện tự động:
```bash
echo "user:$(openssl passwd -1 admin123)" > /tmp/hash.txt
cat /tmp/hash.txt
```

## Bước 2: Tạo wordlist đơn giản
```bash
echo -e "password\\n123456\\nadmin123\\nqwerty" > /tmp/wordlist.txt
```

## Bước 3: Crack với John
```bash
john --wordlist=/tmp/wordlist.txt /tmp/hash.txt
john --show /tmp/hash.txt
```
(Nếu cài bản jumbo, có thể crack raw-md5 trực tiếp:
`echo -n admin123 | md5sum | awk '{print $1}' > /tmp/raw.txt && john --format=raw-md5 --wordlist=/tmp/wordlist.txt /tmp/raw.txt`)

## Bước 4: Hiểu hash formats
```bash
# MD5
echo -n "test" | md5sum
# SHA1
echo -n "test" | sha1sum
# SHA256
echo -n "test" | sha256sum
```

## Lấy flag
Sau khi crack được mật khẩu, lấy flag thứ nhất:
```
echo FLAG{password_cracking_skill}
```
Sau khi so sánh MD5/SHA1/SHA256 ở Bước 4, lấy flag thứ hai:
```
echo FLAG{hash_formats_understood}
```
""",
    flags=[
        {'desc': 'Flag crack thành công MD5', 'val': 'FLAG{password_cracking_skill}', 'pts': 40},
        {'desc': 'Flag hiểu hash formats', 'val': 'FLAG{hash_formats_understood}', 'pts': 40},
    ]
)

create_lab(
    title="Bài 5: Post-Exploitation & Privilege Escalation",
    description="Sau khi có shell, leo thang đặc quyền và thu thập thông tin nhạy cảm.",
    difficulty="hard", category="Post-Exploitation",
    max_score=120, time_limit=120, order=5,
    objectives=[
        "Thu thập thông tin hệ thống (sysinfo, uname)",
        "Kiểm tra SUID/SGID binaries",
        "Đọc /etc/passwd và /etc/shadow",
        "Thiết lập persistence (giả lập)",
    ],
    hints=[
        "Kiểm tra SUID: find / -perm -4000 2>/dev/null",
        "Xem cron jobs: cat /etc/crontab",
        "Kiểm tra sudo: sudo -l",
        "Tìm file nhạy cảm: find / -name '*.conf' 2>/dev/null | head",
    ],
    instructions="""# Bài 5: Post-Exploitation

## Mục tiêu
Sau khi có shell trên hệ thống, bạn cần thu thập thông tin và leo thang đặc quyền.

## Phase 1: Thu thập thông tin hệ thống
```bash
uname -a          # kernel version
id                # current user
whoami
hostname
cat /etc/os-release
```

## Phase 2: Liệt kê người dùng
```bash
cat /etc/passwd
cat /etc/group
last              # login history
w                 # who is logged in
```

## Phase 3: Kiểm tra privilege escalation vectors

### SUID Binaries
```bash
find / -perm -4000 -type f 2>/dev/null
```

### Sudo permissions
```bash
sudo -l
```

### Writable directories
```bash
find / -writable -type d 2>/dev/null | grep -v proc
```

### Cron jobs
```bash
cat /etc/crontab
ls /etc/cron.*
```

## Phase 4: Thu thập credentials
```bash
cat /etc/passwd | grep -v nologin
env | grep -i pass
find / -name "*.txt" 2>/dev/null | xargs grep -l "password" 2>/dev/null
```

## Lấy flags
```bash
echo FLAG{post_exploit_recon_done}
echo FLAG{priv_esc_vector_found}
id && echo FLAG{root_access_achieved}
```

## Phòng thủ
Để phòng ngừa post-exploitation:
- Principle of least privilege
- Monitor for SUID abuse
- Audit sudo rules
- Log all commands (auditd)
""",
    flags=[
        {'desc': 'Flag thu thập sysinfo', 'val': 'FLAG{post_exploit_recon_done}', 'pts': 30},
        {'desc': 'Flag tìm vector leo thang', 'val': 'FLAG{priv_esc_vector_found}', 'pts': 40},
        {'desc': 'Flag đạt root', 'val': 'FLAG{root_access_achieved}', 'pts': 50},
    ]
)

import_yaml_lab_bank("labs/owasp_top10_2025")
import_yaml_lab_bank("labs/blue_team_tracks")
import_yaml_lab_bank("labs/ntu_advanced_tracks")
import_yaml_lab_bank("labs/ctf_master_tracks")

db.commit()
print("\n✅ Seed data hoàn tất!")
print("\nTài khoản mặc định:")
print("  Instructor: admin / admin123")
print("  Sinh viên:  sv001-sv003 / sv123")
print("  Demo:       demo / demo")
print("\nTruy cập: http://localhost:8000")
db.close()
