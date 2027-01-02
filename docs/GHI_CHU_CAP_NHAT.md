# Ghi chú cập nhật

Mỗi mục là một bản cập nhật (gói `CapNhat_MauBieu_<phiên bản>`), mới nhất ở trên.
Mục "Bản tiếp theo" là các thay đổi chưa đóng gói. Khi chạy `tao_ban_cap_nhat.bat`, tiêu đề này được đổi thành số phiên bản và ngày.

## Bản tiếp theo

### Chức năng mới
- **Báo cáo → Báo cáo tổng kết năm** (chỉ Admin): lấy số từ Báo cáo tháng (kỳ cuối của năm) và Nộp/rút ATM, tải file MSIT62 - SLKHDV để có Agribank Plus đang hoạt động và OTT, phần chưa có nguồn thì nhập tay; nạp số năm trước và kế hoạch từ file Excel; xuất Excel đúng mẫu.
- **Báo cáo tháng, tải file:** kéo thả hoặc chọn tất cả file một lần, chương trình tự nhận từng file theo nội dung và báo đã nhận file nào là gì. Vẫn chọn được từng file như cũ.
- **Báo cáo tháng, Còn thiếu:** danh sách file chưa tải và chỉ tiêu chưa có số, kèm nơi lấy số; bấm để đến đúng ô.
- **Báo cáo tháng, Cần kiểm tra trước khi xuất:** liệt kê số tăng giảm quá 50% so với kỳ trước (chênh từ 10 trở lên), lũy kế nhỏ hơn kỳ trước, lệch YC2660. Khi xuất Excel có hỏi lại.
- **Báo cáo tháng, Biểu đồ 12 tháng:** thẻ nội địa, thẻ quốc tế, Mobile Banking, điểm QR, hộ kinh doanh.
- **Báo cáo tháng:** mỗi tab mẫu có bảng **So sánh với kỳ trước**: số kỳ này, số kỳ trước, tăng giảm bao nhiêu và phần trăm. Bảng tự tính lại khi nhập số hoặc tải file.
- **Báo cáo tháng:** rê chuột vào ô số thấy số tháng này (xanh) + lũy kế các tháng trước (vàng) = tổng.
- **Báo cáo tháng:** thêm ô tải file **msit62 - YC2660_01-KHCN**. Chương trình điền số TK thanh toán cá nhân vào Mẫu 20.01 và đối chiếu số khách hàng, số tài khoản với DP01, lệch trên 2% thì cảnh báo.
- **Báo cáo tháng:** thêm tab **Hộ Kinh Doanh** (chỉ hiển thị, không xuất Excel), lấy từ file DP01: tổng số tài khoản, tổng số dư, số dư bình quân một tài khoản, số tài khoản không phát sinh giao dịch (số dư đúng 0, 1, 50.000 hoặc 100.000 đồng). Chỉ cần tải DP01, không cần DPDA08.

### Chỉnh sửa
- **Lãi dự thu 6 tháng (GLST80), file Excel:** bỏ cột A trắng, dòng Cộng KHDN nằm trên dòng Cộng KHCN.

### Lưu ý
- Có migration 0113 (chỉ thêm tên loại báo cáo).

### File
- Thêm: `templates_app/` (export_templates/bao_cao_thang/hkd.xlsx, export_templates/tong_ket_nam.xlsx, report_tong_ket_nam.py, test_tong_ket_nam.py, templates/templates_app/reports/tong_ket_nam.html, migrations/0113_tong_ket_nam.py)
- Sửa: `packages/mau_lai_du_thu_6_thang.xlsx`, `templates_app/` (urls.py, bao_cao_ky_views.py, models/report.py, templates/templates_app/reports/report_hub.html, report_views.py, test_bao_cao_ky.py, bao_cao_thang_mau.py, bao_cao_thang_doc.py, bao_cao_thang_views.py, test_bao_cao_thang.py, templates/templates_app/reports/bao_cao_thang.html)

## 2027.01.01.3 — 01/01/2027

### Chỉnh sửa
- **Báo cáo tháng:** thêm tab **Lãi tồn đọng, Lãi dự thu** để mở Báo cáo Lãi tồn đọng (GLST07) và Lãi dự thu 6 tháng (GLST80) đúng kỳ đang chọn, và xem kỳ đó đã lưu chưa.
- **Báo cáo tháng:** đầu trang liệt kê các kỳ đã lưu, bấm vào để mở.

### Lưu ý
- Không có migration.

### File
- Sửa: `templates_app/` (bao_cao_thang_views.py, report_views.py, test_bao_cao_thang.py, templates/templates_app/reports/bao_cao_thang.html)

## 2027.01.01.2 — 01/01/2027

### Chức năng mới
- **Báo cáo → Báo cáo tháng** (chỉ Admin): 7 mẫu gửi hằng tháng trên một trang (Mẫu 20.02, Mẫu 20.01, Nghiệp vụ thẻ và Mobile Banking, BM02 tồn quỹ ATM, KH tiết kiệm trả lãi, Đóng mở TGTT, Phát triển SPDV).
  - Chọn kỳ, tải các file số liệu (DP01, DPDA08, DPDA19 OPEN/CLOSE, THE CSP, Visa, E, SMS, SMS LOAN, OAB loa, list_transaction), chương trình điền các ô lấy được. THE CSP chỉ tính dòng có CDATE trong tháng. Ô không có file nguồn thì nhập tay, ô chưa có số tô vàng.
  - Rê chuột vào ô để xem nguồn số liệu và số kỳ trước; bấm vào ô để sửa nguồn ở thanh Nguồn.
  - Lũy kế năm, lũy kế quý tự cộng từ kỳ đã lưu trước đó, sang năm/quý mới thì tính lại từ đầu.
  - Lưu vào Kỳ báo cáo; xuất từng mẫu hoặc cả 7 mẫu (zip), chọn được có kèm nguồn trong file Excel hay không.
  - Tab **Báo cáo khác**: tự thêm các báo cáo tháng khác để theo dõi (nguồn, nơi nhận, đã làm), danh sách tự chuyển sang kỳ sau.
- **Báo cáo → Báo cáo Mẫu 1A Thiện Tính:** import tối đa 5 file (Sheet 1A, Nhóm 2, 3, 4, 5), chương trình lưu vào Kỳ báo cáo và xuất Excel 5 sheet theo mẫu đang dùng. File nào không import thì sheet đó không phát sinh.
  - Tự đối chiếu từng nhóm với sheet 1A, lệch thì nhắc, không chặn.
  - Thời điểm ghi ngày cuối tháng, ngày ký ghi ngày đầu tháng sau, sửa được trên Excel.
  - Các cột import chưa xác định được (Nhóm 3: loai_3 đến loai_8; Nhóm 4: loai_5 đến loai_8; Nhóm 5: loai_7, loai_9) nếu có số thì báo cáo ghi "Để trống (cần kiểm tra)" và trang có nhắc.
  - Admin, Trưởng phòng, Phó phòng import, xuất, xóa được; Ban Giám đốc xem và xuất Excel.
- **Mẫu 30/QT và 31/QT, lưu tiến trình:** nút **Lưu** giữ số liệu đang nhập (cả tài khoản, mẫu, dòng đã thêm), danh sách **Mẫu đã lưu** để mở lại làm tiếp hoặc xóa. Mỗi mẫu mỗi kỳ một bản, kỳ lấy theo Ngày số liệu. Kỳ đã có bản lưu khác thì hỏi trước khi ghi đè.
  - Mở được: người lập, Admin, Trưởng phòng, Ban Giám đốc. Hai mẫu này có thêm trong trang Theo dõi kỳ báo cáo để chốt/mở khóa; đã chốt thì không lưu đè, không xóa được.

### Chỉnh sửa
- **Thu hộ học phí và điện lực:** chỉ tính giao dịch thành công (Tình trạng GD bắt đầu bằng "8 -"). Trước đây tính cả giao dịch chưa thành công.
- **Mở tài khoản:** "TG thanh toán CN nước ngoài" được tính vào cá nhân.

### Lưu ý
- Có migration (templates_app/0110, 0111, 0112), không đổi dữ liệu cũ.
- Báo cáo tháng, lần đầu dùng: bấm **Nạp số liệu đầu kỳ**, chọn file số liệu kỳ 11/2026 (chép riêng qua USB, không có trong gói cập nhật). Nếu kỳ 12/2026 đã lỡ lưu trước thì mở kỳ đó và bấm **Lấy lại lũy kế**. Kỳ 12/2026 sẽ cộng lũy kế từ đó.
- Báo cáo tháng chỉ lưu số tổng hợp, không lưu file tải lên và thông tin khách hàng.
- Mẫu 1A Thiện Tính lưu cả tên, mã khách hàng và dư nợ trên máy chủ. Kỳ không cần nữa thì xóa.
- Mẫu 31 đã lưu có thể chứa tên khách hàng. Nộp xong, không cần nữa thì xóa.

### File
- Mới: `templates_app/` (bao_cao_thang_mau.py, bao_cao_thang_doc.py, bao_cao_thang_views.py, test_bao_cao_thang.py, export_templates/bao_cao_thang/, migrations/0112_bao_cao_thang.py, templates/templates_app/reports/bao_cao_thang.html, report_mau_1a.py, test_mau_1a.py, export_templates/mau_1a_thien_tinh.xlsx, migrations/0111_mau_1a_thien_tinh.py, templates/templates_app/reports/mau_1a_thien_tinh.html, report_quyet_toan_luu.py, migrations/0110_quyet_toan_ky_bao_cao.py, templates/templates_app/reports/_qt_da_luu.html, _qt_luu_js.html)
- Sửa: `templates_app/` (report_thu_ho_views.py, report_dong_mo_tk_views.py, report_tiet_kiem_tra_lai_views.py, report_quyet_toan_views.py, report_quyet_toan_mau_31.py, bao_cao_ky_views.py, models/report.py, test_quyet_toan.py, urls.py, templates/templates_app/base.html, templates/templates_app/reports/report_hub.html, quyet_toan_mau_30.html, quyet_toan_mau_31.html)

## 2027.01.01 — 01/01/2027

### Chức năng mới
- **Báo cáo → Quyết toán → Mẫu 31/QT:** báo cáo dữ liệu được điều chỉnh, các sheet 05, 13, 14, 15a, 15b, 16, 18, 20a, 22, 23, 24a và mẫu thêm ở Mẫu 30. Mẫu 20a, 22, 23 và mẫu thêm chưa có quy định tên cột nên ghi "-------", sửa được trên trang. Tài khoản cấp V và số dư lấy từ Mẫu 30 vừa lập. Từng tài khoản chọn "Khớp đúng" hoặc "Không khớp"; chọn không khớp thì nhập số liệu của riêng tài khoản đó, mỗi mẫu có các cột riêng (tên khách hàng, số dư, lãi suất, ngày gửi...). Tài khoản có nhiều khách hàng không khớp thì bấm "Thêm dòng". Có nút Thêm tài khoản.
- **Mẫu 30/QT, nút "Thêm mẫu":** nhập số mẫu và tên để có thêm một sheet, rồi thêm tài khoản vào đó. Mẫu thêm chỉ có trong lần lập đó.

### Lưu ý
- Không có migration. Số liệu không lưu trên máy chủ.

### File
- Mới: `templates_app/` (report_quyet_toan_mau_31.py, templates/templates_app/reports/quyet_toan_mau_31.html, _mau_31_dong.html)
- Sửa: `templates_app/` (report_quyet_toan_views.py, test_quyet_toan.py, urls.py, templates/templates_app/base.html, templates/templates_app/reports/quyet_toan.html, quyet_toan_mau_30.html, report_hub.html)

## 2026.12.31 — 31/12/2026

### Chức năng mới
- **Báo cáo → Quyết toán → Mẫu 30/QT:** tải file GLCB41 (AFTER Accrual - Base - Evaluation Rate), chương trình tự lấy số dư từng tài khoản cấp V cho 8 mẫu con 13, 15a, 15b, 18, 20a, 22, 23, 24a. Nhập số liệu trên báo cáo quyết toán (cột 6) để xem chênh lệch, rồi xuất Excel mỗi mẫu một sheet.
  - Mỗi mẫu gồm đúng các tài khoản cấp V (6 số) đã quy định, ví dụ mẫu 18: 922001, 926001, 928001. Tài khoản khác cùng nhóm có số dư thì trang nhắc để kiểm tra, không tự đưa vào mẫu.
  - Nút **Thêm tài khoản** ở từng mẫu, dùng khi phát sinh: nhập 6 số, số dư tự lấy từ GLCB41. Tài khoản thêm chỉ có trong lần lập đó.

### Lưu ý
- Không có migration. Số liệu không lưu trên máy chủ.

### File
- Mới: `templates_app/` (report_quyet_toan_views.py, test_quyet_toan.py, templates/templates_app/reports/quyet_toan.html, quyet_toan_mau_30.html)
- Sửa: `templates_app/` (urls.py, templates/templates_app/base.html, templates/templates_app/reports/report_hub.html)

## 2026.12.30.6 — 30/12/2026

### Chỉnh sửa
- **Notes7202, Admin không tự kết nối được vào máy người khác:** chỉ các Admin nhận được yêu cầu hỗ trợ mới kết nối được, chỉ vào đúng máy đã gửi, trong 30 phút kể từ lúc gửi (nối lại được nếu rớt mạng). Người dùng bấm Từ chối hoặc Dừng thì phải có yêu cầu mới. Máy chủ chặn, nên áp dụng cả với Notes7202 bản cũ.

### Lưu ý
- Không có migration. Máy chưa lên Notes7202 1.21.0 không có nút gửi yêu cầu nên không hỗ trợ từ xa được. Máy của Admin cũng vậy, vì Admin không có nút này.
- Khởi động lại máy chủ thì các yêu cầu đang chờ mất hiệu lực, người dùng gửi lại.

### File
- Sửa: `notes7202/` (man_hinh_xa.py, views.py, tests.py, templates/notes7202/qt_cai_dat.html, templates/notes7202/qt_tu_xa.html)

## 2026.12.30.5 — 30/12/2026

### Tính năng mới
- **Notes7202 1.21.0, nút "Gửi yêu cầu hỗ trợ"** (phần máy chủ): người dùng, kể cả tài khoản khách, ghi việc cần giúp. Máy chủ gửi thành tin nhắn riêng tới các Admin đang mở Notes7202. Chưa có Admin nào mở thì báo để người dùng gọi điện. Mỗi người gửi cách nhau ít nhất 1 phút.
  - Admin kết nối như trước: nhập mật khẩu, máy kia vẫn báo trước 10 giây và từ chối được. Lý do được điền sẵn từ yêu cầu gửi trong ngày.

### Lưu ý
- Cập nhật máy chủ trước, rồi mới phát hành Notes7202 1.21.0. Không có migration.

### File
- Sửa: `notes7202/` (views.py, urls.py, tests.py)

## 2026.12.30.4 — 30/12/2026

### Chỉnh sửa
- **Notes7202, hỗ trợ từ xa áp dụng cho cả tài khoản khách:** Admin kết nối vào máy của khách như máy nhân viên (báo trước 10 giây, từ chối được, có khung đỏ và nút Dừng). Nhật ký ghi rõ là khách của đơn vị nào. Khách không kết nối được vào máy của ai. Admin có chức vụ từ Trưởng phòng trở lên không thấy khách trong danh sách nên không hỗ trợ được, theo quy tắc đã có.

### Lưu ý
- Không có migration. Không cần cài lại Notes7202 1.20.0.

### File
- Sửa: `notes7202/` (views.py, quan_tri.py, tests.py, templates/notes7202/qt_tu_xa.html)

## 2026.12.30.3 — 30/12/2026

### Tính năng mới
- **Notes7202 1.20.0, hỗ trợ từ xa** (phần máy chủ): Admin xem và điều khiển máy đang mở Notes7202. Hình và thao tác đi qua máy chủ trên cổng mã hóa 8889, không mở thêm cổng nào. Mặc định **bật**, tắt ở Quản trị Notes7202 → Cài đặt chung.
  - Admin phải nhập lại mật khẩu và lý do. Máy trạm báo trước 10 giây (từ chối được), có khung đỏ và nút Dừng trong suốt phiên. Tối đa 3 phiên cùng lúc, mỗi phiên 60 phút.
  - Trang Quản trị Notes7202 có thêm thẻ **Hỗ trợ từ xa**: nhật ký ai kết nối vào máy nào, lúc nào, bao lâu, lý do, kết quả. Không lưu hình màn hình hay phím đã gõ.
  - Không áp dụng cho tài khoản khách.

### Lưu ý
- Có migration (notes7202/0006). Cập nhật MauBieu trước, rồi mới phát hành Notes7202 1.20.0.
- Màn hình nhân viên có dữ liệu khách hàng: cập nhật xong là tính năng có hiệu lực, nên cần Ban Giám đốc đồng ý bằng văn bản và thông báo cho nhân viên trước khi phát hành Notes7202 1.20.0.

### File
- Mới: `notes7202/` (man_hinh_xa.py, migrations/0006_ho_tro_tu_xa.py, templates/notes7202/qt_tu_xa.html)
- Sửa: `notes7202/` (auth.py, https.py, models.py, quan_tri.py, tests.py, urls.py, views.py, templates/notes7202/qt_base.html, qt_cai_dat.html)

## 2026.12.30.2 — 30/12/2026

### Sửa lỗi
- **Mở trang Đóng thẻ ATM làm tắt cả server trên máy LAN** (trang mất định dạng rồi không vào được nữa): thư viện AI bị sập trên máy đó và kéo theo cả trang web. Nay AI đọc thẻ chạy ở tiến trình riêng: AI có sập thì chỉ trang Đóng thẻ báo "AI đọc thẻ trên máy chủ bị lỗi, vui lòng nhập tay", các trang khác vẫn chạy.

### Tính năng mới
- **kiem_tra_ai.bat** (trong thư mục cài đặt): chạy trên máy chủ để biết AI đọc thẻ có chạy được không. Không ảnh hưởng server đang chạy.

### Lưu ý
- Không có migration, không thêm thư viện.

### File
- Mới: `kiem_tra_ai.bat`
- Sửa: `templates_app/` (doc_the_atm.py, report_dong_the_views.py, test_dong_the.py)

## 2026.12.30 — 30/12/2026

