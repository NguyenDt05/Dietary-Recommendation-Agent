# Kế hoạch tự huấn luyện và đánh giá offline

Đầu ra nghiên cứu là bộ phân loại 15 intent huấn luyện cục bộ, đi cùng parser slot, Dialogue State Tracking và các agent hiện tại. Tách ba phần khi đo lỗi. Bộ dự báo glucose tiếp tục dùng Bayesian M0 làm baseline với tùy chọn M1 hiện có của dự án. Ba mô hình trong bảng chỉ dùng cho chatbot NLU.

| Phương án | Thiết kế thí nghiệm | Ưu điểm | Hạn chế |
| --- | --- | --- | --- |
| TF-IDF + Logistic Regression | scikit-learn. Ghép n-gram ký tự 2–5 và từ 1–2. Thử `C` ở 0.1, 1, 10, cân bằng lớp và chuẩn hóa nhất quán | Dễ tái lập, nhanh trên CPU, tạo baseline mạnh khi dữ liệu ít, n-gram ký tự hỗ trợ chính tả không dấu | Khó hiểu tham chiếu và trình tự, cần feature ngữ cảnh hoặc luật DST |
| TF-IDF + MLP PyTorch | Dùng vectorizer như baseline. Một tầng 128 hoặc 256 nút, ReLU, dropout, cross-entropy và AdamW. Chặn kích thước vocab và chuyển sparse sang dense từng batch | Đo được lợi ích của tương tác phi tuyến với cùng đặc trưng. Chạy offline với checkpoint nhỏ nếu giới hạn vocab | Dễ quá khớp khi lớp hiếm, chi phí bộ nhớ dense, vẫn thiếu trình tự |
| Embedding + BiLSTM | Embedding PyTorch học từ Train, thử embedding 100/200 chiều, BiLSTM một tầng 64/128 hidden mỗi chiều, padding/mask, pooling và head phân loại. Giữ token `<unk>` và format ngữ cảnh dùng chung | Có thứ tự từ, hỗ trợ phân biệt cấu trúc phủ định và tín hiệu tăng/giảm khi đủ mẫu | Nhạy với vocab tiếng Việt, lớp ít dữ liệu và độ dài. Tốn thời gian đánh giá, cần theo dõi OOV và khả năng tổng quát |

Huấn luyện baseline trước. Thử hai mô hình PyTorch trên cùng tập và quy tắc. Chọn mô hình từ validation theo macro F1 và chất lượng định tuyến thao tác. Ưu tiên mô hình phức tạp hơn khi cải thiện ổn định trên nhóm ngữ nghĩa và độ trễ CPU phù hợp. Nếu độ tin cậy thấp hoặc thiếu slot, hỏi làm rõ. Dùng bộ nhận diện alias, đơn vị và số có luật với cả ba mô hình để so sánh công bằng. Các `expected_action`, nhãn, provenance, ID nguồn và gold state sau lượt chỉ dùng làm mục tiêu, đánh giá hoặc truy vết. Chỉ dùng ngữ cảnh hoặc trạng thái trước lượt có thể thu được tại runtime làm đầu vào.

## Giao thức và chỉ số

- Chuẩn hóa dữ liệu theo [kế hoạch tiền xử lý](DATA_PREPROCESSING_PLAN.md). Fit TF-IDF, vocab, trọng số lớp và mọi hiệu chỉnh ngưỡng chỉ trên split được phép. Chọn hyperparameter, early stopping và ngưỡng xác suất trên Validation. Cố định seed chia tập, chạy ít nhất 3 seed huấn luyện cho PyTorch khi có đủ dữ liệu, lưu kết quả từng seed.
- Đo macro F1, accuracy, precision/recall/F1 và support theo intent, confusion matrix, coverage khi hệ thống có quyền từ chối. Báo cáo riêng câu có dấu, không dấu, câu có số/đơn vị, câu ngoài miền gần và lớp hiếm. So sánh biến thể theo cặp cùng mẫu cha.
- Đo slot span F1 và exact match cho `food_id`, vai slot và gram chuẩn. Đo cả cặp món–gram để thấy lỗi ánh xạ đúng món nhưng sai khối lượng. Với thao tác mâm, đo exact match hành động và tỷ lệ cập nhật sai mâm hay thay đổi khi thiếu quyền xác nhận.
- Đo DST theo joint goal accuracy của các slot trạng thái tại mỗi lượt, độ chính xác `state_before → state_after`, tỷ lệ hỏi lại đúng, tỷ lệ thành công toàn hội thoại và cặp mâm trước/sau. Chạy cả với state chuẩn để phân tích lỗi NLU và state hệ thống tự tích lũy để đo lỗi lan truyền.
- Tách điểm trên tập public-derived, tập đặc thù và bộ hội thoại kiểm thử cuối. Báo cáo số nhóm, support và khoảng biến động giữa seed, ưu tiên bootstrap theo hội thoại hoặc cụm khi phù hợp. Đo median/p95 latency, RAM và kích thước artifact trên CPU cấu hình demo. Công bố mục tiêu và điều kiện đạt trước khi mở test cuối, gồm 0 cập nhật mâm sai hoặc xác nhận trái quyền trong các ca an toàn đã thiết kế.

## Artifact huấn luyện

| Thành phần | Nội dung |
| --- | --- |
| Mô hình | Baseline lưu TF-IDF, trọng số classifier và ánh xạ lớp. PyTorch lưu `state_dict` và cấu hình kiến trúc. BiLSTM thêm tokenizer, vocab, pad ID và giới hạn độ dài. |
| Manifest | Hash train/validation/test, catalog, ruleset, phiên bản tiền xử lý, phiên bản thư viện, checkpoint hash, seed, cấu hình mô hình, ngưỡng và báo cáo metric. |
| Inference | Nạp từ đường dẫn cục bộ, dùng CPU mặc định, kiểm tra checksum và phiên bản label map. PyTorch dùng `eval()` và `inference_mode()`. Nếu artifact không tương thích, dùng baseline đã đóng gói hoặc chuyển sang xử lý cục bộ bằng luật với chế độ hỏi lại, không truy cập mạng. |
| Chứng minh offline | Chạy smoke server và bộ hội thoại khi chặn egress Internet, không cấu hình key, với Neo4j cục bộ hoặc NetworkX. Kiểm các nhánh định tuyến, RAG, IntentAgent và ReportComposer theo [kế hoạch tích hợp](IMPLEMENTATION_PLAN.md). |

Hiện chưa có checkpoint, số đo mô hình hoặc kết quả so sánh thực nghiệm. Đây là hệ thống nghiên cứu, chưa được kiểm chứng lâm sàng.
