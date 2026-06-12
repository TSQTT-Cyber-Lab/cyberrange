"""
CyberRange — Import Lab từ file YAML
Usage:
    python import_lab.py labs/my_lab.yml
    python import_lab.py labs/my_lab.yml --update 5      # cập nhật lab id=5
    python import_lab.py labs/                           # import cả thư mục
    python import_lab.py labs/my_lab.yml --server http://192.168.1.10:8000
"""
import sys, os, json, argparse
import urllib.request, urllib.error

try:
    import yaml
except ImportError:
    print("Cài PyYAML trước: pip install pyyaml")
    sys.exit(1)

# ── Config mặc định ───────────────────────────────────────────
DEFAULT_SERVER   = os.environ.get("CYBERRANGE_URL",  "http://localhost:8000")
DEFAULT_USERNAME = os.environ.get("CYBERRANGE_USER", "admin")
DEFAULT_PASSWORD = os.environ.get("CYBERRANGE_PASS", "admin123")

CATEGORIES = [
    "Reconnaissance", "Scanning & Enumeration", "Exploitation",
    "Post-Exploitation", "Privilege Escalation", "Password Cracking",
    "Network Analysis", "Web Security", "Forensics", "Cryptography",
]
DIFFICULTIES = ["easy", "medium", "hard"]


# ── Helpers ───────────────────────────────────────────────────
def api(server, path, method="GET", data=None, token=None):
    url = server.rstrip("/") + path
    body = json.dumps(data).encode() if data else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        raise RuntimeError(f"HTTP {e.code} — {body}")


def login(server, username, password):
    resp = api(server, "/api/auth/login", "POST",
               {"username": username, "password": password})
    if resp.get("role") != "instructor":
        raise RuntimeError("Tài khoản phải là instructor để import lab")
    return resp["access_token"]


def validate(lab: dict) -> list[str]:
    """Trả về danh sách lỗi; list rỗng = OK."""
    errs = []
    if not lab.get("title"):
        errs.append("Thiếu 'title'")
    if lab.get("difficulty") not in DIFFICULTIES:
        errs.append(f"'difficulty' phải là {DIFFICULTIES}")
    if lab.get("category") not in CATEGORIES:
        errs.append(f"'category' không hợp lệ. Hợp lệ: {CATEGORIES}")
    if not isinstance(lab.get("flags"), list) or len(lab["flags"]) == 0:
        errs.append("Phải có ít nhất 1 flag trong 'flags'")
    for i, f in enumerate(lab.get("flags", [])):
        if not f.get("value"):
            errs.append(f"flags[{i}]: thiếu 'value'")
        if not isinstance(f.get("points", 0), int):
            errs.append(f"flags[{i}]: 'points' phải là số nguyên")
    total_pts = sum(f.get("points", 0) for f in lab.get("flags", []))
    max_score = lab.get("max_score", 100)
    if total_pts != max_score:
        errs.append(
            f"Tổng điểm flags ({total_pts}) ≠ max_score ({max_score}). "
            "Hãy chỉnh lại để khớp.")
    return errs


def yaml_to_payload(lab: dict) -> dict:
    return {
        "title":              lab["title"],
        "description":        lab.get("description", ""),
        "objectives":         lab.get("objectives", []),
        "hints":              lab.get("hints", []),
        "instructions":       lab.get("instructions", ""),
        "difficulty":         lab.get("difficulty", "medium"),
        "category":           lab.get("category", "Reconnaissance"),
        "max_score":          int(lab.get("max_score", 100)),
        "time_limit_minutes": int(lab.get("time_limit_minutes", 60)),
        "is_active":          bool(lab.get("is_active", True)),
        "order_index":        int(lab.get("order_index", 0)),
        "flags": [
            {
                "description": f.get("description", ""),
                "flag_value":  f["value"],
                "points":      int(f.get("points", 20)),
                "order_index": i,
            }
            for i, f in enumerate(lab.get("flags", []))
        ],
    }


def import_file(path: str, server: str, token: str, update_id: int = None):
    with open(path, encoding="utf-8") as f:
        lab = yaml.safe_load(f)

    errs = validate(lab)
    if errs:
        print(f"\n  ✗ {os.path.basename(path)} — Lỗi validation:")
        for e in errs:
            print(f"      • {e}")
        return False

    payload = yaml_to_payload(lab)

    if update_id:
        result = api(server, f"/api/labs/{update_id}", "PUT", payload, token)
        print(f"  ✓ Cập nhật lab #{update_id}: {result['title']}")
    else:
        result = api(server, "/api/labs", "POST", payload, token)
        print(f"  ✓ Tạo mới lab #{result['id']}: {result['title']} "
              f"[{result['difficulty']}] ({len(result['flags'])} flags)")
    return True


# ── Main ──────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Import bài lab từ YAML vào CyberRange")
    parser.add_argument("path",
        help="File .yml hoặc thư mục chứa các file .yml")
    parser.add_argument("--update", type=int, default=None, metavar="LAB_ID",
        help="Cập nhật lab có ID này thay vì tạo mới")
    parser.add_argument("--server", default=DEFAULT_SERVER,
        help=f"URL server (mặc định: {DEFAULT_SERVER})")
    parser.add_argument("--user", default=DEFAULT_USERNAME,
        help=f"Username instructor (mặc định: {DEFAULT_USERNAME})")
    parser.add_argument("--password", default=DEFAULT_PASSWORD,
        help="Password instructor")
    args = parser.parse_args()

    print(f"\n[CyberRange Lab Importer]")
    print(f"  Server : {args.server}")
    print(f"  User   : {args.user}")

    # Login
    try:
        token = login(args.server, args.user, args.password)
        print(f"  Auth   : ✓ Đăng nhập thành công\n")
    except Exception as e:
        print(f"  Auth   : ✗ {e}")
        sys.exit(1)

    # Collect files
    target = args.path
    if os.path.isdir(target):
        files = sorted(
            os.path.join(target, f)
            for f in os.listdir(target)
            if f.endswith(".yml") and f != "template.yml"
        )
        if not files:
            print("  Không tìm thấy file .yml nào (template.yml bị bỏ qua)")
            sys.exit(0)
        print(f"  Tìm thấy {len(files)} file:\n")
    elif os.path.isfile(target):
        files = [target]
    else:
        print(f"  ✗ Không tìm thấy: {target}")
        sys.exit(1)

    # Import
    ok = err = 0
    for f in files:
        try:
            success = import_file(f, args.server, token, args.update)
            if success:
                ok += 1
            else:
                err += 1
        except Exception as e:
            print(f"  ✗ {os.path.basename(f)}: {e}")
            err += 1

    print(f"\n  Kết quả: {ok} thành công, {err} lỗi")
    if err:
        sys.exit(1)


if __name__ == "__main__":
    main()
