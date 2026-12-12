"""Mô hình dữ liệu (ERD 9 bảng của hệ thống J-SOIS)."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from jsois_db import Base


class Kenh(Base):
    __tablename__ = "kenh"
    ma_kenh: Mapped[str] = mapped_column(String(10), primary_key=True)
    ten_kenh: Mapped[str] = mapped_column(String(100))


class ChiNhanh(Base):
    __tablename__ = "chi_nhanh"
    ma_cn: Mapped[str] = mapped_column(String(10), primary_key=True)
    ten_cn: Mapped[str] = mapped_column(String(100))
    ma_cua_hang: Mapped[str] = mapped_column(String(20), default="")
    dia_chi: Mapped[str] = mapped_column(String(200), default="")

    @property
    def ten_ngan(self) -> str:
        return self.ten_cn.replace("Jollibee ", "")


class Mon(Base):
    __tablename__ = "mon"
    ma_mon: Mapped[str] = mapped_column(String(10), primary_key=True)
    ten_mon: Mapped[str] = mapped_column(String(100))
    dvt: Mapped[str] = mapped_column(String(20))
    gia: Mapped[int] = mapped_column(Integer)


class NguyenLieu(Base):
    __tablename__ = "nguyen_lieu"
    ma_nl: Mapped[str] = mapped_column(String(10), primary_key=True)
    ten_nl: Mapped[str] = mapped_column(String(100))
    don_vi: Mapped[str] = mapped_column(String(20))


class Bom(Base):
    __tablename__ = "bom"
    __table_args__ = (UniqueConstraint("ma_mon", "ma_nl"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma_mon: Mapped[str] = mapped_column(ForeignKey("mon.ma_mon"))
    ma_nl: Mapped[str] = mapped_column(ForeignKey("nguyen_lieu.ma_nl"))
    dinh_muc: Mapped[float] = mapped_column(Float)


class TonKho(Base):
    __tablename__ = "ton_kho"
    ma_cn: Mapped[str] = mapped_column(ForeignKey("chi_nhanh.ma_cn"), primary_key=True)
    ma_nl: Mapped[str] = mapped_column(ForeignKey("nguyen_lieu.ma_nl"), primary_key=True)
    ton_dau_ky: Mapped[float] = mapped_column(Float)
    ton_hien_tai: Mapped[float] = mapped_column(Float)


class DonHang(Base):
    __tablename__ = "don_hang"
    ma_don: Mapped[str] = mapped_column(String(20), primary_key=True)
    ma_tham_chieu: Mapped[str] = mapped_column(String(40), unique=True)
    ma_kenh: Mapped[str] = mapped_column(ForeignKey("kenh.ma_kenh"))
    ma_cn: Mapped[str] = mapped_column(ForeignKey("chi_nhanh.ma_cn"))
    trang_thai: Mapped[str] = mapped_column(String(20), default="Chờ xác nhận")
    da_che_bien: Mapped[bool] = mapped_column(Boolean, default=False)
    da_hoan: Mapped[bool] = mapped_column(Boolean, default=False)
    canh_bao: Mapped[str | None] = mapped_column(String(300), nullable=True)
    ghi_chu: Mapped[str | None] = mapped_column(String(300), nullable=True)
    tong_tien: Mapped[int] = mapped_column(Integer, default=0)
    tao_luc: Mapped[datetime] = mapped_column(DateTime)
    xac_nhan_luc: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    huy_luc: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    so_lan_gui_lap: Mapped[int] = mapped_column(Integer, default=0)
    chi_tiet: Mapped[list["ChiTietDon"]] = relationship(
        back_populates="don", cascade="all, delete-orphan", lazy="selectin", order_by="ChiTietDon.id"
    )


class ChiTietDon(Base):
    __tablename__ = "chi_tiet_don"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma_don: Mapped[str] = mapped_column(ForeignKey("don_hang.ma_don"))
    ma_mon: Mapped[str] = mapped_column(ForeignKey("mon.ma_mon"))
    so_luong: Mapped[int] = mapped_column(Integer)
    don_gia: Mapped[int] = mapped_column(Integer)
    don: Mapped[DonHang] = relationship(back_populates="chi_tiet")
    mon: Mapped[Mon] = relationship(lazy="selectin")


class GiaoDichKho(Base):
    """Nhật ký kho. so_luong mang dấu: TRỪ âm, HOÀN dương, CẢNH BÁO/BỎ QUA bằng 0."""

    __tablename__ = "giao_dich_kho"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ma_don: Mapped[str | None] = mapped_column(ForeignKey("don_hang.ma_don"), nullable=True)
    ma_cn: Mapped[str] = mapped_column(ForeignKey("chi_nhanh.ma_cn"))
    ma_nl: Mapped[str | None] = mapped_column(ForeignKey("nguyen_lieu.ma_nl"), nullable=True)
    loai: Mapped[str] = mapped_column(String(12))
    so_luong: Mapped[float] = mapped_column(Float, default=0)
    ton_truoc: Mapped[float | None] = mapped_column(Float, nullable=True)
    ton_sau: Mapped[float | None] = mapped_column(Float, nullable=True)
    ghi_chu: Mapped[str] = mapped_column(String(300), default="")
    thoi_gian: Mapped[datetime] = mapped_column(DateTime)

    @property
    def ma_gd(self) -> str:
        return f"GD{self.id:03d}"
