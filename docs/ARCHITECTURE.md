# Kiến trúc triển khai thực tế

## Sơ đồ

![Luồng kiến trúc triển khai](architecture.png)

```mermaid
flowchart TD
 U[Người dùng / trình duyệt] --> F[HTML CSS JS]
 F --> A[FastAPI]
 A --> C[Coordinator: thông điệp, timeout, audit]
 C --> P[Profile + Glucose context + Intent]
 P --> S1[Safety PRE_CHECK]
 S1 --> M[Meal planner / FoodCatalog]
 M --> G[Glucose predictor M0]
 G --> S2[Safety FILTER S5]
 S2 --> R[Recommender: Thompson Sampling hoặc rule]
 R --> K[Knowledge: NetworkX KG + BM25 corpus]
 K --> S3[Safety POST_CHECK]
 S3 --> O[Report composer: template / LLM tùy chọn]
 O --> F
 C <--> D[(SQLite: hồ sơ, glucose, log, feedback, trạng thái mô hình, audit)]
 D --> FB[Phản hồi sau ăn]
 FB --> G
 FB --> R
```

Luồng trên là một pipeline có thứ tự do `Coordinator.recommend` gọi. Các mũi tên tới predictor và recommender từ phản hồi biểu diễn cập nhật có điều kiện trong `Coordinator.submit_feedback`, không phải huấn luyện lại theo lô. Phần ý định và diễn đạt có thể dùng LLM khi cấu hình khóa API; khi không cấu hình, chương trình có đường dự phòng quy tắc/mẫu.

## Tầng dữ liệu và giao tiếp

`frontend/app.js` gửi HTTP tới `backend/app/main.py`; API khởi tạo `Services`. Coordinator truyền `Message` có `type`, `payload`, `task_id` tới từng agent, dùng `ThreadPoolExecutor`, giới hạn thời gian và kiểm tra `Message`. Trạng thái chia sẻ được đọc/ghi qua `Database` SQLite; không có bus thông điệp hay tác tử chạy như tiến trình độc lập. `audit_log` liên kết theo task/recommendation để truy vết. `AgentCallError` báo lỗi khi tác tử không hoàn thành, và hậu kiểm an toàn giữ kết quả không phù hợp khỏi báo cáo.

## Đối chiếu ảnh tham khảo ban đầu

| Ý tưởng trong sơ đồ tham khảo | Hiện thực trong project | Bằng chứng | Trạng thái |
|---|---|---|---|
| Database | SQLite lưu hồ sơ, bữa ăn, feedback, model state, audit | `backend/app/db.py` | Có |
| Machine Learning | Hồi quy tuyến tính Bayes M0, mô hình khẩu vị Bayes | `backend/app/ml/bayes_linear.py`, `agents/predictor.py`, `agents/recommender.py` | Có |
| Deep Learning | Không thấy mạng sâu/checkpoint trong project | `requirements.txt`, `backend/app/ml/` | Chưa có |
| Dự đoán/phân loại nguy cơ mắc bệnh | Chỉ dự báo Gpost sau bữa ăn, không phân loại nguy cơ mắc bệnh | `agents/predictor.py`, `ml/features.py` | Không có bài toán này |
| Knowledge Base | JSON thực phẩm, 11 ghi chú soạn lại | `backend/data/` | Có |
| KG / Neo4j | NetworkX DiGraph, không có Neo4j | `backend/app/kg/graph.py` | KG có; Neo4j không |
| RAG / embedding | BM25 truy xuất và đưa chứng cứ vào báo cáo; không có embedding/vector DB | `backend/app/rag/retriever.py`, `agents/knowledge_agent.py` | Truy xuất có; vector không |
| Agent điều phối | Coordinator trung tâm và 9 agent chuyên môn | `services.py`, `agents/coordinator.py` | Có |
| Rule | S1–S11 trong SafetyAgent, rule baseline xếp hạng | `agents/safety_agent.py`, `agents/recommender.py` | Có, không có rule engine riêng |
| Reinforcement Learning | Contextual bandit Thompson Sampling, reward/feedback một bước | `agents/recommender.py`, `ml/reward.py` | Có dạng bandit; không có RL đa bước/MARL |
| Tư vấn | Gợi ý mâm ăn, diễn giải, chứng cứ và cảnh báo | `agents/report_composer.py`, `frontend/` | Có, phạm vi hỗ trợ thông tin |

## Ranh giới kỹ thuật

Chương 2 của tiểu luận cũ về phân loại nguy cơ đái tháo đường là nền lý thuyết, **không** phải module được tái sử dụng. Chương 5 chia sẻ khái niệm KB/KG/RAG, nhưng bộ JSON, NetworkX và BM25 ở đây là triển khai riêng. Chương 7 liên hệ trực tiếp với kiến trúc agent và bandit của project này. Chương 8 có nội dung web/API, nhưng ứng dụng Dietary dùng frontend và API riêng, không kế thừa ứng dụng AI Intelligent Lab.