### Tính năng mới
- **Báo cáo → Đóng thẻ ATM:** đặt thẻ vào hộp camera, để yên là AI tự đọc số thẻ và tên khách hàng, bíp một tiếng và thêm vào danh sách; đổi thẻ khác thì đọc tiếp, không cần bấm nút. Tắt được "Tự động đọc" để chụp bằng nút hoặc phím Space. Đọc thẻ dập nổi (Visa, Plus Success, Mastercard, JCB) và thẻ in phẳng (Success, kể cả khi tên và số thẻ in ở mặt sau).
  - Khung vàng dùng chung vị trí với "Chụp CCCD 2 mặt" trên cùng máy, chỉnh một lần là đủ.
  - Sửa được từng dòng, nhập tay được. Dòng tô vàng là dòng cần xem lại (thiếu tên, số thẻ sai số kiểm tra, trùng, chữ mờ). Dòng chữ mờ có nút ✓: đối chiếu với thẻ rồi bấm ✓ mới xuất Excel được. AI vẫn có thể đọc sai tên mà không báo, nên luôn đối chiếu danh sách với thẻ. Thẻ đã có trong danh sách thì không thêm lại.
  - Chọn **Đóng thẻ (Close)** hoặc **Mở thẻ (Open)**, rồi bấm Xuất Excel. File gồm 4 cột HO TEN, SO THE, 4 SO CUOI, CLOSE/OPEN để dùng với FimiAutoClick.
  - AI chạy trên máy chủ nội bộ, không cần Internet. Rớt mạng hoặc máy chủ đang bận thì trang tự gửi lại, danh sách trên trang vẫn còn.
  - Ảnh thẻ, số thẻ và danh sách không lưu trên máy chủ. File Excel có số thẻ đầy đủ, dùng xong nên xóa.

### Chỉnh sửa
- **Menu Tiện ích gọn lại:** thay cho một cột dài, các mục chia thành 4 cột: Tra cứu, tính toán; Nghiệp vụ; Văn bản, tài liệu; Công việc, hệ thống. Không bỏ mục nào, quyền xem như cũ. Dòng mô tả nhỏ hiện khi rê chuột vào mục.
- **Đọc file Excel nhanh hơn** ở In sao kê, So sánh Huy động vốn theo file, Tín dụng so sánh (và phân tích MSIT80), Đối chiếu huy động vốn, Lãi tồn đọng, Lãi dự thu. File .xlsx lợi nhiều: thử hai file 20.000 dòng, So sánh Huy động vốn từ 8,5 giây còn 3,5 giây. File .xls chỉ nhanh hơn chút ít. Riêng In sao kê còn được tối ưu phần phân tích giao dịch: sao kê 20.000 dòng từ khoảng 3-4 giây còn khoảng 1,3 giây, cả .xls và .xlsx. Số liệu không đổi.

### Lưu ý
- Không có migration. Thêm thư viện `python-calamine` 0.12.0 (file cài có sẵn trong `packages/`, tự cài khi cập nhật); thiếu thư viện này thì báo cáo vẫn chạy bằng cách đọc cũ. Gói cập nhật lớn hơn khoảng 14 MB, chủ yếu vì kèm mô hình AI đọc chữ (`templates_app/mo_hinh_ocr`).

### File
- Mới: `templates_app/` (doc_the_atm.py, report_dong_the_views.py, test_dong_the.py, test_doc_excel.py, mo_hinh_ocr/det.onnx, mo_hinh_ocr/rec_en.onnx, templates/templates_app/reports/dong_the.html), `packages/python_calamine-0.12.0-cp313-cp313-win_amd64.whl`
- Sửa: `requirements.txt`, `templates_app/` (urls.py, report_views.py, report_huy_dong_von_views.py, hdv_so_sanh.py, td_analysis.py, bank_statement_parser.py, bank_statement_enricher.py, static/js/cccd_qr_scanner.js: nút Sao chép trong hướng dẫn camera nay dùng được cả trên trang không có cửa sổ bật lên, templates/templates_app/base.html, templates/templates_app/reports/report_hub.html)

## 2026.12.29 — 29/12/2026

### Chỉnh sửa
- **Chứng từ, Giao/Nhận → Tra cứu** hiện thành bảng: mỗi cột là một GDV (Ban Giám đốc xem nhiều đơn vị thì cột được nhóm theo đơn vị), mỗi dòng là một ngày chứng từ, mới nhất ở trên, 31 ngày một trang. Mỗi ô là trạng thái từng tập, tô cùng màu với nhãn trạng thái bên Giao/Nhận. Rê chuột lên ô để xem số hồ sơ, tập và người đang giữ; bấm vào ô để xem lịch sử tập đó. Các bộ lọc vẫn dùng được. Nút **Danh sách** chuyển về dạng danh sách cũ. Ban Giám đốc: tập quá 3 ngày không ai giao/nhận có viền đen đậm.
- **Chứng từ, Tra cứu, In báo cáo:** nút **In báo cáo** in đúng bảng đang xem (cùng bộ lọc, cùng trang 31 ngày) ra A4 ngang: tiêu đề, đơn vị, khoảng ngày, bảng màu, tổng số tập theo trạng thái, chỗ ký Người lập, Kiểm soát. Muốn in một tháng thì lọc Từ ngày, Đến ngày rồi bấm In. Một ngày không bị cắt đôi sang trang sau. Nếu bản in không có màu, bật "In hình nền" trong hộp in.
- **Chứng từ, Tra cứu, phạm vi xem:** Trưởng phòng KT&NQ Hội sở và Hậu kiểm xem được tập chứng từ của toàn chi nhánh, có bảng tổng hợp và lọc đơn vị như Ban Giám đốc. KSV (Trưởng/Phó phòng KT&NQ của từng đơn vị) vẫn chỉ xem đơn vị mình. Giám đốc PGD vẫn chỉ xem PGD của mình.
- **Báo cáo Tiền mặt bình quân tại quỹ theo tháng:** file chỉ có số liệu tới giữa tháng (vd. tới 25/12) thì bình quân chia cho số ngày có số liệu (25), báo cáo ghi "Số liệu tới ngày 25", giống báo cáo ATM và báo cáo cả năm. Trước đây luôn chia đủ số ngày của tháng (31), các ngày còn thiếu lấy số dư ngày cuối. Trang hỏi trước khi chia; bấm Cancel nếu các ngày cuối tháng chỉ là ngày nghỉ, khi đó vẫn tính đủ tháng. Ngoại tệ cắt cùng ngày. Kỳ lưu vào hệ thống ghi kèm số ngày.
- **Notes7202, nhắc chấm công "Check out chiều" đổi từ 17:00 thành 17:15**, kể cả máy đã đặt nhắc từ trước (Check out sáng vẫn 11:15). Ai đã tự đổi sang giờ khác thì giữ nguyên. Máy trạm nhận giờ mới trong vài giây sau khi cập nhật MauBieu, không cần đợi Notes7202 1.17.0.
- **Notes7202, hộp báo có bản mới** chỉ còn ghi "Có phiên bản mới cần cập nhật" và số phiên bản, không hiện nội dung cập nhật nữa (áp dụng cho mọi máy trạm ngay sau khi cập nhật MauBieu).
- **Tin nhắn trên web, nút Xóa:** người gửi xóa tin trong vòng 24 giờ thì tin được **thu hồi** (người nhận thấy "Tin nhắn đã được thu hồi", hình và file bị xóa); quá 24 giờ, hoặc người nhận bấm Xóa, thì chỉ **ẩn phía mình**. Trước đây người gửi xóa là mất hẳn tin, nhưng máy Notes7202 đã tải tin đó vẫn còn thấy.
- **Báo cáo Tiền mặt bình quân cả năm lưu được vào Kỳ báo cáo:** trước đây chỉ báo cáo từng tháng mới có nút lưu kỳ, nên số nhập ở phần cả năm không vào trang Theo dõi kỳ báo cáo. Nay tính xong báo cáo cả năm có nút **"Lưu N tháng (Tiền mặt BQ) vào Kỳ báo cáo"**: mỗi tháng có số liệu được lưu nháp (tiền mặt, ngoại tệ, tỷ giá, ATM, kết quả). Tháng đã chốt giữ nguyên, trang báo rõ tháng nào. Tháng cuối chưa đủ ngày được lưu kèm "tới ngày …". Bình quân ATM nhập trong bảng cả năm chỉ lưu trong kỳ Tiền mặt BQ; kỳ "Tồn quỹ ATM" vẫn lưu từ báo cáo ATM từng tháng (cần danh sách từng máy ATM để in lại).

### Tính năng mới
- **Notes7202 1.17.0, thu hồi và xóa tin nhắn** (phần máy chủ):
  - Thu hồi tin của mình trong vòng 24 giờ: mọi người chỉ còn thấy "Tin nhắn đã được thu hồi"; hình, file kèm theo và cảm xúc bị xóa trên máy chủ.
  - Xóa phía tôi (từng tin hoặc cả cuộc hội thoại): chỉ người xóa không thấy nữa, trên mọi máy Notes7202 và trên trang web; người khác vẫn thấy. Tin không bị xóa khỏi máy chủ.
  - Máy Notes7202 bản cũ không có các nút này; tin thu hồi sau khi bản cũ đã tải về thì bản cũ vẫn còn thấy nội dung cũ.
- **Notes7202 1.18.0, tài khoản khách** cho nhân viên chi nhánh khác tới làm việc:
  - Khách tự đăng ký ở màn hình đăng nhập Notes7202 (họ tên, chi nhánh/đơn vị, chức vụ, số điện thoại, tên đăng nhập, mật khẩu, đánh dấu đồng ý cho lưu thông tin). Mỗi máy gửi tối đa 3 đơn một giờ; quá 30 đơn chờ duyệt thì tạm không nhận đơn mới.
  - Admin duyệt ở **Quản trị Notes7202 → Tài khoản khách** (tab có số đỏ là số đơn chờ): Duyệt, Từ chối (xóa luôn đơn), Khóa (Notes7202 của khách bị đăng xuất ngay), Mở khóa, Xóa hẳn (xóa cả tin nhắn, việc, ảnh và thông tin của khách). Trang ghi ai duyệt/khóa lúc nào, lần dùng cuối, và lọc được khách không dùng quá 90 ngày để rà soát.
  - Khách không có hồ sơ trong Quản lý Nhân viên, không vào được trang web MauBieu, không bị kiểm tra IP. Khách nhắn riêng từng người, ghi việc và ghi chú như mọi người; không nhắn cả phòng, không nhận tin, thông báo toàn chi nhánh. Trong danh bạ khách nằm ở nhóm KHÁC, chức vụ ghi "Khách · tên đơn vị".
  - Khách và người từ **Trưởng phòng trở lên** (Giám đốc, Phó Giám đốc, Trưởng phòng, Giám đốc PGD) không thấy nhau trong danh bạ, không nhắn được cho nhau (cả trên web), Ban Giám đốc không giao việc cho khách được.
- **Notes7202 1.19.0, giao/nhận chứng từ trên Notes7202** (phần máy chủ):
  - Tab Công việc của Notes7202 có mục "Chứng từ cần xử lý", lấy thẳng từ trạng thái giao nhận (không lưu bản sao, làm trên web hay trên Notes7202 đều là một). Mỗi thẻ gộp các tập cùng người giao/nhận, cùng trạng thái: "Nguyễn Văn A giao chứng từ ngày 26/12, 27/12 (2 tập), 28/12". Thẻ chỉ có ngày chứng từ, số tập, số hồ sơ, không có tên khách hàng hay số tiền.
  - KSV, Hậu kiểm bấm ngay trên thẻ: Đã nhận (hỏi lại "đã cầm đủ chứng từ giấy"), Ký xong trả GDV, Hoàn thành, Trả lại / Trả sửa (bắt buộc lý do). Cùng quy tắc với trang web (hàm `thuc_hien` dùng chung); lịch sử giao nhận ghi thêm "(Notes7202)". Tập đã đổi trạng thái trên web thì bị bỏ qua và báo lại. Chọn từng tập, giao KSV / Hậu kiểm vẫn làm trên trang Giao/Nhận (nút "Mở trang Giao/Nhận").
  - GDV có thẻ khi KSV ký xong (đem Giám đốc ký), khi KSV trả lại hoặc Hậu kiểm trả sửa, kèm lý do (cùng một lý do thì ghi một lần, khác nhau thì ghi kèm ngày).
  - Chưa bấm "Đã nhận" thì sau 1 tiếng Notes7202 nhắc, rồi cứ mỗi tiếng, chỉ trong giờ làm việc (thứ 2–6, 7:30–17:15). Số thẻ cộng vào số đỏ trên tab Công việc và biểu tượng Notes7202.
- **Notes7202 1.18.0, ảnh đại diện:** mỗi người tự đặt ảnh trong Notes7202 (nút bánh răng → Đổi ảnh đại diện…), hiện ngay trong danh sách tin nhắn và đầu khung chat. Máy chủ cắt vuông, lưu 2 cỡ (256 và 64 px) trong `private_media/anh_dai_dien`, xóa thông tin ẩn trong ảnh (EXIF, vị trí GPS). Admin xem và gỡ được ảnh không phù hợp ở trang Nhân viên và IP, trang Tài khoản khách. Chưa đặt ảnh thì hiện chữ cái đầu tên. Trang web chưa có trang hồ sơ cá nhân nên chưa đổi ảnh trên web.

### Lưu ý
- Có migration `messaging/0006_thu_hoi_xoa_phia_toi` (thêm cột và bảng, không xóa dữ liệu) và `tasks/0006_check_out_chieu_1715` (đổi giờ nhắc). `cap_nhat.bat` tự chạy.
- Có migration `notes7202/0005_khach_anh_dai_dien` (thêm 2 bảng, không đụng dữ liệu cũ).
- Cập nhật MauBieu trước, rồi mới phát hành Notes7202 1.17.0 / 1.18.0 / 1.19.0. Máy Notes7202 bản cũ vẫn chạy bình thường, chỉ không có nút đăng ký khách và ảnh đại diện.

### File
- Mới: `messaging/migrations/0006_thu_hoi_xoa_phia_toi.py`, `tasks/migrations/0006_check_out_chieu_1715.py`, `notes7202/migrations/0005_khach_anh_dai_dien.py`, `notes7202/khach.py`, `notes7202/anh_dai_dien.py`, `notes7202/chung_tu.py`, `notes7202/templatetags/__init__.py`, `notes7202/templatetags/notes7202_qt.py`, `notes7202/templates/notes7202/qt_khach.html`
- Sửa: `templates_app/` (bia_giao_nhan_views.py, test_bia_giao_nhan.py, test_bia_chung_tu.py, bia_chung_tu/giao_nhan.html, bia_chung_tu/in_tra_cuu.html mới), `templates_app/templates/templates_app/reports/atm_fund_balance.html`, `templates_app/views.py`, `messaging/models.py`, `messaging/views.py`, `tasks/phong.py`, `notes7202/models.py`, `notes7202/auth.py`, `notes7202/quan_tri.py`, `notes7202/views.py`, `notes7202/urls.py`, `notes7202/tests.py`, `notes7202/templates/notes7202/qt_base.html`, `notes7202/templates/notes7202/qt_nhan_vien.html`

## 2026.12.23 — 23/12/2026

### Chỉnh sửa
- **Notes7202, danh sách tin nhắn xếp theo chức vụ:** trong mỗi phòng, Giám đốc, Phó Giám đốc, Trưởng phòng, Phó phòng đứng trước, rồi tới nhân viên (cùng chức vụ thì theo tên). Ở Phòng giao dịch, Giám đốc PGD đứng đầu. Không cần cập nhật Notes7202, máy trạm tự đổi thứ tự trong vòng 30 phút hoặc khi mở lại ứng dụng.
- Bộ sticker "Thủ quỹ" nằm trong Notes7202 1.15.0, không cần sửa máy chủ.
- **Báo cáo Tồn quỹ bình quân ATM chia theo số file (mỗi file một ngày):** trước đây luôn chia cho số ngày của tháng, nên tháng chưa đủ file (vd. tháng 12 mới có file tới ngày 25) ra số thấp. Nay chia cho số file đã chọn, báo cáo ghi "Từ ngày 01 đến ngày N". Nếu ít file hơn số ngày của tháng, trang hỏi xác nhận; nhiều hơn thì báo lỗi (file trùng hoặc nhầm tháng). Tháng đủ file thì kết quả không đổi.
- **Báo cáo Tiền mặt bình quân tại quỹ tính đúng số ngày của tháng:** trước đây chia cho số dòng trong file, nên thiếu những ngày không có giao dịch (vd. 01/01) và còn tính cả dòng tổng cuối file ngoại tệ. Nay chia cho đủ số ngày của tháng như báo cáo ATM. Ngày không có giao dịch lấy số dư ngày trước đó, các ngày đầu tháng trước giao dịch đầu tiên lấy số dư đầu ngày (beforebal_dr). Tháng 01/2026 đổi từ 16.292.611.482 thành 16.461.395.297 đồng (tỷ giá 25.930, ATM 3.959.846.774).

### Tính năng mới
- **Kỳ báo cáo: lưu số liệu theo tháng, chốt/khóa kỳ:**
  - Báo cáo Tồn quỹ ATM và Tiền mặt bình quân (tháng): tạo báo cáo xong có nút **"Lưu kỳ MM/YYYY vào hệ thống"**, ai dùng báo cáo cũng lưu được (bản nháp). Lưu lại cùng tháng thì ghi đè bản nháp.
  - Trang **Báo cáo → Theo dõi kỳ báo cáo** (chỉ Admin, Trưởng phòng, Ban Giám đốc): bảng các báo cáo × 12 tháng, mỗi ô là Chưa có / Nháp / Đã chốt, kèm nút Chốt hoặc Mở khóa. Rê chuột lên ô để xem ai lưu, ai chốt. Bấm nhãn để xem kỳ đó, với Tồn quỹ ATM và Tiền mặt BQ thì có nút "In lại báo cáo kỳ này".
  - Kỳ đã chốt thì khóa: Tồn quỹ ATM và Tiền mặt BQ không lưu đè được, Mở tài khoản không ghi đè lịch sử kỳ đó, Nộp/rút ATM không xóa được dữ liệu kỳ đó. Muốn sửa phải mở khóa trước. Mọi lần lưu, chốt, mở khóa đều ghi lịch sử (lần lưu giữ cả số liệu lúc đó).
  - **Thu hộ học phí và điện lực**, **KH Tiết kiệm trả lãi qua TKTGTT:** xử lý xong có ô "Kỳ báo cáo (tháng)" (gõ MM/YYYY) và nút "Lưu kỳ vào hệ thống". Tiết kiệm trả lãi phải chọn thêm "Ngày số liệu". Xem lại kỳ đã lưu: Thu hộ có bảng và nút Tải Excel; Tiết kiệm chỉ có các số lượng, không có danh sách khách hàng chi tiết.
  - **Lãi tồn đọng (GLST07)**, **Lãi dự thu trên 6 tháng (GLST80):** mỗi form có ô "Lưu kỳ vào hệ thống", tích sẵn. Bấm "Xử lý và tạo báo cáo" vẫn tải Excel như cũ, đồng thời lưu dòng Cộng KHCN / Cộng KHDN / Cộng (số LDS, dư nợ, lãi…) vào kỳ là tháng của "Kỳ báo cáo". Thông báo đã lưu hiện ở lần mở trang sau. Nếu tháng đó đã chốt, trang cảnh báo trước: vẫn tải Excel nhưng không lưu đè. Xem lại kỳ đã lưu chỉ có bảng tổng, không tải lại Excel được.
  - Chỉ lưu số tổng hợp, không lưu file gốc hay danh sách khách hàng.
