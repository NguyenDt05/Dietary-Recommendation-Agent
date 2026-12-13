# Ánh xạ nguồn công khai sang nghiệp vụ

## Catalog, khẩu phần và đồ thị

Đã nạp đầy đủ [foods.json](../../backend/data/foods.json) bằng [FoodCatalog](../../backend/app/catalog.py) và kiểm các trường của toàn bộ 62 món. Catalog phiên bản `0.2` có 151 bí danh đã chuẩn hóa và 12 bí danh có nhiều ID khi tra bản có dấu. Tra không dấu cũng có 12 chuỗi ánh xạ nhiều ID. Dinh dưỡng tính trên 100 g phần ăn được đã chế biến. Tham chiếu dinh dưỡng của cả 62 món có trạng thái `unverified_estimate`. Chưa có GI riêng từng món đạt `verified`.

| Nhóm | Số món | Hợp các mức gram trong nhóm |
| --- | ---: | --- |
| `carb` | 16 | 40, 60, 80, 100, 150, 200, 250, 300 |
| `protein` | 19 | 50, 80, 100, 120, 150, 200 |
| `veg` | 15 | 150, 200, 250, 300 |
| `fruit` | 8 | 100, 150, 200, 250 |
| `snack` | 4 | 15, 20, 30, 50, 100, 200, 250 |

Các tập trên là hợp theo nhóm. Mỗi `food_id` có tập `portions` riêng và `default_portion` nằm trong tập đó. Nạp đủ 155 cặp món–khẩu phần và kiểm từng cặp. Mâm chính hiện dùng vai trò `carb`, `protein`, `veg`. Bữa phụ dùng `fruit` hoặc `snack` hoặc kết hợp hai nhóm. Có 9 mã chế biến, 4 tag catalog và 8 mã dị ứng. `MealLogIn` hiện hỗ trợ ghi món thực tế với gram trong miền API rộng hơn. Quy tắc khẩu phần rời rạc của chatbot áp dụng cho đề xuất chỉnh mâm. [MealPlannerAgent](../../backend/app/agents/meal_planner.py) · [Schema hiện tại](../../backend/app/schemas.py)

- **Đơn vị** — Chuẩn nội bộ dùng gram. Đổi `kg` sang `g` theo hệ mét, đọc dấu thập phân tiếng Việt và phân số trước khi xác thực. Với “lạng”, định nghĩa rõ quy ước 100 g trong bảng đơn vị dự án và hỏi lại khi ngữ cảnh mơ hồ. Tách đơn vị đường huyết `mg/dL`, `mmol/L` khỏi khối lượng thực phẩm. [Hàm dinh dưỡng và đường huyết](../../backend/app/nutrition.py)
- **Đơn vị đếm** — `unit_hint` là chuỗi hiển thị gần đúng theo món, có bát, đĩa, quả, lát, miếng, khúc, hộp, cốc và nắm. Dùng bảng ánh xạ có phiên bản theo từng `food_id` nếu cặp số–đơn vị được xác nhận và khối lượng thuộc `portions`. Hai lát bánh mì trắng tương ứng khoảng 60 g theo hint, còn `1 cốc ≈ 200 ml` của sữa đậu nành không cung cấp phép quy đổi ml sang g. Với “nửa bát cơm”, mức 75 g từ hint của cơm trắng nằm ngoài `[100, 150, 200]`, nên hỏi lại mức hợp lệ. Kích thước order `S/M/L` và số người/suất của nguồn phải giữ ở trường nguồn cho đến khi có ánh xạ rõ ràng.
- **Graph** — Từ [kg_triples.json](../../backend/data/kg_triples.json) và toàn bộ catalog, [KnowledgeGraph](../../backend/app/kg/graph.py) dựng được 265 nút và 619 cạnh, gồm 62 `Food`, 155 `Portion`, 155 `HAS_PORTION`, 310 `HAS_NUTRIENT` và 62 `HAS_NUTRITION_SOURCE`. Ngoài ra có liên kết dị ứng, cách chế biến, nhóm và đường cơ chế, với nguồn của từng cạnh. Tệp [Cypher xuất sẵn](../../backend/data/knowledge_graph.cypher) có thêm một `HAS_GI_LEVEL` so với graph dựng từ catalog hiện tại. Freeze snapshot catalog, triples và graph runtime cùng revision. Dựng lại và đối chiếu export trước khi lấy cạnh làm chứng cứ. [Đồng bộ Neo4j và NetworkX](../../backend/app/kg/neo4j_graph.py)

