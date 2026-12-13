# J-SOIS: đồng bộ đơn hàng đa kênh và tồn kho chi nhánh

Sản phẩm đầu ra của đồ án môn Quản trị dự án CNTT (nhóm 3). Hệ thống mô phỏng Jollibee Việt Nam với 3 kênh đặt hàng
(POS, WEB, DEL), 2 chi nhánh, 5 món, 10 nguyên liệu và định mức BOM. Bộ dữ liệu trùng Phụ lục D của báo cáo.

## Chạy trên máy (VS Code)

Yêu cầu: Python 3.10 trở lên.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate        macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Mở http://127.0.0.1:5000. Dữ liệu lưu trong file `instance/jsois.db` (SQLite, tự tạo ở lần chạy đầu).
Trong VS Code có thể bấm F5 (đã có sẵn `.vscode/launch.json`).

## Vào hệ thống

Không cần tài khoản hay mật khẩu. Ở trang đầu bấm chọn một nơi làm việc là vào thẳng:

| Lựa chọn | Phạm vi |
|---|---|
| Jollibee Pasteur (CN01) | Chỉ đơn, tồn kho, nhật ký và dashboard của chi nhánh Pasteur |
| Jollibee Trần Hưng Đạo (CN02) | Chỉ đơn, tồn kho, nhật ký và dashboard của chi nhánh Trần Hưng Đạo |
| Toàn chuỗi | Xem cả 2 chi nhánh; nạp đơn mẫu, sửa BOM, thêm món, khởi tạo lại dữ liệu |

Muốn đổi nơi làm việc thì bấm "Đăng xuất" rồi chọn lại.

## Chạy kịch bản 6 bước (chọn "Toàn chuỗi")

1. Khởi tạo: vào Tồn kho, tồn hiện tại bằng tồn đầu kỳ, đối chiếu 20/20 dòng khớp.
2. Nhận đơn đa kênh: vào Đơn hàng, bấm "Nạp 4 đơn mẫu DH001–DH004" (hoặc tự tạo bằng form, có thể nạp từng đơn mẫu).
3. Xác nhận và trừ kho: mở DH001, bấm "Xác nhận đơn". Kho Pasteur: Gà 48, Dầu 4.920, Khoai 3.900, Pepsi 19.300, Ly 298.
4. Thiếu tồn và tranh tồn: ở danh sách đơn chọn DH003 và DH004, bấm "Xác nhận đồng thời các đơn đã chọn".
   Hệ thống xử lý theo thứ tự ghi nhận: DH003 được xác nhận (nhân tôm Trần Hưng Đạo còn 1), DH004 bị từ chối, giữ "Chờ xác nhận", kho không đổi.
5. Hủy và gửi lại: mở DH002, "Xác nhận đơn", rồi "Hủy đơn và hoàn kho", rồi "Gửi lại lệnh hủy" (không hoàn lần hai).
6. Đối chiếu: vào Tổng quan. Kết quả đúng: 4 đơn; 2 đã xác nhận; 1 chờ; 1 hủy; giá trị đơn xác nhận 190.000 đ; tồn kho đối chiếu khớp.

Các ca ngoại lệ khác: hủy sau "Bắt đầu chế biến" không hoàn kho; "Gửi lại yêu cầu" trên đơn không tạo đơn trùng.
Muốn chạy lại từ đầu: Tổng quan, "Khởi tạo lại dữ liệu" (chỉ có khi vào Toàn chuỗi).

## Xuất Excel / Power BI

Ở Tổng quan bấm "Xuất Excel" để tải file `.xlsx` của dashboard (theo chi nhánh đang xem). File gồm 6 sheet, mỗi sheet là một bảng:
Tổng quan, Đơn theo kênh, Đơn theo chi nhánh, Tồn kho đối chiếu, Danh sách đơn, Nhật ký kho. Dữ liệu là giá trị tĩnh, không dùng công thức.
Power BI Desktop: Get data → Excel workbook → chọn file → tick các bảng cần dùng (tên bảng: TongQuan, DonTheoKenh, DonTheoChiNhanh, TonKhoDoiChieu, DanhSachDon, NhatKyKho).

## Kiểm thử tự động (12 ca + các ca bổ sung)

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

Mã ca kiểm thử (TC-KT-01 đến TC-NG-12) khớp với danh sách chọn ở chân trang web.

## Cấu trúc (tất cả file nằm chung một thư mục, không có thư mục con)

```
app.py              điểm vào cho Vercel, tạo ứng dụng Flask
run.py              chạy trên máy
jsois_db.py         kết nối CSDL (SQLite trên máy, PostgreSQL khi triển khai)
jsois_models.py     mô hình dữ liệu (9 bảng)
jsois_seed.py       bộ dữ liệu theo Phụ lục D, các lựa chọn chi nhánh khi vào, mã ca
jsois_services.py   nghiệp vụ: nhận đơn, xác nhận, hủy, thống kê, đối chiếu
jsois_views.py      các màn hình và giới hạn theo chi nhánh
jsois_xuat.py       xuất dashboard ra Excel
*.html              giao diện (Flask đọc template ngay trong thư mục này)
dang_nhap_noi_dung.html   phần chọn chi nhánh, được dang_nhap.html nhúng vào
jsois.css           kiểu dáng, phục vụ tại /static/jsois.css
test_jsois.py, conftest.py   12 ca kiểm thử + các ca bổ sung
```

Cần đủ cả `base.html`, `dang_nhap.html`, `dang_nhap_noi_dung.html` và `jsois.css` trong cùng thư mục thì web mới chạy.

## Triển khai Vercel (làm sau khi nhóm duyệt)

- Python 3.12 (`.python-version`), phụ thuộc trong `requirements.txt`.
- Đặt biến môi trường `DATABASE_URL` (hoặc `POSTGRES_URL`) trỏ tới PostgreSQL (ví dụ Neon qua Vercel Storage) và `SECRET_KEY` (chuỗi ngẫu nhiên dài).
  Không có CSDL ngoài thì ứng dụng vẫn chạy nhưng dữ liệu nằm ở `/tmp` và có thể mất giữa các lần gọi.
