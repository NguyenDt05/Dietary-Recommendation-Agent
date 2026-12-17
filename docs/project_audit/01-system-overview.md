# 01 · Tổng quan hệ thống

Ứng dụng nghiên cứu hỗ trợ người dùng đã có hồ sơ đái tháo đường hoặc tiền đái tháo đường chọn mâm ăn, xem ước lượng đường huyết sau ăn và ghi nhận phản hồi. Biến `diabetes_type` đến từ hồ sơ khai báo. Đầu vào của một lượt gợi ý gồm loại bữa, Gpre hoặc CGM mô phỏng, đơn vị, câu hỏi tùy chọn, liều insulin đã ghi nhận nếu có, khẩu vị, dị ứng và hạn mức calo. Đầu ra gồm trạng thái, tối đa ba mâm, khẩu phần, dinh dưỡng, dự báo, chứng cứ, lời khuyên, cảnh báo và phần diễn giải. Luồng chat hỗ trợ hỏi kiến thức và tra cứu kỹ thuật, đồng thời có API để gọi gợi ý cá nhân khi đủ ngữ cảnh. [Schema](../../backend/app/schemas.py#L27) · [API](../../backend/app/main.py#L116) · [Khuyến nghị](../../backend/app/agents/coordinator.py#L114)

| Lớp | Công nghệ và trách nhiệm | Trạng thái |
| --- | --- | --- |
| Frontend | HTML, CSS, JavaScript thuần, gọi API cùng origin, hiển thị mâm, dashboard, lịch sử, phản hồi, chat và bằng chứng. | VERIFIED qua Chrome headless và Uvicorn. [Trình gọi API](../../frontend/app.js#L69) · [Hiển thị báo cáo](../../frontend/app.js#L517) |
| Backend và điều phối | FastAPI, Pydantic, Uvicorn. Coordinator tập trung gọi 10 agent theo thông điệp nội tiến trình. | VERIFIED. [Lifespan](../../backend/app/main.py#L41) · [Khởi tạo agent](../../backend/app/services.py#L86) |
| Dữ liệu giao dịch | SQLite giữ hồ sơ, số đo, mâm, phản hồi, posterior và audit. Danh mục thực phẩm và nguồn tra cứu là file cục bộ. | VERIFIED trên SQLite in-memory. [DDL](../../backend/app/db.py#L13) |
| Dự báo | NumPy Bayesian M0 mặc định và cập nhật theo bữa. PyTorch MLP M1 tùy chọn khi khởi động. | VERIFIED cả hai qua API, M1 có checkpoint huấn luyện trên CGMacros. [Cấu hình](../../backend/app/config.py#L74) · [Chọn mô hình](../../backend/app/agents/predictor.py#L56) |
| Tri thức | NetworkX mặc định ở mã, tùy chọn Neo4j trả cùng dạng đường giải thích. BM25 in-memory và một kho tóm tắt sức khỏe có URL. | VERIFIED với NetworkX và BM25. Neo4j local BLOCKED, fallback VERIFIED. [Factory](../../backend/app/services.py#L50) |
| Ngôn ngữ | DeepSeek hoặc OpenAI-compatible tùy cấu hình để parse ý định, chọn công cụ chat và viết lại báo cáo. Template và luật chạy offline. | VERIFIED chọn tool chat, parse ý định và polish qua DeepSeek thật. Có test giả lập nhánh lỗi. [LLM client](../../backend/app/llm/client.py#L57) · [Agent chat](../../backend/app/agents/chatbot_agent.py#L254) |

Luồng chính lấy hồ sơ và Gpre, phân tích ý định nếu có, kiểm tra an toàn, lập mâm, dự báo, lọc và xếp hạng, lấy KG path và BM25, kiểm tra cuối, dựng văn bản rồi lưu báo cáo. Luồng sau ăn ghi mâm thực tế và phản hồi để cập nhật M0 hoặc mô hình khẩu vị theo điều kiện. [Luồng gợi ý](../../backend/app/agents/coordinator.py#L114) · [Phản hồi](../../backend/app/agents/coordinator.py#L568)

- **VERIFIED** · Tạo tài khoản và hồ sơ, gợi ý có giải thích, cảnh báo, ghi bữa, học từ phản hồi và xem lịch sử. Kiểm thử phần cứng CGM sử dụng adapter mô phỏng. [Demo](10-testing-demo.md) · [MockCGMAdapter](../../backend/app/agents/glucose_agent.py#L15)
- **NOT IMPLEMENTED** · Kết nối thiết bị CGM thật, mô hình phân loại nguy cơ mắc bệnh và kiểm chứng lâm sàng. Các mô hình phân loại hoặc chuỗi CGM được nhắc như định hướng trong tài liệu. [Thiết kế](../../DESIGN.md) · [Danh sách mô hình runtime](../../backend/app/services.py#L72)
- Sơ đồ kiến trúc và thứ tự thông điệp nằm trong [05 · Multi-Agent System](05-multi-agent-system.md). Danh sách route và bước trace HTTP nằm trong [07 · Database, API và triển khai](07-database-api-deployment.md).
