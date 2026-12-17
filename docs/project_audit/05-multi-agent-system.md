# 05 · Multi-Agent System

**VERIFIED · 10 agent nghiệp vụ và một Coordinator tập trung.** Factory tạo chín agent trước Coordinator rồi đăng ký Chatbot vào cùng dict. Coordinator là bộ điều phối, có thể gọi 11 thành phần nếu đếm riêng vai trò điều phối. SQLite, Knowledge Graph, Retriever, MockCGMAdapter và LLM client là công cụ hoặc dịch vụ dùng bởi agent. [Lắp ghép](../../backend/app/services.py#L85) · [Lớp cơ sở](../../backend/app/agents/base.py#L33)

| Agent | File/Class | Mục tiêu và trách nhiệm | Input | Output | Công cụ | Agent tương tác qua Coordinator | Điều kiện kích hoạt |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Profile | [ProfileAgent](../../backend/app/agents/profile_agent.py#L14) | Đọc hồ sơ, khẩu vị, bữa gần đây, sổ calo | user, thời gian, Cmax tùy lệnh | Profile, preferences, ledger, recent foods | SQLite, FoodCatalog | Glucose Context, Planner, Recommender nhận dữ liệu qua Coordinator | GET_PROFILE đầu lượt, CALORIE_LEDGER lúc ghi bữa hoặc xem calo |
| Glucose Context | [GlucoseContextAgent](../../backend/app/agents/glucose_agent.py#L36) | Gpre, quy đổi đơn vị, xu hướng từ lịch sử | Gpre/đơn vị/CGM flag, user, giờ | GlucoseContext: nguồn, trend, unusual | SQLite, MockCGMAdapter | Safety rồi Predictor | BUILD_CONTEXT trước bữa |
| Intent | [IntentAgent](../../backend/app/agents/intent_agent.py#L44) | Chuẩn hóa yêu cầu, món muốn/tránh và cờ y tế | Câu hỏi, use_llm | MealIntent và cờ lỗi LLM | Regex, FoodCatalog, LLM tùy cấu hình | Safety, Planner | PARSE_INTENT nếu có câu hỏi |
| Meal Planner | [MealPlannerAgent](../../backend/app/agents/meal_planner.py#L18) | Sinh tổ hợp có khẩu phần theo ngân sách, giảm carb theo cờ | Hồ sơ, khẩu vị, ý định, calo còn, loại bữa | Candidate, cap, meal budget, diagnostics | Danh mục, hàm nutrition, tổ hợp top-k | Predictor, Safety và Recommender | GENERATE sau pre-check |
| Glucose Predictor | [GlucosePredictorAgent](../../backend/app/agents/predictor.py#L27) | Dự báo từng mâm và học M0 từ phản hồi phù hợp | Mâm, Gpre, loại bữa, hồ sơ, liều ghi nhận hoặc Δ quan sát | Prediction, features, version hoặc posterior update | NumPy M0, PyTorch M1, SQLite | Safety, Recommender, Chatbot gián tiếp | PREDICT trước lọc, UPDATE trong feedback |
| Recommender | [RecommenderAgent](../../backend/app/agents/recommender.py#L25) | Xếp hạng mâm đã lọc, cân bằng glucose và khẩu vị | Candidate, dự báo, context, cờ explore hoặc satisfaction | Top mâm, score, estimated taste, version | Thompson Sampling, Bayes, SQLite, rule policy | Safety cung cấp tập hành động, Knowledge giải thích top mâm | RANK sau lọc, UPDATE khi có feedback phù hợp |
| Knowledge | [KnowledgeAgent](../../backend/app/agents/knowledge_agent.py#L42) | Truy hồ sơ tri thức, đường KG, trích evidence | Mâm, topics, query hoặc food ID | Paths, evidence, notes | NetworkX/Neo4j, BM25 | Chatbot, Safety và Composer gián tiếp | EXPLAIN/TOPIC_EVIDENCE hoặc SEARCH_HEALTH/QUERY_GRAPH |
| Safety | [SafetyAgent](../../backend/app/agents/safety_agent.py#L27) | Kiểm tra đầu vào, lọc, kiểm định báo cáo và phản hồi | GlucoseContext, profile, mâm, dự báo, báo cáo, feedback | Quyết định, tập mâm, notice, violations | Luật S1–S11, catalog, lookup chunk | Planner, Predictor, Recommender, Knowledge theo dữ liệu Coordinator cấp | PRE_CHECK, FILTER, POST_CHECK, FEEDBACK_CHECK |
| Report Composer | [ReportComposer](../../backend/app/agents/report_composer.py#L46) | Dựng văn bản theo báo cáo và tùy chọn viết lại | Report đã qua luồng kiểm tra, cờ polish | Narrative, source, lỗi LLM nếu có | Template, LLM, kiểm tra số/tên món | Safety và Knowledge gián tiếp | COMPOSE lúc hoàn tất báo cáo |
| Chatbot | [ChatbotAgent](../../backend/app/agents/chatbot_agent.py#L53) | Phân tuyến kiến thức, KG, hỏi đáp kỹ thuật, dự báo/gợi ý | Message, history, ngữ cảnh user tùy chọn | Status, answer, sources hoặc references, tool calls, report ID tùy nhánh | HealthChat, luật, DeepSeek chọn tool, allowlist, Coordinator | Knowledge hoặc chạy lại workflow gợi ý | REPLY từ `POST /api/chat` |

Luồng gợi ý là task decomposition định nghĩa trong mã, task allocation tĩnh theo tên/lệnh và nhánh điều kiện. Topology hình sao nội tiến trình. `Message` có sender, receiver, type, task ID, payload, timeout, ID, timestamp. `Agent.handle` chọn handler, xác nhận kết quả dict; Coordinator kiểm tra loại và sender trước khi dùng kết quả. Chatbot có thể gọi lại Coordinator, còn route calo gọi Profile trực tiếp, nên không phải mọi lời gọi nội bộ đều đi qua `Coordinator.call`. [Message](../../backend/app/agents/base.py#L12) · [Điều phối](../../backend/app/agents/coordinator.py#L74) · [Chat lồng](../../backend/app/agents/chatbot_agent.py#L414) · [Route calo](../../backend/app/main.py#L250)

Mức tự chủ cục bộ nằm ở chọn mâm, cổng Safety, chọn công cụ giới hạn và xếp hạng thích nghi. Các tác vụ nhỏ như đọc hồ sơ, quy đổi đơn vị và trình bày báo cáo chủ yếu thực thi workflow định sẵn. Agent không tự tạo nhiệm vụ ngoài handler, thương lượng trực tiếp hoặc lập kế hoạch nhiều bước. Bộ nhớ ngắn hạn là payload/request và lịch sử chat phía client, bộ nhớ dài hạn là hồ sơ, measurements, posterior và audit trong SQLite. Lợi ích có thể bảo vệ là phân nhiệm, kiểm thử lỗi riêng, thay backend qua interface và theo dõi từng bước. Chưa có so sánh Single Agent bằng thực nghiệm. [Config workflow](../../backend/app/agents/coordinator.py#L44) · [Lịch sử chat](../../frontend/app.js#L213) · [State](../../backend/app/db.py#L79)

## Sơ đồ kiến trúc

```mermaid
flowchart LR
    Web["Frontend HTML và JavaScript"] --> API["FastAPI"]
    API --> Co["Coordinator"]
    API --> SQL["SQLite"]
    Co --> SQL
    Co --> Profile["Profile"]
    Co --> Context["Glucose Context"]
    Co --> Intent["Intent"]
    Co --> Safety["Safety"]
    Co --> Planner["Meal Planner"]
    Co --> Predictor["Glucose Predictor"]
    Co --> Rank["Recommender"]
    Co --> Knowledge["Knowledge"]
    Co --> Report["Report Composer"]
    Co --> Chat["Chatbot"]
    Chat -. "Tool qua Coordinator" .-> Co
    Chat --> H["HealthChat và JSON tóm tắt"]
    Intent --> DS["DeepSeek tùy cấu hình"]
    Chat --> DS
    Report --> DS
    Knowledge --> NX["NetworkX mặc định ở mã"]
    Knowledge -. "Cấu hình tùy chọn" .-> Neo["Neo4j"]
    Knowledge --> BM["BM25 trên corpus"]
    Predictor --> M0["M0 Bayesian"]
    Predictor -. "Cấu hình tùy chọn" .-> M1["M1 PyTorch"]
    Profile --> SQL
    Context --> SQL
    Predictor --> SQL
    Rank --> SQL
```

## Sequence của lượt gợi ý và phản hồi

```mermaid
sequenceDiagram
    participant UI as Frontend
    participant API as FastAPI
    participant C as Coordinator
    participant P as Profile
    participant G as Glucose Context
    participant I as Intent
    participant S as Safety
    participant M as Meal Planner
    participant V as Glucose Predictor
    participant R as Recommender
    participant K as Knowledge
    participant X as Report Composer
    participant D as SQLite
    UI->>API: POST recommendations kèm Bearer
    API->>C: recommend
    C->>P: GET_PROFILE
    C->>G: BUILD_CONTEXT
    opt Yêu cầu có câu hỏi
        C->>I: PARSE_INTENT
    end
    C->>S: PRE_CHECK
    alt Cần xác nhận hoặc block
        opt Block do Gpre thấp
            C->>D: Lưu Gpre nếu persist
            C->>K: TOPIC_EVIDENCE
        end
        C->>X: COMPOSE báo cáo cảnh báo
        opt Báo cáo BLOCKED có persist
            C->>D: Lưu báo cáo
        end
    else Cho phép sinh mâm
        C->>D: Lưu Gpre nếu persist
        C->>M: GENERATE
        opt Có ứng viên
            C->>V: PREDICT
            C->>S: FILTER
            opt Còn ứng viên
                C->>R: RANK
                C->>K: EXPLAIN và TOPIC_EVIDENCE
                Note right of K: KG paths và BM25
                C->>S: POST_CHECK
            end
        end
        C->>X: COMPOSE
        C->>D: Lưu báo cáo nếu persist
    end
    C-->>API: Report
    API-->>UI: JSON và hiển thị
    opt Người dùng chọn mâm và gửi phản hồi
        UI->>API: POST meal-log
        API->>C: log_meal
        C->>D: Lưu bữa đã ăn
        C->>P: CALORIE_LEDGER
        UI->>API: POST feedback
        API->>C: submit_feedback
        C->>S: FEEDBACK_CHECK
        opt Feedback đủ điều kiện
            C->>V: UPDATE M0
            C->>R: UPDATE khẩu vị nếu đủ điều kiện
        end
        C->>D: Lưu feedback
        C-->>UI: Qua API, kết quả và cảnh báo
    end
```

Trace Chrome ghi 12 bản ghi giao tiếp, theo thứ tự từ GET_PROFILE đến COMPOSE. Audit ghi thời điểm, task, receiver, loại, ok, ms và detail lỗi. Timeout mặc định 30 giây mỗi call, thread pool 8 worker, lỗi Safety fail closed. Predictor có lần thử lại theo nghiệp vụ và Recommender có fallback rule. Không thấy queue durable, retry/backoff chung, hard cancellation hoặc failover Coordinator. [Timeout và audit](../../backend/app/agents/coordinator.py#L69) · [Trace](10-testing-demo.md) · [Reliability](09-security-reliability.md)
