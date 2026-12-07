# Phân tích project Dietary Recommendation Agent

Ngày kiểm chứng: 05/11/2026. Phạm vi: mã nguồn tại thư mục `Dietary Recommendation Agent`, dữ liệu đi kèm, kết quả mô phỏng đã lưu và một lượt chạy demo trên cơ sở dữ liệu tạm. Không sửa logic ứng dụng hay huấn luyện lại mô hình.

## 1. Kết luận nhận diện

Đây là ứng dụng web hỗ trợ gợi ý bữa ăn cho người sống với đái tháo đường, dự báo **đường huyết hai giờ sau ăn** và giải thích gợi ý. Project không phân loại hay dự báo nguy cơ *mắc* bệnh tiểu đường. Tên đề tài gốc “dự đoán nguy cơ” vì vậy chỉ là bối cảnh rộng; tên chính xác của ứng dụng được trình bày trong báo cáo là “Hệ tác tử phối hợp hỗ trợ dự báo đường huyết sau ăn và tư vấn dinh dưỡng cho người bệnh tiểu đường”. Đây là nguyên mẫu nghiên cứu, chưa có chứng cứ thẩm định lâm sàng.

## 2. Cấu trúc và cách chạy

| Thành phần | File chính | Chức năng và dữ liệu |
|---|---|---|
| Điểm vào | `run_server.py` | Chạy Uvicorn cho FastAPI tại `127.0.0.1:8000`. |
| API và trang tĩnh | `backend/app/main.py` | Khởi tạo dịch vụ, nhận/trả JSON, phục vụ `frontend/`. |
| Khởi tạo phụ thuộc | `backend/app/services.py` | Nạp catalog, corpus, graph, retriever, SQLite, các tác tử và coordinator. |
| Điều phối | `backend/app/agents/coordinator.py` | Quy trình gợi ý, phản hồi, audit; gửi `Message` có cấu trúc và chờ phản hồi theo timeout. |
| Dữ liệu | `backend/data/foods.json`, `backend/data/corpus/`, `backend/data/kg_triples.json` | 62 thực phẩm; 11 ghi chú tiếng Việt do nhóm soạn lại, 35 chunk; các bộ ba quan hệ nền. |
| Lưu trữ | `backend/app/db.py`, `dietary_agent.db` | SQLite: users, profiles, preferences, glucose_readings, recommendations, meal_logs, feedback, model_state, audit_log. Trạng thái mô hình ở DB. |
| Giao diện | `frontend/index.html`, `frontend/app.js`, `frontend/styles.css` | Hồ sơ, trang chủ, gợi ý, phản hồi sau ăn, lịch sử. JS gọi API trực tiếp. |
| Mô phỏng | `simulation/run_evaluation.py`, `simulation/simulator.py`, `evaluation/` | So sánh bốn cấu hình trên người dùng ảo. Không phải thử nghiệm bệnh nhân. |
| Kiểm thử | `tests/` | `pytest` chạy 32 test thành công trên `.venv` hiện có. |

Phụ thuộc trong `requirements.txt`: FastAPI, Uvicorn, Pydantic, NumPy, NetworkX, HTTPX, pytest. Không có Neo4j, cơ sở vector hay framework đa tác tử bên ngoài. Không tìm thấy checkpoint mô hình sâu hay notebook huấn luyện trong project này.

## 3. Tác tử và giao tiếp

`services.py` đăng ký chín lớp tác tử chuyên môn (`Agent`): `ProfileAgent`, `GlucoseContextAgent`, `IntentAgent`, `MealPlannerAgent`, `GlucosePredictorAgent`, `RecommenderAgent`, `KnowledgeAgent`, `SafetyAgent`, `ReportComposer`. `Coordinator` là thành phần điều phối thứ mười theo cách đếm trong README, nhưng không kế thừa lớp `Agent`. Tác tử nhận `Message` (`type`, `payload`, `task_id`) và trả `Message`; coordinator là nơi gọi, kiểm tra lỗi/timeout và ghi audit. Các tác tử không thương lượng ngang hàng hay tự lập kế hoạch mở. Kiến trúc đúng là nhiều tác tử chuyên môn **điều phối tập trung**.

| Tác tử | Vai trò, đầu vào → đầu ra | Mã nguồn |
|---|---|---|
| Profile | Hồ sơ, khẩu vị, giới hạn calo → ngữ cảnh cá nhân | `backend/app/agents/profile_agent.py` |
| Glucose context | Đường huyết trước ăn/lịch sử → Gpre và trạng thái nguồn dữ liệu | `backend/app/agents/glucose_agent.py` |
| Intent | Câu hỏi tự nhiên → chủ đề/ý định; LLM tùy chọn, quy tắc dự phòng | `backend/app/agents/intent_agent.py` |
| Meal planner | Ngữ cảnh và catalog → tập mâm ăn ứng viên | `backend/app/agents/meal_planner.py` |
| Glucose predictor | Hồ sơ, Gpre, đặc trưng mâm ăn → trung bình, độ lệch chuẩn, khoảng dự báo Gpost | `backend/app/agents/predictor.py`; `backend/app/ml/features.py`; `bayes_linear.py` |
| Safety | Dữ liệu đầu vào/ứng viên/báo cáo/phản hồi → chặn, lọc, cảnh báo | `backend/app/agents/safety_agent.py` |
| Recommender | Ứng viên đã lọc và dự báo → xếp hạng; có baseline luật | `backend/app/agents/recommender.py`; `backend/app/ml/reward.py` |
| Knowledge | Mâm ăn/chủ đề → đường đi KG và đoạn chứng cứ truy xuất | `backend/app/agents/knowledge_agent.py`; `backend/app/kg/graph.py`; `backend/app/rag/retriever.py` |
| Report composer | Gợi ý, dự báo, chứng cứ, cảnh báo → báo cáo tiếng Việt | `backend/app/agents/report_composer.py` |

