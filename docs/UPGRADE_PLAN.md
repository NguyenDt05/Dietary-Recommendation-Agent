# Kế hoạch nâng cấp Deep Learning, Knowledge Graph có nguồn và Chatbot Agent

## Phạm vi và nguyên tắc

Tài liệu này ghi nhận các điểm tích hợp từ mã nguồn hiện tại. Chưa triển khai chức năng hoặc thay đổi logic nghiệp vụ trong bước lập kế hoạch. Giữ FastAPI, Coordinator và các API đang hoạt động; giữ Bayesian M0 làm baseline và đường dự phòng. Hệ thống phục vụ nghiên cứu, chưa được kiểm chứng lâm sàng. Không dùng dữ liệu giả hoặc kết quả huấn luyện tự tạo để tuyên bố hiệu quả.

## 1. Kiến trúc hiện tại

`backend/app/main.py` tạo FastAPI, khởi tạo `Services` trong lifespan. `backend/app/services.py` lắp ghép SQLite, danh mục món, KG, kho RAG, LLM và 9 agent chuyên trách. `Coordinator` trong `backend/app/agents/coordinator.py` là điểm điều phối tập trung: gửi `Message`, timeout, kiểm tra loại phản hồi, ghi audit; điều khiển luồng gợi ý và phản hồi sau bữa ăn.

| Thành phần | Hiện trạng và vị trí |
| --- | --- |
| Profile Agent | `agents/profile_agent.py`: hồ sơ, sở thích, sổ calo. |
| Glucose Context Agent | `agents/glucose_agent.py`: Gpre, quy đổi đơn vị, CGM giả lập. |
| Intent Agent | `agents/intent_agent.py`: câu hỏi về bữa ăn → `MealIntent`, DeepSeek qua LLM client hoặc luật dự phòng. |
| Meal Planner Agent | `agents/meal_planner.py`: sinh mâm ứng viên từ danh mục. |
| Glucose Predictor Agent | `agents/predictor.py`: M0, dự báo và cập nhật posterior. |
| Recommender Agent | `agents/recommender.py`: xếp hạng mâm trong tập đã qua lọc an toàn, học khẩu vị. |
| Knowledge Agent | `agents/knowledge_agent.py`: đường giải thích KG và bằng chứng từ BM25. |
| Safety Agent | `agents/safety_agent.py`: kiểm tra trước bữa, lọc mâm, hậu kiểm và phản hồi. |
| Report Composer | `agents/report_composer.py`: mẫu câu, tùy chọn DeepSeek viết lại và hậu kiểm. |

Luồng gợi ý hiện là `main.py` → `Coordinator.recommend()` → Profile / Glucose Context / Intent / Safety / Meal Planner / Predictor / Safety / Recommender / Knowledge / Safety / Report Composer. `Coordinator.submit_feedback()` gọi Predictor `UPDATE` sau bữa hợp lệ và cập nhật Recommender khi ăn đúng mâm. Chat sức khỏe hiện là nhánh **độc lập**: `POST /api/chat` → `HealthChat.reply()`; chưa đi qua Coordinator và chưa gọi DeepSeek. Cần giữ rõ ranh giới này khi thêm Chatbot Agent.

## 2. Điểm nối cần tái sử dụng

### Dự báo Bayesian M0 và Deep Learning

- `services.py` đăng ký `GlucosePredictorAgent(db)` dưới tên `glucose_predictor`. `Coordinator.recommend()` gọi `PREDICT` trước Safety `FILTER`; nếu agent lỗi, gọi lại Predictor với `learning=False` để dùng prior quần thể và hạ nhãn tin cậy. `Coordinator.submit_feedback()` tính đặc trưng rồi gọi `UPDATE`.
- `agents/predictor.py` tạo/đọc M0 bằng `BayesLinearRegression` (`ml/bayes_linear.py`), `predictor_prior` và `predictor_x` (`ml/features.py`). Trạng thái M0 lưu trong SQLite `model_state` với khóa `predictor_m0`; `Prediction.model_version` ghi `M0-*`.
- Điểm mở rộng ít xâm lấn là lựa chọn mô hình **bên trong Predictor** hoặc adapter do Predictor gọi, vẫn trả `Prediction`, `model_version`, `features` theo hợp đồng hiện tại. Mô hình PyTorch chỉ được bật sau khi có bộ dữ liệu hợp lệ, tách tập theo người/thời gian, đánh giá độc lập và kiểm tra khoảng bất định dùng cho Safety S5. M0 tiếp tục chạy song song làm baseline, cold start và fallback. Không dùng kết quả mô phỏng làm bằng chứng lâm sàng.

### Xây dựng và truy vấn Knowledge Graph

