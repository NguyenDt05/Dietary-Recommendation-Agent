# 03 · Knowledge Graph và Neo4j

**NetworkX VERIFIED. Neo4j thuộc trường hợp 3 trong môi trường kiểm định.** Cấu hình local đã chọn Neo4j và có thông tin xác thực, nhưng `verify_connectivity()` báo `ServiceUnavailable`. Lượt khởi tạo không ghi dữ liệu đồ thị, có audit `NEO4J_FALLBACK_NETWORKX`, Health HTTP 200 xác nhận NetworkX 265 node và 619 edge. Có Neo4j driver thực, mã đồng bộ và wiring vào Knowledge Agent. Truy vấn và đồng bộ Neo4j trên server thật **BLOCKED** trong phiên này. Kiểm tra thêm cổng Bolt local thấy không có listener và Docker daemon không khả dụng. [Factory](../../backend/app/services.py#L50) · [Kết nối](../../backend/app/kg/neo4j_graph.py#L23) · [Demo và test](10-testing-demo.md)

## Mô hình dữ liệu và nguồn

- `kg_triples.json` lưu nút cơ chế và kết quả, cạnh có `s,r,o,source`. `foods.json` cung cấp 62 món, dinh dưỡng trên 100 g, mã dị ứng, nguồn, cách chế biến và khẩu phần. Node `Source` có metadata URL, version, reference code và status. Ghi chú corpus là tóm tắt nội bộ. Nguồn USDA ở mức đối chiếu, cạnh ADA nối tài liệu hướng dẫn với Condition. Nhiều trị số dinh dưỡng hiện là dữ liệu danh mục nội bộ; GI cần trạng thái verified mới sinh cạnh từ Food. [KG JSON](../../backend/data/kg_triples.json#L1) · [Danh mục](../../backend/data/foods.json#L35) · [Logic dựng graph](../../backend/app/kg/graph.py#L30)
- Node có `id`, `label`, `type` và tùy loại có `polarity`, `grams`, `unit`, `code` hoặc provenance. Edge có `relation`, `source` và có thể có `value`, `unit`, `per_grams`, `status`, `reference_code` hoặc `is_default`. NetworkX dùng `DiGraph` có hướng nên một cặp đỉnh chỉ giữ một bộ thuộc tính cạnh. Neo4j dùng `:KGNode` và label theo type, quan hệ được gắn type Cypher. [NetworkX](../../backend/app/kg/graph.py#L17) · [Neo4j sync](../../backend/app/kg/neo4j_graph.py#L48)
- Đếm trên graph đã dựng: Food 62, Portion 155, Source 11, Allergen 8, Nutrient 5, NutrientProperty 4, GILevel 3, PhysiologicalEffect 9, FoodGroup 2, CookingMethod 2, GlycemicOutcome 2, EnergyOutcome 1, Condition 1. Quan hệ: HAS_NUTRIENT 310, HAS_PORTION 155, HAS_NUTRITION_SOURCE 62, COOKED_BY 31, BELONGS_TO 20, HAS_ALLERGEN 20, RELATED_TO 8, AFFECTS 5, LEADS_TO 5, RICH_IN 2, PROVIDES_GUIDANCE_FOR 1. Đếm được 0 cạnh HAS_GI_LEVEL trong bản dữ liệu hiện có. Kết quả `backend/export_kg_cypher.py --check` xác nhận snapshot hiện hành. [API Health](../../backend/app/main.py#L97) · [Exporter](../../backend/export_kg_cypher.py#L73)

| Subject | Predicate | Object | Source của cạnh |
| --- | --- | --- | --- |
| `F_COM_GAO_LUT` | `BELONGS_TO` | `GRP_WHOLE_GRAIN` | `note_whole_grains` |
| `GRP_WHOLE_GRAIN` | `RICH_IN` | `NUT_FIBER` | `note_whole_grains` |
| `NUT_FIBER` | `AFFECTS` | `EFF_SLOW_CARB_ABSORPTION` | `note_fiber` |
| `EFF_SLOW_CARB_ABSORPTION` | `RELATED_TO` | `OUT_SMALL_RISE` | `note_fiber` |
| `F_COM_TRANG` | `HAS_NUTRIENT` | `NUTRIENT_FIBER` | `SRC_LEGACY_FOODS` |
| `SRC_ADA_PLATE` | `PROVIDES_GUIDANCE_FOR` | `COND_DIABETES` | `SRC_ADA_PLATE` |

Bốn cạnh đầu giải thích đường đi bốn bước trả qua `POST /api/chat` với câu hỏi về cơm gạo lứt. Các triple lấy từ dữ liệu repo đã dựng bằng NetworkX. [Tag gạo lứt và Food](../../backend/data/foods.json#L109) · [Triple cơ chế](../../backend/data/kg_triples.json#L46) · [Cạnh động](../../backend/app/kg/graph.py#L44)

## Đồng bộ và truy vấn

Ở startup Neo4j, driver dùng URI/user/password/database từ môi trường và thử kết nối với connection timeout 5 giây. `_sync` tạo unique constraint `KGNode.id`, dùng `UNWIND` và `MERGE` cho node/edge theo lô, cập nhật thuộc tính, đồng thời dọn cạnh GI legacy và bỏ nhãn Nutrient cũ ở các node được chỉ định. Đồng bộ có thao tác ghi, nên probe kiểm định bỏ qua `_sync` trong tiến trình. Đồ thị đang lưu có thể giữ node hoặc cạnh đã bị xóa khỏi nguồn nếu không nằm trong nhóm dọn cụ thể. Snapshot Cypher có thể kiểm tra đồng nhất với exporter. [Neo4j sync](../../backend/app/kg/neo4j_graph.py#L37) · [Snapshot](../../backend/data/knowledge_graph.cypher)

Cypher dưới đây rút gọn ý chính của truy vấn `explain_food`. `$food_id` và `$outcome_types` là tham số, cutoff mặc định 4, kiểm tra miền 1–10 trước khi đưa vào mẫu. Phần chạy thực còn lọc toàn bộ node/cạnh theo schema và sắp xếp theo loại kết quả, số nút cơ chế, độ dài và thứ tự ổn định. NetworkX dùng `all_simple_paths` và lấy tối đa một đường good, một đường caution. [Cypher hiện hành](../../backend/app/kg/neo4j_graph.py#L95) · [NetworkX scoring](../../backend/app/kg/graph.py#L111)

```cypher
MATCH p=(f:KGNode {id: $food_id})-[*1..4]->(o:KGNode)
WHERE o.type IN $outcome_types
  AND all(n IN nodes(p) WHERE n:KGNode)
  AND all(r IN relationships(p) WHERE r.relation IS NOT NULL)
RETURN [n IN nodes(p) | n.label] AS labels,
       [r IN relationships(p) | r.source] AS sources
```

Knowledge gọi `explain_food()` khi giải thích mâm hoặc khi chat gọi QUERY_GRAPH, rồi dùng nguồn trên đường đi để lọc BM25 theo doc ID trong luồng mâm. Fallback **lúc khởi động** áp dụng cho nhóm lỗi Neo4j được bắt. Thiếu mật khẩu khi đã chọn Neo4j gây lỗi cấu hình. Nếu Neo4j rớt **sau startup**, Knowledge có thể bị bỏ qua ở luồng gợi ý, chat có thể thiếu đường và `/api/health` vẫn gọi `kg.stats()` qua backend đã chọn. Chưa có tự động chuyển backend cho từng truy vấn. Test Neo4j hiện dùng fake session/record, kiểm tra shape MERGE và cách xếp đường, và mock lỗi kết nối. [Knowledge Agent](../../backend/app/agents/knowledge_agent.py#L45) · [Fallback giải thích](../../backend/app/agents/coordinator.py#L292) · [Health](../../backend/app/main.py#L97) · [Test fake Neo4j](../../tests/test_knowledge_graph.py#L89)
