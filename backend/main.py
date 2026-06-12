"""
CyberRange Platform — Backend
FastAPI + SQLite + JWT + WebSocket Terminal
Cross-platform: Windows (pywinpty) + Linux/Mac (pty)
"""
import os, sys, json, asyncio, struct, logging, shutil, subprocess
from datetime import datetime, timedelta
from typing import Optional, List
from pathlib import Path

# ─── Cross-platform terminal backend ─────────────────────────────────────────
_IS_WIN = sys.platform == "win32"

if _IS_WIN:
    try:
        import winpty as _winpty
        _HAS_WINPTY = True
    except ImportError:
        _HAS_WINPTY = False
        log_pre = logging.getLogger("cyberrange")
        log_pre.warning("pywinpty không tìm thấy. "
                        "Cài: pip install pywinpty  (terminal sẽ không hoạt động)")
else:
    import pty, fcntl, termios

from fastapi import (FastAPI, Depends, HTTPException, WebSocket,
                     WebSocketDisconnect, status, Request)
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from sqlalchemy import (create_engine, Column, Integer, String, Boolean,
                        DateTime, Text, ForeignKey, desc, event)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, Session

from pydantic import BaseModel, Field
from passlib.context import CryptContext
from jose import JWTError, jwt

# ─── Config ───────────────────────────────────────────────────────────────────
SECRET_KEY = os.environ.get("SECRET_KEY", "cyberrange-tbd-secret-2024")
ALGORITHM = "HS256"
TOKEN_HOURS = 8
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
DEFAULT_DB_PATH = Path(__file__).parent.parent / "data" / "cyberrange.db"
DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
DB_URL = os.environ.get("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH.as_posix()}")
VALID_ROLES = {"student", "instructor"}
VALID_DIFFICULTIES = {"easy", "medium", "hard"}


def _ensure_sqlite_parent(db_url: str):
    if not db_url.startswith("sqlite:///") or db_url == "sqlite:///:memory:":
        return
    raw_path = db_url.replace("sqlite:///", "", 1)
    db_path = Path(raw_path)
    if not db_path.is_absolute():
        db_path = Path(__file__).parent.parent / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)


def _sqlite_path_from_url(db_url: str) -> Optional[Path]:
    if not db_url.startswith("sqlite:///") or db_url == "sqlite:///:memory:":
        return None
    raw_path = db_url.replace("sqlite:///", "", 1)
    db_path = Path(raw_path)
    if not db_path.is_absolute():
        db_path = Path(__file__).parent.parent / db_path
    return db_path


def _recover_stale_sqlite_journal(db_url: str):
    db_path = _sqlite_path_from_url(db_url)
    if not db_path or not db_path.exists():
        return

    journal_path = Path(str(db_path) + "-journal")
    if not journal_path.exists():
        return

    import sqlite3

    try:
        con = sqlite3.connect(str(db_path))
        con.execute("PRAGMA integrity_check").fetchone()
        con.close()
        return
    except sqlite3.OperationalError as exc:
        if "disk I/O error" not in str(exc):
            return

    backup_path = journal_path.with_name(
        f"{journal_path.name}.stale_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
    )
    shutil.move(str(journal_path), str(backup_path))
    logging.getLogger("cyberrange").warning(
        "Moved stale SQLite journal to %s", backup_path
    )


_ensure_sqlite_parent(DB_URL)
_recover_stale_sqlite_journal(DB_URL)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("cyberrange")

# ─── Database ─────────────────────────────────────────────────────────────────
engine = create_engine(DB_URL, connect_args={"check_same_thread": False, "timeout": 30})


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, connection_record):
    if not DB_URL.startswith("sqlite"):
        return
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id           = Column(Integer, primary_key=True, index=True)
    username     = Column(String(50), unique=True, nullable=False, index=True)
    full_name    = Column(String(100), default="")
    student_id   = Column(String(30), default="")
    password_hash= Column(String(255), nullable=False)
    role         = Column(String(20), default="student")   # student | instructor
    is_active    = Column(Boolean, default=True)
    created_at   = Column(DateTime, default=datetime.utcnow)
    attempts     = relationship("LabAttempt", back_populates="user",
                                cascade="all, delete-orphan")


class Lab(Base):
    __tablename__ = "labs"
    id                 = Column(Integer, primary_key=True, index=True)
    title              = Column(String(200), nullable=False)
    description        = Column(Text, default="")
    objectives         = Column(Text, default="[]")   # JSON array
    hints              = Column(Text, default="[]")   # JSON array
    instructions       = Column(Text, default="")     # Markdown
    difficulty         = Column(String(20), default="medium")  # easy|medium|hard
    category           = Column(String(100), default="Reconnaissance")
    max_score          = Column(Integer, default=100)
    time_limit_minutes = Column(Integer, default=60)
    is_active          = Column(Boolean, default=True)
    order_index        = Column(Integer, default=0)
    created_at         = Column(DateTime, default=datetime.utcnow)
    flags              = relationship("LabFlag", back_populates="lab",
                                      cascade="all, delete-orphan",
                                      order_by="LabFlag.order_index")
    attempts           = relationship("LabAttempt", back_populates="lab",
                                      cascade="all, delete-orphan")


