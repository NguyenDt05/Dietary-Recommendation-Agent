# 07 · Database, API và triển khai

## SQLite

| Bảng | Vai trò và liên kết |
| --- | --- |
| `users` | ID, tên hiển thị và ngày tạo. |
| `user_tokens`, `profiles`, `preferences` | Mỗi user tối đa một dòng từng bảng. Token lưu hash, hồ sơ và sở thích lưu JSON có timestamp. |
| `glucose_readings` | Nhiều số đo mỗi user, timestamp, mg/dL, nguồn, loại pre/post/other. |
| `recommendations` | Report ID, user, loại bữa, trạng thái, context, report/options JSON và model versions. |
| `meal_logs` | User và rec ID tham chiếu bằng FK, bữa đã ăn, adherence, món/tổng dinh dưỡng, Gpre và mean dự báo nếu có. Có index theo user và giờ. Một rec có thể được bảo vệ khỏi ghi trùng bằng logic ứng dụng, schema chưa UNIQUE theo rec ID. |
| `feedback` | FK tới bữa và user, UNIQUE cho meal_log_id, Gpost, rating, satisfaction, reward, cờ dùng cho học. |
| `model_state` | Khóa kép `scope_key, model_name`, posterior JSON, version và giờ, không có FK tới user. `delete_user` xóa scope cá nhân riêng. |
| `audit_log` | Log theo task ID, sender/receiver, loại, kết quả, ms và detail. Không có FK user. |