## 4. Mô hình và tri thức

M0 là hồi quy tuyến tính Bayes với 9 đặc trưng, dùng tiên nghiệm giả định khi chưa có phản hồi và cập nhật posterior theo dữ liệu cá nhân hoặc quần thể. Đầu ra là ước lượng đường huyết sau ăn 2 giờ, độ lệch chuẩn và khoảng 80%; đây không phải chẩn đoán, không phải mạng học sâu. Không có quy trình nạp checkpoint bên ngoài. `RecommenderAgent` dùng contextual bandit Thompson Sampling trên mâm ăn đã qua bộ lọc an toàn; mô hình khẩu vị Bayes cập nhật khi có phản hồi phù hợp, trọng số tiện ích 0,7 cho tiêu chí đường huyết và 0,3 cho hài lòng, trừ phạt. Đây là học trực tuyến một bước, không phải Q-learning hay multi-agent reinforcement learning.

`FoodCatalog` đọc JSON thực phẩm. `KnowledgeGraph` dùng NetworkX `DiGraph`, ghép bộ ba trong JSON với các nút/cạnh thực phẩm; lượt chạy có 85 nút, 153 cạnh. `Retriever` tự cài BM25 dựa trên âm tiết tiếng Việt và cặp âm tiết liền kề, không dùng embedding. `KnowledgeAgent` phối hợp đường đi KG và đoạn corpus. `ReportComposer` dùng mẫu diễn đạt; LLM tương thích API có thể được cấu hình cho diễn đạt/parse ý định, nhưng trong demo `LLM_PROVIDER=none`, `narrative_source=template`. Không nên mô tả đây là GraphRAG hay LLM bắt buộc.

Quy tắc an toàn S1–S11 nằm trong `SafetyAgent`, gồm tiền kiểm, lọc ứng viên, hậu kiểm và kiểm tra phản hồi. Hạ đường huyết dưới 70 mg/dL kích hoạt chặn; giá trị từ 240 mg/dL gây cảnh báo; dị ứng và giới hạn calo được kiểm tra. S5 có chế độ strict/relaxed/fallback; trường hợp fallback chọn tối đa năm mâm ít rủi ro kèm cảnh báo, **không chứng minh mọi mâm đều an toàn về y khoa**. Các câu hỏi liên quan thuốc/liều insulin được chuyển hướng tới bác sĩ. Mock CGM không kết nối thiết bị thực.

## 5. API và trạng thái

`main.py` cung cấp `/api/health`, `/api/meta`, `/api/foods`; quản lý `/api/users`, hồ sơ, sở thích, xuất/xóa dữ liệu; thêm/đọc glucose; tạo/xem recommendation và audit; ghi meal log, feedback; xem pending feedback, calories/today và history. FastAPI dùng Pydantic xác thực JSON. Một lượt gợi ý lưu recommendation và audit; một lượt ghi bữa ăn/feedback có thể cập nhật trạng thái predictor/bandit trong bảng `model_state` tùy cấu hình và hợp lệ dữ liệu.

## 6. Bằng chứng thực thi ngày 05/11/2026

- Môi trường `.venv` sẵn có, chạy `python -m pytest tests -q`: **32 passed**, một cảnh báo deprecation của Starlette, 2,90 giây. Đây là kết quả test phần mềm, không phải độ chính xác lâm sàng.
- Server được chạy với `DB_PATH=docs/verification_demo.db` và `LLM_PROVIDER=none`; GET `/api/health`: trạng thái `ok`, 62 food, KG 85 nút/153 cạnh, corpus 11 tài liệu/35 chunk, LLM không bật.
- Tạo người dùng demo #1 và hồ sơ tạm; POST recommendation với Gpre 130 mg/dL và câu hỏi bữa trưa trả `status=OK`, 2 lựa chọn, 3 đoạn chứng cứ, 12 sự kiện audit, `narrative_source=template`; một lựa chọn có Gpost dự báo 153,4 mg/dL. Đây chỉ là smoke test với dữ liệu giả.
- Giao diện thực tế: [trang chủ](demo_home.jpeg), [báo cáo gợi ý](demo_recommendation.jpeg). Không dùng ảnh mô phỏng thay giao diện.
- Kết quả 20 người dùng ảo ở `evaluation/results.md` được phân tích riêng trong [EXPERIMENT_RESULTS.md](EXPERIMENT_RESULTS.md).

## 7. Giới hạn

Không có nghiên cứu lâm sàng, dữ liệu bệnh nhân thật được xác minh, kiểm định ngoài tập mô phỏng, kết nối CGM thật, dự báo nguy cơ khởi phát bệnh, mô hình deep learning, Neo4j, vector DB, hoặc cơ chế tác tử phân tán. Khuyến nghị là hỗ trợ thông tin; không thay thế chuyên gia y tế. Nguồn tri thức là ghi chú diễn giải nội bộ cần thẩm định nội dung và phiên bản khi triển khai thực tế.
