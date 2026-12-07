# Knowledge Graph: nguồn dữ liệu, nhập và truy vấn

Đồ thị này phục vụ nghiên cứu; hệ thống chưa được kiểm chứng lâm sàng. `foods.json` có 62 món và các giá trị dinh dưỡng trên 100 g kế thừa từ bản 0.1. Chưa có ánh xạ từng món/từng chất tới bản ghi USDA FoodData Central. Vì vậy các giá trị này được gắn `unverified_estimate`, `url: null`, `version: 0.1` và `reference_code` là ID nội bộ của món, **không phải FDC ID**. Các giá trị GI cũ cũng chưa có mã phép đo theo món; mọi `gi_reference` có GI đều ở trạng thái chưa xác minh, và đồ thị không tạo cạnh `HAS_GI_LEVEL` từ chúng.

## Nguồn và schema

| Thành phần | Nguồn thực tế và vai trò |
| --- | --- |
| Food, Nutrient, Allergen, Portion | [foods.json](../backend/data/foods.json#L1), bảng nguồn tại [dòng 35](../backend/data/foods.json#L35), tham chiếu từng món từ [dòng 94](../backend/data/foods.json#L94). Giá trị và mã dị ứng/khẩu phần do danh mục nội bộ cung cấp, chưa được đối chiếu bản ghi gốc. |
| Source: USDA | [FoodData Central](https://fdc.nal.usda.gov/) là nguồn đối chiếu tương lai, chỉ mang trạng thái `reference_only`. USDA dùng FDC ID cho từng bản ghi thực phẩm; không gán nguồn USDA cho số liệu cũ nếu chưa tìm đúng bản ghi và dạng chế biến. Xem [API Guide](https://fdc.nal.usda.gov/api-guide/) và [Data Documentation](https://fdc.nal.usda.gov/data-documentation/). |
| Source: ADA, Condition | [ADA Eating Well & Managing Diabetes](https://diabetes.org/food-nutrition/eating-healthy) hỗ trợ hướng dẫn đĩa ăn chung cho người đái tháo đường. Cạnh `SRC_ADA_PLATE -[:PROVIDES_GUIDANCE_FOR]-> COND_DIABETES` chỉ nối **tài liệu hướng dẫn** với tình trạng bệnh, không khẳng định một món cụ thể điều trị bệnh. |
| Source: tiếng Việt | Bài viết Vinmec từ [health_sources.json](../backend/data/health_sources.json#L1) được ghi là nguồn nền `background_only`; không gán số dinh dưỡng hay kết luận y khoa của món cho bài viết này. |
| Cơ chế và kết quả đường huyết kế thừa | [kg_triples.json](../backend/data/kg_triples.json#L1) và các [ghi chú corpus](../backend/data/corpus/README.md#L1). Ghi chú là bản diễn giải nội bộ, chưa phải trích dẫn nguyên văn hoặc xác nhận lâm sàng. Các cạnh này giữ để tương thích luồng giải thích hiện có; cần đối chiếu từng cạnh với tài liệu gốc trước khi sử dụng trong kết luận y khoa. |

Node dùng `KGNode.id` duy nhất và nhãn kiểu `Food`, `Nutrient`, `Allergen`, `Portion`, `Condition`, `Source` cùng các kiểu giải thích kế thừa. Bốn khái niệm định tính như “giàu chất xơ” trong [kg_triples.json](../backend/data/kg_triples.json#L18) được gắn `NutrientProperty`, tách khỏi `Nutrient` định lượng. Quan hệ mới là `Food -[:HAS_NUTRIENT {value, unit, per_grams:100, source, reference_code, status}]-> Nutrient`, `Food -[:HAS_ALLERGEN]-> Allergen`, `Food -[:HAS_PORTION {is_default}]-> Portion` và `Food -[:HAS_NUTRITION_SOURCE]-> Source`. `Source` có `url`, `version`, `reference_code`, `status` khi dữ liệu đó tồn tại. `url: null` nghĩa là chưa có URL bản ghi, không được hiểu là USDA đã xác nhận. [Mã dựng đồ thị](../backend/app/kg/graph.py#L30) và [cạnh theo món](../backend/app/kg/graph.py#L62) là nguồn chính của schema. [FoodCatalog](../backend/app/catalog.py#L22) kiểm tra nguồn, khẩu phần, mã dị ứng và giá trị không âm khi nạp.

Phân nhóm `F_BI_DO_HAP` thành carbohydrate thay vì rau không tinh bột theo [phân nhóm carbohydrate của ADA](https://diabetes.org/food-nutrition/understanding-carbs). Mọi phân nhóm còn lại vẫn dựa trên danh mục nội bộ, cần rà soát riêng từng món. Cạnh `RICH_IN`/`HAS_PROPERTY` tính bằng ngưỡng số chỉ sinh khi nguồn dinh dưỡng có trạng thái `verified`; cạnh GI chỉ sinh khi tham chiếu GI được xác minh trong [graph.py](../backend/app/kg/graph.py#L82).

## Tạo và nhập Neo4j

Từ thư mục gốc dự án:

```powershell
.venv\Scripts\python backend\export_kg_cypher.py
.venv\Scripts\python backend\export_kg_cypher.py --check
cypher-shell -f backend/data/knowledge_graph.cypher
```

File [knowledge_graph.cypher](../backend/data/knowledge_graph.cypher#L1) được tạo bởi [export_kg_cypher.py](../backend/export_kg_cypher.py#L41). Nó tạo ràng buộc duy nhất `KGNode.id` và dùng `MERGE` cho từng node/quan hệ, nên nhập lại cùng file không nhân bản dữ liệu. Khi nâng từ bản 0.1, các câu lệnh ở đầu file xóa riêng cạnh GI kế thừa có `source: note_gi_gl` và bỏ nhãn `Nutrient` cũ khỏi bốn node định tính. Các node/cạnh cũ khác không được tự dọn; nếu thay đổi dữ liệu nguồn, hãy kiểm tra bản ghi cũ trong Neo4j trước khi kết luận đã đồng bộ hoàn toàn.

Ví dụ truy vấn chỉ đọc:

```cypher
MATCH (f:Food {id: 'F_COM_GAO_LUT'})-[r:HAS_NUTRIENT]->(n:Nutrient)
RETURN f.label, n.label, r.value, r.unit, r.per_grams, r.source, r.status;

MATCH (f:Food {id: 'F_COM_GAO_LUT'})-[:HAS_NUTRITION_SOURCE]->(s:Source)
RETURN s.label, s.url, s.version, s.reference_code, s.status;

MATCH (f:Food {id: 'F_COM_GAO_LUT'})-[:HAS_PORTION]->(p:Portion)
RETURN p.grams ORDER BY p.grams;
```

## Agent truy vấn ở đâu

[services.py dòng 49–60](../backend/app/services.py#L49) nạp `FoodCatalog` và `kg_triples.json`, dựng NetworkX rồi chọn backend qua `KG_BACKEND` ([config.py dòng 77](../backend/app/config.py#L77)). Với `KG_BACKEND=neo4j`, [neo4j_graph.py dòng 48](../backend/app/kg/neo4j_graph.py#L48) đồng bộ cùng node/cạnh bằng `MERGE`; không cần nhập file Cypher thủ công để ứng dụng dùng Neo4j. NetworkX truy đường bằng [graph.py dòng 115](../backend/app/kg/graph.py#L115), Neo4j truy bằng [neo4j_graph.py dòng 94](../backend/app/kg/neo4j_graph.py#L94). [KnowledgeAgent dòng 55–61](../backend/app/agents/knowledge_agent.py#L55) gọi `kg.explain_food()`, rồi tra ghi chú RAG theo `source` của cạnh. Phần giải thích này vẫn dựa trên ghi chú kế thừa và chưa phải bằng chứng lâm sàng đã xác nhận.

Kiểm tra nhất quán và truy vấn: [tests/test_knowledge_graph.py](../tests/test_knowledge_graph.py#L14). Test kiểm tra dữ liệu và hình dạng lệnh đồng bộ Neo4j; môi trường hiện tại chưa chạy kiểm thử nhập hai lần trên máy chủ Neo4j thật. Ngoài đồ thị, [meal_planner.py](../backend/app/agents/meal_planner.py#L40) và [coordinator.py](../backend/app/agents/coordinator.py#L440) chỉ dùng GI đã xác minh để ưu tiên món hoặc phát cảnh báo “GI cao”. Phép tính GL kế thừa trong [nutrition.py](../backend/app/nutrition.py#L40) vẫn dùng GI ước lượng để giữ hợp đồng API/số liệu nghiên cứu hiện tại; không xem GL này là giá trị đã được xác minh.
