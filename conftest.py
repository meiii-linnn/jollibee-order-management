import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import jsois_db as db  # noqa: E402,F401
import jsois_seed as seed  # noqa: E402
from app import create_app  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    # Mặc định dùng SQLite tạm; đặt TEST_DATABASE_URL để chạy cùng bộ ca trên PostgreSQL.
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'kt.db'}"
    ung_dung = create_app(url, secret_key="kiem-thu")
    ung_dung.config["TESTING"] = True
    seed.khoi_tao_du_lieu(lam_moi=True)
    return ung_dung


@pytest.fixture()
def client(app):
    return app.test_client()


def dang_nhap(client, lua_chon="ALL"):
    """Vào hệ thống bằng cách chọn chi nhánh (CN01, CN02) hoặc ALL = toàn chuỗi."""
    return client.post("/dang-nhap", data={"lua_chon": lua_chon})


@pytest.fixture()
def nap_4_don(app):
    """Tạo DH001-DH004 theo Phụ lục D."""
    import jsois_services as services
    with db.SessionLocal.begin() as s:
        for m in seed.DON_MAU[:4]:
            services.tao_don(s, ma_kenh=m["ma_kenh"], ma_cn=m["ma_cn"], items=m["mon"],
                             ma_tham_chieu=m["ma_tham_chieu"], ma_don=m["ma_don"])
