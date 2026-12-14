"""Bộ dữ liệu mô phỏng theo Phụ lục D (2 chi nhánh, 3 kênh, 5 món, 10 nguyên liệu)."""
from sqlalchemy import func, select

import jsois_db as db
from jsois_models import Base, Bom, ChiNhanh, Kenh, Mon, NguyenLieu, TonKho

KENH = [
    ("POS", "Đặt hàng tại quầy"),
    ("WEB", "Website/App Jollibee Vietnam"),
    ("DEL", "Nền tảng giao đồ ăn beFood"),
]

CHI_NHANH = [
    ("CN01", "Jollibee Pasteur", "JBVN003", "194D Pasteur, phường Xuân Hòa, TP.HCM"),
    ("CN02", "Jollibee Trần Hưng Đạo", "JBVN004", "354–356 Trần Hưng Đạo, phường Chợ Quán, TP.HCM"),
]

MON = [
    ("M01", "Gà Giòn Vui Vẻ (1 miếng)", "Miếng", 33000),
    ("M02", "Mì Ý Sốt Cay vừa", "Phần", 40000),
    ("M03", "Burger Tôm", "Cái", 40000),
    ("M04", "Khoai tây chiên vừa", "Phần", 20000),
    ("M05", "Pepsi vừa", "Ly", 12000),
]

NGUYEN_LIEU = [
    ("NL01", "Gà sơ chế", "Miếng"),
    ("NL02", "Mì Ý", "g"),
    ("NL03", "Sốt mì Ý cay", "g"),
    ("NL04", "Bánh burger", "Cái"),
    ("NL05", "Nhân tôm", "Miếng"),
    ("NL06", "Khoai tây", "g"),
    ("NL07", "Dầu chiên", "ml"),
    ("NL08", "Pepsi", "ml"),
    ("NL09", "Ly vừa", "Cái"),
    ("NL10", "Mayonnaise", "g"),
]

# (món, nguyên liệu, định mức cho 1 phần)
BOM = [
    ("M01", "NL01", 1), ("M01", "NL07", 30),
    ("M02", "NL02", 150), ("M02", "NL03", 80),
    ("M03", "NL04", 1), ("M03", "NL05", 1), ("M03", "NL10", 15), ("M03", "NL07", 20),
    ("M04", "NL06", 100), ("M04", "NL07", 20),
    ("M05", "NL08", 350), ("M05", "NL09", 1),
]

# nguyên liệu -> (tồn đầu kỳ CN01, tồn đầu kỳ CN02)
TON_DAU = {
    "NL01": (50, 30), "NL02": (3000, 2000), "NL03": (1600, 1000), "NL04": (20, 10), "NL05": (20, 3),
    "NL06": (4000, 2500), "NL07": (5000, 3000), "NL08": (20000, 12000), "NL09": (300, 200), "NL10": (500, 300),
}

# Đơn mẫu DH001..DH008 (D.3). Chỉ DH001-DH004 nằm trong kịch bản chính, còn lại để thử thêm.
DON_MAU = [
    {"ma_don": "DH001", "ma_kenh": "POS", "ma_cn": "CN01", "ma_tham_chieu": "POS-000001", "mon": {"M01": 2, "M04": 1, "M05": 2}},
    {"ma_don": "DH002", "ma_kenh": "WEB", "ma_cn": "CN01", "ma_tham_chieu": "WEB-000001", "mon": {"M02": 1, "M01": 1}},
    {"ma_don": "DH003", "ma_kenh": "DEL", "ma_cn": "CN02", "ma_tham_chieu": "DEL-000001", "mon": {"M03": 2}},
    {"ma_don": "DH004", "ma_kenh": "WEB", "ma_cn": "CN02", "ma_tham_chieu": "WEB-000002", "mon": {"M03": 2}},
    {"ma_don": "DH005", "ma_kenh": "POS", "ma_cn": "CN02", "ma_tham_chieu": "POS-000002", "mon": {"M03": 4}},
    {"ma_don": "DH006", "ma_kenh": "DEL", "ma_cn": "CN01", "ma_tham_chieu": "DEL-000002", "mon": {"M02": 2}},
    {"ma_don": "DH007", "ma_kenh": "POS", "ma_cn": "CN01", "ma_tham_chieu": "POS-000003", "mon": {"M01": 1, "M04": 1, "M05": 1}},
    {"ma_don": "DH008", "ma_kenh": "WEB", "ma_cn": "CN02", "ma_tham_chieu": "WEB-000003", "mon": {"M01": 2, "M05": 1}},
]

