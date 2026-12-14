# Kế hoạch tích hợp chatbot huấn luyện cục bộ

Giai đoạn 17/12/2026 gồm khảo sát, thử tải và lập kế hoạch. Dự kiến giữ FastAPI và Coordinator làm điểm điều phối. Chatbot nhận mô hình NLU cục bộ, parser slot và bộ theo dõi trạng thái hội thoại. Bayesian M0, bộ dự báo PyTorch M1 hiện có, Neo4j và fallback NetworkX tiếp tục phục vụ các agent. Chế độ chatbot mới chạy offline, kể cả nhánh gợi ý, giải thích và kiến thức sức khỏe.

## Điểm nối trong dự án hiện tại

Luồng hiện tại là `POST /api/chat → Coordinator.chat → ChatbotAgent.REPLY`. [ChatRequest](../../backend/app/schemas.py) nhận `message`, tối đa 8 lượt `history` và tùy chọn `user_id`, `meal_type`, `g_pre`. [FastAPI](../../backend/app/main.py) xác minh Bearer khi có `user_id`. Chatbot hiện dùng luật, lịch sử chuỗi và tùy cấu hình có router LLM hoặc RAG. Nhánh gợi ý/dự báo gọi `Coordinator.recommend` và `_meal_tool` hiện lấy phương án đầu trong report. Chưa có trạng thái mâm có phiên bản dùng xuyên lượt để sửa hoặc xác nhận.

| Thành phần hiện tại | Trách nhiệm ở luồng offline dự kiến |
| --- | --- |
| [ChatbotAgent](../../backend/app/agents/chatbot_agent.py) | Kiểm nội dung cần xử lý an toàn, gọi NLU/parser cục bộ, dùng state để giải tham chiếu, định tuyến action và trả lời theo template tiếng Việt. Giữ đường dẫn thông tin dự án hiện có qua luật. |
| [IntentAgent](../../backend/app/agents/intent_agent.py) | `PARSE_INTENT` phục vụ gợi ý và `MealIntent` hiện chỉ biểu diễn `MEAL_RECOMMENDATION`/ `OTHER`. Giữ schema này, đưa 15 intent chatbot vào kiểu nội bộ riêng và chiếu xuống `MealIntent` khi gọi luồng gợi ý. Tái dùng logic alias và cờ y khoa khi phù hợp. |
| [ProfileAgent](../../backend/app/agents/profile_agent.py) và [GlucoseContextAgent](../../backend/app/agents/glucose_agent.py) | Tải hồ sơ/sở thích, sổ calo và bối cảnh đường huyết cho người dùng đã xác thực. Ưu tiên dữ liệu backend, xử lý thiếu dữ kiện qua hỏi lại. |
| [MealPlannerAgent](../../backend/app/agents/meal_planner.py) | Sinh mâm gợi ý theo flow hiện tại. Bổ sung nhánh tạo ứng viên từ mâm nháp và thao tác đã kiểm, tái dùng catalog, tính dinh dưỡng và quy tắc vai trò. |
| [GlucosePredictorAgent](../../backend/app/agents/predictor.py) | Dự báo trên đúng mâm hoặc lựa chọn đang được nhắc, qua Bayesian M0 hoặc M1 theo cấu hình có sẵn. Gọi dự báo chỉ đọc khi người dùng hỏi xem trước. |
| [SafetyAgent](../../backend/app/agents/safety_agent.py) | Tái dùng `PRE_CHECK`, `FILTER`, `POST_CHECK` cho ứng viên đã sửa. Kiểm dị ứng, món tránh và giới hạn của flow hiện tại trước khi đưa mâm vào trạng thái có thể xác nhận. |
| [RecommenderAgent](../../backend/app/agents/recommender.py) | Xếp hạng khi luồng gợi ý có nhiều ứng viên. Khi chỉnh một mâm cụ thể, Coordinator giữ đúng tham chiếu lựa chọn và chỉ chạy xếp hạng nếu cần chọn giữa nhiều phương án hợp lệ. |
| [KnowledgeAgent](../../backend/app/agents/knowledge_agent.py) và [HealthChat](../../backend/app/rag/health_chat.py) | `QUERY_GRAPH`, `EXPLAIN`, `SEARCH_HEALTH` và kiểm an toàn hiện có. Trả lời kiến thức qua corpus/nguồn đã duyệt, ghi liên kết chứng cứ hoặc `no_evidence`. Dinh dưỡng/so sánh tính từ catalog với nhãn ước tính và nguồn. |
| [ReportComposer](../../backend/app/agents/report_composer.py) | Dùng template cục bộ cho mâm, thay đổi, dự báo và giải thích. Không gọi chức năng viết lại báo cáo bằng provider trong profile chatbot offline. |
| [Coordinator](../../backend/app/agents/coordinator.py) | Quản lý thứ tự agent, giới hạn gọi, timeout và audit. Thêm điều phối nội bộ cho mâm chỉnh sửa để gọi lại kiểm tra và dự báo trên đúng ứng viên. Dùng luồng log meal hiện có sau xác nhận nghiệp vụ rõ ràng. |

