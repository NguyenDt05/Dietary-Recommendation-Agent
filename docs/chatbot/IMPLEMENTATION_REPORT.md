# Báo cáo triển khai

Chatbot tiếng Việt chạy từ checkpoint tự huấn luyện, parser slot và state SQLite. FastAPI và Coordinator hiện tại vẫn là đường vào hệ thống. Luồng sửa mâm gọi lại Planner, Predictor, Safety, Knowledge và Report Composer. Profile offline được bật mặc định bởi run_server.py. M0 và M1 giữ nguyên code huấn luyện và artifact. [Kiến trúc](CHATBOT_ARCHITECTURE.md)

| Hạng mục | Kết quả |
| --- | --- |
| Nguồn và chia tập | 2.104 record, 1.052 câu gốc, 410 nhóm, 0 giao nhóm. [Báo cáo dữ liệu](DATASET_REPORT.md) |
| Mô hình | Đã lưu Logistic Regression, MLP và BiLSTM. BiLSTM được chọn qua Validation. [So sánh](MODEL_COMPARISON.md) |
| Hồi quy | Mốc đầu 96 đạt. Sau triển khai 105 đạt, gồm 9 test mới cho API chat cục bộ, parser và Safety. |
| Knowledge Graph | Exporter kiểm thành công. Runtime có 265 nút, 619 cạnh. Cypher có đúng 619 câu tạo cạnh. Chuỗi HAS_GI_LEVEL duy nhất trong Cypher thuộc câu dọn cạnh GI cũ chưa xác minh. Giữ nguyên catalog, triples và snapshot Cypher. |
| Benchmark RAG | Giữ nguyên câu hỏi, khóa, log và kết quả lịch sử. Sáu ca hồi quy được chạy riêng khi demo chatbot. |
| Hội thoại đã khóa | 20/20 lượt, 3/3 hội thoại, Safety 5/5, 0 cập nhật mâm khi Safety chặn. [Đánh giá](MULTITURN_EVALUATION.md) |
| Chặn Internet | Docker chỉ có loopback, kết nối thử bị hệ điều hành chặn, 0 kết nối/phân giải tên ra ngoài từ ứng dụng. [Bằng chứng](OFFLINE_VERIFICATION.md) |

## Tệp thêm

- Runtime gồm `backend/app/chat_dialogue.py`, `backend/app/chat_language.py`, `backend/app/chat_nlu.py`.
- Chuẩn bị dữ liệu và huấn luyện gồm `scripts/chatbot_dataset.py`, `scripts/chatbot_sources.json`, `scripts/chatbot_scenarios.json`, `scripts/chatbot_taskmaster_review.json`, `scripts/train_chatbot.py`, `requirements-chatbot.txt` và bản kiểm kê nguồn trong `backend/data/datasets/chatbot/`.
- Đánh giá gồm `scripts/evaluate_chatbot.py`, `scripts/chatbot-offline.Dockerfile`, `tests/test_chatbot_offline.py`, bộ khóa và JSON kết quả trong `evaluation/chatbot/`.
- Checkpoint, tokenizer/vectorizer, manifest, metric và biểu đồ nằm trong `models/chatbot/`. Mười báo cáo triển khai nằm trong `docs/chatbot/`.

## Tệp sửa

- `.env.example`, `.gitattributes`, `run_server.py`, `README.md`, `docs/ARCHITECTURE.md`.
- `backend/app/config.py`, `db.py`, `main.py`, `schemas.py`, `services.py` và bốn agent `chatbot_agent.py`, `coordinator.py`, `meal_planner.py`, `safety_agent.py`.
- `frontend/app.js` và `frontend/index.html`.

Không có tệp bị xóa. Các thay đổi có sẵn trong báo cáo và benchmark RAG trước khi triển khai nằm ngoài đợt này.

## Giới hạn

Validation và tập kiểm hội thoại có quy mô nhỏ. Tập Taskmaster dùng một lượt rà soát có AI hỗ trợ và thiếu chấm độc lập. Báo cáo mô hình ghi chênh lệch đáng kể giữa Validation và Test. Kiểm soát ngoại tuyến xác nhận hành vi trong cấu hình đã kiểm. Hệ thống phục vụ nghiên cứu và chưa được kiểm chứng lâm sàng.
