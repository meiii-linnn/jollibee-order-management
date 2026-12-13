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
    dang_nhap(client, "CN01")
    html = client.get("/don-hang").get_data(as_text=True)
    assert "/don-hang/DH001" in html and "/don-hang/DH002" in html
    assert "/don-hang/DH003" not in html and "/don-hang/DH004" not in html
    assert client.get("/don-hang/DH003").status_code == 403
    assert client.post("/don-hang/DH003/xac-nhan").status_code == 403
    assert don("DH003").trang_thai == services.CHO and ton("CN02", "NL05") == 3
    # vào chi nhánh nào thì đơn mới luôn thuộc chi nhánh đó, dù gửi lên CN02
    r = client.post("/don-hang/tao", data={"kenh": "POS", "cn": "CN02", "sl_M05": "1"})
    assert r.status_code == 302
    with db.SessionLocal() as s:
        moi = s.scalars(select(DonHang).order_by(DonHang.ma_don.desc())).first()
    assert moi.ma_cn == "CN01" and moi.ma_don == "DH005"
    # chi nhánh khác: không thấy đơn của CN01, tồn kho và nhật ký chỉ của chi nhánh mình
    c2 = app.test_client()
    dang_nhap(c2, "CN02")
    assert c2.get("/don-hang/DH001").status_code == 403
    html2 = c2.get("/ton-kho").get_data(as_text=True)
    assert c2.get("/ton-kho").status_code == 200 and "Pasteur" not in html2.split("<main")[1]
    # chức năng dùng chung cả chuỗi chỉ có ở chế độ Toàn chuỗi
    for url in ("/khoi-tao-lai", "/don-hang/nap-mau", "/mon/them"):
        assert c2.post(url).status_code == 403, url
    assert client.post("/bom/1/sua", data={"dinh_muc": "2"}).status_code == 403
    assert ton("CN01", "NL01") == 50 and don("DH001") is not None  # không có gì bị đặt lại
    c3 = app.test_client()
    dang_nhap(c3, "ALL")
    assert c3.post("/bom/1/sua", data={"dinh_muc": "2"}).status_code == 302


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
def test_chon_chi_nhanh_de_vao(app, client):
    assert client.get("/don-hang").status_code == 302  # chưa chọn thì chuyển về trang chọn chi nhánh
    html = client.get("/dang-nhap").get_data(as_text=True)
    assert "Jollibee Pasteur" in html and "Trần Hưng Đạo" in html and "Toàn chuỗi" in html
    assert "mật khẩu" not in html.lower() and "tên đăng nhập" not in html.lower()
    assert "không hợp lệ" in client.post("/dang-nhap", data={"lua_chon": "CN99"}).get_data(as_text=True)
    assert client.get("/don-hang").status_code == 302
    assert dang_nhap(client, "CN02").headers["Location"].endswith("/don-hang")
    assert dang_nhap(client, "ALL").headers["Location"].endswith("/")


def test_tong_quan_theo_chi_nhanh(app, client, nap_4_don):
    chay(services.xac_nhan, "DH001")
    chay(services.xac_nhan, "DH003")
    dang_nhap(client, "CN01")
    html = client.get("/").get_data(as_text=True)
    assert "Tổng quan chi nhánh" in html and "Khởi tạo lại dữ liệu" not in html
    assert client.get("/?cn=CN02").get_data(as_text=True) == html  # không xem lẫn được chi nhánh khác
    dang_nhap(client, "ALL")
    assert "Tổng quan chuỗi" in client.get("/").get_data(as_text=True)


def _mo_excel(resp):
    from io import BytesIO
    from openpyxl import load_workbook
    assert resp.status_code == 200
    assert resp.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert ".xlsx" in resp.headers["Content-Disposition"]
    return load_workbook(BytesIO(resp.data))


def _bang(wb, ten_sheet):
    ws = wb[ten_sheet]
    (ten_bang, ref), = ws.tables.items()
    return [[c.value for c in r] for r in ws[ref]], ten_bang