## Xử lý nhiều lượt

1. **Nhận và định tuyến.** API kiểm danh tính. Kiểm tín hiệu an toàn trước khi dự báo hoặc chuyển mâm sang trạng thái có thể xác nhận. Phân loại câu, trích slot, giữ thao tác bằng cấu trúc có kiểu. Đối với yêu cầu gồm nhiều thao tác, chỉ xây tập thay đổi nguyên tử sau khi xác định đủ thứ tự, đối tượng và lượng. Nếu mơ hồ thì hỏi làm rõ.
2. **Tải state thuộc phiên.** Trạng thái server gồm `conversation_id`, chủ sở hữu hoặc phiên khách, `meal_type`, `report_id`, `option_ref`, danh sách mục `{item_ref, food_id, grams}`, mục được nhắc gần nhất, slot đang chờ, `plan_version` và trạng thái xác nhận. Chỉ dùng `history` của client làm ngữ cảnh ngôn ngữ. Báo cáo, số liệu và danh tính đáng tin cậy lấy từ backend. Phiên khách chỉ được thao tác nháp về mặt hội thoại, không ghi vào hồ sơ.
3. **Giải tham chiếu và chỉnh mâm nháp.** Ví dụ cấu trúc “giảm món đó” cần một mục được tham chiếu duy nhất và mức gram thấp hơn hợp lệ. Nếu không có mức thấp hơn, trả kết quả giải thích và giữ mâm hiện tại. “Đổi X thành Y” kiểm vai trò, mức gram và các ràng buộc từ profile, sau đó tính lại cả mâm. Trả bản xem trước cùng kết quả kiểm an toàn, dự báo hoặc lý do không thể hoàn tất. Nếu một agent lỗi, giữ nguyên bản nháp đã xác thực gần nhất và yêu cầu thử lại.
4. **Xác nhận có phiên bản.** Lưu một `pending_confirmation` gắn mâm và `plan_version`. Chỉnh món tiếp theo làm mất hiệu lực xác nhận cũ. “Chốt mâm” xác nhận lựa chọn trong phiên. Chỉ gọi `Coordinator.log_meal` khi người dùng yêu cầu rõ ghi nhận bữa đã ăn, có quyền, và đối tượng là đúng bản đã chốt. Dùng giới hạn bản ghi sẵn có, giao dịch và khóa idempotency theo phiên/phiên bản để retry hoặc request đồng thời không ghi trùng. Kiểm logging và việc cập nhật state trong cùng luồng đã xác định, để phục hồi được nếu một bước lỗi.
5. **Chuyển phiên.** Dùng state store phía server và cơ chế nhận diện phiên theo chủ thể. Nếu cần trao đổi `conversation_id` hoặc version qua API, thiết kế trường bổ sung tùy chọn và trả tương thích với client cũ. Không tái nhận một phiên của người khác chỉ dựa vào ID client gửi lên. Test song song hai tab, phiên khách, hết hạn phiên và reset khi bắt đầu mâm mới.

Tính nhất quán cần giữ giữa món và gram đã chốt, report/option, giá trị dự báo, bản ghi bữa, sổ calo và audit. Thao tác chỉ đọc gồm câu hỏi dinh dưỡng, so sánh, giải thích và dự báo xem trước. Dữ liệu huấn luyện chỉ dạy nhận diện và cập nhật state theo cấu trúc, còn câu trả lời lấy từ agent và nguồn cục bộ.