- **Báo cáo Tiền mặt bình quân tại quỹ cả năm (12 tháng)** (bước 9–13, cuối trang Báo cáo Tồn quỹ ATM):
  - Chọn năm, một file Tiền mặt và một file Ngoại tệ xuất cả năm (chọn nhiều file cùng lúc cũng được). Tháng được xếp theo ngày giao dịch ở cột A.
  - Chọn xong, hệ thống tự đọc file và hiện xem trước: số liệu tới ngày nào, kèm cảnh báo (tháng chưa có số liệu, tháng cuối chưa đủ ngày, file Ngoại tệ thiếu tháng hoặc ngắn hơn). Sau đó mới hiện bảng nhập, mỗi tháng có số ngày có số liệu (VND - USD).
  - Nhập tỷ giá (bắt buộc) và bình quân ATM cho các tháng có số liệu, rồi bấm "Tính và tạo báo cáo cả năm". Số đã nhập được lưu trên máy. Ô ATM tự điền nếu đã chạy báo cáo ATM tháng đó trên máy này (từ bản này báo cáo ATM nhớ số của từng tháng).
  - Tính tới ngày cuối cùng có số liệu trong file Tiền mặt. Ví dụ file tới 25/12 thì tháng 12 chia cho 25 ngày, tiêu đề ghi "SỐ LIỆU TỚI NGÀY 25 THÁNG 12". Tháng chưa có số liệu để trống, ghi chú "Chưa có số liệu", không cần nhập tỷ giá hay ATM.
  - Tháng chưa nhập ATM thì hỏi xác nhận trước khi tính (tính là 0).
  - Trang 1 là bảng 12 tháng (không có dòng tổng) cùng chữ ký. Trang 2 là chi tiết từng tháng: số ngày có số liệu, bình quân VND và USD, tỷ giá, quy đổi, ATM.

### Lưu ý
- Có migration `templates_app/0109_bao_cao_ky` (2 bảng mới: kỳ báo cáo, lịch sử kỳ báo cáo). Bản cập nhật tự chạy migrate.

### File
- Mới: `templates_app/bao_cao_ky_views.py`, `templates_app/test_bao_cao_ky.py`, `templates_app/templates/templates_app/reports/` (theo_doi_ky.html, _luu_ky.html, _ky_xem_banner.html), `templates_app/migrations/0109_bao_cao_ky.py`
- Sửa: `notes7202/` (views.py, tests.py), `templates_app/` (models/report.py, models/__init__.py, urls.py, report_views.py (báo cáo Lãi tồn đọng/Lãi dự thu), report_atm_views.py, report_dong_mo_tk_views.py, report_thu_ho_views.py, report_tiet_kiem_tra_lai_views.py), `templates_app/templates/templates_app/reports/` (atm_fund_balance.html, report_hub.html, lai_ton_dong.html, thu_ho_hoc_phi.html, tiet_kiem_tra_lai.html, _tktl_row.html)

## 2026.12.22 — 22/12/2026

### Chức năng mới
- **Notes7202, thả cảm xúc vào tin nhắn** (từ bản 1.14.0): 👍 ❤️ 😆 😮 😢 🙏, mỗi người một biểu tượng cho mỗi tin, bấm lại để gỡ. Trang Tin nhắn trên web hiện nhãn dưới tin (rê chuột để xem ai đã thả), không thả được trên web. Người gửi không bị bật thông báo.

### Lưu ý
- Có migration `messaging/0005` (thêm bảng cảm xúc). Cập nhật Hệ thống Mẫu biểu trước, rồi mới phát hành Notes7202 1.14.0.

### File
- Thêm: `messaging/migrations/0005_cam_xuc.py`
- Sửa: `messaging/` (models.py, views.py, inbox.html), `notes7202/` (views.py, urls.py, tests.py)

## 2026.12.21 — 21/12/2026

### Chức năng mới
- **Chứng từ, Điều chỉnh số tập** (Trưởng/Phó phòng KT&NQ): GDV khai thiếu hoặc thừa tập thì nhập số tập đúng, hệ thống tự chèn hoặc bỏ tập, đẩy số hồ sơ phía sau (kể cả các ngày sau), tính lại Tập x/N. Có xem trước, lý do và lịch sử. Trạng thái Giao/Nhận đi theo đúng tập. Bìa đã in hiện nhãn "cũ …, cần thay bìa" hoặc "cần in lại" cho tới khi in lại; tìm theo số cũ vẫn ra.
- **Báo cáo, sắp xếp thứ tự** (Admin): bấm "Sắp xếp" trên trang Báo cáo, kéo thả các thẻ rồi bấm "Lưu thứ tự". Mọi người thấy cùng thứ tự này. "Về mặc định" trả lại thứ tự ban đầu. Báo cáo thêm sau này đứng cuối cho tới khi Admin sắp lại.
- **Tự sao lưu database hằng ngày:** server tự tạo `sao_luu/db_<ngày>.zip`, giữ 14 bản mới nhất, không cần tắt máy hay dừng làm việc. Muốn có thêm bản ở ổ khác thì khai `SAO_LUU_THU_MUC_2` trong `.env`. Cách khôi phục: `INSTALL_LAN.md` mục 4.
- **Công việc lặp theo thứ trong tuần** (web và Notes7202 từ bản 1.13.0): chọn các thứ muốn lặp, ví dụ thứ 2 đến thứ 6, hoặc chỉ thứ 3. Không cần chọn ngày, hệ thống tự lấy ngày gần nhất.
- **Nhắc check in, check out** (Notes7202 từ bản 1.13.0): khung gợi ý ở đầu thẻ Công việc, sẵn 4 giờ 7:30, 11:15, 13:00, 17:00, từ thứ 2 đến thứ 6, đổi được giờ và ngày. Chỉ nhắc, không tự chấm công. Ngày lễ vẫn nhắc.

### Chỉnh sửa
- **Database chạy chế độ WAL:** người xem và người lưu không còn chặn nhau, khi bận thì chờ tới 20 giây thay vì 5 giây, giảm lỗi "database is locked". `cap_nhat.bat`, `khoi_phuc.bat` sao lưu đủ cả dữ liệu mới nhất.
- **Chứng từ, Cấp số:** hai người cấp cùng số một lúc thì người sau thấy báo "Số hồ sơ đã tồn tại" kèm số tiếp theo còn trống, không còn lỗi 500. Khi báo lỗi, các GDV và số tập vừa nhập được giữ nguyên. Sửa bìa và import cũng chặn trường hợp này.
- **Thống kê chỉ tiêu SPDV:** mở trang nhanh hơn, số liệu không đổi.
- **Báo cáo Điện lực, Bảng kê giao dịch** (in theo ngày và in cả tháng): chữ nhỏ hơn 1pt, cột Nội dung rộng hơn, lề trang hẹp hơn, nên mỗi trang chứa được nhiều dòng hơn.
- **Chứng từ, Sửa bìa:** tập đã giao đi không còn đổi được Số hồ sơ và GDV, để trạng thái giao nhận không bị lệch.
- **Công việc lặp hàng ngày, hàng tuần:** trước đây quên tích hoàn thành thì kỳ sau không được nhắc. Nay tới kỳ sau vẫn nhắc:
  - Việc tự ghi cho mình: chính việc đó dời sang ngày mới, không dồn thành nhiều dòng.
  - Việc được giao: tạo việc mới cho kỳ sau, việc kỳ cũ vẫn nằm lại và báo quá hạn để người giao theo dõi.
- **Notes7202, chạy nhanh hơn khi đông máy:** lượt đồng bộ được xếp hàng (tối đa 6 lượt cùng lúc, gửi file không phải chờ), phần tính "Đã nhận", "Đã đọc" nhẹ hơn. Thử với 100 máy giả lập: thời gian đồng bộ từ khoảng 10 giây còn dưới 0,1 giây, không còn lỗi "database is locked".
- **Cơ sở dữ liệu chuyển sang chế độ WAL:** đọc và ghi không chặn nhau, cả trang web cũng đỡ chờ. Sao lưu và khôi phục trong gói cập nhật đã sửa theo.
- **Tích nhầm rồi bỏ tích việc lặp của mình:** không còn dư một dòng cho kỳ sau.
- **Ngừng một việc lặp:** xóa kỳ mới nhất là ngừng hẳn, hệ thống không tự tạo lại.
- **Notes7202, danh sách tin nhắn** (từ bản 1.12.0): người đang online tên đậm có chấm xanh, người offline tên mờ, người chưa đăng nhập Notes7202 lần nào thì không hiện.

### Lưu ý
- Có migration `templates_app/0108` (thêm một bảng nhỏ lưu thứ tự báo cáo).
- Thư mục `sao_luu/` chứa dữ liệu khách hàng, chỉ người quản trị được mở. Mỗi bản khoảng 70 MB (14 bản khoảng 1 GB). Bản sao lưu chỉ có database, chưa gồm `media/` và `private_media/`.
- Khi server chạy, cạnh `db.sqlite3` có thêm `db.sqlite3-wal` và `db.sqlite3-shm`. Không xóa hai file này.
- Có migration `templates_app/0107` (thêm hai cột vào bìa chứng từ và một bảng lịch sử, dữ liệu cũ giữ nguyên).
- Có migration `tasks/0005` (chỉ thêm một cột). Cập nhật Hệ thống Mẫu biểu trước, rồi mới phát hành Notes7202 1.13.0.
- Sau khi cập nhật, các việc lặp hàng ngày, hàng tuần còn dở từ trước sẽ được nhắc lại. Việc nào không cần nữa thì người tạo xóa hoặc sửa thành "Không lặp".

- Từ bản này cạnh `db.sqlite3` có thêm `db.sqlite3-wal` và `db.sqlite3-shm`. **Không xóa hai file này.** Tự chép database để sao lưu thì tắt `run.bat` trước, nếu còn file `-wal` thì chép kèm.

### File
- Thêm: `templates_app/` (sao_luu.py, test_sao_luu.py, test_spdv_kpi_dashboard.py)
- Sửa: `wordgen/settings.py`, `run_waitress.py`, `scripts/release/` (apply_update.py, build_update.py), `templates_app/` (spdv_kpi_views.py, bia_chung_tu/cap_so.html, test_bia_chung_tu.py, test_cap_nhat_mo_hinh.py), `INSTALL_LAN.md`, `.env.example`, `.gitignore`
- Thêm: `templates_app/` (migrations/0108_thu_tu_bao_cao.py, test_report_hub.py)
- Sửa: `templates_app/` (models/report.py, models/__init__.py, report_views.py, urls.py, reports/report_hub.html, reports/dien_luc.html)
- Thêm: `templates_app/` (bia_dieu_chinh_views.py, test_bia_dieu_chinh.py, migrations/0107_dieu_chinh_so_tap.py, bia_chung_tu/dieu_chinh.html, bia_chung_tu/_so_ho_so.html)
- Sửa: `templates_app/` (bia_chung_tu_views.py, bia_giao_nhan_views.py, models/cash.py, models/__init__.py, urls.py, giao diện bia_chung_tu/), `docs/HUONG_DAN_TAO_BIA_CHUNG_TU` (.md, .docx)
- Thêm: `tasks/migrations/0005_lap_theo_thu.py`
- Sửa: `wordgen/settings.py`, `scripts/release/apply_update.py`, `templates_app/test_cap_nhat_mo_hinh.py`, `INSTALL_LAN.md`, `.gitignore`
- Sửa: `notes7202/` (auth.py, https.py, models.py, views.py, tests.py), `tasks/` (models.py, views.py, forms.py, task_list.html)

## 2026.12.18.2 — 18/12/2026

### Chức năng mới
- **Notes7202, gửi file trong tin nhắn** (từ bản 1.11.0): tối đa 20 MB mỗi file, gồm Word, Excel, PowerPoint, PDF, TXT, CSV, hình và file nén. Không nhận file chạy và file Office có macro. Chỉ người gửi và người nhận tải được, tải được cả ở trang Tin nhắn trên web. File tự xóa sau 14 ngày, tin nhắn vẫn còn.
- **Quản trị Notes7202, thẻ Gửi file:** dung lượng đang lưu, ai gửi, ai tải, lúc nào. Không hiện tên file, nội dung và người nhận. Bật/tắt gửi file ở thẻ Cài đặt chung (mặc định bật).
- **Notes7202, danh sách tin nhắn** chỉ hiện người đang online (từ bản 1.11.0), gõ tên để tìm cả người offline.

### Chỉnh sửa
- **Notes7202, đồng bộ:** sửa lỗi 500 "database is locked" thỉnh thoảng xảy ra khi nhiều máy cùng nhận tin.

### Lưu ý
- Có migration `messaging/0004` và `notes7202/0004` (chỉ thêm cột và bảng). Cập nhật Hệ thống Mẫu biểu trước, rồi mới phát hành Notes7202 1.11.0.
- File nằm trong `private_media/tin_nhan_file/`, không mã hóa trên ổ đĩa. Để ý dung lượng trống của ổ đĩa máy chủ.

### File
- Thêm: `messaging/tep.py`, `messaging/migrations/0004_gui_file.py`, `notes7202/migrations/0004_gui_file.py`, `notes7202/templates/notes7202/qt_gui_file.html`
- Sửa: `messaging/` (models.py, views.py, urls.py, inbox.html), `notes7202/` (auth.py, https.py, models.py, quan_tri.py, views.py, urls.py, tests.py, qt_base.html, qt_cai_dat.html)

## 2026.12.18 — 18/12/2026

### Chức năng mới
- **Chứng từ, Ban Giám đốc xem toàn bộ chứng từ** (Giao/Nhận chứng từ → Tra cứu, chỉ xem, không thao tác): Ban Giám đốc Hội sở xem cả Hội sở và 2 PGD, Giám đốc PGD xem PGD của mình. Thấy cả bìa cũ/import (trạng thái "Không theo dõi"), có cột và bộ lọc Đơn vị, lọc "Đang ở (tên)".
- **Chứng từ, bảng tổng hợp cho Ban Giám đốc:** số tập theo đơn vị × trạng thái, bấm vào số để xem danh sách. Cột "Quá 3 ngày" đếm các tập chưa hoàn thành mà 3 ngày không ai giao/nhận; các tập này tô vàng trong danh sách.

### Chỉnh sửa
- **Chứng từ:** trạng thái "Hậu kiểm đã nhận" đổi sang màu tím, không còn trùng màu với "KSV đã nhận – đang ký".

### Lưu ý
- Không có migration. Quyền xem lấy theo Phòng ban "Ban Giám đốc" và Chi nhánh trong hồ sơ nhân viên.

### File
- Sửa: `templates_app/bia_giao_nhan_views.py`, `templates_app/test_bia_giao_nhan.py`, `templates_app/templates/templates_app/bia_chung_tu/` (giao_nhan.html, _trang_thai_gn.html)

## 2026.12.17.2 — 17/12/2026

### Chức năng mới
- **Notes7202, trạng thái tin nhắn:** người gửi thấy tin "Đã nhận", "Đã đọc" kèm giờ đọc (từ bản 1.10.0). Tin gửi cả phòng hiện số người, bấm vào để xem từng người. Chỉ người gửi xem được.

### Lưu ý
- Có migration `notes7202/0003` (thêm một bảng, không đổi dữ liệu đang có). Cập nhật Hệ thống Mẫu biểu trước, rồi mới phát hành Notes7202 1.10.0.

### File
- Thêm: `notes7202/migrations/0003_da_nhan_tin.py`
- Sửa: `notes7202/` (models.py, views.py, urls.py, tests.py)

## 2026.12.17 — 17/12/2026

### Chức năng mới
- **Notes7202, kết nối mã hóa:** mở thêm cổng **8889** (HTTPS) chỉ dành cho ứng dụng Notes7202 (từ bản 1.7.0). Trang web vẫn dùng cổng 8888 như cũ.
- **Chứng từ, xoá nhiều bìa:** tích chọn các bìa rồi bấm **Xoá đã chọn** (Trưởng/Phó phòng KT&NQ và superuser, trong đơn vị mình). Bìa đã giao KSV/Hậu kiểm được giữ lại và báo số hồ sơ.

### Chỉnh sửa
- **In nhãn bao thư phát hành thẻ** (Envelope Monarch): không còn trang trống xen giữa, mỗi nhãn đúng một trang. Không cần chọn trang 2, 4, 6 khi in nữa.
- **Báo cáo Điện lực, in bảng kê theo tháng:** in 2 mặt thì ngày nào cũng bắt đầu ở mặt trước của tờ mới. Trang trắng chỉ chèn khi ngày đó có số trang lẻ.
- **Báo cáo Điện lực:** bỏ chức năng "Bảng Kê Thanh Toán Hoá Đơn Tiền Điện" (xuất Excel).

### Lưu ý
- Không có migration. Sau khi cập nhật và khởi động lại server, chạy `mo_cong_8889.bat` trong gói Notes7202 bằng quyền quản trị để mở tường lửa (một lần). Chưa mở thì ứng dụng vẫn chạy, nhưng không mã hóa.
- Lần chạy đầu server tự tạo chứng chỉ trong `private_media/notes7202_https/`. Giữ và sao lưu thư mục này; mất thì từng máy phải chọn "Đặt lại kết nối mã hóa". Thư mục có khóa riêng, không chép cho người khác.
- Máy Notes7202 đã chuyển sang mã hóa thì không tự quay lại HTTP. Nếu khôi phục MauBieu về bản trước, từng máy phải chọn "Đặt lại kết nối mã hóa".

### File
- Thêm: `notes7202/https.py`
- Sửa: `run_waitress.py`, `notes7202/` (views.py, urls.py, tests.py)
- Sửa: `templates_app/` (bia_chung_tu_views.py, urls.py, test_bia_chung_tu.py, bia_chung_tu/list.html, reports/phat_hanh_the_print_preview.html, report_dien_luc_views.py, reports/dien_luc.html)

## 2026.12.16.5 — 16/12/2026

