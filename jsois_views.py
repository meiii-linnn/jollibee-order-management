"""Các màn hình và thao tác của hệ thống, kèm giới hạn phạm vi theo chi nhánh đã chọn khi vào."""
from __future__ import annotations

import re
from functools import wraps

from flask import (Blueprint, abort, flash, g, redirect, render_template, request, send_file, session, url_for)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

import jsois_db as db
import jsois_seed as seed
import jsois_services as services
from jsois_models import (Bom, ChiNhanh, DonHang, GiaoDichKho, Kenh, Mon, NguyenLieu, TonKho)
from jsois_services import LoiNghiepVu

PHIEN_BAN = "1.0.0"
BAN_DUNG = "2026.12.12-r1"

bp = Blueprint("jsois", __name__)

NHAN_KENH = {"POS": "Tại quầy", "WEB": "Website/App", "DEL": "Giao hàng beFood"}
MENU = [
    ("jsois.tong_quan", "Tổng quan",
     '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/>'),
    ("jsois.don_hang", "Đơn hàng", '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>'),
    ("jsois.ton_kho", "Tồn kho", '<path d="M21 8l-9-5-9 5v8l9 5 9-5V8z"/><path d="M3 8l9 5 9-5M12 13v8"/>'),
    ("jsois.nhat_ky_kho", "Nhật ký kho", '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
    ("jsois.danh_muc_bom", "Danh mục & BOM", '<path d="M4 4h12a4 4 0 014 4v12H8a4 4 0 01-4-4V4z"/><path d="M8 4v16"/>'),
]


# ------------------------------------------------------------------ tiện ích

def _so(x) -> str:
    return services.so_dong(x or 0)


def _tien(x) -> str:
    return f"{int(x):,}".replace(",", ".")


@bp.app_template_filter("tien")
def f_tien(x):
    return _tien(x)


@bp.app_template_filter("so")
def f_so(x):
    return _so(x)


@bp.app_template_filter("gio")
def f_gio(d, mau="%d/%m/%Y %H:%M"):
    return d.strftime(mau) if d else "—"


@bp.app_template_filter("trang_thai_chip")
def f_chip(tt):
    return {services.CHO: "wt", services.DA_XN: "ok", services.DA_HUY: "no"}.get(tt, "no")


@bp.app_template_filter("loai_chip")
def f_loai_chip(loai):
    return {"TRỪ": "bad", "HOÀN": "ok", "CẢNH BÁO": "wt", "BỎ QUA": "no"}.get(loai, "no")


@bp.before_request
def nap_nguoi_dung():
    g.nd = None
    ma = session.get("lua_chon")
    if ma in seed.LUA_CHON:
        g.nd = {"ma": ma, **seed.LUA_CHON[ma]}


@bp.app_context_processor
def ngu_canh():
    nd = getattr(g, "nd", None)
    menu = list(MENU) if nd else []
    return {
        "nd": nd, "menu": menu, "PHIEN_BAN": PHIEN_BAN, "BAN_DUNG": BAN_DUNG,
        "ds_ma_ca": seed.MA_CA, "ma_ca": session.get("ma_ca", seed.MA_CA[0][0]),
        "endpoint": request.endpoint, "NHAN_KENH": NHAN_KENH,
        "bay_gio": services.bay_gio(),
    }


def can_dang_nhap(f):
    @wraps(f)
    def boc(*a, **kw):
        if g.nd is None:
            return redirect(url_for("jsois.dang_nhap"))
        return f(*a, **kw)
    return boc


def chi_toan_chuoi(f):
    """Chức năng dùng chung cả chuỗi (nạp đơn mẫu, đặt lại dữ liệu, sửa BOM): chỉ khi vào chế độ Toàn chuỗi."""
    @wraps(f)
    def boc(*a, **kw):
        if g.nd is None:
            return redirect(url_for("jsois.dang_nhap"))
        if g.nd["cn"] is not None:
            return loi(403, "Chức năng này áp dụng cho cả chuỗi. Hãy đăng xuất rồi chọn Toàn chuỗi để dùng.")
        return f(*a, **kw)
    return boc


def loi(ma, thong_diep):
    return render_template("loi.html", ma=ma, thong_diep=thong_diep), ma


def pham_vi_cn() -> str | None:
    """Khi vào theo một chi nhánh thì chỉ làm việc với chi nhánh đó."""
    return g.nd["cn"] if g.nd else None


def kiem_tra_cn_don(don: DonHang):
    cn = pham_vi_cn()
    if cn and don.ma_cn != cn:
        abort(403)


@bp.errorhandler(403)
def e403(_):
    return loi(403, "Đơn hoặc dữ liệu này thuộc chi nhánh khác. Bạn đang vào chi nhánh khác nên không xem hay sửa được.")


@bp.errorhandler(404)
def e404(_):
    return loi(404, "Không tìm thấy trang hoặc dữ liệu yêu cầu.")


def _thong_bao(kq: dict):
    don = kq["don"]
    r = kq["ket_qua"]
    if r == "ok":
        flash(f"Đã xác nhận đơn {don.ma_don}. Kho chi nhánh đã được trừ theo BOM.", "ok")
    elif r == "thieu":
        chi_tiet = "; ".join(f"{t['ten_nl']}: cần {_so(t['can'])}, còn {_so(t['con'])} {t['don_vi'].lower()}" for t in kq["thieu"])
        flash(f"Từ chối xác nhận đơn {don.ma_don} vì thiếu nguyên liệu ({chi_tiet}). Kho không thay đổi, đơn giữ trạng thái Chờ xác nhận.", "bad")
    elif r == "da_xac_nhan":
        flash(f"Đơn {don.ma_don} đã được xác nhận trước đó. Không trừ kho lần nữa.", "wt")
    elif r == "da_huy":
        flash(f"Đơn {don.ma_don} đã hủy, không thể xác nhận.", "bad")


def _chay_ghi(ham, thu_lai: int = 3):
    """Chạy một giao dịch ghi; thử lại nếu va chạm khóa mã tự sinh."""
    for lan in range(thu_lai):
        try:
            with db.SessionLocal.begin() as s:
                return ham(s)
        except IntegrityError:
            if lan == thu_lai - 1:
                raise
    return None


# ------------------------------------------------------------------ đăng nhập

@bp.route("/dang-nhap", methods=["GET", "POST"])
def dang_nhap():
    if request.method == "POST":
        ma = request.form.get("lua_chon", "")
        if ma in seed.LUA_CHON:
            session.clear()
            session["lua_chon"] = ma
            return redirect(url_for("jsois.tong_quan" if seed.LUA_CHON[ma]["cn"] is None else "jsois.don_hang"))
        flash("Lựa chọn không hợp lệ, hãy chọn lại.", "bad")
    return render_template("chon_chi_nhanh.html", lua_chon=list(seed.LUA_CHON.items()))


@bp.post("/dang-xuat")
def dang_xuat():
    session.clear()
    return redirect(url_for("jsois.dang_nhap"))


@bp.post("/ma-ca")
def chon_ma_ca():
    ma = request.form.get("ma_ca")
    if ma in {m for m, _ in seed.MA_CA}:
        session["ma_ca"] = ma
    return redirect(request.referrer or url_for("jsois.dang_nhap"))


# ------------------------------------------------------------------ tổng quan

@bp.route("/")
@can_dang_nhap
def tong_quan():
    ma_cn = pham_vi_cn() or request.args.get("cn") or None
    with db.SessionLocal() as s:
        chi_nhanh = s.scalars(select(ChiNhanh).order_by(ChiNhanh.ma_cn)).all()
        if ma_cn and ma_cn not in {c.ma_cn for c in chi_nhanh}:
            ma_cn = None
        tk = services.thong_ke(s, ma_cn)
        dc = services.doi_chieu(s, ma_cn)
        canh_bao = services.canh_bao_dang_mo(s, ma_cn)
        nl = {n.ma_nl: n for n in s.scalars(select(NguyenLieu).order_by(NguyenLieu.ma_nl))}
        ten_cn = {c.ma_cn: c.ten_ngan for c in chi_nhanh}
        ton = {}
        for d in dc:
            ton.setdefault(d["ma_nl"], {})[d["ma_cn"]] = d
        cb = []
        for don in canh_bao:
            thieu = []
            for n in services.phan_tich_bom(s, services.items_cua_don(don)):
                t = s.get(TonKho, (don.ma_cn, n["ma_nl"]))
                if t.ton_hien_tai < n["nhu_cau"]:
                    thieu.append(f"{n['ten_nl'].lower()} tại {ten_cn[don.ma_cn]} còn {_so(t.ton_hien_tai)} {n['don_vi'].lower()}, "
                                 f"không đủ cho đơn {don.ma_don} (cần {_so(n['nhu_cau'])})")
            if thieu:
                cb.append("; ".join(thieu))
    khop_nl = {k: all(d["khop"] for d in v.values()) for k, v in ton.items()}
    return render_template("tong_quan.html", chi_nhanh=chi_nhanh, ma_cn=ma_cn, tk=tk, ton=ton, nl=nl, khop_nl=khop_nl,
                           so_khop=sum(1 for d in dc if d["khop"]), tong_dong=len(dc), canh_bao=cb,
                           cn_co_dinh=pham_vi_cn())


@bp.route("/tong-quan/xuat-excel")
@can_dang_nhap
def xuat_excel():
    """Tải dữ liệu dashboard ra Excel (mỗi sheet là một bảng, Power BI nhập trực tiếp được)."""
    ma_cn = pham_vi_cn() or request.args.get("cn") or None
    with db.SessionLocal() as s:
        if ma_cn and s.get(ChiNhanh, ma_cn) is None:
            ma_cn = None
        import jsois_xuat as xuat  # chỉ nạp openpyxl khi thật sự xuất file
        tep = xuat.tao_excel(s, ma_cn, services.bay_gio())
    ten = f"J-SOIS_tong_quan_{ma_cn or 'toan_chuoi'}_{services.bay_gio():%Y%m%d_%H%M}.xlsx"
    return send_file(tep, as_attachment=True, download_name=ten,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.post("/khoi-tao-lai")
@chi_toan_chuoi
def khoi_tao_lai():
    seed.khoi_tao_du_lieu(lam_moi=True)
    session["ma_ca"] = seed.MA_CA[0][0]
    flash("Đã khởi tạo lại dữ liệu về trạng thái đầu kỳ.", "ok")
    return redirect(url_for("jsois.tong_quan"))


# ------------------------------------------------------------------ đơn hàng

def _du_lieu_tao_don(s):
    mon = s.scalars(select(Mon).order_by(Mon.ma_mon)).all()
    nl = {n.ma_nl: n for n in s.scalars(select(NguyenLieu))}
    bom: dict[str, dict[str, float]] = {}
    for b in s.scalars(select(Bom).order_by(Bom.id)):
        bom.setdefault(b.ma_mon, {})[b.ma_nl] = b.dinh_muc
    ton: dict[str, dict[str, float]] = {}
    for t in s.scalars(select(TonKho)):
        ton.setdefault(t.ma_cn, {})[t.ma_nl] = t.ton_hien_tai
    ten_mon = {m.ma_mon: m.ten_mon for m in mon}
    mau = []
    for m in seed.DON_MAU:
        noi_dung = ", ".join(f"{sl} {ten_mon[k].split(' (')[0]}" for k, sl in m["mon"].items())
        mau.append({"ma": m["ma_don"], "kenh": m["ma_kenh"], "cn": m["ma_cn"], "mon": m["mon"],
                    "nhan": f"{m['ma_don']} · {noi_dung} · {m['ma_kenh']}"})
    return {
        "mon": [{"ma": m.ma_mon, "ten": m.ten_mon, "gia": m.gia} for m in mon],
        "bom": bom, "ton": ton,
        "nl": {k: {"ten": v.ten_nl, "dv": v.don_vi} for k, v in nl.items()},
        "ma_tc": services.ma_tham_chieu_ke_tiep_nhieu_kenh(s, list(s.scalars(select(Kenh.ma_kenh)))),
        "mau": mau,
    }


@bp.route("/don-hang")
@can_dang_nhap
def don_hang():
    cn_co_dinh = pham_vi_cn()
    f_kenh = request.args.get("kenh") or ""
    f_cn = cn_co_dinh or request.args.get("cn") or ""
    f_tt = request.args.get("tt") or ""
    with db.SessionLocal() as s:
        q = select(DonHang).order_by(DonHang.ma_don)
        if f_kenh:
            q = q.where(DonHang.ma_kenh == f_kenh)
        if f_cn:
            q = q.where(DonHang.ma_cn == f_cn)
        if f_tt:
            q = q.where(DonHang.trang_thai == f_tt)
        ds = s.scalars(q).all()
        chi_nhanh = s.scalars(select(ChiNhanh).order_by(ChiNhanh.ma_cn)).all()
        ten_cn = {c.ma_cn: c.ten_ngan for c in chi_nhanh}
        dong = [{"don": d, "noi_dung": ", ".join(f"{c.so_luong} {c.mon.ten_mon.split(' (')[0]}" for c in d.chi_tiet)}
                for d in ds]
        du_lieu = _du_lieu_tao_don(s)
    return render_template("don_hang.html", dong=dong, chi_nhanh=chi_nhanh, ten_cn=ten_cn, f_kenh=f_kenh,
                           f_cn=f_cn, f_tt=f_tt, cn_co_dinh=cn_co_dinh, du_lieu=du_lieu,
                           cn_mac_dinh=cn_co_dinh or chi_nhanh[0].ma_cn,
                           trang_thai=[services.CHO, services.DA_XN, services.DA_HUY])


@bp.post("/don-hang/tao")
@can_dang_nhap
def tao_don():
    ma_kenh = request.form.get("kenh", "")
    ma_cn = pham_vi_cn() or request.form.get("cn", "")
    ma_tc = (request.form.get("ma_tham_chieu") or "").strip() or None
    items = {}
    for k, v in request.form.items():
        if k.startswith("sl_") and v.isdigit() and int(v) > 0:
            items[k[3:]] = int(v)
    try:
        if ma_tc and not re.fullmatch(rf"{re.escape(ma_kenh)}-\d{{6}}", ma_tc):
            raise LoiNghiepVu("Mã tham chiếu không đúng định dạng của kênh.")
        don, moi = _chay_ghi(lambda s: tao_don_ghi(s, ma_kenh, ma_cn, items, request.form.get("ghi_chu", ""), ma_tc))
    except LoiNghiepVu as e:
        flash(str(e), "bad")
        return redirect(url_for("jsois.don_hang"))
    if moi:
        flash(f"Đã nhận đơn {don[0]} ({don[1]}). Tồn kho chưa thay đổi cho tới khi xác nhận.", "ok")
    else:
        flash(f"Mã tham chiếu {don[1]} đã có (đơn {don[0]}). Hệ thống không tạo đơn trùng và không trừ kho thêm.", "wt")
    return redirect(url_for("jsois.chi_tiet_don", ma_don=don[0]))


def tao_don_ghi(s, ma_kenh, ma_cn, items, ghi_chu, ma_tc):
    don, moi = services.tao_don(s, ma_kenh=ma_kenh, ma_cn=ma_cn, items=items, ghi_chu=ghi_chu, ma_tham_chieu=ma_tc)
    return (don.ma_don, don.ma_tham_chieu), moi


@bp.post("/don-hang/nap-mau")
@chi_toan_chuoi
def nap_mau():
    pham_vi = request.form.get("nhom", "kich_ban")
    ds = seed.DON_MAU[:4] if pham_vi == "kich_ban" else seed.DON_MAU[4:]

    def ghi(s):
        moi = 0
        for m in ds:
            _, la_moi = services.tao_don(s, ma_kenh=m["ma_kenh"], ma_cn=m["ma_cn"], items=m["mon"],
                                         ma_tham_chieu=m["ma_tham_chieu"], ma_don=m["ma_don"])
            moi += la_moi
        return moi

    moi = _chay_ghi(ghi)
    if moi:
        flash(f"Đã nạp {moi} đơn mẫu. Các đơn gửi trùng mã tham chiếu được bỏ qua, không tạo lại.", "ok")
    else:
        flash("Các đơn mẫu này đã có sẵn, hệ thống không tạo trùng.", "wt")
    return redirect(url_for("jsois.don_hang"))


@bp.post("/don-hang/xac-nhan-dong-thoi")
@can_dang_nhap
def xac_nhan_dong_thoi():
    ds = request.form.getlist("ma_don")
    if not ds:
        flash("Chưa chọn đơn nào để xác nhận.", "wt")
        return redirect(url_for("jsois.don_hang"))

    def ghi(s):
        for m in ds:
            d = s.get(DonHang, m)
            if d is None:
                raise LoiNghiepVu(f"Không tìm thấy đơn {m}.")
            kiem_tra_cn_don(d)
        return services.xac_nhan_dong_thoi(s, ds)

    try:
        kq = _chay_ghi(ghi)
    except LoiNghiepVu as e:
        flash(str(e), "bad")
        return redirect(url_for("jsois.don_hang"))
    flash("Xử lý lần lượt theo thứ tự ghi nhận đơn: " + ", ".join(k["don"].ma_don for k in kq) + ".", "wt")
    for k in kq:
        _thong_bao(k)
    return redirect(url_for("jsois.don_hang"))


@bp.route("/don-hang/<ma_don>")
@can_dang_nhap
def chi_tiet_don(ma_don):
    with db.SessionLocal() as s:
        don = s.get(DonHang, ma_don)
        if don is None:
            abort(404)
        kiem_tra_cn_don(don)
        cn = s.get(ChiNhanh, don.ma_cn)
        kenh = s.get(Kenh, don.ma_kenh)
        nhat_ky = s.scalars(select(GiaoDichKho).where(GiaoDichKho.ma_don == ma_don).order_by(GiaoDichKho.id)).all()
        ten_nl = {n.ma_nl: n.ten_nl for n in s.scalars(select(NguyenLieu))}
        bom = services.phan_tich_bom(s, services.items_cua_don(don))
        tru = {g_.ma_nl: g_ for g_ in nhat_ky if g_.loai == services.TRU}
        che_do = "du_kien"
        for n in bom:
            t = s.get(TonKho, (don.ma_cn, n["ma_nl"]))
            n["hien_tai"] = t.ton_hien_tai
            n["thieu"] = t.ton_hien_tai < n["nhu_cau"]
            if n["ma_nl"] in tru:
                n["truoc"], n["sau"] = tru[n["ma_nl"]].ton_truoc, tru[n["ma_nl"]].ton_sau
        if don.trang_thai == services.DA_XN:
            che_do = "da_tru"
        elif don.trang_thai == services.DA_HUY:
            che_do = "da_huy"
        co_thieu = any(n["thieu"] for n in bom)
    return render_template("chi_tiet_don.html", don=don, cn=cn, kenh=kenh, bom=bom, che_do=che_do,
                           nhat_ky=nhat_ky, ten_nl=ten_nl, co_thieu=co_thieu)


def _hanh_dong(ma_don, ham):
    def ghi(s):
        d = s.get(DonHang, ma_don)
        if d is None:
            abort(404)
        kiem_tra_cn_don(d)
        return ham(s)

    return _chay_ghi(ghi)


@bp.post("/don-hang/<ma_don>/xac-nhan")
@can_dang_nhap
def xac_nhan(ma_don):
    kq = _hanh_dong(ma_don, lambda s: services.xac_nhan(s, ma_don))
    _thong_bao(kq)
    return redirect(url_for("jsois.chi_tiet_don", ma_don=ma_don))


@bp.post("/don-hang/<ma_don>/che-bien")
@can_dang_nhap
def che_bien(ma_don):
    try:
        _hanh_dong(ma_don, lambda s: services.bat_dau_che_bien(s, ma_don))
        flash(f"Đơn {ma_don} đã bắt đầu chế biến. Từ đây hủy đơn sẽ không hoàn kho tự động.", "wt")
    except LoiNghiepVu as e:
        flash(str(e), "bad")
    return redirect(url_for("jsois.chi_tiet_don", ma_don=ma_don))


@bp.post("/don-hang/<ma_don>/huy")
@can_dang_nhap
def huy(ma_don):
    kq = _hanh_dong(ma_don, lambda s: services.huy(s, ma_don))
    thong_bao = {
        "huy_chua_tru": ("Đã hủy đơn. Đơn chưa trừ kho nên tồn không đổi.", "ok"),
        "hoan_kho": ("Đã hủy đơn và hoàn đúng lượng nguyên liệu đã trừ về kho.", "ok"),
        "huy_khong_hoan": ("Đã hủy đơn đã chế biến. Hệ thống không hoàn kho tự động.", "wt"),
        "da_huy_truoc_do": ("Đơn đã hủy trước đó. Hệ thống bỏ qua lệnh gửi lại, không hoàn thêm lần nữa.", "wt"),
    }[kq["ket_qua"]]
    flash(*thong_bao)
    return redirect(url_for("jsois.chi_tiet_don", ma_don=ma_don))


@bp.post("/don-hang/<ma_don>/gui-lai")
@can_dang_nhap
def gui_lai(ma_don):
    def ghi(s):
        d = s.get(DonHang, ma_don)
        if d is None:
            abort(404)
        kiem_tra_cn_don(d)
        _, moi = services.tao_don(s, ma_kenh=d.ma_kenh, ma_cn=d.ma_cn, items=services.items_cua_don(d),
                                  ma_tham_chieu=d.ma_tham_chieu)
        return moi

    _chay_ghi(ghi)
    flash("Đã gửi lại yêu cầu tạo đơn cùng mã tham chiếu. Hệ thống không tạo đơn trùng, không trừ kho thêm.", "wt")
    return redirect(url_for("jsois.chi_tiet_don", ma_don=ma_don))


# ------------------------------------------------------------------ kho

@bp.route("/ton-kho")
@can_dang_nhap
def ton_kho():
    ma_cn = pham_vi_cn() or request.args.get("cn") or None
    with db.SessionLocal() as s:
        chi_nhanh = s.scalars(select(ChiNhanh).order_by(ChiNhanh.ma_cn)).all()
        if ma_cn not in {c.ma_cn for c in chi_nhanh}:
            ma_cn = None
        dc = services.doi_chieu(s, ma_cn)
    cac_cn = [c for c in chi_nhanh if not ma_cn or c.ma_cn == ma_cn]
    nhom = {c.ma_cn: [d for d in dc if d["ma_cn"] == c.ma_cn] for c in cac_cn}
    return render_template("ton_kho.html", chi_nhanh=chi_nhanh, cac_cn=cac_cn, nhom=nhom, ma_cn=ma_cn,
                           co_chon_cn=pham_vi_cn() is None,
                           so_khop=sum(1 for d in dc if d["khop"]), tong_dong=len(dc))


@bp.route("/nhat-ky-kho")
@can_dang_nhap
def nhat_ky_kho():
    ma_cn = pham_vi_cn() or request.args.get("cn") or ""
    loai = request.args.get("loai") or ""
    ma_don = (request.args.get("ma_don") or "").strip().upper()
    with db.SessionLocal() as s:
        chi_nhanh = s.scalars(select(ChiNhanh).order_by(ChiNhanh.ma_cn)).all()
        q = select(GiaoDichKho).order_by(GiaoDichKho.id)
        if ma_cn:
            q = q.where(GiaoDichKho.ma_cn == ma_cn)
        if loai:
            q = q.where(GiaoDichKho.loai == loai)
        if ma_don:
            q = q.where(GiaoDichKho.ma_don == ma_don)
        ds = s.scalars(q).all()
        ten_nl = {n.ma_nl: (n.ten_nl, n.don_vi) for n in s.scalars(select(NguyenLieu))}
        ten_cn = {c.ma_cn: c.ten_ngan for c in chi_nhanh}
    return render_template("nhat_ky_kho.html", ds=ds, ten_nl=ten_nl, ten_cn=ten_cn, chi_nhanh=chi_nhanh,
                           f_cn=ma_cn, f_loai=loai, f_don=ma_don, co_chon_cn=pham_vi_cn() is None,
                           loai_ds=[services.TRU, services.HOAN, services.CANH_BAO, services.BO_QUA])


# ------------------------------------------------------------------ danh mục và BOM

@bp.route("/danh-muc-bom")
@can_dang_nhap
def danh_muc_bom():
    with db.SessionLocal() as s:
        mon = s.scalars(select(Mon).order_by(Mon.ma_mon)).all()
        nl = {n.ma_nl: n for n in s.scalars(select(NguyenLieu).order_by(NguyenLieu.ma_nl))}
        bom = s.scalars(select(Bom).order_by(Bom.ma_mon, Bom.id)).all()
    ten_mon = {m.ma_mon: m.ten_mon for m in mon}
    return render_template("danh_muc_bom.html", mon=mon, nl=nl, bom=bom, ten_mon=ten_mon,
                           duoc_sua=pham_vi_cn() is None)


@bp.post("/bom/<int:id_bom>/sua")
@chi_toan_chuoi
def sua_bom(id_bom):
    try:
        dm = float(request.form.get("dinh_muc", "").replace(",", "."))
        if dm <= 0:
            raise ValueError
    except ValueError:
        flash("Định mức phải là số lớn hơn 0.", "bad")
        return redirect(url_for("jsois.danh_muc_bom"))
    with db.SessionLocal.begin() as s:
        b = s.get(Bom, id_bom)
        if b is None:
            abort(404)
        b.dinh_muc = dm
    flash("Đã cập nhật định mức. Chỉ áp dụng cho các đơn xác nhận từ bây giờ, đơn đã trừ kho không đổi.", "ok")
    return redirect(url_for("jsois.danh_muc_bom"))


@bp.post("/bom/them")
@chi_toan_chuoi
def them_bom():
    ma_mon, ma_nl = request.form.get("ma_mon"), request.form.get("ma_nl")
    try:
        dm = float(request.form.get("dinh_muc", "").replace(",", "."))
        if dm <= 0:
            raise ValueError
    except ValueError:
        flash("Định mức phải là số lớn hơn 0.", "bad")
        return redirect(url_for("jsois.danh_muc_bom"))
    try:
        with db.SessionLocal.begin() as s:
            if s.get(Mon, ma_mon) is None or s.get(NguyenLieu, ma_nl) is None:
                raise LoiNghiepVu("Món hoặc nguyên liệu không hợp lệ.")
            s.add(Bom(ma_mon=ma_mon, ma_nl=ma_nl, dinh_muc=dm))
    except IntegrityError:
        flash("Món này đã có nguyên liệu đó trong BOM. Hãy sửa định mức của dòng hiện có.", "bad")
        return redirect(url_for("jsois.danh_muc_bom"))
    except LoiNghiepVu as e:
        flash(str(e), "bad")
        return redirect(url_for("jsois.danh_muc_bom"))
    flash("Đã thêm dòng định mức vào BOM.", "ok")
    return redirect(url_for("jsois.danh_muc_bom"))


@bp.post("/mon/them")
@chi_toan_chuoi
def them_mon():
    ten = (request.form.get("ten_mon") or "").strip()
    dvt = (request.form.get("dvt") or "").strip() or "Phần"
    try:
        gia = int(request.form.get("gia", ""))
        if not ten or gia <= 0:
            raise ValueError
    except ValueError:
        flash("Cần nhập tên món và giá bán lớn hơn 0.", "bad")
        return redirect(url_for("jsois.danh_muc_bom"))

    def ghi(s):
        so = max((int(m[1:]) for m in s.scalars(select(Mon.ma_mon)) if m[1:].isdigit()), default=0)
        s.add(Mon(ma_mon=f"M{so + 1:02d}", ten_mon=ten, dvt=dvt, gia=gia))

    _chay_ghi(ghi)
    flash("Đã thêm món mới. Hãy thêm định mức nguyên liệu cho món trước khi bán.", "ok")
    return redirect(url_for("jsois.danh_muc_bom"))
