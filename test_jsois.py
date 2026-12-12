"""12 ca kiểm thử (mã ca TC-<nhóm>-<số>) bám theo kịch bản Phụ lục D.
Ca ngoại lệ: TC-TT-04, TC-GL-07, TC-TR-11, TC-NG-12."""
import threading

from sqlalchemy import func, select

from conftest import dang_nhap
import jsois_db as db
import jsois_seed as seed
import jsois_services as services
from jsois_models import DonHang, GiaoDichKho, TonKho


def ton(ma_cn, ma_nl):
    with db.SessionLocal() as s:
        return s.get(TonKho, (ma_cn, ma_nl)).ton_hien_tai


def don(ma):
    with db.SessionLocal() as s:
        return s.get(DonHang, ma)


def chay(ham, *a, **kw):
    with db.SessionLocal.begin() as s:
        return ham(s, *a, **kw)


def log(ma_don=None, loai=None):
    with db.SessionLocal() as s:
        q = select(GiaoDichKho)
        if ma_don:
            q = q.where(GiaoDichKho.ma_don == ma_don)
        if loai:
            q = q.where(GiaoDichKho.loai == loai)
        return s.scalars(q.order_by(GiaoDichKho.id)).all()


# TC-KT-01 ---------------------------------------------------------------
def test_tc_kt_01_khoi_tao(app):
    from jsois_models import Bom, ChiNhanh, Kenh, Mon, NguyenLieu
    with db.SessionLocal() as s:
        dem = lambda m: s.scalar(select(func.count()).select_from(m))
        assert (dem(Kenh), dem(ChiNhanh), dem(Mon), dem(NguyenLieu), dem(Bom), dem(TonKho), dem(DonHang)) == (3, 2, 5, 10, 12, 20, 0)
        assert all(t.ton_dau_ky == t.ton_hien_tai for t in s.scalars(select(TonKho)))
    assert ton("CN01", "NL01") == 50 and ton("CN02", "NL05") == 3


# TC-DH-02 ---------------------------------------------------------------
def test_tc_dh_02_nhan_don_da_kenh(app, nap_4_don):
    d1, d2, d3, d4 = (don(f"DH00{i}") for i in range(1, 5))
    assert [d.ma_kenh for d in (d1, d2, d3, d4)] == ["POS", "WEB", "DEL", "WEB"]
    assert [d.ma_cn for d in (d1, d2, d3, d4)] == ["CN01", "CN01", "CN02", "CN02"]
    assert [d.tong_tien for d in (d1, d2, d3, d4)] == [110000, 73000, 80000, 80000]
    assert all(d.trang_thai == services.CHO for d in (d1, d2, d3, d4))
    assert ton("CN01", "NL01") == 50 and not log()  # nhận đơn chưa trừ kho


# TC-XN-03 ---------------------------------------------------------------
def test_tc_xn_03_xac_nhan_tru_kho(app, nap_4_don):
    kq = chay(services.xac_nhan, "DH001")
    assert kq["ket_qua"] == "ok" and don("DH001").trang_thai == services.DA_XN
    assert [ton("CN01", n) for n in ("NL01", "NL07", "NL06", "NL08", "NL09")] == [48, 4920, 3900, 19300, 298]
    assert len(log("DH001", services.TRU)) == 5
    dau = next(g for g in log("DH001") if g.ma_nl == "NL07")
    assert (dau.so_luong, dau.ton_truoc, dau.ton_sau) == (-80, 5000, 4920)  # dầu dùng chung: 2×30 + 1×20


# TC-TT-04 (ngoại lệ) ----------------------------------------------------
def test_tc_tt_04_thieu_ton(app, nap_4_don):
    chay(services.xac_nhan, "DH003")
    assert ton("CN02", "NL05") == 1
    truoc = {n: ton("CN02", n) for n in ("NL04", "NL05", "NL07", "NL10")}
    kq = chay(services.xac_nhan, "DH004")
    assert kq["ket_qua"] == "thieu" and kq["thieu"][0]["ten_nl"] == "Nhân tôm"
    d = don("DH004")
    assert d.trang_thai == services.CHO and d.canh_bao == "Thiếu nhân tôm"
    assert {n: ton("CN02", n) for n in truoc} == truoc  # không trừ kho
    cb = log("DH004", services.CANH_BAO)
    assert len(cb) == 1 and "Cần 2, còn 1" in cb[0].ghi_chu and not log("DH004", services.TRU)