### Chức năng mới
- **Tin nhắn có hình ảnh:** nhận hình dán từ Notes7202 (từ bản 1.5.0) và xem được cả ở trang Tin nhắn. Chỉ người gửi và người nhận xem được hình. Xóa tin thì xóa luôn hình.

### Lưu ý
- Có migration `messaging/0003` (thêm cột, không đổi dữ liệu đang có).
- Hình nằm trong `private_media/tin_nhan/`, sao lưu cùng các thư mục dữ liệu khác.

### File
- Thêm: `messaging/hinh_anh.py`, `messaging/migrations/0003_message_image.py`
- Sửa: `messaging/` (models.py, views.py, urls.py, inbox.html), `notes7202/` (views.py, urls.py, tests.py)

## 2026.12.16.4 — 16/12/2026

### Chỉnh sửa
- **Notes7202, đăng nhập:** tên đăng nhập không còn phân biệt chữ hoa/thường. Mật khẩu vẫn phân biệt. Trang web không đổi.

### File
- Sửa: `notes7202/auth.py`, `notes7202/tests.py`

## 2026.12.16.3 — 16/12/2026

### Chức năng mới
- **Quản lý Nhân viên, lịch sử chuyển chi nhánh:** khi đổi chi nhánh, chọn ngày bắt đầu làm ở chi nhánh mới (mặc định hôm nay). Mỗi lần chuyển được lưu lại và hiện ở cửa sổ Xem và Sửa nhân viên. Ghi sai thì sửa hoặc xóa ở trang Admin → Hồ sơ nhân viên.
- **Báo cáo phát hành thẻ** xếp từng thẻ theo chi nhánh của GDV vào đúng ngày phát hành, kể cả khi chuyển đi rồi chuyển về.

### Chỉnh sửa
- **Báo cáo phát hành thẻ** (theo ngày và theo Tháng): xếp GDV vào Hội sở/PGD theo hồ sơ ở Quản lý Nhân viên (Chi nhánh, Tài khoản IPCAS, Tài khoản phát hành thẻ CSP), không phân biệt chữ hoa/thường. Danh sách cấu hình cũ chỉ dùng cho user chưa khai trong hồ sơ. GDV mới chỉ cần khai hồ sơ là có trong báo cáo.

### File
- Sửa: `templates_app/` (report_phat_hanh_the_views.py, employee_views.py, admin.py, models/system.py, models/__init__.py, employee_list.html)
- Thêm: `templates_app/test_phat_hanh_the.py`, `templates_app/migrations/0106_lich_su_chuyen_chi_nhanh.py`

### Lưu ý
- Có migration `templates_app/0106_lich_su_chuyen_chi_nhanh` (thêm bảng, không đổi dữ liệu đang có).
- Lịch sử chỉ có từ khi cài bản này. Lần chuyển trước đó cần nhập thêm nếu muốn báo cáo tháng cũ đúng.

## 2026.12.16.2 — 16/12/2026

### Chức năng mới
- **Công việc:**
  - Việc được giao có 3 trạng thái **Chờ nhận → Đã nhận → Hoàn thành**, kèm giờ nhận và giờ hoàn thành. Người được giao bấm nút "Đã nhận".
  - Thêm **giờ hẹn**, nhắc trước, lặp **hàng ngày / hàng tuần**.
- **Tin nhắn:** gửi cho cả phòng hoặc toàn chi nhánh, thành viên lấy theo hồ sơ nhân viên.
- **Notes7202:** phần máy chủ cho ứng dụng ghi chú trên desktop. Trang `/notes7202/kiem-tra-ip/` cho biết máy chủ thấy máy đang dùng là IP nào và có khớp hồ sơ không.
- **Quản trị Notes7202** (chỉ superuser, menu Tiện ích): ai đang online, chưa cài, thiếu hoặc trùng IP; duyệt IP bằng một nút; đăng xuất máy từ xa; gửi **thông báo quan trọng** phải bấm "Đã đọc"; thống kê giao việc theo phòng; phát hành bản cập nhật ứng dụng; cài đặt chung.
- **Bảng LED** (đồng bộ với bản chạy riêng trên PC LED):
  - **Ảnh:** tải nhiều ảnh một lần, xem trước đúng khung bảng trước khi gửi. Mỗi ảnh chọn Cắt đầy khung, Hiện trọn ảnh hoặc **Tự chỉnh kích thước** (chiều rộng, chiều cao theo % khung, có khóa tỷ lệ). Kéo thả để đổi thứ tự.
  - **Trang Giao diện:** tên chi nhánh, logo, màu nền, màu chữ, cỡ chữ.
  - **Đồng hồ** ở góc trái trên của bảng tỷ giá và lãi suất, lấy giờ của máy đang mở bảng; tự ẩn khi chiếu ảnh để không che logo trong ảnh.
  - Công tắc bật/tắt riêng cho tỷ giá, lãi suất, ảnh, chữ chạy, đồng hồ. Bảng cập nhật trong vòng 1 phút sau khi lưu.

### Chỉnh sửa
- **Công việc:** nhân viên sửa việc được giao không còn làm mất người được giao. Trang dùng được khi máy không có Internet (trước tải jQuery từ mạng ngoài).
- **Công việc, phạm vi giao việc:** Ban Giám đốc (Hội sở) giao toàn chi nhánh; lãnh đạo phòng và lãnh đạo PGD chỉ giao trong phòng/PGD mình.
- **Sổ tay:** hết cảnh báo "Your models in app(s): 'so_tay' have changes..." khi cập nhật trên máy chủ. Cảnh báo này không ảnh hưởng dữ liệu; không cần chạy makemigrations trên máy chủ.

### Lưu ý
- Có migration `tasks/0004`, `messaging/0002`, `notes7202/0001`, `notes7202/0002` (thêm cột và bảng, không xóa dữ liệu).
- Việc đã giao mà chưa xong sẽ chuyển thành "Chờ nhận", người được giao cần bấm "Đã nhận" một lần.
- Notes7202 chỉ đăng nhập được khi **IP trong Quản lý Nhân viên** khớp với máy. PGD đi qua NAT thì miễn kiểm tra ở Quản trị Notes7202 → Cài đặt chung.
- Có migration `led_board/0005_dong_bo_bang_led` (thêm cột, không đổi dữ liệu đang có).

### File
- Sửa: `tasks/` (models.py, forms.py, views.py, urls.py, admin.py, task_list.html), `messaging/` (models.py, views.py, inbox.html), `wordgen/settings.py`, `wordgen/urls.py`
- Thêm: `notes7202/`, `tasks/phong.py`, `tasks/migrations/0004_task_accepted_at_task_due_time_task_remind_before_and_more.py`, `messaging/migrations/0002_message_client_id_message_recipient_room_and_more.py`
- Sửa: `so_tay/migrations/0001_initial.py`, `led_board/` (models.py, forms.py, views.py, urls.py, context_processors.py, tests.py), `led_board/templates/led_board/` (board.html, rate_edit.html, slide_settings.html, _nav.html)
- Thêm: `led_board/migrations/0005_dong_bo_bang_led.py`, `led_board/templates/led_board/` (appearance.html, _toggle.html, _size_controls.html, _place_image_js.html)

## 2026.12.16 — 16/12/2026

### Chỉnh sửa
- **Chứng từ → Tạo bìa chứng từ / Giao nhận:** từ bìa thứ 1.000 trở đi tạo được nhưng không in được (báo "Chưa chọn bìa nào để in"), không lưu số tờ, không giao nhận được. Nút "Dùng số gợi ý" cũng dùng lại được khi số hồ sơ từ 1000 trở lên. Bìa đã tạo vẫn còn nguyên, cập nhật xong in lại được ngay.
- **Bảng lương, Thống kê lương:** bộ lọc theo Năm dùng lại được (trước gửi lên "2.026" nên không lọc đúng).
- **Các chức năng khác có cùng nguyên nhân** (mã nội bộ hoặc số trang từ 1.000 trở lên bị chèn dấu phân cách): Tin nhắn (đánh dấu đã đọc), Công việc (sửa/xoá/hoàn thành), Sổ tay (góp ý theo bước, giữ ảnh cũ), Khách hàng 360 (mẫu nhanh, biến động, phân trang), Sao kê (phân trang), ATM, Nhân viên, Phân quyền, KPI SPDV, Tín dụng, Lãi tiết kiệm/trái phiếu, tạo văn bản từ mẫu.
- **Bảng LED → Ảnh và thiết lập:** nhận thêm ảnh JFIF, BMP, GIF (tự đổi sang JPG/PNG, GIF chỉ lấy khung đầu) và ảnh đến 30 MB (trên 10 MB tự thu nhỏ). Chọn ảnh mà bấm nhầm "Lưu thiết lập" thì được nhắc bấm "Thêm ảnh", không còn mất ảnh mà không báo.

### File
- Sửa: `led_board/forms.py`, `led_board/tests.py`, `led_board/templates/led_board/slide_settings.html`, `templates_app/templates/templates_app/bia_chung_tu/` (list.html, cap_so.html, edit.html, giao_nhan.html), `templates_app/test_bia_chung_tu.py`, `kh360/templates/kh360/_mau_nhanh.html`, `kh360/templates/kh360/_phan_trang.html`, `kh360/templates/kh360/bien_dong.html`, `kh360/templates/kh360/cap_nhat.html`, `kh360/templates/kh360/thong_ke_so.html`, `messaging/templates/messaging/inbox.html`, `payroll_statistics/templates/payroll_statistics/statistics.html`, `salary/templates/salary/dashboard.html`, `savings_calculator/templates/savings_calculator/bond_calculator.html`, `savings_calculator/templates/savings_calculator/calculator.html`, `so_tay/templates/so_tay/chi_tiet.html`, `so_tay/templates/so_tay/form.html`, `tasks/templates/tasks/task_list.html`, `templates_app/templates/admin/template_bulk_import.html`, `templates_app/templates/templates_app/access_stats.html`, `templates_app/templates/templates_app/atm/discrepancy_create_multi.html`, `templates_app/templates/templates_app/atm/travel_claim.html`, `templates_app/templates/templates_app/atm/vehicle_duty_schedule.html`, `templates_app/templates/templates_app/bank_statement_result.html`, `templates_app/templates/templates_app/business/dashboard.html`, `templates_app/templates/templates_app/course_add_students.html`, `templates_app/templates/templates_app/customer_list.html`, `templates_app/templates/templates_app/dashboard.html`, `templates_app/templates/templates_app/employee_list.html`, `templates_app/templates/templates_app/news_feed.html`, `templates_app/templates/templates_app/permission_management.html`, `templates_app/templates/templates_app/spdv_kpi/dashboard.html`, `templates_app/templates/templates_app/td_dashboard.html`, `templates_app/templates/templates_app/td_ftp_config.html`, `templates_app/templates/templates_app/template_form.html`
- Thêm: `templates_app/test_dau_phan_cach.py`

## 2026.12.01 — 01/12/2026

### Chức năng mới
- **Sổ tay nghiệp vụ** (menu chính → **Sổ tay**): mọi người ghi lại cách làm các nghiệp vụ theo **từng bước (Bước 1, 2, 3…)**, mỗi bước có nội dung và **ảnh minh họa** — bấm "Chèn ảnh", **dán ảnh chụp màn hình bằng Ctrl+V** hoặc kéo thả ảnh vào khung bước; đổi thứ tự bước bằng nút lên/xuống.
  - Chia theo 3 nghiệp vụ: **Kế toán ngân quỹ, Tín dụng, Tổng hợp** (tab lọc trên trang danh sách); tìm theo tiêu đề và nội dung các bước; lọc "Chỉ của tôi".
  - **Ai cũng xem được; chỉ người tạo mới sửa/xóa được** cách làm của mình (quản trị viên xóa được trong Quản trị → Sổ tay nghiệp vụ).
  - Ảnh lưu ở `private_media/so_tay/` (không nằm trong thư mục media công khai), phải đăng nhập mới xem được; tối đa 10 MB/ảnh. Trang nhập có nhắc che thông tin khách hàng trên ảnh chụp màn hình.
  - **Căn cứ và ngày hiệu lực:** ghi số văn bản/quy trình làm căn cứ. Cách làm **hơn 12 tháng chưa cập nhật** hiện nhãn "Đã cũ" và nhắc đối chiếu văn bản hiện hành.
  - **Lưu ý từng bước:** khung vàng "⚠ Lưu ý" cho điểm dễ sai.
  - **Góp ý, báo sai:** góp ý chung hoặc theo từng bước (nút "Góp ý bước này"); **người soạn nhận tin nhắn nội bộ**, đánh dấu "Đã xử lý" được.
  - **In** (bản in gọn, ẩn menu/nút) và **tải file Word** (Times New Roman, kèm ảnh, lưu ý, căn cứ).
  - **Hữu ích và lượt xem:** nút 👍 Hữu ích; danh sách sắp xếp theo Mới cập nhật / Hữu ích nhất / Xem nhiều nhất. Người soạn tự xem không tính lượt.
  - **Lịch sử sửa:** mỗi lần lưu có thay đổi tạo một phiên bản (ai sửa, lúc nào, đổi gì: "Bước 2: lưu ý", "Thêm bước 4"...); xem lại nội dung chữ từng phiên bản (ảnh cũ không lưu, chỉ ghi số lượng).
  - **Liên kết chức năng / báo cáo:** gõ tên để chọn chức năng hoặc báo cáo trong hệ thống (cùng danh sách với ô tìm Ctrl+K), hoặc dán đường dẫn trang bất kỳ; trang xem hiện các nút "Chức năng liên quan". Chỉ nhận đường dẫn nội bộ.
  - **Trang chủ:** ô truy cập nhanh "Sổ tay" và khối "Sổ tay nghiệp vụ — mới cập nhật" (5 cách làm gần nhất).
  - **Tìm không dấu** ("mo tai khoan") trong tiêu đề, mô tả, căn cứ, các bước, lưu ý **và chữ trong ảnh** (OCR Tesseract chạy nền sau khi lưu; máy chủ chưa cài Tesseract thì chỉ bỏ qua phần chữ trong ảnh).