def test_xuat_excel_dashboard(app, client, nap_4_don):
    assert client.get("/tong-quan/xuat-excel").status_code == 302  # chưa vào thì không tải được
    chay(services.xac_nhan, "DH001")
    chay(services.xac_nhan_dong_thoi, ["DH003", "DH004"])
    chay(services.xac_nhan, "DH002")
    chay(services.huy, "DH002")
    dang_nhap(client, "ALL")
    wb = _mo_excel(client.get("/tong-quan/xuat-excel"))
    assert wb.sheetnames == ["Tổng quan", "Đơn theo kênh", "Đơn theo chi nhánh", "Tồn kho đối chiếu", "Danh sách đơn", "Nhật ký kho"]
    tq, ten = _bang(wb, "Tổng quan")
    assert ten == "TongQuan" and dict(tq[1:]) == {
        "Tổng số đơn": 4, "Đơn đã xác nhận": 2, "Đơn chờ xác nhận": 1, "Đơn đã hủy": 1,
        "Giá trị đơn xác nhận (đ)": 190000, "Số dòng tồn kho đối chiếu khớp": 20, "Tổng số dòng tồn kho đối chiếu": 20}
    assert dict((r[0], r[2]) for r in _bang(wb, "Đơn theo kênh")[0][1:]) == {"POS": 1, "WEB": 2, "DEL": 1}
    assert dict((r[0], r[2]) for r in _bang(wb, "Đơn theo chi nhánh")[0][1:]) == {"CN01": 2, "CN02": 2}
    ton_kho, _ = _bang(wb, "Tồn kho đối chiếu")
    assert len(ton_kho) == 21 and all(r[10] == "Khớp" for r in ton_kho[1:])
    cn2 = {r[2]: r[9] for r in ton_kho[1:] if r[0] == "CN02"}
    assert cn2["NL05"] == 1 and cn2["NL04"] == 8
    don_ds, _ = _bang(wb, "Danh sách đơn")
    assert [r[0] for r in don_ds[1:]] == ["DH001", "DH002", "DH003", "DH004"]
    assert [r[5] for r in don_ds[1:]] == ["Đã xác nhận", "Đã hủy", "Đã xác nhận", "Chờ xác nhận"]
    assert len(_bang(wb, "Nhật ký kho")[0]) - 1 == len(log())
    # dữ liệu tĩnh (không công thức) để Power BI đọc được giá trị
    assert not any(c.data_type == "f" for ws in wb for row in ws.iter_rows() for c in row)
    # lọc theo chi nhánh; vào theo chi nhánh thì luôn bị giới hạn ở chi nhánh đó
    wb1 = _mo_excel(client.get("/tong-quan/xuat-excel?cn=CN01"))
    assert dict(_bang(wb1, "Tổng quan")[0][1:])["Tổng số đơn"] == 2
    assert len(_bang(wb1, "Tồn kho đối chiếu")[0]) == 11
    c2 = app.test_client()
    dang_nhap(c2, "CN02")
    wb2 = _mo_excel(c2.get("/tong-quan/xuat-excel?cn=CN01"))
    assert {r[3] for r in _bang(wb2, "Danh sách đơn")[0][1:]} == {"CN02"}


def test_xuat_excel_khi_chua_co_don(app, client):
    dang_nhap(client)
    wb = _mo_excel(client.get("/tong-quan/xuat-excel"))
    assert dict(_bang(wb, "Tổng quan")[0][1:])["Tổng số đơn"] == 0
    assert len(wb["Danh sách đơn"].tables) == 1


def test_giao_dien_khong_chua_chu_demo(app, client, nap_4_don):
    html = client.get("/dang-nhap").get_data(as_text=True).lower()
    assert "demo" not in html
    dang_nhap(client)
    for url in ("/", "/don-hang", "/don-hang/DH001", "/ton-kho", "/nhat-ky-kho", "/danh-muc-bom"):
        html = client.get(url).get_data(as_text=True).lower()
        assert "demo" not in html, url