# Lựa chọn khi vào hệ thống: không có tài khoản hay phân vai trò, chỉ chọn phạm vi làm việc.
# "cn" là chi nhánh bị giới hạn (None = toàn chuỗi, xem được mọi chi nhánh).
LUA_CHON = {
    "CN01": {"ten": "Jollibee Pasteur", "mo_ta": "194D Pasteur, phường Xuân Hòa, TP.HCM", "cn": "CN01", "viet_tat": "01"},
    "CN02": {"ten": "Jollibee Trần Hưng Đạo", "mo_ta": "354–356 Trần Hưng Đạo, phường Chợ Quán, TP.HCM", "cn": "CN02", "viet_tat": "02"},
    "ALL": {"ten": "Toàn chuỗi", "mo_ta": "Xem và xử lý đơn, kho của cả 2 chi nhánh", "cn": None, "viet_tat": "TC"},
}

# Mã ca kiểm thử: TC-<nhóm>-<số thứ tự>
MA_CA = [
    ("TC-KT-01", "Khởi tạo dữ liệu và tồn đầu kỳ"),
    ("TC-DH-02", "Nhận đơn đa kênh"),
    ("TC-XN-03", "Xác nhận đơn, trừ kho theo BOM"),
    ("TC-TT-04", "Thiếu nguyên liệu"),
    ("TC-DT-05", "Xác nhận đồng thời, tranh tồn"),
    ("TC-HH-06", "Hủy đơn, hoàn kho"),
    ("TC-GL-07", "Gửi lại lệnh hủy"),
    ("TC-DB-08", "Đối chiếu Dashboard"),
    ("TC-PB-09", "Phân bổ đơn về chi nhánh"),
    ("TC-CB-10", "Hủy sau khi chế biến, không hoàn"),
    ("TC-TR-11", "Gửi lại tạo đơn cùng mã tham chiếu"),
    ("TC-NG-12", "Không để tồn âm khi đơn đồng thời"),
]


def da_co_du_lieu() -> bool:
    """Kiểm tra nhanh bằng một truy vấn: bảng đã tạo và đã nạp dữ liệu đầu kỳ chưa."""
    try:
        with db.SessionLocal() as s:
            return bool(s.scalar(select(func.count()).select_from(Kenh)))
    except Exception:
        return False


def khoi_tao_du_lieu(lam_moi: bool = False) -> bool:
    """Tạo bảng và nạp dữ liệu đầu kỳ. Trả về True nếu vừa nạp mới."""
    if lam_moi:
        Base.metadata.drop_all(db.engine)
    Base.metadata.create_all(db.engine)
    with db.SessionLocal.begin() as s:
        if s.scalar(select(func.count()).select_from(Kenh)):
            return False
        s.add_all(Kenh(ma_kenh=a, ten_kenh=b) for a, b in KENH)
        s.add_all(ChiNhanh(ma_cn=a, ten_cn=b, ma_cua_hang=c, dia_chi=d) for a, b, c, d in CHI_NHANH)
        s.add_all(Mon(ma_mon=a, ten_mon=b, dvt=c, gia=d) for a, b, c, d in MON)
        s.add_all(NguyenLieu(ma_nl=a, ten_nl=b, don_vi=c) for a, b, c in NGUYEN_LIEU)
        s.flush()
        s.add_all(Bom(ma_mon=a, ma_nl=b, dinh_muc=c) for a, b, c in BOM)
        for ma_nl, (cn1, cn2) in TON_DAU.items():
            s.add(TonKho(ma_cn="CN01", ma_nl=ma_nl, ton_dau_ky=cn1, ton_hien_tai=cn1))
            s.add(TonKho(ma_cn="CN02", ma_nl=ma_nl, ton_dau_ky=cn2, ton_hien_tai=cn2))
    return True
