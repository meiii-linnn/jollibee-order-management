"""Xuất dữ liệu dashboard ra Excel. Mỗi sheet là một Excel Table với dữ liệu tĩnh (không công thức),
nên Power BI (Get data → Excel workbook) đọc được ngay từng bảng."""
from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from sqlalchemy import select

import jsois_services as services
from jsois_models import ChiNhanh, DonHang, GiaoDichKho, Kenh, NguyenLieu

DINH_DANG_GIO = "dd/mm/yyyy hh:mm"
DINH_DANG_SO = "#,##0.##"


def _bang(ws, ten_bang: str, dong_dau: int, tieu_de: list[str], dong: list[list], dinh_dang: dict[int, str] | None = None):
    """Ghi tiêu đề + dữ liệu bắt đầu từ cột A, dòng dong_dau, rồi gói thành Excel Table."""
    for j, t in enumerate(tieu_de, start=1):
        ws.cell(row=dong_dau, column=j, value=t)
    for i, d in enumerate(dong, start=dong_dau + 1):
        for j, v in enumerate(d, start=1):
            c = ws.cell(row=i, column=j, value=v)
            if dinh_dang and j in dinh_dang and v is not None:
                c.number_format = dinh_dang[j]
    cuoi = dong_dau + max(len(dong), 1)  # bảng rỗng vẫn giữ 1 dòng trống để Excel không báo lỗi
    ref = f"A{dong_dau}:{get_column_letter(len(tieu_de))}{cuoi}"
    bang = Table(displayName=ten_bang, ref=ref)
    bang.tableStyleInfo = TableStyleInfo(name="TableStyleMedium3", showRowStripes=True)
    ws.add_table(bang)
    for j, t in enumerate(tieu_de, start=1):
        do_rong = max([len(str(t))] + [len(str(d[j - 1])) for d in dong if d[j - 1] is not None] + [8])
        ws.column_dimensions[get_column_letter(j)].width = min(do_rong + 3, 52)
    ws.freeze_panes = ws.cell(row=dong_dau + 1, column=1)
    for c in ws[dong_dau][:len(tieu_de)]:
        c.alignment = Alignment(wrap_text=True, vertical="center")
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="D7192D")


