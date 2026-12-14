"""J-SOIS: hệ thống đồng bộ đơn hàng đa kênh và tồn kho theo chi nhánh.

Điểm vào cho Vercel (biến `app`) và cho `python app.py`. Toàn bộ file nằm chung một thư mục.
"""
import os
import threading

from flask import Flask, abort, send_from_directory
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

    app.before_request(dam_bao_du_lieu)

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