- `services.py` dựng `KnowledgeGraph` từ `backend/data/kg_triples.json` và `foods.json`. `kg/graph.py` thêm cạnh suy ra từ thuộc tính món, truy vấn đường bằng NetworkX `explain_food()`; mỗi cạnh hiện có `source` là ID ghi chú trong `backend/data/corpus/`.
- Khi `KG_BACKEND=neo4j`, `services.py` dùng `kg/neo4j_graph.py` đồng bộ graph sang Neo4j bằng `MERGE`, rồi `explain_food()` truy vấn Cypher. NetworkX là backend mặc định và cần tiếp tục được hỗ trợ. `backend/export_kg_cypher.py` xuất snapshot `backend/data/knowledge_graph.cypher`.
- `KnowledgeAgent.explain()` lấy các đường KG, dùng `rag/retriever.py` tìm chunk BM25 theo ID ghi chú và tạo `Evidence`. `schemas.py` đã có `KGPath.sources`, `Evidence` và `Explanation`. `SafetyAgent.post_check()` hiện chỉ xác nhận `chunk_id` tồn tại; chưa kiểm chứng nội dung chunk hỗ trợ từng cạnh/khẳng định.
- Nguồn cho chat sức khỏe nằm riêng ở `backend/data/health_sources.json` với URL và ngày rà soát; chưa là nút/cạnh của KG. Các ghi chú corpus là bản diễn giải, **không phải trích dẫn nguyên văn** (`backend/data/corpus/README.md`). Cần phân biệt URL tài liệu gốc, đoạn diễn giải và câu trích nguyên văn.

### Hỏi đáp sức khỏe và DeepSeek

- `main.py` nhận `ChatRequest` (`message`, tối đa 8 lượt `history`) ở `POST /api/chat`; `GET /api/knowledge/sources` liệt kê nguồn. `rag/health_chat.py` kiểm tra câu hỏi khẩn cấp/liều thuốc/chẩn đoán, xếp hạng tóm tắt theo từ khóa, trả `answered`, `no_evidence`, `safety` hoặc `greeting` kèm nguồn. Hiện không gửi nội dung chat ra ngoài.
- `llm/client.py` đã có `BaseLLM`, `OpenAICompatibleLLM` cho DeepSeek và `NullLLM`; `config.py` lấy key từ môi trường / `.env`. Intent Agent và Report Composer đã dùng client này. Chatbot Agent có thể dùng cùng client nhưng cần đường an toàn và kiểm chứng nguồn riêng; khi LLM lỗi hoặc không có bằng chứng, giữ kết quả dự phòng theo luật và hợp đồng API chat hiện tại.
- README mô tả chat hiện tại không gửi dữ liệu cho dịch vụ ngoài. Trước khi cho Chatbot Agent gọi DeepSeek, cần quyết định và công bố rõ phạm vi dữ liệu gửi, điều kiện bật tính năng và cách xử lý dữ liệu sức khỏe; không âm thầm đổi hành vi mặc định.

## 3. Kế hoạch theo phase

| Phase | Công việc | Điều kiện hoàn thành |
| --- | --- | --- |
| 0. Chốt hợp đồng và mốc so sánh | Ghi nhận schema `Prediction`, `Explanation`, `/api/chat`; chạy test hiện có, lưu kết quả M0 **đo thật** với tập đánh giá được phép sử dụng; lập danh mục nguồn và quyền sử dụng dữ liệu. | Có tập dữ liệu/nguồn được phép dùng, quy tắc chia tập và chỉ số MAE, RMSE, độ phủ khoảng; không điền số giả. Nếu chưa có dữ liệu, dừng phần huấn luyện tại phase này. |
| 1. Nguồn chứng cứ cho KG | Chuẩn hóa định danh nguồn, URL, phiên bản/ngày rà soát và liên kết cạnh → tài liệu → chunk. Kiểm tra cạnh thiếu nguồn, nguồn không tồn tại, sai loại nguồn, sai lệch giữa NetworkX và Neo4j. Chỉ đưa khẳng định đã đối chiếu vào câu trả lời. | Mỗi đường giải thích hiển thị có nguồn truy vết được; thiếu hoặc chưa xác minh nguồn thì bỏ khẳng định; hai backend trả kết quả tương đương cho bộ ca kiểm thử. |
| 2. Predictor PyTorch | Thêm adapter mô hình PyTorch và pipeline huấn luyện/đánh giá tái lập được; dùng dữ liệu thực/công khai có quyền sử dụng, không dùng bản tóm tắt nguồn y khoa để huấn luyện dự báo. So sánh với M0, hiệu chuẩn khoảng dự báo, ghi phiên bản model và nguồn dữ liệu. Chỉ bật chọn mô hình mới bằng cấu hình sau khi vượt tiêu chí đã định. | `PREDICT` vẫn trả schema cũ; S5 nhận khoảng đã kiểm định; `UPDATE` và fallback M0 còn hoạt động. Không có checkpoint giả hoặc tuyên bố cải thiện khi chưa đo. |
| 3. Chatbot Agent | Thêm agent hỏi đáp có điều phối qua Coordinator: kiểm tra an toàn trước truy xuất, lấy nguồn đã duyệt, dùng DeepSeek chỉ để diễn đạt từ chứng cứ, hậu kiểm câu trả lời và nguồn; thiếu nguồn/timeout → `HealthChat` hiện tại hoặc `no_evidence`. Bảo toàn `/api/chat` và `/api/knowledge/sources`. | Test liều thuốc, chẩn đoán, cấp cứu, câu ngoài kho, nguồn sai, prompt injection, LLM timeout và không có key; không phát sinh thông tin y khoa không có nguồn. Tài liệu quyền riêng tư được cập nhật trước khi bật gửi dữ liệu ra ngoài. |
| 4. Tích hợp và đánh giá | Chạy test unit, API, luồng, lỗi và an toàn; kiểm tra audit/version, độ trễ và nhánh fallback. Đối chiếu kết quả M0 với PyTorch trên cùng dữ liệu hợp lệ; rà soát thủ công tính trung thực của chứng cứ. | Chỉ công bố kết quả đo được, nêu hạn chế và phạm vi nghiên cứu; không thay đổi API cũ hoặc bỏ chức năng đang hoạt động. |