## Cấu hình chạy offline

- Sau khi tích hợp, bắt buộc đường `/api/chat` và các nhánh nó gọi chạy offline. Khi khởi tạo [services](../../backend/app/services.py), nạp artifact NLU từ đĩa và cấp `NullLLM` cho luồng chat, gồm cả IntentAgent và ReportComposer được gọi qua Coordinator. Cấu hình triển khai đặt `LLM_PROVIDER=none`, `RAG_DEEPSEEK_ENABLED=false`, tắt `use_llm` và `polish_report` cho luồng chat. Ràng buộc offline có hiệu lực kể cả khi môi trường có key hoặc provider được đặt cho một luồng khác.
- Luồng kiến thức dùng tra cứu cục bộ qua corpus hiện tại và Neo4j trên máy hoặc NetworkX. RAG có thể lấy đoạn trích hoặc dùng template với nguồn và trạng thái `no_evidence`. Tách nhánh tra [câu hỏi RAG có sẵn](../../backend/app/rag/generation.py) khỏi việc nhận diện intent và khỏi data pipeline. Chạy smoke khi chặn mạng Internet để kiểm không có lazy download model, embedding, tokenizer hoặc request gọi provider.
- Giữ cấu hình profile cũ cho các workflow hiện tại cần kiểm thử đối chiếu. Nếu bước tích hợp cần thay đổi bất kỳ file nào bị ghi hash trong benchmark lock, giữ kết quả benchmark cũ theo revision đã khóa. Ghi bằng chứng cho luồng chatbot offline ở đợt đánh giá riêng.

## Các mốc triển khai tiếp theo

| Mốc | Công việc | Điều kiện hoàn thành |
| --- | --- | --- |
| 1. Chuẩn bị dữ liệu | Xây CLI và manifest như [DATA_PREPROCESSING_PLAN.md](DATA_PREPROCESSING_PLAN.md). Thử mapping nhỏ và đóng băng catalog/ruleset. | Tải lại được nguồn chọn, mọi mẫu có provenance, 0 cặp món–gram không hợp lệ trong mẫu thực thi, 0 giao nhóm giữa các split. |
| 2. Hoàn thiện tập phát triển | Duyệt pilot và ghi histogram từ public, chỉ lấp khoảng trống thật. Xây và khóa bộ kiểm thử cuối riêng. | Có số mẫu đạt theo intent, slot, nguồn và split. Mọi mẫu sinh mới có lý do về khoảng trống. |
| 3. Huấn luyện NLU | Chạy ba thí nghiệm theo [TRAINING_PLAN.md](TRAINING_PLAN.md), đóng gói checkpoint và ngưỡng trên validation. | Có kết quả tái lập, inference CPU và đường fallback offline hoạt động. |
| 4. Tích hợp DST và MAS | Nối với Coordinator và các agent. Duy trì bảo mật endpoint, xác nhận theo version, hỗ trợ profile offline. | Qua test tiếp nối đổi/thêm/bỏ món, chỉnh mức gram, xem dự báo, truy vấn KG, hoàn tác thao tác khi agent lỗi, và xác nhận đồng thời không lặp bản ghi. |
| 5. Kiểm thử cuối và báo cáo | Chạy test đã khóa, kiểm hợp đồng API và demo với Internet bị chặn. | Báo cáo metric riêng cho intent, slot, DST, workflow và lỗi an toàn. Trình diễn thành công bằng Neo4j cục bộ hoặc fallback NetworkX. |

Ưu tiên test hiện có `test_chatbot_agent.py`, `test_health_chat.py`, `test_knowledge_graph.py`, `test_api.py`, `test_flows.py`, `test_security_integration.py` và `test_rag_generation.py`. Ở giai đoạn triển khai, thêm kiểm thử cho parser số/đơn vị và mơ hồ alias, trạng thái phiên, nlu thiếu checkpoint, xác nhận stale, retry và rollback khi SafetyAgent chặn. Dùng cả đầu vào API cũ và flow nhiều lượt mới.
