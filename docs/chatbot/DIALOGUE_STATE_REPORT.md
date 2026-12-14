# Trạng thái hội thoại và mâm

Bảng `chat_conversations` lưu ID phiên sinh phía server, chủ sở hữu, thời hạn, revision giao dịch và state JSON. State giữ ID báo cáo gốc, phương án hiện tại, mâm ban đầu, tối đa 24 snapshot liền trước, món đang tham chiếu, thao tác đang chờ, số phiên bản chờ xác nhận và phiên bản đã chốt. Mỗi mâm chứa ID món, gram, dinh dưỡng, dự báo và bằng chứng.

- Phiên cá nhân yêu cầu cùng chủ sở hữu đã xác minh Bearer. Phiên khách có mã ngẫu nhiên 128 bit, dùng để tra kiến thức chung. API lấy báo cáo và phương án từ SQLite. Chế độ offline bỏ qua lịch sử do client gửi khi định tuyến và xác thực.
- Plan version tăng khi mở hoặc tạo mâm, sửa món hoặc khẩu phần, và khi phục hồi. SQLite kiểm revision trước khi ghi state. Khi có hai cập nhật đồng thời, một yêu cầu nhận xung đột. Phiên được gia hạn 24 giờ sau mỗi cập nhật state.
- Đổi món kiểm cùng nhóm. Khối lượng tuyệt đối và tương đối kiểm theo từng món. Trứng gà luộc có hint 50 g/quả và hỗ trợ mức 50 g. Chuối có hint 100 g/quả và catalog chỉ cho 100 g, nên yêu cầu nửa quả dẫn đến hỏi lại. Hint theo ml cần thông tin quy đổi riêng.
- So sánh và dự báo xem trước dùng đúng bản đang được nhắc. Dự báo hỏi lại trên mâm vừa chỉnh dùng snapshot hiện tại. Khi Planner, Predictor hoặc Safety lỗi trước bước ghi, phiên giữ mâm hợp lệ gần nhất.
- Xác nhận lựa chọn yêu cầu đúng phiên bản và kiểm tra lại. Ghi bữa ăn cần yêu cầu riêng cho đúng bản đã chốt. SQLite kiểm revision trong thao tác ghi và giữ một bản ghi bữa ăn cho mỗi báo cáo gốc. Mâm đã chỉnh đi theo luồng nhập món thực tế OTHER.

Đã kiểm hai người dùng, hai phiên, truy cập báo cáo trái quyền, lịch sử client giả, xác nhận cũ, ghi lặp, SQLite compare-and-swap và lỗi bộ dự báo. [Kiểm thử](../../tests/test_chatbot_offline.py)
