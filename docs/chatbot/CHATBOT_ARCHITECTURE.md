# Kiến trúc chatbot ngoại tuyến

```mermaid
flowchart LR
    A[FastAPI /api/chat] --> C[Coordinator]
    C --> B[Chatbot Agent]
    B --> S[Safety CHAT_CHECK]
    S --> N[BiLSTM 15 intent + parser slot]
    N --> D[Dialogue Manager]
    D <--> SQL[(SQLite)]
    D --> C
    C --> P[Profile + Glucose Context + Intent Agent]
    P --> S1[Safety PRE_CHECK]
    S1 --> M[Meal Planner + Food Catalog]
    M --> G[Glucose Predictor M0 / M1]
    G --> S2[Safety FILTER]
    S2 -->|Gợi ý mới| R[Recommender]
    S2 -->|Mâm đã chỉnh| K[Knowledge Agent]
    R --> K
    K --> S3[Safety POST_CHECK]
    S3 --> O[Report Composer cục bộ]
    O --> A
```

FastAPI giữ endpoint và 10 agent hiện có. Bộ quản lý hội thoại chạy trong Chatbot Agent. Nó nạp NLU đã xác minh từ ổ đĩa, nhận diện lệnh rõ bằng luật, hỏi lại khi thiếu slot và chuyển intent chat vào luồng nghiệp vụ. Intent Agent tiếp tục cấp MealIntent cho Planner. Coordinator tải hồ sơ mới, dựng ứng viên từ cặp ID–gram trong catalog, dự báo lại, áp dụng Safety, lấy bằng chứng và dựng báo cáo cục bộ. Bayesian M0 và M1 giữ nguyên checkpoint và triển khai dự báo.

Truy vấn mã dự án và đường đồ thị dùng dữ liệu cục bộ. Neo4j trong cấu hình offline dùng địa chỉ loopback. NetworkX hỗ trợ cùng đồ thị khi không chạy Neo4j. Kiến thức sức khỏe dùng danh sách nguồn đã biên soạn. Báo cáo chỉnh mâm lấy bằng chứng qua Knowledge Agent và corpus trên đĩa. [Sơ đồ toàn dự án](../ARCHITECTURE.md)