- **Tiện ích → Chuẩn hóa văn bản:** tải file Word (.docx) lên → kiểm tra thể thức theo **Nghị định 30/2020/NĐ-CP** và chính tả → **bên trái (2/3) là văn bản gốc** tô vàng đoạn lỗi, **bên phải (1/3) là danh sách lỗi theo nhóm** → **tích chọn từng lỗi muốn sửa** (hoặc cả nhóm) → tải file Word. **Chỉ các lỗi đã tích mới được sửa**; bấm vào lỗi để nhảy tới đoạn đó; tab "Bản sau khi sửa" xem trước kết quả theo lựa chọn hiện tại. Lỗi không tự sửa được hiện ⚠ "cần sửa tay".
  - Kiểm tra: khổ A4, lề (trên/dưới 20–25, trái 30–35, phải 15–20 mm), font Times New Roman, cỡ chữ 13–14 (chọn 13 hoặc 14 khi sửa), căn đều, thụt đầu dòng 1/1,27 cm, giãn dòng 1–1,5, cách đoạn ≥ 6 pt, ký tự Markdown do AI sinh ra (**chữ**, ##), ghi chú (comment), track changes, tên người soạn trong metadata. Font ký hiệu/checkbox giữ nguyên; dòng kẻ "____", "***" không bị coi là Markdown.
  - Quốc hiệu, tên cơ quan, khối chữ ký (thường nằm trong bảng), tiêu đề và dòng căn giữa không bị đổi cỡ chữ/căn lề theo quy tắc đoạn nội dung.
  - **Phần đầu văn bản** — kiểm tra theo TỪNG DÒNG (kể cả ô bảng nhiều dòng ngắt bằng Shift+Enter); chỉ viết lại chữ khi dòng chỉ sai dấu/hoa-thường, dòng có nội dung khác thì chỉ báo "cần sửa tay", không ghi đè:
    - **Quốc hiệu** "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM" (chấp nhận cả "HOÀ"): in hoa, đúng chữ, cỡ 12–13, đậm, đứng, căn giữa.
    - **Tiêu ngữ** "Độc lập - Tự do - Hạnh phúc": chữ in thường, viết hoa chữ đầu mỗi cụm, gạch nối có cách chữ (chấp nhận "-" và "–" do Word tự đổi; báo lỗi gạch dài "—"), cỡ 13–14, đậm, căn giữa, ngay dưới Quốc hiệu, **có đường kẻ ngang nét liền phía dưới** (gạch chân, viền dưới hoặc hình vẽ).
    - **Tên cơ quan** (ô bên trái Quốc hiệu): chủ quản in hoa, không đậm; **cơ quan ban hành (VD: CHI NHÁNH GIÁ RAI BẠC LIÊU) in hoa, đậm, có gạch dưới** (chấp nhận dòng * của văn bản Đảng); cỡ 12–13, căn giữa.
    - **Địa danh – ngày tháng:** **viết nghiêng**, cỡ 13–14, căn giữa, viết hoa chữ đầu địa danh, có dấu phẩy sau địa danh, ngày < 10 và tháng 1, 2 thêm số 0 (ngày 05 tháng 02; tháng 3–9 không thêm 0). Dòng để trống ngày tháng ("ngày … tháng … năm") vẫn được kiểm tra.
  - **Gợi ý sửa chính tả:** chỗ sai tô đỏ trên bản gốc (xanh "→ từ mới" = sẽ sửa), nhóm "Chính tả" trong danh sách lỗi có ô tích từng chỗ. Bấm vào chữ tô đỏ để chọn/bỏ.
    - **Từ điển lỗi hay gặp** (~65 cặp có sẵn: tính dụng → tín dụng, sử lý → xử lý, bổ xung → bổ sung…) — sửa/thêm/tắt ở **Quản trị → Từ điển lỗi chính tả** (link ngay trên trang).
    - **AI kiểm tra chính tả** chạy trên máy chủ nội bộ, không cần Internet: sửa lỗi gõ sai, sót phím Telex, lỗi OCR, mất dấu, dính chữ, chữ in hoa. Chạy nền có thanh tiến độ (văn bản 3 trang ≈ 1 phút), trong lúc chờ vẫn xem và tải file được. Không sửa số, mã văn bản, email, chữ viết tắt (kể cả CN, PGD… trong dòng in hoa); từ viết hoa giữa câu và gợi ý trong dòng in hoa (tên cơ quan, tiêu đề — thường có tên riêng) mặc định không tích.
    - **Từ đúng — không sửa:** nút ✓ cạnh mỗi gợi ý ("Từ này đúng") thêm từ vào từ điển, lần sau AI không gợi ý sửa từ đó nữa (cần quyền thêm từ điển). Có sẵn: Giá Rai, Bạc Liêu, Agribank, Phong Thạnh. Trong Quản trị: dòng có Cách viết sai = Cách viết đúng.
    - Đã thử 46 câu/4 đoạn mẫu văn phong ngân hàng: gợi ý đúng cả 32/32 câu lỗi (30 câu tích sẵn, 2 câu in hoa để người dùng tự tích), không sửa sai câu đúng nào.
  - **Kiểm tra bổ sung** (mỗi lỗi có ô tích để chọn sửa):
    - **Dấu câu, khoảng trắng:** thừa dấu cách trước dấu câu, thiếu dấu cách sau dấu phẩy/chấm phẩy/hai chấm, dấu cách trong ngoặc, hai dấu cách liền nhau (3 dấu cách trở lên coi là chỗ chừa trống để điền tay, không báo). Không báo nhầm số thập phân, giờ, email, website.
    - **Số trang** (NĐ 30): giữa phần lề trên, cỡ 13–14, không hiện số trang đầu; văn bản dài hơn 1 trang mà chưa đánh số thì nhắc. Sửa: chuyển số trang từ cuối trang lên đầu, căn giữa, ẩn trang 1.
    - **Viết hoa đầu câu, đầu đoạn** (Phụ lục II NĐ 30): bỏ qua dòng liệt kê (a), -, 1.) và chữ viết tắt (TP., v.v.).
    - **Thống nhất cách viết trong văn bản:** dùng lẫn tỷ/tỉ, kỹ/kĩ, lý/lí, mỹ/mĩ, sỹ/sĩ, hy/hi vọng; lẫn kiểu bỏ dấu cũ/mới (hoà/hòa, thuỷ/thủy) → đổi theo kiểu dùng nhiều hơn. Tên riêng viết hoa (Lý, Mỹ) không đụng.
    - **Dấu mức độ khẩn** (HỎA TỐC, THƯỢNG KHẨN, KHẨN): in hoa, đậm, cỡ 13–14, khung viền đơn; **độ mật** (MẬT, TỐI MẬT, TUYỆT MẬT): in hoa, đậm.
    - **Văn bản Đảng (HD 05-HD/VPTW):** tự nhận diện tiêu đề "ĐẢNG CỘNG SẢN VIỆT NAM" (không đòi Quốc hiệu, Tiêu ngữ); kiểm tra tiêu đề in hoa, đậm, căn giữa; tên cơ quan; dấu * dưới tên cơ quan; ngày tháng nghiêng. Chưa kiểm tra cỡ chữ theo HD 05. Trang hiện nhãn loại văn bản tự nhận diện.
    - **Font cũ TCVN3 (.VnTime, .VnTimeH…) / VNI (VNI-Times…):** phát hiện và **chuyển sang Unicode** (Times New Roman; font chữ hoa .VnTimeH → chữ hoa). Đổi font thường không còn làm hỏng chữ font cũ. Đoạn font cũ chưa soát chính tả — tải file đã chuyển rồi kiểm tra lại.
    - **Tên loại văn bản** (QUYẾT ĐỊNH, TỜ TRÌNH, BÁO CÁO…): in hoa, đậm, cỡ 13–14, căn giữa; **trích yếu** đậm, căn giữa, có đường kẻ ngang dưới (tự thêm khi sửa). **"V/v" công văn**: cỡ 12–13, không đậm.
    - **Nơi nhận:** "Nơi nhận:" cỡ 12, nghiêng, đậm; danh sách cỡ 11, đứng, mỗi dòng bắt đầu "-", kết thúc ";", dòng cuối "." — tự sửa chữ và định dạng.
  - **Bố cục in** (thanh công cụ): *Gửi file (1 mặt)* hoặc *In 2 mặt* — lề đối xứng (lề trong 30 mm, lề ngoài 15 mm).
  - **Từ điển chính tả bổ sung dữ liệu VBTM** (đã được tác giả cho phép, ghi nguồn ở `templates_app/data/tu_dien/vbtm/README.md`): ~40 lỗi gõ + 458 cụm từ hay nhầm (tỏ chức → tổ chức, ủy nhân dân → ủy ban nhân dân…; lỗi chắc chắn tích sẵn, lỗi phụ thuộc ngữ cảnh không tích sẵn), ~1.400 tên riêng / viết tắt / thuật ngữ nước ngoài là từ đúng; danh sách 7.222 âm tiết chuẩn để lọc câu nghi sai. Từ đúng so khớp **nguyên cụm** ("chi ủy" không chặn sửa "chi tiêu" → "chỉ tiêu"); tên riêng chỉ bỏ qua khi viết hoa. Thêm cột **"Tích sẵn"** trong Quản trị → Từ điển lỗi chính tả.
  - **Danh sách từ đúng `tudung.txt`** (310 từ) đi theo gói cập nhật (`templates_app/data/tu_dien/tudung.txt`), đã lọc bỏ mục gõ dính (lậpsổ, giaođội).
  - **Gợi ý AI "cân nhắc":** khi AI đổi một từ có thật sang từ có thật khác (tri thức → trí thức, vây → vay) — AI chỉ đoán theo ngữ cảnh nên hay nhầm — gợi ý hiện nhãn "AI – cân nhắc", gạch chân chấm màu cam, **không tích sẵn**. Từ sai thật (không phải âm tiết tiếng Việt, dính chữ, sót phím) vẫn tích sẵn. AI không còn gợi ý chỉ đổi hoa/thường (bánh Chưng → chưng).
  - **Dấu câu bổ sung:** thừa dấu cách quanh dấu gạch chéo giữa hai chữ (trần/ sàn → trần/sàn; ngày 30/ 11 để nguyên), thiếu dấu cách sau dấu chấm/chấm than/chấm hỏi (hết câu.Câu mới — không bắt 1.000, tên miền, TP.HCM, v.v.), lặp dấu câu ngay sau chữ (,, ;; .. — dấu lửng "..." và dòng chấm điền tay để nguyên), dấu ngoặc kép thẳng và cong: thừa dấu cách bên trong, thiếu dấu cách bên ngoài; ngoặc kép chưa đóng/mở đủ → báo "cần sửa tay".
  - **Viết hoa theo NĐ 30 (Phụ lục II, mục V):** viện dẫn "Điều 5", "Chương II" viết hoa; "khoản 2", "điểm a" giữa câu viết thường; "Mục", "Phần" chỉ xét trong chuỗi viện dẫn ("khoản 2 Điều 103 Mục 5 Chương XII"); tên loại văn bản có số ("Quyết định số 12/…", "Nghị định số…"), tên luật ("Luật Đất đai", "Bộ luật Dân sự"); "Nhân dân", "Nhà nước" khi là danh từ (của Nhà nước, phục vụ Nhân dân) — không bắt "ủy ban nhân dân", "cơ quan nhà nước", "ngân sách nhà nước".
  - **Tên cơ quan, địa danh (NĐ 30 Phụ lục II, mục III, IV):** tên cơ quan viết hoa thừa ("Ủy Ban Nhân Dân" → "Ủy ban nhân dân", "Ngân Hàng Nhà Nước" → "Ngân hàng Nhà nước"; chỉ xét khi chữ đầu viết hoa — "ủy ban nhân dân các cấp" để nguyên); danh từ chung chỉ đơn vị hành chính giữa câu viết thường ("Tỉnh Bạc Liêu" → "tỉnh Bạc Liêu", giữ "Thành phố Hồ Chí Minh", "Tỉnh ủy", "Huyện đoàn"); đơn vị đặt theo số viết hoa ("quận 5" → "Quận 5").
  - **Tùy chọn "Chính tả: Theo QĐ 1989"** (thanh công cụ, mặc định "Thông dụng"): khi tải file / xem bản sửa đổi tỷ → tỉ, kỳ → kì, lý → lí, ký → kí, hy vọng → hi vọng (Điều 9) và hòa → hoà, thủy → thuỷ, khỏe → khoẻ (Điều 8). Không đổi tên riêng (Nguyễn Vỹ, Mỹ, Hy Lạp), chữ in hoa (Quốc hiệu), "quý".
  - **Ngày tháng, số (QĐ 1989/QĐ-BGDĐT Điều 10, 11):** "20 / 11 / 2017" → "20/11/2017"; báo dùng lẫn "20-11-2017" và "20/11/2017" (trừ khoảng thời gian "15/10/2017 - 20/11/2017"); số thập phân trước dấu % dùng dấu phẩy ("6.5%" → "6,5%"); báo dùng lẫn kiểu tách nghìn "1.000.000" và "1 000 000". Không ép theo QĐ 1989 ở i/y (tỉ/tỷ), dấu thanh (hoà/hòa) và tách nghìn bằng khoảng trắng vì quyết định chỉ áp dụng cho sách giáo khoa, văn bản hành chính theo NĐ 30 — chỉ yêu cầu thống nhất trong một văn bản.
  - **Sửa lỗi file tải về Word báo "found a problem with its contents":** đường kẻ dưới trích yếu và khung dấu KHẨN chèn thẻ viền đoạn sai thứ tự chuẩn OOXML. Đã sửa, và thêm lớp bảo vệ: trước khi lưu, tự sắp lại thứ tự thẻ thuộc tính (đoạn, chữ, trang, ô bảng) theo chuẩn — kể cả chỗ sai có sẵn trong file gốc; chỉ đổi thứ tự, không đổi nội dung.
  - **Phần đầu dạng bảng nhiều hàng:** tên cơ quan nằm ở nhiều hàng bảng (mỗi dòng một hàng) nay được nhận đủ (báo chưa căn giữa…); "Tiêu ngữ ngay dưới Quốc hiệu" chỉ xét cùng cột; chỉ dòng cuối tên cơ quan có gạch dưới — các dòng trên bị gạch chân thì báo và bỏ gạch.
  - **Tiêu đề tự do:** dòng in hoa ngắn ngay dưới phần đầu (VD "VĂN BẢN CHỈ ĐẠO") được xét như tên loại văn bản: in đậm, căn giữa, cỡ 13–14; dòng ngay dưới là trích yếu.
  - **Đánh số / gạch đầu dòng tự động của Word:** bản xem trước nay hiện ký hiệu (•, -, 1., a)…); thụt lề của danh sách được đọc từ định nghĩa đánh số và kiểm tra như đoạn thường (ký hiệu thụt 1–1,27 cm, các dòng sau sát lề); khi sửa vẫn giữ đánh số tự động.
  - **Thụt lề đoạn nội dung:** ngoài thụt đầu dòng, nay bắt cả đoạn bị thụt lề trái/phải (các dòng sau cũng thụt vào), thụt treo (hanging) và văn bản dùng lẫn thụt đầu dòng 1 cm với 1,27 cm (các đoạn không thẳng hàng). Khi sửa: đưa đoạn sát lề, giữ mức thụt đầu dòng đúng sẵn có, rồi thống nhất một mức cho cả văn bản. Đoạn có đánh số tự động của Word không xét.
  - **Tô đúng chỗ lỗi:** lỗi dấu câu và viết hoa chỉ tô từ bị sai trên bản xem trước (VD "tra,giám"), không tô cả đoạn; bấm vào lỗi bên phải sẽ nhảy tới đúng chỗ.
  - **Màn hình chờ AI:** khi AI đang kiểm tra chính tả, phía trên bản xem trước hiện khung "AI đang kiểm tra chính tả — vui lòng chờ" với vòng quay, thanh tiến độ, lượt 1/2 · 2/2 và phần trăm; xong hiện "AI đã kiểm tra xong toàn bộ văn bản". Bấm tải file khi AI chưa xong sẽ được hỏi lại.
  - **Sửa lỗi:** cặp từ điển dạng "thiếu chữ" (… việt → … việt nam, ủy ban nhân → ủy ban nhân dân) không còn bắt nhầm khi văn bản đã viết đủ; số trên nhãn mỗi nhóm lỗi nay là số lỗi (trước hiển thị nhầm số ký tự).
  - **Kiểm tra bằng từ ghép:** mỗi chỗ AI sửa được ghép với từ liền trước và liền sau, tra trong từ điển từ ghép (vi_vbtm.dic, bigram_frequency.json của VBTM, tên riêng, tudung.txt và các cụm "từ đúng" khai báo ở Quản trị). Từ gốc đã có nghĩa còn từ AI đề xuất thì không → bỏ gợi ý (bánh chưng, Bạc Liêu). Từ đề xuất có nghĩa còn từ gốc thì không → tích sẵn (đề nghi → đề nghị, vây vốn → vay vốn, kể cả dòng in hoa: QUY CHÊ → QUY CHẾ). Cả hai đều có nghĩa (tri thức/trí thức) → vẫn là gợi ý cân nhắc. Bộ thử 32 câu lỗi: tích sẵn sửa đúng 30/32 (trước 21/32), không câu đúng nào bị tích sửa nhầm.
  - **AI chính tả nhanh hơn ~4 lần:** chạy 2 giai đoạn — trước tiên chỉ các câu nghi sai (có từ không phải âm tiết tiếng Việt / gõ mất dấu) → hiện gợi ý ngay; sau đó rà nốt các câu còn lại ở nền (bắt lỗi đúng âm tiết nhưng sai ngữ cảnh như "đề nghi", "quy đỉnh"). Ô đã tích/bỏ được giữ nguyên khi danh sách cập nhật.
  - **Từ điển: Nhập từ file .txt** (Quản trị → Từ điển lỗi chính tả → nút "Nhập từ file .txt"): danh sách *từ đúng* (mỗi dòng một từ, VD `tudung.txt`) hoặc *cặp lỗi* (`sai|đúng`).
- **Tiện ích → Tạo khung văn bản:** chọn loại (Công văn, Quyết định, Thông báo, Tờ trình, Báo cáo, Kế hoạch, Chương trình, Hướng dẫn, Giấy mời, Giấy giới thiệu, Biên bản), số ký hiệu (tự thêm QĐ-, TB-…), trích yếu, độ khẩn/mật, Kính gửi, nội dung, thẩm quyền ký (TM., KT., Q., TL., TUQ.), nơi nhận → tải file Word đúng thể thức NĐ 30 (phần đầu 2 cột, tên cơ quan đậm gạch dưới, ngày tháng nghiêng thêm số 0, đường kẻ dưới trích yếu, "Nơi nhận" cỡ 12 nghiêng đậm + danh sách cỡ 11 tự thêm "-", ";", ".", số trang giữa lề trên ẩn trang 1). Tên cơ quan, địa danh, Giám đốc lấy sẵn từ Cấu hình chi nhánh.
- **Tiện ích → Tạo mã QR:** nhập link hoặc nội dung → xem mã QR → tải ảnh PNG; chọn kích thước và mức chống mờ/rách.

### Chỉnh sửa
- **Báo cáo → KH Tiết kiệm trả lãi qua TKTGTT:** dùng file **DP01 thay RT13** (nhận .csv, .zip, Excel). TK trạng thái `Close` bị loại khỏi mọi chỉ tiêu; các chỉ tiêu **"đang hoạt động"** (KH trên 15 tuổi, TK thanh toán cá nhân/tổ chức) nay chỉ tính TK có `ACCOUNT_STATUS = Normal` — trước đây RT13 không có trạng thái nên số "đang hoạt động" luôn bằng số "có tài khoản". Dưới kết quả có bảng **"Đối chiếu cách phân loại file DP01"** (số TK theo từng trạng thái và loại KH) để kiểm tra.

