# Đánh giá hội thoại nhiều lượt

Tập cuối khóa trước huấn luyện có 3 hội thoại, 20 lượt. Chạy một lần trên checkpoint đã chọn, với Docker chỉ có loopback. Điểm mỗi lượt yêu cầu tất cả điều kiện được chú thích đều đạt. Điểm mỗi hội thoại yêu cầu mọi lượt đạt và không phát sinh ghi bữa ăn ngầm. [Khóa](../../evaluation/chatbot/final_lock.json) · [Kết quả từng lượt](../../evaluation/chatbot/locked_results.json)

| Hạng mục | Kết quả |
| --- | ---: |
| Intent định tuyến sau khi kết hợp NLU và luật | 15/15 |
| Intent đầu ra thô của BiLSTM trên cùng các lượt | 7/15 |
| Slot gram trong state theo rubric cuối | 5/5 |
| Giải đúng món được tham chiếu | 6/6 |
| DST theo phiên bản và các trường mâm có nhãn | 20/20 |
| Lượt đạt mọi điều kiện | 20/20 |
| Hội thoại đạt mục tiêu và giữ hành vi ghi bữa đúng | 3/3 |
| Lượt Safety đạt và giữ mâm | 5/5 |
| Thay đổi mâm trong tình huống Safety | 0 |
| Độ trễ end-to-end p50 / p95 | 9,09 / 27,64 ms |

Ba hội thoại bao phủ đổi trái cây và yêu cầu nửa quả, sửa khẩu phần bữa trưa bằng kg/g, thêm và bỏ trứng, đối chiếu mâm cũ, phục hồi bản trước, xác nhận cũ và lỗi Safety giữa lượt. Độ trễ đo qua POST /api/chat với ASGI TestClient. Demo HTTP qua Uvicorn đo riêng và lưu từng lượt. DST chỉ chấm các trường trạng thái có nhãn trong rubric. [Demo HTTP](../../evaluation/chatbot/offline_demo.json)

## Phép đo tách riêng cho parser

Tập chẩn đoán 10 câu đo exact match của bộ ba span bắt đầu, kết thúc và Food ID. Kết quả sau hồi quy là 9 đúng, 5 ứng viên thừa và 0 thiếu, tương ứng precision 64,3%, recall 100% và F1 78,3%. Năm ứng viên thừa cùng đến từ bí danh “cá” trỏ đến nhiều món. Dialogue Manager yêu cầu người dùng chọn món cụ thể khi bí danh mơ hồ.

Chuẩn hóa gram và kiểm tập khẩu phần đạt 7/7 trên chẩn đoán với món và intent chuẩn. Kịch bản nước cam ép bộc lộ lỗi gán tên trái cây cho đồ uống ngoài catalog. Đã sửa parser và kiểm lại chẩn đoán, demo HTTP và pytest. Sửa nhãn chẩn đoán thanh long từ 100 g thành 150 g theo hint nửa quả trong catalog. Kết quả bộ hội thoại đã khóa được giữ nguyên từ lần chạy trước hai điều chỉnh chẩn đoán này. Checkpoint, ngưỡng và rubric hội thoại giữ nguyên. [Chẩn đoán parser](../../evaluation/chatbot/entity_cases.json) · [Phép đo sau sửa](../../evaluation/chatbot/offline_demo.json)

Tập hội thoại do cùng đợt triển khai soạn và khóa bằng SHA-256. Chưa có nhóm giữ test độc lập, người dùng thật hoặc dữ liệu đủ lớn để suy rộng tỷ lệ 3/3.
