# Dữ liệu từ điển chính tả lấy từ VBTM

Nguồn: phần mềm **VBTM – Chuẩn Hóa Văn Bản Tiếng Việt** phiên bản 2.3.7, tác giả Văn Vũ Thiên (moniter.io.vn),
thư mục `SpellCheck\Data` của bộ cài. Người dùng MauBieu7202 đã xin phép tác giả để sử dụng dữ liệu
(ghi nhận ngày 30/11/2026) — lưu giữ văn bản/tin nhắn đồng ý của tác giả cùng hồ sơ dự án.

Chỉ dùng DỮ LIỆU (danh sách từ, cặp lỗi). Không dùng mã nguồn và mô hình AI của VBTM
(mô hình ProtonX có giấy phép phi thương mại riêng của ProtonX).

| File | Dùng ở đâu |
|---|---|
| `typo_map.json` | Migration 0105 → cặp lỗi trong bảng LoiChinhTa (bỏ nhóm `tone_placement`) |
| `confusable_phrases.json` | Migration 0105 → cặp lỗi; `severity=error` tích sẵn, `warning` không tích sẵn |
| `vi_proper_names.dic`, `vi_abbreviations.dic`, `vi_foreign_terms.dic` | Migration 0105 → từ đúng (AI không sửa) |
| `vi_core.dic` | `templates_app/am_tiet.py` — danh sách âm tiết hợp lệ để lọc câu nghi sai trước khi gọi AI |
| `vi_vbtm.dic`, `bigram_frequency.json` (+ `vi_proper_names.dic`) | `templates_app/am_tiet.py` — từ ghép/cụm từ có nghĩa: kiểm tra từ AI sửa có ghép được với từ liền trước/sau không |