class LabFlag(Base):
    __tablename__ = "lab_flags"
    id          = Column(Integer, primary_key=True)
    lab_id      = Column(Integer, ForeignKey("labs.id"), nullable=False)
    description = Column(String(500), default="")
    flag_value  = Column(String(500), nullable=False)
    points      = Column(Integer, default=20)
    order_index = Column(Integer, default=0)
    lab         = relationship("Lab", back_populates="flags")


class LabAttempt(Base):
    __tablename__ = "lab_attempts"
    id           = Column(Integer, primary_key=True, index=True)
    user_id      = Column(Integer, ForeignKey("users.id"), nullable=False)
    lab_id       = Column(Integer, ForeignKey("labs.id"), nullable=False)
    started_at   = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)
    score        = Column(Integer, default=0)
    status       = Column(String(20), default="in_progress")  # in_progress|completed|expired
    user         = relationship("User", back_populates="attempts")
    lab          = relationship("Lab", back_populates="attempts")
    submissions  = relationship("FlagSubmission", back_populates="attempt",
                                cascade="all, delete-orphan")


class FlagSubmission(Base):
    __tablename__ = "flag_submissions"
    id              = Column(Integer, primary_key=True)
    attempt_id      = Column(Integer, ForeignKey("lab_attempts.id"), nullable=False)
    flag_id         = Column(Integer, ForeignKey("lab_flags.id"), nullable=True)
    submitted_value = Column(String(500), nullable=False)
    is_correct      = Column(Boolean, default=False)
    submitted_at    = Column(DateTime, default=datetime.utcnow)
    attempt         = relationship("LabAttempt", back_populates="submissions")


class ProgressEvent(Base):
    """Nhật ký tiến trình làm bài của sinh viên (instructor xem được)."""
    __tablename__ = "progress_events"
    id          = Column(Integer, primary_key=True, index=True)
    attempt_id  = Column(Integer, ForeignKey("lab_attempts.id"), nullable=False, index=True)
    user_id     = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    lab_id      = Column(Integer, ForeignKey("labs.id"), nullable=False, index=True)
    # attempt_started | flag_correct | flag_wrong | hint_viewed | lab_completed | lab_expired
    event_type  = Column(String(40), nullable=False)
    detail      = Column(Text, default="")
    points      = Column(Integer, default=0)
    created_at  = Column(DateTime, default=datetime.utcnow, index=True)


class Evaluation(Base):
    """Đánh giá thủ công của giảng viên cho một lượt làm bài."""
    __tablename__ = "evaluations"
    id            = Column(Integer, primary_key=True, index=True)
    attempt_id    = Column(Integer, ForeignKey("lab_attempts.id"), unique=True, nullable=False)
    instructor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    grade         = Column(Integer)            # điểm đánh giá thủ công 0..100
    feedback      = Column(Text, default="")
    updated_at    = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


Base.metadata.create_all(bind=engine)


def log_event(db: Session, att: "LabAttempt", event_type: str,
              detail: str = "", points: int = 0):
    """Ghi một sự kiện tiến trình. Không commit để gộp với transaction gọi nó."""
    db.add(ProgressEvent(
        attempt_id=att.id, user_id=att.user_id, lab_id=att.lab_id,
        event_type=event_type, detail=detail[:1000], points=points,
    ))

# ─── Auth helpers ─────────────────────────────────────────────────────────────
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer  = HTTPBearer()


def hash_password(plain: str) -> str:
    return pwd_ctx.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_ctx.verify(plain, hashed)


