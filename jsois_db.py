"""Kết nối CSDL.

- Chạy trên máy (VS Code): SQLite, tự tạo file instance/jsois.db, không cần cài thêm.
- Triển khai (Vercel): đặt biến môi trường DATABASE_URL hoặc POSTGRES_URL trỏ tới PostgreSQL.
"""
import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parent


class Base(DeclarativeBase):
    pass


engine = None
SessionLocal = None


def _chuan_hoa_url(url: str) -> str:
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


def _url_mac_dinh() -> str:
    if os.environ.get("VERCEL"):
        return "sqlite:////tmp/jsois.db"
    thu_muc = ROOT / "instance"
    thu_muc.mkdir(exist_ok=True)
    return f"sqlite:///{thu_muc / 'jsois.db'}"


def init_engine(url: str | None = None):
    """Khởi tạo engine và phiên làm việc. Gọi lại được (dùng cho kiểm thử)."""
    global engine, SessionLocal
    url = url or os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or _url_mac_dinh()
    url = _chuan_hoa_url(url)
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"timeout": 30, "check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _ket_noi(dbapi_connection, _):
            # Tự quản lý giao dịch để mở bằng BEGIN IMMEDIATE (khóa ghi ngay từ đầu).
            dbapi_connection.isolation_level = None

        @event.listens_for(engine, "begin")
        def _bat_dau(conn):
            conn.exec_driver_sql("BEGIN IMMEDIATE")
    else:
        # Môi trường serverless: không giữ kết nối giữa các lần gọi.
        engine = create_engine(url, poolclass=NullPool)
    SessionLocal = sessionmaker(engine, expire_on_commit=False)
    return engine