FK được bật bằng PRAGMA. History là bữa đã ghi với LEFT JOIN feedback, trong khi gợi ý riêng đọc theo rec ID. Export trả profile, preferences, glucose và history, với limit 10.000 mỗi danh sách. Export chưa bao gồm toàn bộ report, posterior và audit. Audit không bị cascade khi xóa user. [DDL](../../backend/app/db.py#L13) · [Delete user](../../backend/app/db.py#L165) · [History](../../backend/app/db.py#L347) · [Export](../../backend/app/main.py#L191)

## 22 route API nghiệp vụ

Các đường dẫn trong bảng có tiền tố `/api`. Tài liệu OpenAPI do FastAPI sinh thêm. Middleware yêu cầu Bearer hợp lệ và quyền sở hữu cho route cá nhân. `POST /chat` công khai khi thiếu user_id, có user_id thì xác minh token và chủ tài khoản bên trong handler. Schema request do Pydantic kiểm tra. Nhiều route trả dict trực tiếp, riêng gợi ý trả `Report.model_dump(mode="json")`; khai báo response schema OpenAPI chưa đầy đủ. [Middleware](../../backend/app/main.py#L57) · [Schema](../../backend/app/schemas.py#L17)

| Method và đường dẫn | Request → Response chính |
| --- | --- |
| GET `/health`, GET `/meta`, GET `/foods` | Public. Health trạng thái/backend/số record, meta mã dị ứng/cách nấu/tag, foods có query/group trả danh mục lọc. |
| GET `/knowledge/sources`, POST `/chat` | Danh sách nguồn và ngày review. `ChatRequest` → status, answer, sources/evidence/reference/tool_calls tùy nhánh. |
| POST `/users`, GET `/users` | `UserCreate` → 201 và access_token một lần. GET trả danh sách một tài khoản từ token. |
| GET `/users/{user_id}` | User, profile, preferences và BMI nếu có hồ sơ. |
| PUT `/users/{user_id}/profile` và `/users/{user_id}/preferences` | `ProfileIn` hoặc `PreferencesIn` → dữ liệu đã lưu, BMI cho profile. Food IDs lạ trong preferences trả 422. |
| DELETE `/users/{user_id}`, GET `/users/{user_id}/export` | 204 sau xóa, hoặc JSON user/profile/prefs/glucose/history. |
| POST/GET `/users/{user_id}/glucose` | `GlucoseIn` → 201/id/value_mgdl hoặc danh sách theo limit. |
| POST `/users/{user_id}/recommendations` | `RecommendationRequest` → `Report` 200, kể cả các trạng thái nghiệp vụ BLOCKED/NEED_CONFIRMATION/NO_CANDIDATES. |
| GET `/recommendations/{rec_id}`, GET `/recommendations/{rec_id}/audit` | Báo cáo đã lưu, hoặc audit rows theo task. |
| POST `/recommendations/{rec_id}/meal-log` | `MealLogIn` → 201/meal_log_id/adherence/kcal/ledger. |
| POST `/meal-logs/{meal_log_id}/feedback` | `FeedbackIn` → 201, Gpost, sai số, satisfaction/reward, notices, cập nhật posterior. |
| GET `/users/{user_id}/pending-feedback`, GET `/users/{user_id}/calories/today`, GET `/users/{user_id}/history` | Bữa đang chờ, sổ calo hôm nay hoặc lịch sử. |

Các lỗi nghiệp vụ được map tới 404, 409, 504, 500 hoặc 400, FastAPI trả 422 khi sai schema. Truy cập sai danh tính cho các ca kiểm tra trả 401 hoặc 403. Frontend tạo tài khoản ở trang lần đầu nếu chưa có token, có nút tạo thêm và chuyển tài khoản trong cùng trình duyệt. [Định nghĩa route](../../backend/app/main.py#L97) · [Error mapping](../../backend/app/main.py#L31) · [Onboarding](../../frontend/app.js#L275)

## Trace HTTP đã chạy

Với Uvicorn và Chrome headless, đăng ký user thử, lưu hồ sơ, tab gợi ý nhập bữa trưa/Gpre 120/cơm gạo lứt. `submitRecommendation` gửi JSON với Bearer, route `recommend()` gọi Coordinator. Audit xác nhận chuỗi Profile → Glucose Context → Intent → Safety:PRE_CHECK → Meal Planner → Predictor M0 → Safety:FILTER → Recommender → Knowledge:EXPLAIN → Knowledge:TOPIC_EVIDENCE → Safety:POST_CHECK → Composer. Mâm đầu có dự báo mean 142,6 mg/dL, ba chunk chứng cứ, `narrative_source=template`. API trả 200 và UI render. Sau đó ghi mâm 201, feedback 201, History 200 và có dòng trên UI. [JS gợi ý](../../frontend/app.js#L429) · [API gợi ý](../../backend/app/main.py#L220) · [Audit và số đo demo](10-testing-demo.md)

Trên API với cấu hình M1, cùng kiểu payload đi qua cùng Coordinator và trả `M1-MLP`, kèm S5 info. Trình duyệt hiện gửi `message/history` trong tab chat, nên demo cá nhân dùng tab Gợi ý; muốn gọi dự báo cá nhân qua chat API cần bổ sung user_id, meal_type, g_pre và token của user. [Chat UI](../../frontend/app.js#L213) · [Chat API](../../backend/app/main.py#L116) · [Ngữ cảnh bắt buộc](../../backend/app/agents/chatbot_agent.py#L414)

## Triển khai và tái lập

- **VERIFIED** · `python run_server.py` khởi Uvicorn, mặc định loopback:8000, sửa HOST/PORT qua biến môi trường. FastAPI lifespan nạp DB, catalog, KG, RAG, LLM và checkpoint tùy cấu hình, mount frontend tĩnh cùng origin. [Entry point](../../run_server.py#L10) · [Lifespan](../../backend/app/main.py#L41) · [Static mount](../../backend/app/main.py#L267)
- **PARTIAL** · Có `.env.example`, env override và `requirements.txt` phần lớn là version tối thiểu. Không thấy lockfile dịch vụ, image/container cho stack, pipeline CI/CD hoặc cấu hình reverse proxy/TLS trong cây Git của commit kiểm định. Raw CGMacros và CSV đã xử lý có ở máy thử, bị ignore trong Git. Checkpoint được theo dõi trong Git, đường tạo dữ liệu và huấn luyện có tài liệu. [Config](../../backend/app/config.py#L15) · [Dependencies](../../requirements.txt) · [Ignore](../../.gitignore) · [Dataset](../../docs/DATASETS.md)
- **PARTIAL · Health** · Báo version, trạng thái đối tượng LLM, số món, graph/corpus. Trường LLM available phản ánh client được cấu hình, HTTP 200 với fallback NetworkX vẫn là hành vi dự kiến. Chưa có readiness riêng cho M1, DeepSeek hay kiểm tra SQLite lỗi I/O. `kg.stats()` có thể lỗi khi backend Neo4j rớt sau startup. [Health](../../backend/app/main.py#L97) · [LLM describe](../../backend/app/llm/client.py#L125) · [Neo4j stats](../../backend/app/kg/neo4j_graph.py#L86)