def create_token(data: dict) -> str:
    payload = data.copy()
    payload["exp"] = datetime.utcnow() + timedelta(hours=TOKEN_HOURS)
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    cred: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = decode_token(cred.credentials)
        uid: int = int(payload.get("sub"))
        if uid is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except (JWTError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")
    user = db.query(User).filter(User.id == uid, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def require_instructor(user: User = Depends(get_current_user)) -> User:
    if user.role != "instructor":
        raise HTTPException(status_code=403, detail="Instructor only")
    return user


def require_student(user: User = Depends(get_current_user)) -> User:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Student only")
    return user


# ─── Pydantic schemas ─────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    username:   str
    password:   str
    full_name:  str = ""
    student_id: str = ""
    role:       str = "student"


class FlagSchema(BaseModel):
    description: str = ""
    flag_value:  str
    points:      int = 20
    order_index: int = 0


class LabCreate(BaseModel):
    title:              str
    description:        str = ""
    objectives:         List[str] = Field(default_factory=list)
    hints:              List[str] = Field(default_factory=list)
    instructions:       str = ""
    difficulty:         str = "medium"
    category:           str = "Reconnaissance"
    max_score:          int = 100
    time_limit_minutes: int = 60
    is_active:          bool = True
    order_index:        int = 0
    flags:              List[FlagSchema] = Field(default_factory=list)


class SubmitFlagRequest(BaseModel):
    flag_value: str


class HintLogRequest(BaseModel):
    hint_index: int = 0
    hint_text:  str = ""


class EvaluationRequest(BaseModel):
    grade:    Optional[int] = None
    feedback: str = ""


# ─── FastAPI app ──────────────────────────────────────────────────────────────
app = FastAPI(title="CyberRange", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static frontend
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
    vendor_dir = FRONTEND_DIR / "vendor"
    if vendor_dir.exists():
        app.mount("/vendor", StaticFiles(directory=str(vendor_dir)), name="vendor")


@app.get("/")
def root():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/{page}.html")
def page(page: str):
    f = FRONTEND_DIR / f"{page}.html"
    if f.exists():
        return FileResponse(str(f))
    raise HTTPException(404)


# ─── Auth endpoints ───────────────────────────────────────────────────────────
@app.post("/api/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not user.is_active or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu")
    token = create_token({"sub": str(user.id), "role": user.role})
    return {"access_token": token, "role": user.role,
            "full_name": user.full_name, "username": user.username}


@app.post("/api/auth/register")
def register(req: RegisterRequest, db: Session = Depends(get_db),
             current: User = Depends(require_instructor)):
    _validate_register(req)
    username = req.username.strip()
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(400, "Username đã tồn tại")
    user = User(
        username=username,
        password_hash=hash_password(req.password),
        full_name=req.full_name.strip(),
        student_id=req.student_id.strip(),
        role=req.role,
    )
    db.add(user)
    db.commit()
    return {"id": user.id, "username": user.username, "role": user.role}


@app.get("/api/auth/me")
def me(current: User = Depends(get_current_user)):
    return {
        "id": current.id, "username": current.username,
        "full_name": current.full_name, "student_id": current.student_id,
        "role": current.role,
    }


# ─── Lab endpoints ────────────────────────────────────────────────────────────
def _lab_dict(lab: Lab, with_flags=False, with_answers=False) -> dict:
    def _loads_array(raw: str) -> list:
        try:
            value = json.loads(raw or "[]")
            return value if isinstance(value, list) else []
        except json.JSONDecodeError:
            return []

    d = {
        "id": lab.id, "title": lab.title, "description": lab.description,
        "objectives": _loads_array(lab.objectives),
        "hints": _loads_array(lab.hints),
        "instructions": lab.instructions,
        "difficulty": lab.difficulty, "category": lab.category,
        "max_score": lab.max_score, "time_limit_minutes": lab.time_limit_minutes,
        "is_active": lab.is_active, "order_index": lab.order_index,
        "created_at": lab.created_at.isoformat(),
        "flag_count": len(lab.flags),
    }
    if with_flags:
        d["flags"] = [
            {"id": f.id, "description": f.description, "points": f.points,
             "order_index": f.order_index,
             **({"flag_value": f.flag_value} if with_answers else {})}
            for f in lab.flags
        ]
    return d


def _clean_text_items(items: list[str]) -> list[str]:
    return [str(item).strip() for item in items if str(item).strip()]


def _validate_register(req: RegisterRequest):
    if not req.username.strip():
        raise HTTPException(400, "Username không được để trống")
    if len(req.password) < 4:
        raise HTTPException(400, "Mật khẩu tối thiểu 4 ký tự")
    if req.role not in VALID_ROLES:
        raise HTTPException(400, "Vai trò không hợp lệ")


def _validate_lab_payload(req: LabCreate):
    if not req.title.strip():
        raise HTTPException(400, "Tiêu đề lab không được để trống")
    if req.difficulty not in VALID_DIFFICULTIES:
        raise HTTPException(400, "Độ khó phải là easy, medium hoặc hard")
    if req.max_score <= 0:
        raise HTTPException(400, "Điểm tối đa phải lớn hơn 0")
    if req.time_limit_minutes <= 0:
        raise HTTPException(400, "Thời gian làm bài phải lớn hơn 0")
    if not req.flags:
        raise HTTPException(400, "Lab phải có ít nhất 1 flag")

    flag_values = []
    total_points = 0
    for i, flag in enumerate(req.flags, start=1):
        value = flag.flag_value.strip()
        if not value:
            raise HTTPException(400, f"Flag {i} không được để trống")
        if flag.points <= 0:
            raise HTTPException(400, f"Điểm của flag {i} phải lớn hơn 0")
        flag_values.append(value)
        total_points += flag.points

    if len(flag_values) != len(set(flag_values)):
        raise HTTPException(400, "Các flag trong cùng một lab không được trùng nhau")
    if total_points != req.max_score:
        raise HTTPException(
            400,
            f"Tổng điểm flags ({total_points}) phải bằng điểm tối đa ({req.max_score})",
        )


def _expire_if_needed(att: LabAttempt, db: Session) -> bool:
    if att.status != "in_progress":
        return att.status == "expired"
    deadline = att.started_at + timedelta(minutes=att.lab.time_limit_minutes)
    if datetime.utcnow() <= deadline:
        return False
    att.status = "expired"
    log_event(db, att, "lab_expired", detail=f"Hết giờ ({att.lab.time_limit_minutes} phút)")
    db.commit()
    db.refresh(att)
    return True


@app.get("/api/labs")
def list_labs(current: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    q = db.query(Lab).order_by(Lab.order_index, Lab.id)
    if current.role != "instructor":
        q = q.filter(Lab.is_active == True)
    labs = q.all()
    result = []
    for lab in labs:
        d = _lab_dict(lab, with_flags=True,
                      with_answers=(current.role == "instructor"))
        # attach student's latest attempt status
        if current.role == "student":
            att = (db.query(LabAttempt)
                   .filter(LabAttempt.user_id == current.id,
                           LabAttempt.lab_id == lab.id)
                   .order_by(desc(LabAttempt.started_at)).first())
            d["my_attempt"] = {
                "id": att.id, "status": att.status,
                "score": att.score,
                "started_at": att.started_at.isoformat(),
            } if att else None
        result.append(d)
    return result


@app.get("/api/labs/{lab_id}")
def get_lab(lab_id: int, current: User = Depends(get_current_user),
            db: Session = Depends(get_db)):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        raise HTTPException(404, "Lab not found")
    if current.role != "instructor" and not lab.is_active:
        raise HTTPException(404, "Lab not found")
    return _lab_dict(lab, with_flags=True,
                     with_answers=(current.role == "instructor"))


@app.post("/api/labs")
def create_lab(req: LabCreate, db: Session = Depends(get_db),
               current: User = Depends(require_instructor)):
    _validate_lab_payload(req)
    lab = Lab(
        title=req.title.strip(), description=req.description.strip(),
        objectives=json.dumps(_clean_text_items(req.objectives), ensure_ascii=False),
        hints=json.dumps(_clean_text_items(req.hints), ensure_ascii=False),
        instructions=req.instructions,
        difficulty=req.difficulty, category=req.category,
        max_score=req.max_score, time_limit_minutes=req.time_limit_minutes,
        is_active=req.is_active, order_index=req.order_index,
    )
    db.add(lab)
    db.flush()
    for i, f in enumerate(req.flags):
        db.add(LabFlag(lab_id=lab.id, description=f.description.strip(),
                       flag_value=f.flag_value.strip(), points=f.points,
                       order_index=f.order_index or i))
    db.commit()
    return _lab_dict(lab, with_flags=True, with_answers=True)


@app.put("/api/labs/{lab_id}")
def update_lab(lab_id: int, req: LabCreate, db: Session = Depends(get_db),
               current: User = Depends(require_instructor)):
    _validate_lab_payload(req)
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        raise HTTPException(404)
    lab.title = req.title.strip(); lab.description = req.description.strip()
    lab.objectives = json.dumps(_clean_text_items(req.objectives), ensure_ascii=False)
    lab.hints = json.dumps(_clean_text_items(req.hints), ensure_ascii=False)
    lab.instructions = req.instructions
    lab.difficulty = req.difficulty; lab.category = req.category
    lab.max_score = req.max_score; lab.time_limit_minutes = req.time_limit_minutes
    lab.is_active = req.is_active; lab.order_index = req.order_index
    # replace flags
    for f in lab.flags:
        db.delete(f)
    db.flush()
    for i, f in enumerate(req.flags):
        db.add(LabFlag(lab_id=lab.id, description=f.description.strip(),
                       flag_value=f.flag_value.strip(), points=f.points,
                       order_index=f.order_index or i))
    db.commit()
    db.refresh(lab)
    return _lab_dict(lab, with_flags=True, with_answers=True)


@app.delete("/api/labs/{lab_id}")
def delete_lab(lab_id: int, db: Session = Depends(get_db),
               current: User = Depends(require_instructor)):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        raise HTTPException(404)
    db.delete(lab)
    db.commit()
    return {"ok": True}


# ─── Attempt endpoints ────────────────────────────────────────────────────────
@app.post("/api/labs/{lab_id}/attempt")
def start_attempt(lab_id: int, current: User = Depends(require_student),
                  db: Session = Depends(get_db)):
    lab = db.query(Lab).filter(Lab.id == lab_id, Lab.is_active == True).first()
    if not lab:
        raise HTTPException(404)
    # resume existing in-progress attempt
    att = (db.query(LabAttempt)
           .filter(LabAttempt.user_id == current.id,
                   LabAttempt.lab_id == lab_id,
                   LabAttempt.status == "in_progress")
           .first())
    if att and _expire_if_needed(att, db):
        att = None
    if not att:
        att = LabAttempt(user_id=current.id, lab_id=lab_id)
        db.add(att)
        db.flush()
        log_event(db, att, "attempt_started", detail=f"Bắt đầu lab: {lab.title}")
        db.commit()
        db.refresh(att)
    return {"attempt_id": att.id, "status": att.status,
            "score": att.score, "started_at": att.started_at.isoformat()}


@app.get("/api/attempts/{attempt_id}")
def get_attempt(attempt_id: int, current: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    att = db.query(LabAttempt).filter(LabAttempt.id == attempt_id).first()
    if not att:
        raise HTTPException(404)
    if current.role == "student" and att.user_id != current.id:
        raise HTTPException(403)
    _expire_if_needed(att, db)
    solved_ids = {s.flag_id for s in att.submissions if s.is_correct}
    flags = [
        {"id": f.id, "description": f.description, "points": f.points,
         "solved": f.id in solved_ids}
        for f in att.lab.flags
    ]
    return {
        "id": att.id, "status": att.status, "score": att.score,
        "max_score": att.lab.max_score,
        "started_at": att.started_at.isoformat(),
        "completed_at": att.completed_at.isoformat() if att.completed_at else None,
        "flags": flags,
        "lab": _lab_dict(att.lab, with_flags=False),
    }


@app.post("/api/attempts/{attempt_id}/submit-flag")
def submit_flag(attempt_id: int, req: SubmitFlagRequest,
                current: User = Depends(require_student),
                db: Session = Depends(get_db)):
    att = db.query(LabAttempt).filter(
        LabAttempt.id == attempt_id,
        LabAttempt.user_id == current.id,
        LabAttempt.status == "in_progress",
    ).first()
    if not att:
        raise HTTPException(404, "Attempt not found or not active")
    if _expire_if_needed(att, db):
        raise HTTPException(400, "Thời gian làm bài đã hết")

    solved_ids = {s.flag_id for s in att.submissions if s.is_correct}
    submitted_value = req.flag_value.strip()
    already_solved = any(
        f.flag_value.strip() == submitted_value and f.id in solved_ids
        for f in att.lab.flags
    )
    if already_solved:
        return {
            "correct": False,
            "message": "Flag này đã được ghi nhận trước đó",
            "score": att.score,
            "status": att.status,
        }

    matched_flag = None
    for f in att.lab.flags:
        if f.flag_value.strip() == submitted_value and f.id not in solved_ids:
            matched_flag = f
            break

    sub = FlagSubmission(
        attempt_id=att.id,
        flag_id=matched_flag.id if matched_flag else None,
        submitted_value=submitted_value,
        is_correct=matched_flag is not None,
    )
    db.add(sub)

    message = "Sai flag, thử lại!"
    if matched_flag:
        att.score += matched_flag.points
        solved_ids.add(matched_flag.id)
        message = f"✅ Đúng! +{matched_flag.points} điểm"
        log_event(db, att, "flag_correct",
                  detail=f"Đúng flag: {matched_flag.description or matched_flag.flag_value}",
                  points=matched_flag.points)
        # check completion
        all_flag_ids = {f.id for f in att.lab.flags}
        if solved_ids >= all_flag_ids:
            att.status = "completed"
            att.completed_at = datetime.utcnow()
            message += " 🎉 Lab hoàn thành!"
            log_event(db, att, "lab_completed",
                      detail=f"Hoàn thành với {att.score}/{att.lab.max_score} điểm",
                      points=att.score)
    else:
        log_event(db, att, "flag_wrong", detail=f"Sai: {submitted_value[:80]}")

    db.commit()
    return {
        "correct": matched_flag is not None,
        "message": message,
        "score": att.score,
        "status": att.status,
    }


@app.post("/api/attempts/{attempt_id}/log-hint")
def log_hint(attempt_id: int, req: HintLogRequest,
             current: User = Depends(require_student),
             db: Session = Depends(get_db)):
    att = db.query(LabAttempt).filter(
        LabAttempt.id == attempt_id,
        LabAttempt.user_id == current.id,
    ).first()
    if not att:
        raise HTTPException(404, "Attempt not found")
    # tránh ghi trùng cùng một gợi ý nhiều lần
    already = (db.query(ProgressEvent)
               .filter(ProgressEvent.attempt_id == att.id,
                       ProgressEvent.event_type == "hint_viewed",
                       ProgressEvent.detail.like(f"Gợi ý #{req.hint_index + 1}%"))
               .first())
    if already:
        return {"ok": True, "duplicate": True}
    detail = f"Gợi ý #{req.hint_index + 1}"
    if req.hint_text:
        detail += f": {req.hint_text[:120]}"
    log_event(db, att, "hint_viewed", detail=detail)
    db.commit()
    return {"ok": True}


# ─── Instructor dashboard endpoints ───────────────────────────────────────────
@app.get("/api/instructor/students")
def list_students(db: Session = Depends(get_db),
                  _: User = Depends(require_instructor)):
    students = db.query(User).filter(User.role == "student").all()
    result = []
    for s in students:
        completed = sum(1 for a in s.attempts if a.status == "completed")
        total     = len(s.attempts)
        best_score = max((a.score for a in s.attempts), default=0)
        result.append({
            "id": s.id, "username": s.username,
            "full_name": s.full_name, "student_id": s.student_id,
            "is_active": s.is_active,
            "labs_attempted": total,
            "labs_completed": completed,
            "best_score": best_score,
            "created_at": s.created_at.isoformat(),
        })
    return result


@app.get("/api/instructor/students/{user_id}/attempts")
def student_attempts(user_id: int, db: Session = Depends(get_db),
                     _: User = Depends(require_instructor)):
    attempts = (db.query(LabAttempt)
                .filter(LabAttempt.user_id == user_id)
                .order_by(desc(LabAttempt.started_at)).all())
    evals = {e.attempt_id: e for e in
             db.query(Evaluation).filter(
                 Evaluation.attempt_id.in_([a.id for a in attempts] or [0])).all()}
    return [{
        "id": a.id, "lab_id": a.lab_id,
        "lab_title": a.lab.title, "difficulty": a.lab.difficulty,
        "status": a.status, "score": a.score,
        "max_score": a.lab.max_score,
        "started_at": a.started_at.isoformat(),
        "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        "grade": evals[a.id].grade if a.id in evals else None,
        "has_feedback": bool(a.id in evals and evals[a.id].feedback),
    } for a in attempts]


@app.get("/api/instructor/labs/{lab_id}/stats")
def lab_stats(lab_id: int, db: Session = Depends(get_db),
              _: User = Depends(require_instructor)):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        raise HTTPException(404)
    attempts = db.query(LabAttempt).filter(LabAttempt.lab_id == lab_id).all()
    total     = len(attempts)
    completed = sum(1 for a in attempts if a.status == "completed")
    avg_score = (sum(a.score for a in attempts) / total) if total else 0
    return {
        "lab_id": lab_id, "title": lab.title,
        "total_attempts": total, "completed": completed,
        "completion_rate": round(completed / total * 100, 1) if total else 0,
        "avg_score": round(avg_score, 1),
        "attempts": [{
            "user": a.user.username, "full_name": a.user.full_name,
            "status": a.status, "score": a.score,
            "started_at": a.started_at.isoformat(),
            "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        } for a in sorted(attempts, key=lambda x: x.started_at, reverse=True)],
    }


@app.put("/api/instructor/students/{user_id}/toggle")
def toggle_student(user_id: int, db: Session = Depends(get_db),
                   _: User = Depends(require_instructor)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404)
    user.is_active = not user.is_active
    db.commit()
    return {"is_active": user.is_active}


@app.put("/api/instructor/students/{user_id}/reset-password")
def reset_password(user_id: int, req: dict, db: Session = Depends(get_db),
                   _: User = Depends(require_instructor)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404)
    new_pass = req.get("password", "")
    if len(new_pass) < 4:
        raise HTTPException(400, "Mật khẩu tối thiểu 4 ký tự")
    user.password_hash = hash_password(new_pass)
    db.commit()
    return {"ok": True}


def _evaluation_dict(ev: Optional[Evaluation]) -> Optional[dict]:
    if not ev:
        return None
    return {
        "grade": ev.grade, "feedback": ev.feedback,
        "instructor_id": ev.instructor_id,
        "updated_at": ev.updated_at.isoformat() if ev.updated_at else None,
    }


@app.get("/api/instructor/attempts/{attempt_id}")
def attempt_detail(attempt_id: int, db: Session = Depends(get_db),
                   _: User = Depends(require_instructor)):
    att = db.query(LabAttempt).filter(LabAttempt.id == attempt_id).first()
    if not att:
        raise HTTPException(404, "Attempt not found")
    events = (db.query(ProgressEvent)
              .filter(ProgressEvent.attempt_id == attempt_id)
              .order_by(ProgressEvent.created_at, ProgressEvent.id).all())
    solved_ids = {s.flag_id for s in att.submissions if s.is_correct}
    ev = db.query(Evaluation).filter(Evaluation.attempt_id == attempt_id).first()
    return {
        "id": att.id,
        "user": {"id": att.user.id, "username": att.user.username,
                 "full_name": att.user.full_name, "student_id": att.user.student_id},
        "lab": {"id": att.lab.id, "title": att.lab.title,
                "difficulty": att.lab.difficulty, "max_score": att.lab.max_score},
        "status": att.status, "score": att.score,
        "started_at": att.started_at.isoformat(),
        "completed_at": att.completed_at.isoformat() if att.completed_at else None,
        "flags": [
            {"id": f.id, "description": f.description, "points": f.points,
             "solved": f.id in solved_ids}
            for f in att.lab.flags
        ],
        "wrong_submissions": sum(1 for s in att.submissions if not s.is_correct),
        "hints_used": sum(1 for e in events if e.event_type == "hint_viewed"),
        "events": [
            {"event_type": e.event_type, "detail": e.detail,
             "points": e.points, "created_at": e.created_at.isoformat()}
            for e in events
        ],
        "evaluation": _evaluation_dict(ev),
    }


@app.post("/api/instructor/attempts/{attempt_id}/evaluate")
def evaluate_attempt(attempt_id: int, req: EvaluationRequest,
                     db: Session = Depends(get_db),
                     instructor: User = Depends(require_instructor)):
    att = db.query(LabAttempt).filter(LabAttempt.id == attempt_id).first()
    if not att:
        raise HTTPException(404, "Attempt not found")
    if req.grade is not None and not (0 <= req.grade <= 100):
        raise HTTPException(400, "Điểm đánh giá phải trong khoảng 0..100")
    ev = db.query(Evaluation).filter(Evaluation.attempt_id == attempt_id).first()
    if not ev:
        ev = Evaluation(attempt_id=attempt_id, instructor_id=instructor.id)
        db.add(ev)
    ev.grade = req.grade
    ev.feedback = req.feedback.strip()
    ev.instructor_id = instructor.id
    db.commit()
    db.refresh(ev)
    return _evaluation_dict(ev)


# ─── WebSocket Terminal ───────────────────────────────────────────────────────
# active_terminals: attempt_id → TermSession object
active_terminals: dict = {}


class _UnixTermSession:
    """PTY session cho Linux/Mac."""
    def __init__(self):
        self.master_fd: int = -1
        self.pid: int = -1

    def start(self):
        self.pid, self.master_fd = pty.fork()
        if self.pid == 0:
            os.environ["TERM"] = "xterm-256color"
            os.environ["PS1"] = (
                r"\[\033[01;32m\]cyberrange\[\033[00m\]:"
                r"\[\033[01;34m\]\w\[\033[00m\]\$ ")
            os.execvp("bash", ["bash"])

    def is_alive(self) -> bool:
        try:
            os.kill(self.pid, 0)
            return True
        except (ProcessLookupError, OSError):
            return False

    async def read(self) -> bytes:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, lambda: os.read(self.master_fd, 4096))

    def write(self, data: bytes):
        os.write(self.master_fd, data)

    def resize(self, rows: int, cols: int):
        winsize = struct.pack("HHHH", rows, cols, 0, 0)
        try:
            fcntl.ioctl(self.master_fd, termios.TIOCSWINSZ, winsize)
        except OSError:
            pass


class _WinTermSession:
    """PTY session cho Windows dùng pywinpty."""
    def __init__(self):
        self._proc = None
        self.shell_name = "Windows shell"
        self.banner = ""

    def _wsl_is_usable(self, wsl_path: str) -> bool:
        try:
            result = subprocess.run(
                [wsl_path, "-e", "sh", "-lc", "command -v bash"],
                capture_output=True,
                timeout=4,
                text=True,
                check=False,
            )
            return result.returncode == 0
        except Exception:
            return False

    def _bash_is_usable(self, bash_path: str) -> bool:
        try:
            result = subprocess.run(
                [bash_path, "--version"],
                capture_output=True,
                timeout=4,
                text=True,
                check=False,
            )
            return result.returncode == 0 and "bash" in result.stdout.lower()
        except Exception:
            return False

    def _resolve_shell(self):
        custom = os.environ.get("CYBERRANGE_TERMINAL_CMD", "").strip()
        if custom:
            return custom, "custom shell", ""

        wsl = shutil.which("wsl.exe")
        if wsl and self._wsl_is_usable(wsl):
            return (
                [wsl, "-e", "bash", "-l"],
                "WSL bash",
                "\r\n\x1b[32m[Terminal: WSL bash]\x1b[0m\r\n",
            )

        git_bash_candidates = [
            shutil.which("bash.exe"),
            r"C:\Program Files\Git\bin\bash.exe",
            r"C:\Program Files (x86)\Git\bin\bash.exe",
        ]
        for bash_path in git_bash_candidates:
            if bash_path and Path(bash_path).exists() and self._bash_is_usable(bash_path):
                return (
                    [bash_path, "--login", "-i"],
                    "Git Bash",
                    "\r\n\x1b[33m[Terminal: Git Bash. Các lệnh Linux cơ bản dùng được, "
                    "nhưng công cụ như nmap/tcpdump/john cần cài riêng hoặc chạy bằng Docker.]\x1b[0m\r\n",
                )

        powershell = shutil.which("powershell.exe") or "powershell.exe"
        return (
            [powershell, "-NoLogo"],
            "PowerShell",
            "\r\n\x1b[31m[Terminal đang chạy PowerShell/cmd trên Windows. "
            "Các lab dùng lệnh Linux; hãy chạy bằng Docker hoặc cấu hình CYBERRANGE_TERMINAL_CMD "
            "trỏ tới WSL/Git Bash.]\x1b[0m\r\n",
        )

    def start(self):
        env = dict(os.environ)
        env["TERM"] = "xterm-256color"
        shell, self.shell_name, self.banner = self._resolve_shell()
        self._proc = _winpty.PtyProcess.spawn(shell, dimensions=(24, 80), env=env)

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.isalive()

    async def read(self) -> bytes:
        loop = asyncio.get_event_loop()
        try:
            data = await loop.run_in_executor(None, self._proc.read, 4096)
            if isinstance(data, str):
                return data.encode("utf-8", errors="replace")
            return data
        except Exception:
            return b""

    def write(self, data: bytes):
        try:
            text = data.decode("utf-8", errors="replace")
            self._proc.write(text)
        except Exception:
            pass

    def resize(self, rows: int, cols: int):
        try:
            self._proc.setwinsize(rows, cols)
        except Exception:
            pass


def _new_session() -> "_UnixTermSession | _WinTermSession | None":
    if _IS_WIN:
        if not _HAS_WINPTY:
            return None
        s = _WinTermSession()
    else:
        s = _UnixTermSession()
    s.start()
    return s


async def _reader_task(session, ws: WebSocket):
    try:
        while True:
            data = await session.read()
            if not data:
                await asyncio.sleep(0.05)
                continue
            await ws.send_bytes(data)
    except (OSError, WebSocketDisconnect, Exception):
        pass


@app.websocket("/ws/terminal/{attempt_id}")
async def terminal_ws(websocket: WebSocket, attempt_id: int, token: str = ""):
    # ── Auth ──
    db = SessionLocal()
    try:
        payload = decode_token(token)
        uid = int(payload.get("sub"))
        user = db.query(User).filter(User.id == uid, User.is_active == True).first()
        att  = db.query(LabAttempt).filter(LabAttempt.id == attempt_id).first()
        if not user or not att:
            await websocket.close(code=4001); return
        if user.role == "student" and att.user_id != user.id:
            await websocket.close(code=4003); return
    except Exception:
        await websocket.close(code=4001); return
    finally:
        db.close()

    await websocket.accept()

    # ── Get or create terminal session ──
    sess = active_terminals.get(attempt_id)
    if sess and not sess.is_alive():
        del active_terminals[attempt_id]
        sess = None

    if sess is None:
        sess = _new_session()
        if sess is None:
            await websocket.send_text(
                "\r\n\x1b[31m[Terminal không khả dụng trên hệ thống này."
                " Cài pywinpty: pip install pywinpty]\x1b[0m\r\n")
            await websocket.close(); return
        # Unix: pty.fork() — child process replaced by bash, parent continues
        if _IS_WIN or sess.pid != 0:
            active_terminals[attempt_id] = sess
        banner = getattr(sess, "banner", "")
        if banner:
            await websocket.send_text(banner)

    read_task = asyncio.create_task(_reader_task(sess, websocket))

    try:
        while True:
            msg = await websocket.receive()
            if "bytes" in msg:
                data: bytes = msg["bytes"]
                # resize packet: 0x01 + rows(2B LE) + cols(2B LE)
                if len(data) >= 5 and data[0] == 0x01:
                    rows = int.from_bytes(data[1:3], "little")
                    cols = int.from_bytes(data[3:5], "little")
                    sess.resize(rows, cols)
                else:
                    sess.write(data)
            elif "text" in msg:
                sess.write(msg["text"].encode())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        read_task.cancel()


# ─── Startup: create default admin if DB is empty ────────────────────────────
@app.on_event("startup")
def startup():
    db = SessionLocal()
    if not db.query(User).filter(User.role == "instructor").first():
        db.add(User(
            username="admin",
            password_hash=hash_password("admin123"),
            full_name="Administrator",
            role="instructor",
        ))
        db.commit()
        log.info("Default instructor created: admin / admin123")
    db.close()


if __name__ == "__main__":
    import uvicorn
    reload_enabled = os.environ.get("UVICORN_RELOAD", "0") == "1"
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=reload_enabled)