`DESIGN.md` hiện mô tả LLM chỉ ở Intent và Report Composer, còn README đã mô tả `/api/chat` độc lập. Khi phase 3 được triển khai, cập nhật hai tài liệu để phản ánh đúng Chatbot Agent và việc gửi dữ liệu ra ngoài nếu được bật.

## 4. Dự kiến file theo phạm vi

Đây là **danh sách dự kiến cho các phase sau**, không phải thay đổi đã thực hiện.

| Loại | File | Lý do |
| --- | --- | --- |
| Thêm | `backend/app/ml/torch_predictor.py`, `backend/app/ml/train_torch.py` | Adapter PyTorch và huấn luyện/đánh giá tách khỏi M0; chỉ tạo khi có dữ liệu hợp lệ. |
| Thêm | `backend/app/agents/chatbot_agent.py` | Hợp đồng agent cho hỏi đáp sức khỏe có kiểm chứng nguồn. |
| Thêm | `backend/app/kg/provenance.py` | Xác thực ánh xạ cạnh, tài liệu và chunk dùng chung cho hai backend KG. |
| Thêm | `tests/test_torch_predictor.py`, `tests/test_kg_provenance.py`, `tests/test_chatbot_agent.py` | Kiểm thử đặc thù mô hình, nguồn và an toàn chat. |
| Sửa | `backend/app/services.py`, `backend/app/agents/coordinator.py`, `backend/app/agents/predictor.py`, `backend/app/config.py` | Đăng ký agent/adapter, chọn model qua cấu hình và giữ fallback M0. |
| Sửa | `backend/app/kg/graph.py`, `backend/app/kg/neo4j_graph.py`, `backend/app/agents/knowledge_agent.py`, `backend/app/agents/safety_agent.py`, `backend/app/rag/retriever.py` | Nối nguồn chứng cứ và kiểm tra trích dẫn; giữ truy vấn NetworkX và Neo4j. |
| Sửa | `backend/app/main.py`, `backend/app/rag/health_chat.py`, `backend/app/schemas.py`, `backend/app/llm/client.py` | Nối Chatbot Agent vào API cũ và tái sử dụng DeepSeek; chỉ mở rộng schema khi cần tương thích. |
| Sửa khi nguồn được rà soát | `backend/data/kg_triples.json`, `backend/data/health_sources.json`, `backend/data/corpus/`, `backend/data/knowledge_graph.cypher` | Bổ sung metadata/nguồn đã xác minh và tái xuất Cypher; không tự tạo chứng cứ. |
| Sửa | `.env.example`, `requirements.txt`, `README.md`, `DESIGN.md`, các test hiện có liên quan | Cấu hình không chứa bí mật, phụ thuộc PyTorch, hướng dẫn và hồi quy API. |
| Xóa | Không có file dự kiến xóa. | Giữ chức năng hiện tại. |

Sau **mỗi thay đổi** trong từng phase, chạy test liên quan; trước khi kết thúc phase chạy lại bộ test API, luồng và an toàn hiện có. Kết quả và lỗi phải được ghi đúng theo lệnh chạy thực tế.
