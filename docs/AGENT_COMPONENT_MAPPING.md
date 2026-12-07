# Ánh xạ tác tử và thành phần

Quy ước: 9 agent chuyên môn kế thừa `Agent`; thêm `Coordinator` điều phối là 10 thành phần theo README. Đây là kiến trúc phối hợp tập trung. Đường dẫn bên dưới tính từ gốc project.

| Thành phần | File/lớp | Nguồn vào → kết quả | Phối hợp và trạng thái |
|---|---|---|---|
| Coordinator | `backend/app/agents/coordinator.py:Coordinator` | Yêu cầu API → `Report`, audit; meal log/feedback → cập nhật | Gọi agent theo chuỗi; `Message`/`Message`, timeout; DB. Không kế thừa `Agent`. |
| Profile | `backend/app/agents/profile_agent.py:ProfileAgent` | user ID → hồ sơ, sở thích, giới hạn | DB, gửi ngữ cảnh cho planner/safety. |
| Glucose context | `backend/app/agents/glucose_agent.py:GlucoseContextAgent` | Gpre và bản ghi → ngữ cảnh glucose | DB, gửi Gpre cho safety/predictor. |
| Intent | `backend/app/agents/intent_agent.py:IntentAgent` | câu hỏi tự nhiên → ý định/chủ đề | LLM tùy chọn; rule fallback. |
| Meal planner | `backend/app/agents/meal_planner.py:MealPlannerAgent` | catalog, hồ sơ, sở thích → ứng viên | Catalog 62 món/thuộc tính. |
| Predictor | `backend/app/agents/predictor.py:GlucosePredictorAgent` | Gpre, hồ sơ, 9 đặc trưng mâm → mean, SD, khoảng 80% Gpost | Bayes linear; `model_state` SQLite; phản hồi đủ điều kiện cập nhật. |
| Safety | `backend/app/agents/safety_agent.py:SafetyAgent` | hồ sơ, glucose, ứng viên, báo cáo, feedback → chặn/lọc/cảnh báo | Quy tắc S1–S11; PRE_CHECK/FILTER/POST_CHECK/FEEDBACK_CHECK. |
| Recommender | `backend/app/agents/recommender.py:RecommenderAgent` | ứng viên đã lọc, dự báo, taste → thứ hạng | Thompson Sampling hoặc rule baseline; feedback cập nhật posterior. |
| Knowledge | `backend/app/agents/knowledge_agent.py:KnowledgeAgent` | món/chủ đề → KG path và BM25 chunks | NetworkX, retriever, corpus; không truy cập Neo4j. |
| Report composer | `backend/app/agents/report_composer.py:ReportComposer` | lựa chọn, dự báo, chứng cứ, cảnh báo → văn bản báo cáo | Mẫu tiếng Việt, LLM tùy chọn cho diễn đạt. |

## Chuyển giao nhiệm vụ

1. API gọi coordinator và tạo `task_id`.
2. Profile, glucose context, intent cung cấp ngữ cảnh; safety tiền kiểm.
3. Planner sinh ứng viên; predictor ước lượng Gpost; safety lọc S5.
4. Recommender xếp hạng; knowledge bổ sung chứng cứ; safety hậu kiểm; composer tạo báo cáo.
5. API trả JSON, lưu recommendation/audit. Khi người dùng ghi bữa đã ăn và Gpost/phản hồi, coordinator chạy kiểm tra phản hồi rồi cập nhật M0/bandit theo cấu hình.

Các agent là các lớp Python trong cùng một tiến trình dịch vụ. Không có giao thức peer-to-peer, bỏ phiếu tập thể, quy hoạch tự chủ dài hạn, hay chia sẻ memory ngoài dữ liệu SQLite. Kết quả của tác tử trước là payload cho bước kế tiếp; coordinator quyết định nhánh và điều kiện dừng. Đây là cơ chế đa tác tử có phân vai và giao tiếp thông điệp, với mức tự chủ giới hạn.

## Ánh xạ khái niệm nghiên cứu

- **Dự báo**: predictor dự báo nồng độ đường huyết sau ăn; không xác suất mắc bệnh.
- **Học tăng cường**: contextual bandit dùng feedback một bước, không có trạng thái chuyển tiếp/return nhiều bước.
- **RAG**: retrieval BM25/KG cung cấp chứng cứ cho câu trả lời; LLM không bắt buộc.
- **An toàn**: rule hard constraint và lọc mềm; fallback vẫn cần cảnh báo, không bảo đảm y khoa.
- **Cá nhân hóa**: posterior ở phạm vi cá nhân hoặc quần thể tùy `CoordinatorConfig`; cold start dựa trên prior giả định.