# TC-DT-05 ---------------------------------------------------------------
def test_tc_dt_05_xac_nhan_dong_thoi_theo_thu_tu(app, nap_4_don):
    kq = chay(services.xac_nhan_dong_thoi, ["DH004", "DH003"])  # gửi ngược thứ tự
    assert [k["don"].ma_don for k in kq] == ["DH003", "DH004"]
    assert [k["ket_qua"] for k in kq] == ["ok", "thieu"]
    assert (ton("CN02", "NL05"), ton("CN02", "NL04"), ton("CN02", "NL10"), ton("CN02", "NL07")) == (1, 8, 270, 2960)


# TC-HH-06 ---------------------------------------------------------------
def test_tc_hh_06_huy_hoan_kho(app, nap_4_don):
    chay(services.xac_nhan, "DH001")
    chay(services.xac_nhan, "DH002")
    assert (ton("CN01", "NL02"), ton("CN01", "NL01"), ton("CN01", "NL07")) == (2850, 47, 4890)
    kq = chay(services.huy, "DH002")
    assert kq["ket_qua"] == "hoan_kho" and don("DH002").trang_thai == services.DA_HUY and don("DH002").da_hoan
    assert (ton("CN01", "NL02"), ton("CN01", "NL03"), ton("CN01", "NL01"), ton("CN01", "NL07")) == (3000, 1600, 48, 4920)
    assert len(log("DH002", services.HOAN)) == 4


# TC-GL-07 (ngoại lệ) ----------------------------------------------------
def test_tc_gl_07_gui_lai_lenh_huy(app, nap_4_don):
    chay(services.xac_nhan, "DH002")
    chay(services.huy, "DH002")
    sau_huy = {n: ton("CN01", n) for n in ("NL01", "NL02", "NL03", "NL07")}
    kq = chay(services.huy, "DH002")
    assert kq["ket_qua"] == "da_huy_truoc_do"
    assert {n: ton("CN01", n) for n in sau_huy} == sau_huy
    assert len(log("DH002", services.HOAN)) == 4
    assert "đã hoàn" in log("DH002", services.BO_QUA)[-1].ghi_chu


# TC-DB-08 ---------------------------------------------------------------
def test_tc_db_08_kich_ban_day_du_va_dashboard(app, nap_4_don):
    chay(services.xac_nhan, "DH001")
    chay(services.xac_nhan_dong_thoi, ["DH003", "DH004"])
    chay(services.xac_nhan, "DH002")
    chay(services.huy, "DH002")
    chay(services.huy, "DH002")
    with db.SessionLocal() as s:
        tk = services.thong_ke(s)
        dc = services.doi_chieu(s)
    assert tk["tong"] == 4
    assert tk["theo_trang_thai"] == {"Chờ xác nhận": ["DH004"], "Đã xác nhận": ["DH001", "DH003"], "Đã hủy": ["DH002"]}
    assert tk["theo_kenh"] == {"DEL": 1, "POS": 1, "WEB": 2} and tk["theo_cn"] == {"CN01": 2, "CN02": 2}
    assert tk["gia_tri_xac_nhan"] == 190000
    cn1 = {d["ma_nl"]: d["hien_tai"] for d in dc if d["ma_cn"] == "CN01"}
    cn2 = {d["ma_nl"]: d["hien_tai"] for d in dc if d["ma_cn"] == "CN02"}
    assert cn1 == dict(NL01=48, NL02=3000, NL03=1600, NL04=20, NL05=20, NL06=3900, NL07=4920, NL08=19300, NL09=298, NL10=500)
    assert cn2 == dict(NL01=30, NL02=2000, NL03=1000, NL04=8, NL05=1, NL06=2500, NL07=2960, NL08=12000, NL09=200, NL10=270)
    assert all(d["khop"] for d in dc) and len(dc) == 20


# TC-PB-09 ---------------------------------------------------------------
def test_tc_pb_09_phan_bo_chi_nhanh(app, client, nap_4_don):
    dang_nhap(client, "thungan01")
    html = client.get("/don-hang").get_data(as_text=True)
    assert "/don-hang/DH001" in html and "/don-hang/DH002" in html
    assert "/don-hang/DH003" not in html and "/don-hang/DH004" not in html
    assert client.get("/don-hang/DH003").status_code == 403
    assert client.post("/don-hang/DH003/xac-nhan").status_code == 403
    assert don("DH003").trang_thai == services.CHO and ton("CN02", "NL05") == 3
    # chi nhánh của thu ngân luôn bị ép về CN01 dù gửi lên CN02
    r = client.post("/don-hang/tao", data={"kenh": "POS", "cn": "CN02", "sl_M05": "1"})
    assert r.status_code == 302
    with db.SessionLocal() as s:
        moi = s.scalars(select(DonHang).order_by(DonHang.ma_don.desc())).first()
    assert moi.ma_cn == "CN01" and moi.ma_don == "DH005"
    # nhân viên kho không vào được đơn hàng
    c2 = app.test_client()
    dang_nhap(c2, "kho01")
    assert c2.get("/don-hang").status_code == 403 and c2.get("/ton-kho").status_code == 200