### Lưu ý
- Gói cài thêm thư viện **segno 1.6.6** (tạo mã QR), **onnxruntime 1.32.0**, **sentencepiece 0.2.3** (+ flatbuffers, protobuf) cho AI chính tả — đã có file `.whl` trong `packages/`.
- **Mô hình AI (~420MB, thư mục `models\vn_spell\`, không nằm trong git) đi kèm gói cập nhật tự động:** `tao_ban_cap_nhat.bat` thấy mô hình mới/đã đổi so với lần đóng gói trước thì hỏi "Kèm mô hình vào gói?" (USB cần thêm ~420MB); `cap_nhat.bat` trên máy LAN tự chép vào `models\vn_spell\` (kiểm tra mã băm, máy đã có bản đó thì bỏ qua). Các lần sau mô hình không đổi thì gói nhẹ như cũ. Cài máy LAN mới: `tao_ban_cap_nhat.bat --kem-mo-hinh` để luôn kèm. Chưa có mô hình thì trang vẫn chạy, chỉ tắt ô "Kiểm tra chính tả bằng AI" (từ điển vẫn dùng được).
- Mô hình: `nrl-ai/vn-spell-correction-base` (giấy phép Apache 2.0), chuyển sang ONNX int8. Số luồng CPU dùng cho AI: biến môi trường `CHINH_TA_THREADS` (mặc định 4).
- Có migration `templates_app/0100_loi_chinh_ta` (bảng từ điển), `0101_loi_chinh_ta_mac_dinh` (nạp sẵn danh sách lỗi), `0102_tu_dung_mac_dinh` (từ đúng: Giá Rai, Bạc Liêu…), `0103_tu_dung_tu_file` (nạp `tudung.txt`), `0104_loi_chinh_ta_chon_san` (cột Tích sẵn), `0105_tu_dien_vbtm` (nạp dữ liệu VBTM) — `cap_nhat.bat` tự chạy, không cần nhập tay.
- Đường dẫn trang: `/chuan-hoa-van-ban/` (`/van-ban/` vẫn là Sổ văn bản đi/đến).
- File Word chỉ xử lý trong bộ nhớ: không lưu vào cơ sở dữ liệu hay ổ đĩa; file gốc giữ tạm 30 phút để đổi lựa chọn và tải lại, chỉ người tải lên dùng được. Nội dung mã QR không lưu lại.

### File
- Mới: `templates_app/van_ban_service.py`, `templates_app/chinh_ta_service.py`, `templates_app/models/van_ban.py`, `templates_app/migrations/0100_loi_chinh_ta.py`, `templates_app/migrations/0101_loi_chinh_ta_mac_dinh.py`, `templates_app/migrations/0102_tu_dung_mac_dinh.py`, `templates_app/test_van_ban.py`, `templates_app/test_van_ban_dau.py`, `templates_app/test_van_ban_them.py`, `templates_app/am_tiet.py`, `templates_app/font_cu.py`, `templates_app/the_thuc_khoi.py`, `templates_app/test_van_ban_khoi.py`, `templates_app/test_tu_dien_file.py`, `templates_app/migrations/0103_tu_dung_tu_file.py`, `templates_app/migrations/0104_loi_chinh_ta_chon_san.py`, `templates_app/migrations/0105_tu_dien_vbtm.py`, `templates_app/data/tu_dien/` (tudung.txt, vbtm/), `templates_app/the_thuc_them.py`, `templates_app/khung_van_ban.py`, `templates_app/templates/templates_app/khung_van_ban.html`, `templates_app/templates/admin/loi_chinh_ta_changelist.html`, `templates_app/templates/admin/loi_chinh_ta_nhap_file.html`, `templates_app/test_cap_nhat_mo_hinh.py`, `templates_app/templates/templates_app/van_ban.html`, `templates_app/templates/templates_app/qr_code.html`, `packages/` (segno, onnxruntime, sentencepiece, flatbuffers, protobuf), `so_tay/` (Sổ tay nghiệp vụ), `templates_app/test_tiet_kiem_tra_lai.py`
- Sửa: `templates_app/report_tiet_kiem_tra_lai_views.py`, `templates_app/templates/templates_app/reports/tiet_kiem_tra_lai.html`, `templates_app/views.py`, `templates_app/templates/templates_app/news_feed.html`, `wordgen/urls.py`, `templates_app/tools_views.py`, `templates_app/urls.py`, `templates_app/models/__init__.py`, `templates_app/admin.py`, `templates_app/templates/templates_app/base.html` (menu Tiện ích), `wordgen/settings.py`, `requirements.txt`, `.gitignore`, `scripts/release/build_update.py`, `scripts/release/apply_update.py`, `tao_ban_cap_nhat.bat` (kèm mô hình AI vào gói cập nhật)

## 2026.11.26.4 — 26/11/2026

### Chỉnh sửa
- **Đối chiếu Hóa đơn điện tử – file import:**
  - Dòng ngoại tệ ghi **số tiền đã quy đổi** (nguyên tệ × tỷ giá nhập); cột Tiền tệ / Tỷ giá giữ nguyên loại tiền và tỷ giá. Cách 1: dòng Phí DV kiều hối ghi số VND từ IPCAS (không chia tỷ giá nữa).
  - **Bỏ các món âm** khỏi file import. Cách 2: bỏ bút toán âm (đảo/hoàn phí) cùng bút toán dương bị đảo tương ứng (cùng user, CIF, loại tiền, TK, số tiền), trang báo số món đã bỏ; Cách 1: bỏ HĐ riêng có số tiền ≤ 0 và dòng kiều hối âm.
  - Cách 2: mặc định **gom theo nhóm phí như Cách 1** (7202CD → Phí thường niên, 7202EI → Phí DV kiều hối, còn lại → Phí DV chuyển tiền); lãi vay vẫn lập từng bút toán. Chế độ "Kết hợp" và "Từng bút toán" vẫn chọn được.
- **Chứng từ → Tạo bìa chứng từ:** GDV phòng KT&NQ vào được danh sách bìa **của chính mình** để chọn và in PDF; không sửa, xoá, cấp số, nhập số tờ (vẫn do Trưởng/Phó phòng KT&NQ làm).

### File
- Sửa: `templates_app/hddt_doi_chieu.py`, `templates_app/hddt_glcb06.py`, `templates_app/hddt_views.py`, `templates_app/test_hddt.py`, `templates_app/bia_chung_tu_views.py`, `templates_app/bia_giao_nhan_views.py`, `templates_app/test_bia_chung_tu.py`, `templates_app/test_bia_giao_nhan.py`, `templates_app/templates/templates_app/bia_chung_tu/` (list.html, _nav.html)

## 2026.11.26.3 — 26/11/2026

### Chức năng mới
- **Kế toán Ngân quỹ → Đối chiếu Hóa đơn điện tử** (phòng KT&NQ, Hậu kiểm, Superuser) — thay cho file macro "DOI CHIEU HDDT.xlsm":
  - Tải file **Einvoice** (xuất từ website / BKCT) và **IPCAS** (GLST30 – Day, SOLD), tên file theo ngày **DDMM** như trước; chọn nhiều ngày cùng lúc để đối chiếu theo lô (ghép cặp theo tên file).
  - Xem trước: **đối chiếu theo user** (Einvoice / Ipcas / Chênh lệch / Số món lệch), **giao dịch IPCAS chưa có hoá đơn**, **lỗi hoá đơn Einvoice** (chưa ký, đảo doanh thu thành tổng thanh toán, sai tỷ giá, DN chưa có MST). Tải **file kết quả** (ketquaDDMMYYYY.xlsx, cùng bố cục file cũ) từng ngày hoặc cả lô (.zip).
  - **Tạo file import HĐĐT** (LOAD DDMM.xlsx): gom chênh lệch — **7202CD → Phí thường niên**; **7202EI → Phí dịch vụ kiều hối** (USD, bắt buộc nhập **tỷ giá quy đổi**, trang nhắc khi có kiều hối); còn lại → **Phí dịch vụ chuyển tiền**. Chọn user đưa vào file (user chênh lệch âm từ 1 triệu trở lên — thường là HĐ lập riêng như đấu giá tài sản — mặc định không gom).
  - **Hoá đơn riêng** khi khách hàng yêu cầu xuất riêng (vd **Thu lãi tiền vay** cho DN): chọn loại, nhập số tiền, thông tin khách hàng; tích "Xuất file riêng" thì tải về .zip gồm file chính + file riêng.
  - Đã đối chiếu lại toàn bộ dữ liệu tháng 11: bảng theo user khớp 448/448 dòng với file kết quả cũ, file import khớp 38/38 dòng.
  - **Kiểm tra lỗi hoá đơn bổ sung:** đơn giá ≠ doanh số chưa thuế, thuế suất khác 10% (trừ hàng không chịu thuế: lãi tiền vay, lãi thấu chi, phí trả nợ trước hạn, bảo lãnh…), tiền GTGT ≠ 10%, tổng thanh toán ≠ đơn giá + VAT, hoá đơn không có user.
  - **Tra Khách hàng 360:** ở hoá đơn riêng gõ CIF bấm tra → tự điền tên, địa chỉ, cá nhân/tổ chức, số TK; tab lỗi hoá đơn gợi ý CIF cho HĐ "DN chưa có MST" (khớp theo Số cif hoặc tên tổ chức). Lưu ý: KH 360 hiện chưa có MST của tổ chức (DP01 không có) — MST vẫn nhập tay.
  - Trang tải file chọn **Cách 1 – GLST30** (như cũ) hoặc **Cách 2 – GLCB06 + GLCB41** (theo cách làm file "DCHD", mỗi lần 1 ngày): 1 file Einvoice + **GLCB41** (bảng cân đối, bắt buộc) + các file **GLCB06 – Transaction List in Account** (mỗi lần search 1 tài khoản ra 1 file: 453101 và TK thu lãi 702…, đủ các loại tiền — chọn nhiều file cùng lúc); GLST30 tuỳ chọn (đơn giá thật). Tạm thời chưa đưa TK 711… vào GLCB06.
    - Khớp theo user + bút toán + số tiền + loại tiền + TK; tổng hợp **theo user – loại tiền** (nguyên tệ / VND); bút toán chưa có HĐ (tô riêng **tiền vay** TK 702…, đánh dấu "Nhập đơn giá" khi VAT lẻ); HĐ không có bút toán bên IPCAS; **cân đối GLCB41** (453101 / 702 / 711 so với tổng hoá đơn gốc).
    - File import: mặc định **kết hợp** — tổ chức (theo KH 360) và lãi vay lập 1 HĐ / bút toán có tên, địa chỉ (RefNo = user-số bút toán), cá nhân gom theo nhóm phí; hoặc chọn lập từng bút toán / gom tất cả. Ngoại tệ nhập tỷ giá theo từng loại tiền.
    - Không cần xuất Msit81 / CMCC01 / DPCOM như file cũ (thông tin KH lấy từ Khách hàng 360). Đã kiểm lại với dữ liệu trong file DCHD: trạng thái 4.173/4.173 bút toán và bảng theo user – loại tiền 14/14 dòng khớp kết quả của file.

### Chỉnh sửa
- **Chứng từ → Giao/Nhận chứng từ – bước Hậu kiểm:** sau khi xác nhận đã nhận (trạng thái *"Hậu kiểm đã nhận – đang kiểm tra"*), Hậu kiểm viên bấm **"Hoàn thành chứng từ"** hoặc **"HKV trả chứng từ để GDV sửa"** (bắt buộc lý do). GDV sửa xong giao lại Hậu kiểm (hoặc giao KSV nếu cần ký lại); thu hồi thì về đúng trạng thái trước khi giao. Tập "HKV trả sửa" được đếm vào số việc của GDV.

### Lưu ý
- Có migration `templates_app/0099_bia_giao_nhan_hau_kiem` (thêm 2 trạng thái giao nhận; không đổi dữ liệu). Các tập đang ở "Hậu kiểm đã nhận" giữ nguyên — Hậu kiểm viên bấm "Hoàn thành chứng từ" để kết thúc.
- Kết quả đối chiếu HĐĐT lưu tạm 24 giờ trong `tmp/hddt` (chỉ người tải xem được, tự xoá), không lưu dữ liệu khách hàng vào cơ sở dữ liệu.

### File
- Thêm: `templates_app/hddt_doi_chieu.py`, `templates_app/hddt_glcb06.py`, `templates_app/hddt_views.py`, `templates_app/test_hddt.py`, `templates_app/templates/templates_app/hddt/` (upload.html, ket_qua.html, ket_qua_glcb06.html, _dong_rieng.html, _dong_xem.html), `templates_app/migrations/0099_bia_giao_nhan_hau_kiem.py`
- Sửa: `templates_app/urls.py`, `templates_app/templates/templates_app/base.html`, `templates_app/models/cash.py`, `templates_app/bia_giao_nhan_views.py`, `templates_app/test_bia_giao_nhan.py`, `templates_app/templates/templates_app/bia_chung_tu/` (giao_nhan.html, _bang_gn.html, _trang_thai_gn.html), `scripts/release/build_update.py`, `tao_ban_cap_nhat.bat`

## 2026.11.26 — 26/11/2026

### Chức năng mới
- **Khách hàng 360 → Việc cần làm** (mọi người dùng; nhân viên chỉ thấy KH của đơn vị mình theo hồ sơ người dùng, cấp quản lý KH 360 và Superuser thấy toàn chi nhánh). 3 danh sách để liên hệ KH, mỗi dòng ghi được **kết quả liên hệ** (Thành công / Chưa quyết định / KH rút – từ chối / Không liên lạc được + ghi chú), có cột **Tiến độ liên hệ** theo cán bộ và xuất Excel:
  - **Sổ đến hạn:** sổ tiết kiệm đến hạn trong 7 / 15 / 30 ngày tới, hoặc đã đến hạn kể từ ngày dữ liệu.
  - **Khoản vay sắp trả:** khoản vay có kỳ trả gốc/lãi tiếp theo trong 7 / 15 / 30 ngày tới (số tiền trả, dư nợ, nhóm nợ, cán bộ tín dụng).
  - **KH chưa dùng dịch vụ:** KH cá nhân có tiền gửi từ ngưỡng chọn (mặc định 10 triệu) nhưng chưa có thẻ, Agribank Plus, SMS Banking, SMS tiền gửi, tiền gửi trực tuyến — để tư vấn bán chéo.
  - Lọc theo PGD, cán bộ, "Chỉ KH của tôi" (khớp họ tên trong hồ sơ người dùng), tình trạng liên hệ, mã/tên KH; bấm mã KH mở hồ sơ KH 360.
- **Kế toán Ngân quỹ → Chứng từ** (đổi tên từ "Tạo bìa chứng từ"), gồm 2 tab:
  - **Tạo bìa chứng từ** (như cũ, Trưởng/Phó phòng KT&NQ) — danh sách có thêm cột trạng thái giao nhận.
  - **Giao/Nhận chứng từ** (mọi người dùng): mỗi bìa đã cấp số là 1 tập chứng từ của GDV. Luồng: **GDV giao KSV** (Trưởng/Phó phòng) → **KSV xác nhận đã nhận** → **KSV ký xong trả GDV** (trạng thái *"KSV trả chứng từ chờ GĐ ký"*) → GDV đem GĐ ký xong **giao Hậu kiểm** → **Hậu kiểm xác nhận đã nhận**. KSV / Hậu kiểm trả lại được (bắt buộc lý do); GDV thu hồi được khi bên nhận chưa nhận. Chọn nhiều tập để xử lý cùng lúc.
  - Mục **Chờ tôi xử lý** (KSV / Hậu kiểm), **Tập chứng từ của tôi** (GDV, có nút chọn nhanh "Chưa giao" / "Chờ GĐ ký"), **Tra cứu** (theo ngày, trạng thái, số hồ sơ, GDV) kèm **lịch sử ngày giờ** từng lần giao / nhận / trả lại. Tab có số đếm việc đang chờ.
  - GDV / Hậu kiểm vào menu "Chứng từ" được chuyển thẳng sang tab Giao/Nhận (không thấy tab Tạo bìa). GDV chỉ tra cứu tập của mình; Trưởng/Phó phòng KT&NQ xem cả đơn vị; Hậu kiểm và Superuser xem tất cả.
  - Bìa đã cấp trước bản này và bìa import (in bù) **không theo dõi** giao nhận; bìa cấp số từ nay tự vào trạng thái "GDV đang giữ". Muốn theo dõi bìa cũ: ở tab Tạo bìa chứng từ chọn bìa → **Đưa vào giao nhận** (GDV sẽ thấy ở "Tập chứng từ của tôi").

### Chỉnh sửa
- **ATM – Bảng kê thanh toán & Giấy đi đường** (trang Công tác phí ATM):
  - **Tách theo giai đoạn Ban:** khi Trưởng ban, Phó ban (Trưởng phòng KTNQ) hoặc Cán bộ phụ trách ATM đổi người trong khoảng ngày đã chọn, trang liệt kê từng giai đoạn (ai giữ chức vụ nào) kèm nút Xem / Bảng kê / Giấy đi đường riêng cho từng giai đoạn.
  - **Kiểm tra dữ liệu Ban trước khi xuất:** cảnh báo nhiệm kỳ 2 người cùng chức vụ chồng ngày, khoảng ngày không có nhiệm kỳ khớp (đang tạm lấy người "Đang hoạt động") hoặc không có ai, người chưa nhập "Hiệu lực từ / đến ngày" khi chức vụ có nhiều người, người được thanh toán chưa có số tài khoản.
  - **Chống thanh toán trùng:** mỗi lần xuất Bảng kê được ghi lại (khoảng ngày, tổng tiền, số người, người xuất — không lưu họ tên / số tài khoản). Khoảng ngày đang xem trùng với lần xuất trước thì hiện cảnh báo đỏ và hỏi lại khi bấm xuất. Có bảng 10 lần xuất gần nhất; xuất nhầm thì xóa bản ghi trong trang quản trị (Lịch sử xuất Bảng kê ATM).
  - **Xem trước từng tờ Giấy đi đường:** tên file, máy ATM, các ngày tiếp quỹ, Trưởng ban / Phó ban / CB phụ trách ATM / tài xế trên tờ.
  - **Chuyến tài xế không được tính tiền** (tài xế trực ngày đó đi tiếp quỹ) hiện thành danh sách để đối chiếu Lịch trực xe.

### Lưu ý
- Có migration `templates_app/0097_atmpaymentexportlog` (bảng lịch sử xuất Bảng kê ATM). Lịch sử bắt đầu ghi từ lúc cập nhật; các lần xuất trước đó không có.
- Có migration `templates_app/0098_bia_giao_nhan` (trạng thái + lịch sử giao nhận bìa chứng từ; bìa cũ đặt về "không theo dõi") và `kh360/0006_lien_he_kh` (kết quả liên hệ Việc cần làm).
- Việc cần làm lọc theo đơn vị trong hồ sơ người dùng (Hội sở / PGD Phường 1 / PGD Láng Tròn): người dùng chưa khai báo đơn vị sẽ không thấy danh sách — Admin cần cập nhật hồ sơ. KH thuộc PGD Tân Phong chỉ cấp quản lý xem được.

### File
- Thêm: `templates_app/migrations/0097_atmpaymentexportlog.py`, `templates_app/migrations/0098_bia_giao_nhan.py`, `templates_app/bia_giao_nhan_views.py`, `templates_app/templatetags/bia_tags.py`, `templates_app/test_bia_giao_nhan.py`, `templates_app/templates/templates_app/bia_chung_tu/` (giao_nhan.html, _bang_gn.html, _trang_thai_gn.html), `kh360/migrations/0006_lien_he_kh.py`, `kh360/viec_can_lam.py`, `kh360/templates/kh360/viec_can_lam.html`, `kh360/templates/kh360/_viec_dong.html`
- Sửa: `templates_app/atm_travel_claim.py`, `templates_app/atm_views.py`, `templates_app/templates/templates_app/atm/travel_claim.html`, `templates_app/models/atm.py`, `templates_app/models/__init__.py`, `templates_app/admin.py`, `templates_app/urls.py`, `templates_app/templates/templates_app/base.html`, `templates_app/models/cash.py`, `templates_app/bia_chung_tu_views.py`, `templates_app/test_bia_chung_tu.py`, `templates_app/templates/templates_app/bia_chung_tu/_nav.html`, `templates_app/templates/templates_app/bia_chung_tu/list.html`, `kh360/models.py`, `kh360/urls.py`, `kh360/templates/kh360/_header.html`

## 2026.11.25 — 25/11/2026

### Chức năng mới
- **So sánh HĐV theo file (theo kỳ)** (mọi người dùng, menu **Kế toán Ngân quỹ**): chọn kiểu so sánh **file DP01 / MSIT81 (file TG) / RT13**, chọn từ 2 file trở lên (.csv, .zip, .xlsx, .xls; tự sắp theo ngày trong tên file) → xem kết quả ngay trên trang và xuất Excel theo bộ lọc. So khớp theo **Mã KH + Loại tiền** (cộng số dư mọi TK của KH — tất toán rồi mở lại sổ sinh số TK mới vẫn tính đúng KH); **ngoại tệ tách riêng** từng loại tiền. Các phần:
  - **Tổng hợp** theo loại tiền (tách Không kỳ hạn / Có kỳ hạn), số KH Mới / Tăng / Giảm / Tất toán / Không đổi; top 5 cán bộ tăng / giảm nhiều nhất.
  - **Cán bộ huy động** (cột EMPLOYEE_NAME) và **PGD**: mỗi cán bộ / PGD tăng hay giảm bao nhiêu (có thanh so sánh), chênh lệch KKH / CKH, số KH mới / tăng / giảm / tất toán.
  - **Loại KH** (cá nhân / tổ chức…), **Chi tiết KH** (lọc theo ngưỡng số tiền, %, trạng thái, cán bộ, PGD, loại KH, tìm mã/tên), **Cần chăm sóc** (KH tất toán / giảm, kèm số điện thoại), **Chuyển CB/PGD** (KH đổi cán bộ hoặc PGD giữa 2 kỳ).
  - Từ 3 file trở lên: **Xu hướng** theo từng kỳ (biểu đồ tổng / KKH / CKH, số dư từng cán bộ qua các kỳ; Excel có thêm số dư từng KH qua các kỳ).
  - Đối chiếu **Đăng ký chỉ tiêu HĐV** (khớp CCCD + loại tiền, ngày dự kiến gửi trong khoảng 2 kỳ): KH tăng có / chưa có đăng ký.
  - Bấm Mã KH mở hồ sơ **Khách hàng 360**.
  - Kết quả lưu tạm 24 giờ trong thư mục `tmp/` (chỉ người tải mới xem được, tự xóa), không lưu dữ liệu khách hàng vào cơ sở dữ liệu.

### Chỉnh sửa
- **ATM – Bảng kê thanh toán & Giấy đi đường: xuất theo Trưởng ban.** Có ô chọn **Trưởng ban**; chọn xong thì khoảng ngày tự điền theo nhiệm kỳ người đó (vẫn sửa được), và Bảng kê / Giấy đi đường chỉ gồm các chuyến trong nhiệm kỳ đó. Tên file có thêm tên Trưởng ban.
- Giấy đi đường: mỗi tờ chỉ có **1 Trưởng ban, 1 Phó ban (Trưởng phòng KTNQ), 1 Cán bộ phụ trách ATM** — đổi người ở bất kỳ chức vụ nào (sang nhiệm kỳ mới) thì tự tách tờ mới (trước đây tờ có thể có 2 Phó ban khi Phó ban đổi giữa kỳ). Nếu khoảng ngày đã chọn có từ 2 nhiệm kỳ trở lên, trang hiện cảnh báo kèm nút xem / xuất riêng cho từng nhiệm kỳ.

### File
- Thêm: `templates_app/hdv_so_sanh.py`, `templates_app/hdv_so_sanh_views.py`, `templates_app/templates/templates_app/hdv/so_sanh_file.html`, `templates_app/templates/templates_app/hdv/so_sanh_ket_qua.html`
- Sửa: `templates_app/atm_views.py`, `templates_app/atm_travel_claim.py`, `templates_app/templates/templates_app/atm/travel_claim.html`, `templates_app/urls.py`, `templates_app/templates/templates_app/base.html`, `templates_app/report_views.py`, `.gitignore`

## 2026.11.24 — 24/11/2026

### Chức năng mới
- **Thống kê truy cập menu** (chỉ Superuser, menu **Tiện ích → Thống kê truy cập**): xem số lượt mở từng menu theo **ngày / tuần / tháng** (chọn số kỳ gần nhất), số người dùng và lần mở cuối của từng menu; bảng theo từng người dùng, lọc xem riêng 1 người. Mặc định chỉ hiện các mục có trên menu; bỏ chọn để xem cả trang con. Lượt truy cập tự xóa sau 400 ngày.

### Lưu ý
- Có migration `templates_app/0096_menu_access_log` (tạo bảng lượt truy cập). Thống kê bắt đầu đếm từ lúc cập nhật, không có số liệu của trước đó.

### Chỉnh sửa
- **Nhận bì thư – mã ghi khoảng ngày** (vd. `EMBND013157202107` = Thẻ ghi nợ nội địa, phát hành từ ngày 13 đến 15, CN 7202): trước đây báo "không phải mã bì thư"; nay nhận được, ô Ngày phát hành điền ngày đầu của khoảng (13), dòng gợi ý dưới ô mã ghi rõ "từ 13 đến 15/MM".
- Mã bì thư dạng EMB… mà không tách được ngày / chi nhánh thì không còn bị từ chối: vẫn điền mã và loại thẻ, báo để người nhận tự nhập ngày phát hành, chi nhánh.

### File
- Sửa: `templates_app/templates/templates_app/reports/mail_envelope_tracking.html`, `templates_app/templates/templates_app/reports/_mail_envelope_huong_dan.html`
- Thêm: `templates_app/middleware.py`, `templates_app/access_log_views.py`, `templates_app/templates/templates_app/access_stats.html`, `templates_app/migrations/0096_menu_access_log.py`, `templates_app/test_access_log.py`
- Sửa: `templates_app/models/system.py`, `templates_app/models/__init__.py`, `templates_app/urls.py`, `templates_app/templates/templates_app/base.html`, `wordgen/settings.py`

## 2026.11.19 — 19/11/2026

### Chỉnh sửa
- **Nhận bì thư – mã có số thứ tự 4 chữ số** (vd. `EMBND041172021302` = Thẻ ghi nợ nội địa, 04/11, CN 7202): trước đây quét được nhưng báo "không phải mã bì thư"; nay nhận đúng. Mã đọc được nhiều cách (có / không có số 0 thừa ở đầu) thì chọn ngày phát hành gần ngày nhận nhất.
- **KH 360 – bảng chi tiết khách hàng:** trên một số máy dùng Google Chrome bản cũ, bảng chi tiết chỉ hiện một khung hẹp giữa màn hình (màn 1280×768…); nay bung đủ rộng như các máy khác.

### File
- Sửa: `templates_app/templates/templates_app/reports/mail_envelope_tracking.html`, `kh360/templates/kh360/_assets.html`

## 2026.11.10 — 10/11/2026

### Chỉnh sửa
- **Nhận bì thư – quét bằng camera:** nút **Bật camera** mở khung camera ngay trên trang và quét liên tục (bật 1 lần, quét lần lượt từng bì thư), thay cho cửa sổ quét QR căn cước. Đọc được **mã vạch** (Code 128) trên bì thư — to và rõ hơn QR nên camera để xa / camera tài liệu (USB Camera) vẫn đọc được — và vẫn đọc QR như trước. Có ô chọn camera khi máy gắn nhiều camera.
- **Nhận bì thư:** ô **Người nhận** mặc định là tài khoản (username) đang đăng nhập; vẫn chọn / sửa sang người khác được.

### File
- Thêm: `templates_app/static/js/zxing.min.js` (thư viện đọc mã vạch ZXing 0.21.3, chạy offline)
- Sửa: `templates_app/report_views.py`, `templates_app/templates/templates_app/reports/mail_envelope_tracking.html`, `templates_app/templates/templates_app/reports/_mail_envelope_huong_dan.html`

## 2026.11.09.3 — 09/11/2026

### Chức năng mới
- **KH 360 – Thống kê sổ tiết kiệm** (Thống kê → tab **Sổ tiết kiệm**): lọc sổ tiết kiệm / tiền gửi có kỳ hạn theo ngày đến hạn (7 ngày tới, 30 ngày tới, tháng này, tháng sau, đã qua hạn, khoảng ngày tự chọn), kỳ hạn (chọn nhiều hoặc từ … tháng trở lên), số tháng đã gửi, số dư sổ, lãi suất, hình thức (trả lãi khi đến hạn / định kỳ / gửi góp), loại và hạng khách hàng, điểm giao dịch, khách đã có / chưa có một dịch vụ. Hiện số sổ, số khách hàng, tổng số dư, lãi suất bình quân; bảng tổng hợp theo kỳ hạn và theo tháng đến hạn; danh sách sổ có số ngày còn lại đến hạn, bấm vào để mở hồ sơ khách hàng; xuất Excel. Có 9 mẫu lọc nhanh (đến hạn trong 7 ngày, đến hạn tháng này mà khách chưa có Agribank Plus…).
- **KH 360 – Thống kê tiền vay** (Thống kê → tab **Tiền vay**): lọc khoản vay theo dư nợ, thời hạn vay (số tháng hoặc nhóm ngắn / trung / dài hạn), số tháng đã vay, ngày giải ngân (7 / 30 ngày qua, tháng này, tháng trước, khoảng ngày), ngày đáo hạn, kỳ trả nợ tiếp theo, nhóm nợ, cho vay / thấu chi, loại vay, mục đích, cán bộ tín dụng, lãi suất, tình trạng (còn dư nợ / đã tất toán), loại và hạng khách hàng, khách đã có / chưa có một dịch vụ. Hiện số món, số khách, tổng dư nợ, lãi suất bình quân, nợ xấu; bảng theo nhóm nợ, theo thời hạn, theo cán bộ tín dụng; danh sách khoản vay (số ngày còn đến đáo hạn, kỳ trả tiếp), bấm vào để mở hồ sơ khách hàng; xuất Excel. 11 mẫu lọc nhanh (giải ngân 30 ngày qua mà khách chưa có Agribank Plus, kỳ trả nợ trong 7 ngày tới, nợ xấu…).
- **KH 360 – Quản lý mẫu nhanh** (cả 3 tab Thống kê): chọn điều kiện rồi bấm **Lưu thành mẫu** để tạo mẫu mới; bấm một mẫu, chỉnh điều kiện rồi bấm **Lưu đè mẫu** để sửa điều kiện; nút **Quản lý mẫu** để đổi tên, đổi thứ tự, xoá, hoặc **Khôi phục mẫu mặc định** (chỉ thêm lại mẫu mặc định đã xoá, mẫu tự tạo vẫn giữ). Mẫu dùng chung cho mọi người xem được Thống kê; người chỉ được Tra cứu thì không sửa được.

### Chỉnh sửa
- **KH 360 – Thống kê theo khách hàng:** tách số dư thành **Tổng số dư tiền gửi** (TK thanh toán + tiết kiệm), **Số dư không kỳ hạn (TK thanh toán)** và **Số dư tiết kiệm / có kỳ hạn** (cộng các sổ) — mỗi loại lọc được từ … đến … ("đến 0" = chưa có sổ tiết kiệm). Bảng kết quả, ô tóm tắt và file Excel có thêm 2 cột tương ứng. Mẫu nhanh mới: TK thanh toán ≥ 50 triệu, chưa có sổ tiết kiệm. Lưu ý: tab này tính theo **khách hàng** (cộng mọi tài khoản của khách), còn tab Sổ tiết kiệm tính theo **từng sổ**, nên số lượng hai bên khác nhau là bình thường.
- **KH 360 – Tổng số dư tiền gửi:** không còn cộng số dư âm của tài khoản thấu chi (211108) vào tổng số dư tiền gửi (khoản thấu chi đã tính ở dư nợ). Tổng số dư của khách có thấu chi và của toàn chi nhánh trước đây bị thấp hơn thực tế; cần **cập nhật lại file DP01** để số liệu đúng. Hồ sơ khách hàng ghi nhãn **Thấu chi** cho các tài khoản này và hiện hình thức gửi của sổ.
- **Quản lý nhân viên:** file **Export Excel** import lại được ngay, không cần sửa tiêu đề hay thêm bớt cột (trước đây báo "Thiếu Username hoặc Mã nhân viên"). Chi nhánh, Phòng ban, Chức vụ, Nghiệp vụ ghi bằng tên (vd. "Phòng Kế toán & Ngân quỹ") hay bằng mã (KE_TOAN) đều nhận; giá trị không có trong danh sách thì báo cảnh báo và giữ giá trị cũ. Dòng trống được bỏ qua.
- Đồng bộ **Người sử dụng** và **Nhân viên**: sửa họ tên nhân viên thì họ tên tài khoản đổi theo; trang sửa Người sử dụng (Admin) hiện luôn hồ sơ nhân viên (chi nhánh, phòng ban, chức vụ, nghiệp vụ…).

### Lưu ý
- Có migration `kh360/0003_hinh_thuc_tien_gui` (thêm cột hình thức tiền gửi). Sau khi cập nhật, nạp lại DP01 để có hình thức gửi và tổng số dư đúng.
- Có migration `kh360/0004_so_du_tach_thoi_han_vay`: thêm số dư không kỳ hạn / có kỳ hạn của khách hàng và thời hạn vay; tự tính từ dữ liệu đã nạp nên không bắt buộc nạp lại file cho phần này.
- Có migration `kh360/0005_mau_thong_ke`: tạo bảng mẫu nhanh và nạp sẵn 29 mẫu mặc định (9 theo khách hàng, 9 sổ tiết kiệm, 11 tiền vay).

### File
- Thêm: `kh360/migrations/0003_hinh_thuc_tien_gui.py`, `kh360/migrations/0004_so_du_tach_thoi_han_vay.py`, `kh360/templates/kh360/thong_ke_so.html`, `kh360/templates/kh360/thong_ke_vay.html`, `kh360/templates/kh360/_thong_ke_nav.html`, `kh360/templates/kh360/_loc_chu.html`, `kh360/templates/kh360/_phan_trang.html`, `kh360/migrations/0005_mau_thong_ke.py`, `kh360/mau_mac_dinh.py`, `kh360/templates/kh360/_mau_nhanh.html`
- Sửa: `kh360/models.py`, `kh360/parsers.py`, `kh360/importer.py`, `kh360/views.py`, `kh360/urls.py`, `kh360/tests.py`, `kh360/templates/kh360/_header.html`, `kh360/templates/kh360/_ho_so.html`, `kh360/templates/kh360/thong_ke.html`, `kh360/templates/kh360/_bang_kh.html`

## 2026.11.09.2 — 09/11/2026

### Chức năng mới
- **Nhận bì thư**: quét QR trên bì thư (webcam, máy quét cầm tay hoặc dán chuỗi) để tự điền mã bì thư, loại thẻ (Visa / Ghi nợ nội địa / Phát hành lại khác CN / Smartform / Emobile), ngày phát hành và chi nhánh gốc. Báo cáo bì thư có thêm 3 cột này.
- Nút **Hướng dẫn** (biểu tượng ?) trên các trang **Khách hàng 360** và **Nhận bì thư / Báo cáo bì thư**: mở cửa sổ hướng dẫn sử dụng. Ở KH 360, phần Thống kê / Biến động / Cập nhật dữ liệu chỉ hiện với người có quyền dùng các chức năng đó.

### Chỉnh sửa
- Trang Nhận bì thư / Báo cáo bì thư bị lỗi trên máy thiếu bảng dữ liệu: tự tạo lại bảng khi cập nhật.
- Lưu xong giữ nguyên ngày nhận và người nhận để nhận tiếp bì thư sau; báo rõ khi bì thư đã được nhận trước đó.

### Lưu ý
- Có migration mới (0094, 0095): cần chạy cập nhật đầy đủ (migrate).

## 2026.11.09 — 09/11/2026

### Chức năng mới
- **Khách hàng 360** (menu **KH 360**, mọi người dùng): tra cứu một khách hàng theo mã KH, tên (gõ không dấu cũng được), CCCD, số điện thoại hoặc số tài khoản. Hồ sơ gồm: thông tin cá nhân, các sản phẩm dịch vụ đã có / chưa có (TKTT, TK số đẹp, thẻ, Agribank Plus, OTT, SMS…), tài khoản tiền gửi, khoản vay (dư nợ, nhóm nợ, kỳ trả tiếp, cán bộ tín dụng), doanh số Loa Thần tài theo từng kỳ, QR code, Ebanking tổ chức và lịch sử biến động của khách hàng.
- **Cập nhật dữ liệu KH 360:** nạp file **CN05** và **DP01** (bắt buộc), kèm **LN01**, **Thống kê doanh số Loa**, **Tổng hợp QR**, **Quản trị khách hàng tổ chức** (không bắt buộc). Có thể cập nhật bất cứ lúc nào. Nhật ký ghi "Đã cập nhật vào ngày … – dữ liệu ngày …". File nào không chọn thì giữ nguyên dữ liệu lần trước.
- **Tra cứu KH 360:** danh sách kết quả 10 dòng mỗi trang, bấm tiêu đề cột để sắp xếp (mã KH, tên, loại, hạng, số dư, dư nợ, điểm GD). Bấm **Xem** (hoặc bấm vào dòng) để mở hồ sơ thành bảng nổi, nền phía sau làm mờ. Hồ sơ chia tab: Hồ sơ 360°, Tiền gửi, Khoản vay, Dịch vụ, Loa & QR, Biến động.
- **Phân hạng khách hàng (BC06 / MSPL09):** nạp thêm file BC06 (không bắt buộc). Hạng (Platinum VIP, Gold VIP, Thân thiết…) hiện cạnh tên khách hàng, kèm điểm xếp hạng chi nhánh, lợi ích mang lại, số dư bình quân tiền gửi có kỳ hạn, tiền gửi thanh toán và tiền vay.
- **Ghi chú khách hàng:** cán bộ ghi chú ngay trong hồ sơ (nhu cầu, lịch hẹn…). Ghi chú lưu tên người sửa và thời gian, không bị mất khi cập nhật lại dữ liệu.
- **Thống kê KH 360:** lọc khách hàng theo tổng số dư tiền gửi (từ … đến …), đang vay / không vay, cá nhân / tổ chức, hạng BC06, điểm giao dịch, tuổi, có / chưa có từng dịch vụ (kết hợp nhiều điều kiện, ví dụ vừa có OTT vừa có SMS Banking), Loa, QR, Ebanking tổ chức. Có 8 mẫu lọc nhanh (tiền gửi ≥ 1 tỷ chưa có Agribank Plus, đang vay chưa có Agribank Plus…). Hiện số khách hàng, tổng số dư, tổng dư nợ; xuất Excel toàn bộ kết quả.
- **Phân quyền KH 360:** Admin dùng toàn bộ (gồm Cập nhật dữ liệu). Ban Giám đốc (Giám đốc, Phó Giám đốc, phòng Ban Giám đốc), Giám đốc / Phó Giám đốc Phòng giao dịch, Trưởng phòng, Phó phòng, Hậu kiểm viên được Tra cứu, Thống kê, Biến động.
- **Giao diện KH 360 theo kích thước màn hình:** màn rộng (1920×1080) hiện đủ cột; màn 1600×900 hoặc màn phóng to 125% ẩn bớt cột Điểm GD; màn đứng và màn nhỏ chỉ giữ Tên, Hạng, Số dư (mã KH hiện dưới tên). Bảng hồ sơ nổi cuộn được trên màn thấp, chiếm toàn màn hình trên màn nhỏ; tab hồ sơ cuộn ngang. Các chức vụ còn lại chỉ được Tra cứu.
- **Biến động KH 360:** sau mỗi lần cập nhật, liệt kê những gì mới và những gì mất so với lần trước: KH mới / mất, TK mở mới / đóng, vay mới giải ngân / tất toán, đăng ký / hủy dịch vụ, Loa mới / mất, QR mới / mất, Ebanking tổ chức mới / mất. Lọc theo kỳ và loại, xuất Excel.

### Chỉnh sửa
- **Thanh menu:** khi có nhiều mục (tài khoản Admin, tên đăng nhập dài), menu tự xuống dòng thay vì tràn ngang làm trang bị cuộn ngang và trắng nền bên phải. Mục **Khách hàng** thành menu thả xuống: Danh sách khách hàng, Khách hàng 360.

### Lưu ý
- Lần đầu nạp mỗi loại file chỉ làm **mốc**, chưa tính biến động. Biến động có từ lần nạp thứ hai.
- File ZIP tải về từ IPCAS có mật khẩu, nên phải giải nén rồi chọn file **.csv** bên trong.
- Ebanking tổ chức được ghép với khách hàng theo **tên** (file không có mã KH). Tổ chức nào không ghép được sẽ hiện ở trang Cập nhật để nhập mã KH một lần; các lần sau hệ thống tự nhớ.
- Có migration `kh360/0001_initial`, `kh360/0002_xep_hang_ghi_chu` (tạo bảng mới, không sửa bảng cũ).

### File
- Thêm: `kh360/` (models, parsers, importer, views, urls, templates, templatetags, tests, `migrations/0001_initial.py`, `migrations/0002_xep_hang_ghi_chu.py`)
- Sửa: `wordgen/settings.py`, `wordgen/urls.py`, `templates_app/templates/templates_app/base.html`

## 2026.11.05.3 — 05/11/2026

### Chức năng mới
- **Đăng ký Loa Thần tài:** nút mới trên trang Đăng ký QR / Loa, nhập Số tài khoản, Họ tên khách hàng, Địa chỉ, Số điện thoại. Sửa, xóa, đánh dấu đã in, tải danh sách (Admin) làm giống bảng QR.
- **Đăng ký bảng QR / Loa Thần tài — ô Đã in:** Admin tích ô "Đã in" sau khi in; tên người đánh dấu và thời gian hiện ở cột Đã in. Cán bộ đăng ký thấy ô này nhưng không tích được. Có thể lọc theo Đã in / Chưa in.

### Chỉnh sửa
- **Đổi tên thành Đăng ký bảng QR / Loa Thần tài; Dashboard QR thành Dashboard QR / Loa Thần tài:** Dashboard thống kê riêng bảng QR và Loa theo ngày, cán bộ, phòng giao dịch. Danh sách có thêm bộ lọc Loại và bộ đếm Loa.
- **Bộ đếm và Dashboard QR / Loa:** đếm số đã đăng ký (gồm cả chưa in) trong tháng và trong năm; Dashboard có thêm biểu đồ 12 tháng trong năm. Biểu đồ theo ngày tính đúng theo giờ Việt Nam.
- **Đăng ký bảng QR:**
  - Admin xem được toàn bộ đăng ký của tất cả các phòng ngay trên trang Đăng ký QR.
  - Bản ghi đã in thì cán bộ không sửa, xóa được nữa (Admin vẫn làm được).
  - File danh sách QR của Admin có thêm cột Trạng thái (Đã in / Chưa in); hướng dẫn sử dụng có thêm mục mới.

### Lưu ý
- Có migration `0091`, `0092`, `0093`: thêm loại đăng ký, địa chỉ, số điện thoại và ô Đã in. Các đăng ký cũ đều là loại Bảng QR, chưa in.

### File
- Thêm: `templates_app/migrations/0091_qr_trang_thai_in.py`, `templates_app/migrations/0092_qr_loa_than_tai.py`, `templates_app/migrations/0093_qr_da_in.py`, `templates_app/test_qr_registration.py`
- Sửa: `templates_app/models/registration.py`, `templates_app/qr_reg_views.py`, `templates_app/urls.py`, `templates_app/templates/templates_app/qr/registration_list.html`, `templates_app/templates/templates_app/qr/dashboard.html`, `templates_app/templates/templates_app/qr/_nav.html`, `templates_app/templates/templates_app/base.html`

## 2026.11.05 — 05/11/2026

### Chức năng mới
- **Bảng LED tỷ giá** (menu Tiện ích, cần quyền `led_board | Tỷ giá | Can change`): nhập tỷ giá mua tiền mặt, mua/bán chuyển khoản, xem lịch sử sửa tỷ giá, nhập và hiện bảng lãi suất của sản phẩm tiết kiệm đã chọn, dòng chữ chạy, ảnh trình chiếu có ngày hiệu lực và số giây riêng, xem trước khung cắt ảnh, nhắc khi chưa nhập tỷ giá, hẹn giờ tắt PC LED. PC nối bảng LED mở trang `/led/`, không cần đăng nhập, tự cập nhật sau tối đa 5 phút.

### Chỉnh sửa
- **Tạo bìa chứng từ:** nhãn QR ở trang 2 chuyển xuống giữa trang.

### File
- Thêm: `led_board/`, `scripts/led/mo_bang_led.bat`
- Sửa: `templates_app/bia_chung_tu_views.py`, `templates_app/test_bia_chung_tu.py`, `templates_app/templates/templates_app/base.html`, `wordgen/settings.py`, `wordgen/urls.py`

## 2026.11.03.2 — 03/11/2026

### Chức năng mới
- **Ghi chú cập nhật** (menu Tiện ích, giữa Cấu hình hệ thống và Quản trị; mọi người dùng đều xem được): xem các bản cập nhật đã cài, mỗi bản ghi file nào thay đổi và chức năng nào được thêm hoặc sửa. Bản máy đang chạy được đánh dấu.

### Chỉnh sửa
- Gói cập nhật tự ghi số phiên bản và ngày vào mục ghi chú của bản đó.

### File
- Thêm: `docs/GHI_CHU_CAP_NHAT.md`, `templates_app/changelog_views.py`, `templates_app/templates/templates_app/ghi_chu_cap_nhat.html`, `templates_app/test_changelog.py`
- Sửa: `templates_app/urls.py`, `templates_app/templates/templates_app/base.html`, `scripts/release/build_update.py`

## 2026.11.03 — 03/11/2026

### Chức năng mới
- **Báo cáo Lãi dự thu trên 6 tháng (GLST80)**, nằm cùng trang với Báo cáo Lãi tồn đọng: lấy các LDS của kỳ hiện tại, so với dư nợ kỳ trước, xuất theo mẫu Excel mới.

### Chỉnh sửa
- **Báo cáo Lãi tồn đọng (GLST07):** phải chọn ngày của 2 kỳ (mặc định cuối tháng trước và cuối tháng trước nữa); khách hàng doanh nghiệp xếp lên trước; cập nhật mẫu Excel.
- **Tạo bìa chứng từ:**
  - Tập trong mã QR và dòng "Tập" trên nhãn đếm riêng từng GDV (GDV có 1 tập là 1/1). "Số tập chứng từ trong ngày" vẫn là tổng của cả phòng.
  - Cập nhật hướng dẫn (.md và .docx).

### File
- Thêm: `packages/mau_lai_du_thu_6_thang.xlsx`
- Sửa: `packages/mau_lai_tondong.xlsx`, `templates_app/report_views.py`, `templates_app/urls.py`, `templates_app/templates/templates_app/base.html`, `templates_app/templates/templates_app/reports/lai_ton_dong.html`, `templates_app/templates/templates_app/reports/report_hub.html`, `templates_app/bia_chung_tu_views.py`, `templates_app/test_bia_chung_tu.py`, `docs/HUONG_DAN_TAO_BIA_CHUNG_TU.md`, `docs/HUONG_DAN_TAO_BIA_CHUNG_TU.docx`

## 2026.10.30 — 30/10/2026

### Chỉnh sửa
- **Theo dõi khoá học (Dashboard e-learning):** sửa lỗi bấm mở khoá học hoặc tích hoàn thành không có tác dụng khi mã khoá học/học viên từ 1000 trở lên (mã bị hiển thị thành "1.000").

### File
- Sửa: `templates_app/templates/templates_app/course_dashboard.html`

## 2026.10.29 — 29/10/2026

### Chỉnh sửa
- Sắp xếp lại mã nguồn: tách các file lớn `views.py`, `models.py`, `report_views.py` thành nhiều file theo từng nhóm chức năng (ATM, sao kê, khách hàng, nhân viên, e-learning, báo cáo…). **Không thay đổi chức năng.**
- Dọn tài liệu cũ, gộp hướng dẫn cài đặt vào `INSTALL_LAN.md`, viết lại `docs/README.md`.

### File
- 82 file: thêm 30, sửa 15, xoá 31, đổi chỗ 6.
- Thêm: `templates_app/models/` (14 file), các file `*_views.py` mới (`atm_views.py`, `bank_statement_views.py`, `customer_views.py`, `employee_views.py`, `elearning_views.py`, `report_*_views.py`, …)
- Sửa: `templates_app/views.py`, `templates_app/report_views.py`, `templates_app/urls.py`, `templates_app/admin.py`, `INSTALL_LAN.md`, `docs/README.md`, …
- Xoá: `templates_app/models.py` (đã tách vào thư mục `models/`), các tài liệu cũ ở thư mục gốc và `docs/`
- Đổi chỗ: các script kiểm tra cũ chuyển vào `scripts/`

## 2026.10.28.4 — 28/10/2026

### Chức năng mới
- **Đăng ký bảng QR:** nút **Hướng dẫn** (xem trên màn hình hoặc tải file Word).
- **Quản lý ATM:** nút **Hướng dẫn sử dụng** (tải file Word).
- **Phân tích sao kê:** nút **Hướng dẫn** (tải file Word).

### File
- Thêm: `docs/HUONG_DAN_PHAN_TICH_SAO_KE.md`, `docs/HUONG_DAN_PHAN_TICH_SAO_KE.docx`
- Sửa: `templates_app/qr_reg_views.py`, `templates_app/views.py`, `templates_app/urls.py`, `templates_app/templates/templates_app/atm/dashboard.html`, `templates_app/templates/templates_app/bank_statement_result.html`, `templates_app/templates/templates_app/bank_statement_upload.html`, `templates_app/templates/templates_app/qr/_nav.html`, `templates_app/test_bank_statement.py`

## 2026.10.28.3 — 28/10/2026

### Chỉnh sửa
- **Tạo bìa chứng từ:** trang bìa luôn ghi "CHI NHÁNH GIÁ RAI BẠC LIÊU"; dòng dưới theo đơn vị: Hội sở là PHÒNG KẾ TOÁN VÀ NGÂN QUỸ, Láng Tròn là PHÒNG GIAO DỊCH LÁNG TRÒN, Phường 1 là PHÒNG GIAO DỊCH PHƯỜNG 1.

### File
- Sửa: `templates_app/bia_chung_tu_views.py`, `templates_app/test_bia_chung_tu.py`

## 2026.10.28.2 — 28/10/2026

### Chức năng mới
- **Tạo bìa chứng từ:** nút **Tải hướng dẫn** (file Word).

### Chỉnh sửa
- **Tạo bìa chứng từ:** trên nhãn QR, "Người hậu kiểm chứng từ" lấy theo người có nghiệp vụ **Hậu kiểm viên** (dùng chung Hội sở và 2 PGD, không ai giữ vai trò này thì in dòng chấm); "Người đóng chứng từ" là GDV của tập đó.

### File
- Thêm: `docs/HUONG_DAN_TAO_BIA_CHUNG_TU.md`, `docs/HUONG_DAN_TAO_BIA_CHUNG_TU.docx`
- Sửa: `templates_app/bia_chung_tu_views.py`, `templates_app/urls.py`, `templates_app/templates/templates_app/bia_chung_tu/_nav.html`, `templates_app/test_bia_chung_tu.py`

## 2026.10.28 — 28/10/2026

### Chỉnh sửa
- **Tạo bìa chứng từ:** số hồ sơ PGD có hậu tố riêng (`7202LT-2026.NNNN`, `7202P1-2026.NNNN`); nhãn QR điền sẵn người hậu kiểm và người đóng chứng từ (là Trưởng/Phó phòng in bìa).
- **Đăng ký bảng QR:** thêm bộ đếm số QR đã phát hành trong tháng và tổng số QR toàn bộ.
- **Phiếu chênh lệch ATM:** Số thẻ, Số trace, ID giao dịch không còn bắt buộc; sửa lỗi phiếu nhiều giao dịch in nhầm tổng tiền ở dòng "KH: …" của giao dịch đầu tiên.

### Lưu ý
- Có thay đổi cơ sở dữ liệu (migration 0090), gói cập nhật tự chạy.

### File
- Thêm: `templates_app/migrations/0090_alter_atmdiscrepancy_card_number_and_more.py`
- Sửa: `templates_app/models.py`, `templates_app/views.py`, `templates_app/qr_reg_views.py`, `templates_app/bia_chung_tu_views.py`, `templates_app/templates/templates_app/qr/registration_list.html`, `templates_app/templates/templates_app/bia_chung_tu/cap_so.html`, `templates_app/test_bia_chung_tu.py`

## 2026.10.27.3 — 27/10/2026

### Chỉnh sửa
- **Tạo bìa chứng từ:** thêm "Số tờ của tập chứng từ" (in ở nhãn QR, để trống thì in "(…. tờ)"); file import có thêm cột **User** (GDV) và **Số tờ của tập chứng từ**; import lại cùng file thì cập nhật bìa đã có.
- **Trang chủ:** bỏ thẻ cảnh báo CCCD khách hàng sắp hết hạn trong mục "Cần chú ý".

### Lưu ý
- Có thay đổi cơ sở dữ liệu (migration 0089), gói cập nhật tự chạy.

### File
- Thêm: `templates_app/migrations/0089_bia_so_to_tap.py`
- Sửa: `templates_app/models.py`, `templates_app/views.py`, `templates_app/bia_chung_tu_views.py`, `templates_app/templates/templates_app/news_feed.html`, `templates_app/templates/templates_app/bia_chung_tu/edit.html`, `templates_app/templates/templates_app/bia_chung_tu/import.html`, `templates_app/templates/templates_app/bia_chung_tu/list.html`, `templates_app/test_bia_chung_tu.py`

## 2026.10.27.2 — 27/10/2026

### Chỉnh sửa
- **Tạo bìa chứng từ:** cột **Thứ tự in** ở màn hình Cấp số theo ngày, tự nhớ cho lần sau; ô Số bắt đầu để trống kèm nút "Dùng số gợi ý".
- **Trang chủ:** bỏ dòng đếm CCCD đã hết hạn.

### Lưu ý
- Có thay đổi cơ sở dữ liệu (migration 0088), gói cập nhật tự chạy.

### File
- Thêm: `templates_app/migrations/0088_bia_thu_tu_in.py`
- Sửa: `templates_app/models.py`, `templates_app/views.py`, `templates_app/bia_chung_tu_views.py`, `templates_app/templates/templates_app/bia_chung_tu/cap_so.html`, `templates_app/templates/templates_app/news_feed.html`, `templates_app/test_bia_chung_tu.py`

## 2026.10.27 — 27/10/2026

### Chức năng mới
- **Tạo bìa chứng từ** (menu Kế toán Ngân quỹ): cấp số hồ sơ theo ngày cho các GDV, import bìa cũ từ Excel, sửa/xoá, in PDF bìa M01/LHS kèm nhãn mã QR. Dành cho Trưởng/Phó phòng Kế toán.
- **Tìm chức năng** (biểu tượng kính lúp trên thanh menu hoặc Ctrl+K): gõ tên để mở nhanh chức năng.
- **Trang chủ:** mục "Cần chú ý" (công việc quá hạn/sắp đến hạn, hồ sơ HĐV chờ duyệt…).
- **Đăng ký bảng QR:** Admin tải được danh sách QR của tất cả cán bộ ra Excel.
- Ghi nhật ký hệ thống vào thư mục `logs/` (phục vụ tra lỗi).

### Lưu ý
- Có thay đổi cơ sở dữ liệu (migration 0087), gói cập nhật tự chạy.

### File
- Thêm: `templates_app/bia_chung_tu_views.py`, `templates_app/migrations/0087_bia_chung_tu.py`, `templates_app/templates/templates_app/bia_chung_tu/` (5 file), `templates_app/test_bia_chung_tu.py`
- Sửa: `.gitignore`, `scripts/release/build_update.py`, `templates_app/models.py`, `templates_app/views.py`, `templates_app/urls.py`, `templates_app/qr_reg_views.py`, `templates_app/td_views.py`, `templates_app/templates/templates_app/base.html`, `templates_app/templates/templates_app/news_feed.html`, `templates_app/templates/templates_app/qr/registration_list.html`, `wordgen/settings.py`
- Xoá: `templates_app/templates/templates_app/test_address_selector.html`

## 2026.10.25 — 25/10/2026

### Chỉnh sửa
- **Phân tích sao kê:** nhận đúng mã và tên ngân hàng chuyển trong file FXIR64; giao dịch chuyển tiền ra TK Agribank khác được ghi là "Chuyển khoản nội bộ Agribank" kèm số TK nhận.

### File
- Sửa: `templates_app/bank_statement_enricher.py`, `templates_app/bank_statement_parser.py`, `templates_app/test_bank_statement.py`

## 2026.10.23.2 — 23/10/2026

### Chức năng mới
- **Phân tích sao kê:** nhận thêm file FX (FXIR64 chiều đến, FXOR88 chiều đi) để bổ sung tên, số TK, ngân hàng đối tác; tra tên ngân hàng theo bảng mã CITAD; nhận diện giao dịch nộp thuế điện tử và phí kèm theo.

### File
- Thêm: `templates_app/data/citad_codes.json`
- Sửa: `templates_app/bank_statement_enricher.py`, `templates_app/bank_statement_parser.py`, `templates_app/views.py`, `templates_app/templates/templates_app/bank_statement_upload.html`, `templates_app/test_bank_statement.py`

## 2026.10.23 — 23/10/2026

### Chỉnh sửa
- **Báo cáo Phát hành thẻ:** chọn theo **tháng** thay cho quý.
- **Chụp chữ ký khách hàng:** khung chữ ký kéo di chuyển và co giãn được (thanh trượt hoặc lăn chuột), máy nhớ cỡ khung cho lần sau.

### File
- Sửa: `templates_app/report_views.py`, `templates_app/urls.py`, `templates_app/static/js/signature_capture.js`, `templates_app/templates/templates_app/customer_list.html`, `templates_app/templates/templates_app/reports/phat_hanh_the.html`

## 2026.10.22.2 — 22/10/2026

### Chỉnh sửa
- **Ngân hàng câu hỏi trắc nghiệm:** sửa lỗi cập nhật dừng giữa chừng khi một câu hỏi bị import 2 lần vào cùng một đề.

### File
- Sửa: `quiz/migrations/0003_question_bank_m2m.py`

## 2026.10.22 — 22/10/2026

### Chức năng mới
- Bản đầu tiên cập nhật bằng USB: chép thư mục cập nhật vào máy, chạy `cap_nhat.bat` (tự sao lưu dữ liệu trước khi cập nhật); `khoi_phuc.bat` để quay lại bản trước. Số phiên bản hiện ở chân trang.

### File
- Gói đầy đủ: toàn bộ mã nguồn.