## Schema nghiệp vụ đề xuất

`intent` nhận một trong 15 nhãn dưới đây. Dữ liệu lưu `slots` tách theo vai trò như `food_id`, `from_food_id`, `to_food_id`, `food_ids`, `item_ref`, `meal_type`, `target_grams`, `delta_grams`, `portion_step`, `nutrient`, `criterion`, `option_ref`, `topic`. Các slot có thể chứa `span`, giá trị bề mặt đã nói và nguồn `explicit`, `state` hoặc `missing`. `dialogue_act` và `expected_action` lưu nhu cầu làm rõ, từ chối, đọc dữ liệu, đề xuất chỉnh sửa hoặc xác nhận. Nhãn intent và quyết định có thực thi được là hai trường riêng.

| Intent | Điều kiện gán và nguồn ưu tiên | Slot hoặc trạng thái để định tuyến |
| --- | --- | --- |
| `MEAL_RECOMMENDATION` | Người dùng xin món hoặc bữa phù hợp. Chỉ dùng lượt gợi ý món thực sự trong nguồn công khai. Bổ sung kịch bản mục tiêu của dự án | `meal_type`, `must_include`, `avoid`, tùy chọn mục tiêu. Gợi ý cá nhân cần hồ sơ và bối cảnh đường huyết qua Coordinator |
| `FOOD_SUBSTITUTION` | Taskmaster có tín hiệu đổi và xác định được món cũ–mới vào đúng vai trò. Dựng thêm các mẫu tiếp nối còn thiếu | `from_food_id` hoặc `item_ref`, `to_food_id`, mâm đang hoạt động. Hỏi làm rõ khi nhiều món có thể là món cũ |
| `FOOD_ADDITION` | Taskmaster nêu thêm một món vào mâm đã có. Một đơn hàng mới hoặc topping của món không tự đạt điều kiện này | `food_id`, `target_grams` tùy chọn, mâm hiện tại. Dùng `default_portion` chỉ khi hành vi đã định nghĩa rõ và đáp lại bằng mức cụ thể |
| `FOOD_REMOVAL` | Taskmaster có thao tác bỏ món đang hiện diện. Điều kiện tránh một món khi gợi ý bữa mới thuộc intent gợi ý và slot `avoid` | `food_id` hoặc `item_ref`, mâm hiện tại |
| `PORTION_INCREASE` | Câu diễn đạt rõ chiều tăng, kể cả tăng đến mốc tuyệt đối. Taskmaster cung cấp cấu trúc, gram phải theo catalog | `item_ref`, `current_grams`, `delta_grams`, `target_grams` hoặc `portion_step` |
| `PORTION_DECREASE` | Câu diễn đạt rõ chiều giảm, kể cả giảm đến mốc tuyệt đối. Bổ sung mẫu vì bộ lọc thử chưa tìm thấy lượt phù hợp | Các slot như tăng, giới hạn mức nhỏ nhất theo từng món |
| `PORTION_CHANGE` | Đặt mức mục tiêu khi câu chỉ yêu cầu đổi mức, ví dụ cấu trúc “đổi thành [khối lượng]”. Chiều tăng/giảm nêu rõ được ưu tiên gán nhãn tương ứng | `item_ref`, `target_grams`, `current_grams` từ trạng thái nếu cần |
| `FOOD_COMPARISON` | So sánh hai món thật theo tiêu chí ăn uống. Restaurant search nói về giá/dịch vụ chỉ dùng tham chiếu cấu trúc | Hai `food_id`, `criterion` và cơ sở so sánh 100 g hoặc phần chỉ định |
| `EXPLAIN_RECOMMENDATION` | Giải thích lý do hệ thống đã gợi ý món/mâm. Bổ sung với ngữ cảnh report của dự án | `report_id`, `option_ref`, `food_id` hoặc chủ đề giải thích |
| `GLUCOSE_PREDICTION` | Yêu cầu ước lượng đường huyết cá nhân cho mâm/khẩu phần. Tạo dữ liệu nhận diện và định tuyến theo luồng hiện có | Mâm tham chiếu, `meal_type`, hồ sơ, đường huyết trước ăn theo kênh đã xác thực |
| `NUTRITION_QUERY` | Hỏi kcal, carb, đạm, xơ, béo hoặc GI của một món hay mâm. Bổ sung với catalog | `food_id` hoặc mâm, `nutrient`, `target_grams` hoặc cơ sở 100 g nếu hỏi chung. GI cần nguồn xác minh riêng |
| `CONFIRM_MEAL` | Taskmaster có xác nhận đúng đối tượng vừa được đề nghị. Lời đồng ý với giờ giao hàng, giá, hoặc lời “được” ngoài ngữ cảnh không đủ để commit | `option_ref`, `plan_version`, trạng thái `pending_confirmation` và quyền sở hữu |
| `HEALTH_KNOWLEDGE` | Hỏi kiến thức sức khỏe hoặc dinh dưỡng nói chung. Chọn chủ đề độc lập với benchmark RAG và lấy câu trả lời qua nguồn nội bộ | `topic`, routed evidence hoặc `no_evidence`. Câu cần cảnh báo đi qua kiểm tra an toàn |
| `GREETING` | MASSIVE `general_greet` sau khi duyệt nghĩa câu | Không cần slot nghiệp vụ |
| `OUT_OF_SCOPE` | MASSIVE báo thức/thời tiết và đối chứng gần miền như đặt giao hàng. Không gán mặc định cho yêu cầu y tế rủi ro | Có thể lưu lý do từ chối. Không gọi tool thao tác mâm |