# TC-CB-10 ---------------------------------------------------------------
def test_tc_cb_10_huy_sau_che_bien_khong_hoan(app, nap_4_don):
    chay(services.xac_nhan, "DH001")
    chay(services.bat_dau_che_bien, "DH001")
    sau = {n: ton("CN01", n) for n in ("NL01", "NL07", "NL08")}
    kq = chay(services.huy, "DH001")
    assert kq["ket_qua"] == "huy_khong_hoan"
    d = don("DH001")
    assert d.trang_thai == services.DA_HUY and not d.da_hoan
    assert {n: ton("CN01", n) for n in sau} == sau and not log("DH001", services.HOAN)
    with db.SessionLocal() as s:
        assert all(r["khop"] for r in services.doi_chieu(s))  # đối chiếu vẫn khớp


# TC-TR-11 (ngoại lệ) ----------------------------------------------------
def test_tc_tr_11_gui_lai_tao_don_cung_ma(app):
    m = seed.DON_MAU[0]
    d1, moi1 = chay(services.tao_don, ma_kenh=m["ma_kenh"], ma_cn=m["ma_cn"], items=m["mon"], ma_tham_chieu="POS-000001")
    d2, moi2 = chay(services.tao_don, ma_kenh=m["ma_kenh"], ma_cn=m["ma_cn"], items=m["mon"], ma_tham_chieu="POS-000001")
    assert moi1 and not moi2 and d1.ma_don == d2.ma_don
    with db.SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(DonHang)) == 1
    chay(services.xac_nhan, "DH001")
    chay(services.tao_don, ma_kenh="POS", ma_cn="CN01", items=m["mon"], ma_tham_chieu="POS-000001")
    chay(services.xac_nhan, "DH001")  # xác nhận lại cũng không trừ lần hai
    assert ton("CN01", "NL01") == 48 and len(log("DH001", services.TRU)) == 5
    assert don("DH001").so_lan_gui_lap == 2


# TC-NG-12 (ngoại lệ) ----------------------------------------------------
def test_tc_ng_12_khong_ton_am_khi_dong_thoi(app):
    ds = []
    with db.SessionLocal.begin() as s:
        for i in range(4):
            d, _ = services.tao_don(s, ma_kenh="WEB", ma_cn="CN02", items={"M03": 1})
            ds.append(d.ma_don)
    kq, loi = [], []

    def xu_ly(ma):
        try:
            with db.SessionLocal.begin() as s:
                kq.append(services.xac_nhan(s, ma)["ket_qua"])
        except Exception as e:  # pragma: no cover
            loi.append(e)

    luong = [threading.Thread(target=xu_ly, args=(m,)) for m in ds]
    [t.start() for t in luong]
    [t.join() for t in luong]
    assert not loi
    assert sorted(kq) == ["ok", "ok", "ok", "thieu"]
    assert ton("CN02", "NL05") == 0 and ton("CN02", "NL04") == 7
    with db.SessionLocal() as s:
        assert all(r["khop"] and r["hien_tai"] >= 0 for r in services.doi_chieu(s))


# Bổ sung ----------------------------------------------------------------
def test_dang_nhap_sai_va_dung(app, client):
    assert "chưa đúng" in client.post("/dang-nhap", data={"ten_dn": "quanly01", "mat_khau": "sai"}).get_data(as_text=True)
    assert client.get("/don-hang").status_code == 302  # chưa đăng nhập thì chuyển về trang đăng nhập
    assert dang_nhap(client, "thungan02").headers["Location"].endswith("/don-hang")


def test_giao_dien_khong_chua_chu_demo(app, client, nap_4_don):
    dang_nhap(client)
    for url in ("/", "/don-hang", "/don-hang/DH001", "/ton-kho", "/nhat-ky-kho", "/danh-muc-bom", "/dang-nhap"):
        html = client.get(url).get_data(as_text=True).lower()
        assert "demo" not in html, url
