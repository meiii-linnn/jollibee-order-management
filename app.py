"""J-SOIS: hệ thống đồng bộ đơn hàng đa kênh và tồn kho theo chi nhánh.

Điểm vào cho Vercel (biến `app`) và cho `python app.py`. Toàn bộ file nằm chung một thư mục.
"""
import os
import threading
import time

from flask import Flask, abort, g, has_request_context, send_from_directory
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

import jsois_db as db
import jsois_seed as seed
from jsois_db import ROOT

_khoi_tao_lock = threading.Lock()


def create_app(db_url: str | None = None, secret_key: str | None = None) -> Flask:
    # static_folder=None: không phục vụ cả thư mục gốc (sẽ lộ mã nguồn); chỉ phục vụ riêng file jsois.css bên dưới.
    app = Flask(__name__, static_folder=None, template_folder=str(ROOT))
    app.config["SECRET_KEY"] = secret_key or os.environ.get("SECRET_KEY") or "jsois-dev-khoa-bi-mat"
    app.config["JSON_AS_ASCII"] = False

    db.init_engine(db_url)
    state = {"xong": False}

    def dam_bao_du_lieu():
        if state["xong"]:
            return
        with _khoi_tao_lock:
            if state["xong"]:
                return
            try:
                if seed.da_co_du_lieu():
                    state["xong"] = True
                    return
                seed.khoi_tao_du_lieu()
            except IntegrityError:
                # Hai tiến trình khởi động cùng lúc: bên kia đã nạp xong.
                pass
            state["xong"] = True

    # Đo thời gian để biết trang chậm ở đâu: mở F12 → Network → bấm vào trang → tab Timing (mục Server Timing).
    dem = {"so_yeu_cau": 0}

    @event.listens_for(db.engine, "before_cursor_execute")
    def _bat_dau_truy_van(conn, cursor, statement, parameters, context, executemany):
        if has_request_context():
            g._t_truy_van = time.perf_counter()

    @event.listens_for(db.engine, "after_cursor_execute")
    def _xong_truy_van(conn, cursor, statement, parameters, context, executemany):
        if has_request_context() and hasattr(g, "_t_truy_van"):
            g.db_ms = getattr(g, "db_ms", 0.0) + (time.perf_counter() - g._t_truy_van) * 1000
            g.db_n = getattr(g, "db_n", 0) + 1

    @app.before_request
    def _bat_dau_do():
        g._t0 = time.perf_counter()
        dem["so_yeu_cau"] += 1
        g.lanh = dem["so_yeu_cau"] == 1

    app.before_request(dam_bao_du_lieu)

    @app.after_request
    def _ghi_do(resp):
        t0 = getattr(g, "_t0", None)
        if t0 is not None:
            tong = (time.perf_counter() - t0) * 1000
            resp.headers["Server-Timing"] = (
                f'tong;dur={tong:.0f};desc="tong xu ly tren may chu", '
                f'csdl;dur={getattr(g, "db_ms", 0.0):.0f};desc="{getattr(g, "db_n", 0)} truy van", '
                f'{"khoi-dong-lanh" if getattr(g, "lanh", False) else "may-chu-dang-am"};dur=0')
        return resp

    @app.get("/healthz")
    def healthz():
        with db.SessionLocal() as s:
            s.execute(__import__("sqlalchemy").text("SELECT 1"))
        return "ok", 200, {"Cache-Control": "no-store"}

    def tep_css(filename):
        if filename != "jsois.css":
            abort(404)
        ph = send_from_directory(str(ROOT), "jsois.css", mimetype="text/css", max_age=3600)
        return ph

    app.add_url_rule("/static/<path:filename>", endpoint="static", view_func=tep_css)

    from jsois_views import bp
    app.register_blueprint(bp)
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
