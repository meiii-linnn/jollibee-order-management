"""Nghiệp vụ: nhận đơn, xác nhận (trừ kho theo BOM), hủy (hoàn kho), thống kê, đối chiếu.

Quy tắc chính (Phụ lục D và yêu cầu FR-05 đến FR-09):
- Nhận đơn chưa làm thay đổi tồn kho.
- Xác nhận: Qi = Σ qj × bij; đủ toàn bộ nguyên liệu mới trừ, thiếu dù một loại thì cảnh báo,
  không trừ kho, đơn giữ trạng thái "Chờ xác nhận".
- Hủy trước khi chế biến: hoàn đúng lượng đã trừ, đúng một lần. Hủy sau khi bắt đầu chế biến: không hoàn.
- Gửi lại cùng một yêu cầu không làm trùng đơn, không trừ hay hoàn thêm.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from jsois_models import (Bom, ChiNhanh, ChiTietDon, DonHang, GiaoDichKho, Kenh, Mon, NguyenLieu, TonKho)

CHO, DA_XN, DA_HUY = "Chờ xác nhận", "Đã xác nhận", "Đã hủy"
TRU, HOAN, CANH_BAO, BO_QUA = "TRỪ", "HOÀN", "CẢNH BÁO", "BỎ QUA"


class LoiNghiepVu(Exception):
    """Lỗi đầu vào hoặc vi phạm quy tắc nghiệp vụ, thông điệp hiển thị được cho người dùng."""


def bay_gio() -> datetime:
    """Giờ Việt Nam (UTC+7), không kèm múi giờ."""
    return (datetime.now(timezone.utc) + timedelta(hours=7)).replace(tzinfo=None, microsecond=0)


def _so(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".") if float(x).is_integer() else f"{x:,.2f}".replace(",", ".")


# ---------------------------------------------------------------- BOM

def phan_tich_bom(s, items: dict[str, int]) -> list[dict]:
    """Nhu cầu nguyên liệu của một tập món: Qi = Σ qj × bij, giữ thứ tự xuất hiện."""
    ket_qua: dict[str, dict] = {}
    theo_mon: dict[str, list] = {}
    if items:  # một truy vấn cho tất cả món thay vì mỗi món một lần
        for b in s.scalars(select(Bom).where(Bom.ma_mon.in_(list(items))).order_by(Bom.id)):
            theo_mon.setdefault(b.ma_mon, []).append(b)
    for ma_mon, sl in items.items():
        for b in theo_mon.get(ma_mon, []):
            nl = ket_qua.setdefault(b.ma_nl, {"ma_nl": b.ma_nl, "nhu_cau": 0.0, "phan": []})
            nl["nhu_cau"] += sl * b.dinh_muc
            nl["phan"].append(f"{sl} × {_so(b.dinh_muc)}")
    ten = {n.ma_nl: n for n in s.scalars(select(NguyenLieu))}
    for ma_nl, nl in ket_qua.items():
        nl["ten_nl"] = ten[ma_nl].ten_nl
        nl["don_vi"] = ten[ma_nl].don_vi
        nl["cach_tinh"] = " + ".join(nl["phan"])
    return list(ket_qua.values())


def items_cua_don(don: DonHang) -> dict[str, int]:
    kq: dict[str, int] = {}
    for ct in don.chi_tiet:
        kq[ct.ma_mon] = kq.get(ct.ma_mon, 0) + ct.so_luong
    return kq


# ---------------------------------------------------------------- Nhật ký

def _ghi(s, *, ma_don, ma_cn, ma_nl, loai, so_luong=0.0, truoc=None, sau=None, ghi_chu=""):
    s.add(GiaoDichKho(ma_don=ma_don, ma_cn=ma_cn, ma_nl=ma_nl, loai=loai, so_luong=so_luong,
                      ton_truoc=truoc, ton_sau=sau, ghi_chu=ghi_chu, thoi_gian=bay_gio()))
    s.flush()


def _khoa_don(s, ma_don: str) -> DonHang:
    don = s.scalars(select(DonHang).where(DonHang.ma_don == ma_don).with_for_update()
                    .execution_options(populate_existing=True)).first()
    if don is None:
        raise LoiNghiepVu(f"Không tìm thấy đơn {ma_don}.")
    return don


def _khoa_ton(s, ma_cn: str, ds_nl) -> dict[str, TonKho]:
    ds = sorted(ds_nl)
    rows = s.scalars(select(TonKho).where(TonKho.ma_cn == ma_cn, TonKho.ma_nl.in_(ds))
                     .order_by(TonKho.ma_nl).with_for_update()
                     .execution_options(populate_existing=True)).all()
    return {r.ma_nl: r for r in rows}


# ---------------------------------------------------------------- Tạo đơn

def _ma_don_ke_tiep(s) -> str:
    cac_ma = s.scalars(select(DonHang.ma_don)).all()
    so = max((int(m[2:]) for m in cac_ma if m[2:].isdigit()), default=0)
    return f"DH{so + 1:03d}"


def ma_tham_chieu_ke_tiep(s, ma_kenh: str) -> str:
    tien_to = f"{ma_kenh}-"
    cac_ma = s.scalars(select(DonHang.ma_tham_chieu).where(DonHang.ma_tham_chieu.like(tien_to + "%"))).all()
    so = max((int(m[len(tien_to):]) for m in cac_ma if m[len(tien_to):].isdigit()), default=0)
    return f"{tien_to}{so + 1:06d}"


def ma_tham_chieu_ke_tiep_nhieu_kenh(s, cac_kenh: list[str]) -> dict[str, str]:
    """Mã tham chiếu kế tiếp của nhiều kênh chỉ bằng một truy vấn."""
    tat_ca = s.scalars(select(DonHang.ma_tham_chieu)).all()
    kq = {}
    for k in cac_kenh:
        tien_to = f"{k}-"
        so = max((int(m[len(tien_to):]) for m in tat_ca if m.startswith(tien_to) and m[len(tien_to):].isdigit()), default=0)
        kq[k] = f"{tien_to}{so + 1:06d}"
    return kq


def tao_don(s, *, ma_kenh: str, ma_cn: str, items: dict[str, int], ghi_chu: str = "",
            ma_tham_chieu: str | None = None, ma_don: str | None = None) -> tuple[DonHang, bool]:
    """Nhận đơn. Trả về (đơn, tạo_mới). Gửi lại cùng mã tham chiếu thì không tạo trùng."""
    if ma_tham_chieu:
        cu = s.scalars(select(DonHang).where(DonHang.ma_tham_chieu == ma_tham_chieu)).first()
        if cu is not None:
            cu.so_lan_gui_lap += 1
            _ghi(s, ma_don=cu.ma_don, ma_cn=cu.ma_cn, ma_nl=None, loai=BO_QUA,
                 ghi_chu=f"Gửi lại yêu cầu tạo đơn {ma_tham_chieu}. Không tạo đơn mới, tồn không đổi")
            return cu, False

    if s.get(Kenh, ma_kenh) is None:
        raise LoiNghiepVu("Kênh đặt hàng không hợp lệ.")
    if s.get(ChiNhanh, ma_cn) is None:
        raise LoiNghiepVu("Chi nhánh không hợp lệ.")
    items = {k: int(v) for k, v in items.items() if int(v) > 0}
    if not items:
        raise LoiNghiepVu("Đơn phải có ít nhất một món.")
    tong = 0
    chi_tiet = []
    for ma_mon, sl in items.items():
        mon = s.get(Mon, ma_mon)
        if mon is None:
            raise LoiNghiepVu(f"Món {ma_mon} không tồn tại.")
        tong += mon.gia * sl
        chi_tiet.append(ChiTietDon(ma_mon=ma_mon, so_luong=sl, don_gia=mon.gia))

    if not ma_don or s.get(DonHang, ma_don) is not None:
        ma_don = _ma_don_ke_tiep(s)
    don = DonHang(ma_don=ma_don, ma_tham_chieu=ma_tham_chieu or ma_tham_chieu_ke_tiep(s, ma_kenh),
                  ma_kenh=ma_kenh, ma_cn=ma_cn, trang_thai=CHO, ghi_chu=(ghi_chu or None),
                  tong_tien=tong, tao_luc=bay_gio(), chi_tiet=chi_tiet)
    s.add(don)
    s.flush()
    return don, True


# ---------------------------------------------------------------- Xác nhận

def xac_nhan(s, ma_don: str) -> dict:
    """Xác nhận đơn. Trả về dict có khóa 'ket_qua': ok | thieu | da_xac_nhan | da_huy."""
    don = _khoa_don(s, ma_don)
    if don.trang_thai == DA_XN:
        _ghi(s, ma_don=don.ma_don, ma_cn=don.ma_cn, ma_nl=None, loai=BO_QUA,
             ghi_chu="Đơn đã xác nhận trước đó. Không trừ kho lần nữa")
        return {"ket_qua": "da_xac_nhan", "don": don}
    if don.trang_thai == DA_HUY:
        return {"ket_qua": "da_huy", "don": don}

    nhu_cau = phan_tich_bom(s, items_cua_don(don))
    ton = _khoa_ton(s, don.ma_cn, [n["ma_nl"] for n in nhu_cau])
    thieu = [n for n in nhu_cau if ton[n["ma_nl"]].ton_hien_tai < n["nhu_cau"]]

    if thieu:
        for n in thieu:
            hien = ton[n["ma_nl"]].ton_hien_tai
            _ghi(s, ma_don=don.ma_don, ma_cn=don.ma_cn, ma_nl=n["ma_nl"], loai=CANH_BAO,
                 truoc=hien, sau=hien,
                 ghi_chu=f"Cần {_so(n['nhu_cau'])}, còn {_so(hien)}. Không trừ kho")
        don.canh_bao = "Thiếu " + ", ".join(n["ten_nl"].lower() for n in thieu)
        s.flush()
        return {"ket_qua": "thieu", "don": don, "thieu": [
            {"ten_nl": n["ten_nl"], "can": n["nhu_cau"], "con": ton[n["ma_nl"]].ton_hien_tai,
             "don_vi": n["don_vi"]} for n in thieu]}

    for n in nhu_cau:
        t = ton[n["ma_nl"]]
        truoc = t.ton_hien_tai
        t.ton_hien_tai = truoc - n["nhu_cau"]
        _ghi(s, ma_don=don.ma_don, ma_cn=don.ma_cn, ma_nl=n["ma_nl"], loai=TRU, so_luong=-n["nhu_cau"],
             truoc=truoc, sau=t.ton_hien_tai, ghi_chu=f"Trừ theo BOM: {n['cach_tinh']}")
    don.trang_thai = DA_XN
    don.canh_bao = None
    don.xac_nhan_luc = bay_gio()
    s.flush()
    return {"ket_qua": "ok", "don": don}


def xac_nhan_dong_thoi(s, ds_ma_don: list[str]) -> list[dict]:
    """Nhiều đơn cùng yêu cầu xác nhận: xử lý lần lượt theo thứ tự ghi nhận (mã đơn tăng dần)."""
    thu_tu = sorted(set(ds_ma_don), key=lambda m: (len(m), m))
    return [xac_nhan(s, m) for m in thu_tu]


# ---------------------------------------------------------------- Chế biến và hủy

def bat_dau_che_bien(s, ma_don: str) -> DonHang:
    don = _khoa_don(s, ma_don)
    if don.trang_thai != DA_XN:
        raise LoiNghiepVu("Chỉ đơn đã xác nhận mới bắt đầu chế biến.")
    don.da_che_bien = True
    s.flush()
    return don


def huy(s, ma_don: str) -> dict:
    """Hủy đơn. ket_qua: huy_chua_tru | hoan_kho | huy_khong_hoan | da_huy_truoc_do."""
    don = _khoa_don(s, ma_don)
    if don.trang_thai == DA_HUY:
        don.so_lan_gui_lap += 1
        ghi_chu = "Gửi lại lệnh hủy, đã hoàn" if don.da_hoan else "Gửi lại lệnh hủy, không hoàn thêm"
        _ghi(s, ma_don=don.ma_don, ma_cn=don.ma_cn, ma_nl=None, loai=BO_QUA, ghi_chu=ghi_chu)
        return {"ket_qua": "da_huy_truoc_do", "don": don}

    if don.trang_thai == CHO:
        don.trang_thai, don.huy_luc, don.canh_bao = DA_HUY, bay_gio(), None
        _ghi(s, ma_don=don.ma_don, ma_cn=don.ma_cn, ma_nl=None, loai=BO_QUA,
             ghi_chu="Hủy trước khi trừ kho. Tồn không đổi")
        return {"ket_qua": "huy_chua_tru", "don": don}

    if don.da_che_bien:
        don.trang_thai, don.huy_luc = DA_HUY, bay_gio()
        _ghi(s, ma_don=don.ma_don, ma_cn=don.ma_cn, ma_nl=None, loai=BO_QUA,
             ghi_chu="Đã bắt đầu chế biến. Không hoàn kho")
        return {"ket_qua": "huy_khong_hoan", "don": don}

    # Đã xác nhận, chưa chế biến: hoàn đúng lượng đã trừ, đúng một lần.
    da_tru = s.scalars(select(GiaoDichKho).where(GiaoDichKho.ma_don == don.ma_don, GiaoDichKho.loai == TRU)
                       .order_by(GiaoDichKho.id)).all()
    ton = _khoa_ton(s, don.ma_cn, [g.ma_nl for g in da_tru])
    for g in da_tru:
        t = ton[g.ma_nl]
        truoc = t.ton_hien_tai
        t.ton_hien_tai = truoc + (-g.so_luong)
        _ghi(s, ma_don=don.ma_don, ma_cn=don.ma_cn, ma_nl=g.ma_nl, loai=HOAN, so_luong=-g.so_luong,
             truoc=truoc, sau=t.ton_hien_tai, ghi_chu="Hoàn kho do hủy đơn")
    don.da_hoan = True
    don.trang_thai, don.huy_luc = DA_HUY, bay_gio()
    s.flush()
    return {"ket_qua": "hoan_kho", "don": don}


# ---------------------------------------------------------------- Thống kê và đối chiếu

def thong_ke(s, ma_cn: str | None = None) -> dict:
    q = select(DonHang)
    if ma_cn:
        q = q.where(DonHang.ma_cn == ma_cn)
    don = s.scalars(q.order_by(DonHang.ma_don)).all()
    theo_tt = {CHO: [], DA_XN: [], DA_HUY: []}
    for d in don:
        theo_tt[d.trang_thai].append(d.ma_don)
    theo_kenh = {k.ma_kenh: 0 for k in s.scalars(select(Kenh).order_by(Kenh.ma_kenh))}
    theo_cn = {c.ma_cn: 0 for c in s.scalars(select(ChiNhanh).order_by(ChiNhanh.ma_cn))}
    for d in don:
        theo_kenh[d.ma_kenh] += 1
        theo_cn[d.ma_cn] += 1
    return {
        "tong": len(don), "theo_trang_thai": theo_tt, "theo_kenh": theo_kenh, "theo_cn": theo_cn,
        "gia_tri_xac_nhan": sum(d.tong_tien for d in don if d.trang_thai == DA_XN),
    }


def doi_chieu(s, ma_cn: str | None = None) -> list[dict]:
    """Tồn đối chiếu = Tồn đầu kỳ − ΣTRỪ + ΣHOÀN, so với tồn hiện tại."""
    q = select(TonKho).order_by(TonKho.ma_cn, TonKho.ma_nl)
    if ma_cn:
        q = q.where(TonKho.ma_cn == ma_cn)
    nl = {n.ma_nl: n for n in s.scalars(select(NguyenLieu))}
    tong = {(r[0], r[1], r[2]): r[3] for r in s.execute(
        select(GiaoDichKho.ma_cn, GiaoDichKho.ma_nl, GiaoDichKho.loai, func.sum(GiaoDichKho.so_luong))
        .where(GiaoDichKho.loai.in_([TRU, HOAN])).group_by(GiaoDichKho.ma_cn, GiaoDichKho.ma_nl, GiaoDichKho.loai))}
    dm_max = dict(s.execute(select(Bom.ma_nl, func.max(Bom.dinh_muc)).group_by(Bom.ma_nl)).all())
    he_so = {ma: (dm_max.get(ma) or 0) for ma in nl}
    ket_qua = []
    for t in s.scalars(q):
        tru = -(tong.get((t.ma_cn, t.ma_nl, TRU)) or 0)
        hoan = tong.get((t.ma_cn, t.ma_nl, HOAN)) or 0
        doi = t.ton_dau_ky - tru + hoan
        ket_qua.append({
            "ma_cn": t.ma_cn, "ma_nl": t.ma_nl, "ten_nl": nl[t.ma_nl].ten_nl, "don_vi": nl[t.ma_nl].don_vi,
            "dau_ky": t.ton_dau_ky, "tru": tru, "hoan": hoan, "hien_tai": t.ton_hien_tai,
            "doi_chieu": doi, "khop": abs(doi - t.ton_hien_tai) < 1e-9,
            "sap_het": t.ton_hien_tai < 2 * he_so[t.ma_nl],
        })
    return ket_qua


def canh_bao_dang_mo(s, ma_cn: str | None = None) -> list[DonHang]:
    q = select(DonHang).where(DonHang.trang_thai == CHO, DonHang.canh_bao.is_not(None))
    if ma_cn:
        q = q.where(DonHang.ma_cn == ma_cn)
    return list(s.scalars(q.order_by(DonHang.ma_don)))


def so_dong(x: float) -> str:
    return _so(x)