def tao_excel(s, ma_cn: str | None, bay_gio) -> BytesIO:
    chi_nhanh = s.scalars(select(ChiNhanh).order_by(ChiNhanh.ma_cn)).all()
    ten_cn = {c.ma_cn: c.ten_cn for c in chi_nhanh}
    ten_kenh = {k.ma_kenh: k.ten_kenh for k in s.scalars(select(Kenh).order_by(Kenh.ma_kenh))}
    ten_nl = {n.ma_nl: n.ten_nl for n in s.scalars(select(NguyenLieu))}
    tk = services.thong_ke(s, ma_cn)
    dc = services.doi_chieu(s, ma_cn)
    q_don = select(DonHang).order_by(DonHang.ma_don)
    q_log = select(GiaoDichKho).order_by(GiaoDichKho.id)
    if ma_cn:
        q_don, q_log = q_don.where(DonHang.ma_cn == ma_cn), q_log.where(GiaoDichKho.ma_cn == ma_cn)
    don, nhat_ky = s.scalars(q_don).all(), s.scalars(q_log).all()
    pham_vi = f"{ten_cn[ma_cn]} ({ma_cn})" if ma_cn else "Toàn chuỗi (tất cả chi nhánh)"

    wb = Workbook()
    ws = wb.active
    ws.title = "Tổng quan"
    ws["A1"], ws["A1"].font = "J-SOIS · Tổng quan đơn hàng và tồn kho", Font(bold=True, size=14, color="D7192D")
    ws["A2"] = f"Phạm vi: {pham_vi} · Xuất lúc {bay_gio:%H:%M %d/%m/%Y}"
    ws["A2"].font = Font(italic=True, color="6B625C")
    tt = tk["theo_trang_thai"]
    _bang(ws, "TongQuan", 4, ["Chỉ số", "Giá trị"], [
        ["Tổng số đơn", tk["tong"]],
        ["Đơn đã xác nhận", len(tt[services.DA_XN])],
        ["Đơn chờ xác nhận", len(tt[services.CHO])],
        ["Đơn đã hủy", len(tt[services.DA_HUY])],
        ["Giá trị đơn xác nhận (đ)", tk["gia_tri_xac_nhan"]],
        ["Số dòng tồn kho đối chiếu khớp", sum(1 for d in dc if d["khop"])],
        ["Tổng số dòng tồn kho đối chiếu", len(dc)],
    ], {2: "#,##0"})
    ws.freeze_panes = None
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 16

    ws = wb.create_sheet("Đơn theo kênh")
    _bang(ws, "DonTheoKenh", 1, ["Mã kênh", "Tên kênh", "Số đơn"],
          [[k, ten_kenh[k], n] for k, n in tk["theo_kenh"].items()])

    ws = wb.create_sheet("Đơn theo chi nhánh")
    _bang(ws, "DonTheoChiNhanh", 1, ["Mã chi nhánh", "Chi nhánh", "Số đơn"],
          [[c, ten_cn[c], n] for c, n in tk["theo_cn"].items() if not ma_cn or c == ma_cn])

    ws = wb.create_sheet("Tồn kho đối chiếu")
    _bang(ws, "TonKhoDoiChieu", 1,
          ["Mã chi nhánh", "Chi nhánh", "Mã nguyên liệu", "Nguyên liệu", "Đơn vị", "Tồn đầu kỳ", "Tổng trừ", "Tổng hoàn",
           "Tồn đối chiếu", "Tồn hiện tại", "Đối chiếu", "Sắp hết"],
          [[d["ma_cn"], ten_cn[d["ma_cn"]], d["ma_nl"], d["ten_nl"], d["don_vi"], d["dau_ky"], d["tru"], d["hoan"],
            d["doi_chieu"], d["hien_tai"], "Khớp" if d["khop"] else "Lệch", "Có" if d["sap_het"] else "Không"] for d in dc],
          {j: DINH_DANG_SO for j in range(6, 11)})

    ws = wb.create_sheet("Danh sách đơn")
    _bang(ws, "DanhSachDon", 1,
          ["Mã đơn", "Mã tham chiếu", "Mã kênh", "Mã chi nhánh", "Chi nhánh", "Trạng thái", "Đã chế biến", "Tổng tiền (đ)",
           "Tạo lúc", "Xác nhận lúc", "Hủy lúc", "Cảnh báo"],
          [[d.ma_don, d.ma_tham_chieu, d.ma_kenh, d.ma_cn, ten_cn[d.ma_cn], d.trang_thai,
            "Có" if d.da_che_bien else "Không", d.tong_tien, d.tao_luc, d.xac_nhan_luc, d.huy_luc, d.canh_bao or ""]
           for d in don], {8: "#,##0", 9: DINH_DANG_GIO, 10: DINH_DANG_GIO, 11: DINH_DANG_GIO})

    ws = wb.create_sheet("Nhật ký kho")
    _bang(ws, "NhatKyKho", 1,
          ["Mã giao dịch", "Thời gian", "Mã đơn", "Mã chi nhánh", "Mã nguyên liệu", "Nguyên liệu", "Loại", "Số lượng",
           "Tồn trước", "Tồn sau", "Ghi chú"],
          [[g.ma_gd, g.thoi_gian, g.ma_don or "", g.ma_cn, g.ma_nl or "", ten_nl.get(g.ma_nl, ""), g.loai, g.so_luong,
            g.ton_truoc, g.ton_sau, g.ghi_chu] for g in nhat_ky],
          {2: DINH_DANG_GIO, 8: DINH_DANG_SO, 9: DINH_DANG_SO, 10: DINH_DANG_SO})

    bo_nho = BytesIO()
    wb.save(bo_nho)
    bo_nho.seek(0)
    return bo_nho