## Ánh xạ khóa nguồn

| Nguồn | Trường đầu vào | Cách dùng |
| --- | --- | --- |
| Taskmaster-2 | `speaker`, `conversation_id`, `index`, `segments` | Giữ thứ tự. Dùng USER làm mẫu mục tiêu, ASSISTANT và các lượt trước làm ngữ cảnh. `name.item` là ứng viên thực thể, hướng thao tác phải lấy từ câu và trạng thái trước đó. Giữ `instruction_id` để rà trùng mẫu. |
| FoodOrdering | `SRC`, cây `EXR`/`TOPALIAS` | Phân biệt món, topping và số lượng bằng độ sâu cây, giữ scope phủ định. Xem như tham chiếu trong v1. |
| VN-SLU | `dish_name`, `meal`, `ingredient`, `number_of_serving(s)` | Có thể chiếu thành món, loại bữa, thành phần và số suất khi mở lại nguồn. Liên kết span trong câu và giữ tên slot gốc để truy vết. |
| MASSIVE | `utt`, `annot_utt`, `intent`, `id`, `partition` | Gán GREETING hoặc OUT_OF_SCOPE khi ý nghĩa phù hợp. Giữ ID SLURP, split và provenance upstream. `takeaway_query` chỉ gán gợi ý món khi câu thực sự nói về chọn món để ăn và qua rà soát nghiệp vụ. |
| ViWOZ | Dialogue act, belief state, goal theo bài báo | Tham chiếu mô hình trạng thái. Chưa có khóa tệp để viết adapter. |

Liên kết thực thể bằng bí danh có ranh giới từ, ưu tiên cụm tên dài. Khi có nhiều ứng viên, giới hạn theo mâm và vai trò rồi hỏi lại nếu vẫn mơ hồ. Khi thay món trong mẫu công khai, chọn cùng vai trò ngữ nghĩa và kiểm tra cách chế biến, dị ứng, món cần tránh và tính khả dụng của mức gram. Giữ quan hệ giữa các lần nhắc cùng thực thể trong cả hội thoại. Mẫu nghiệp vụ cần thực thi chỉ có món và mức gram giải được từ catalog. Câu thiếu dữ kiện có thể giữ để dạy hành vi hỏi lại, với slot thiếu được đánh dấu và không phát lệnh thay đổi.
