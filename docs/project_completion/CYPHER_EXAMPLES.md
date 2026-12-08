# Property graph và Cypher

Trong property graph, node có label và thuộc tính dạng khóa–giá trị. Relationship có hướng, type và thuộc tính riêng. Trong Project, node `(:KGNode:Food {id: 'F_COM_GAO_LUT'})` biểu diễn một món ăn. Cạnh `HAS_NUTRIENT` có thể mang `value`, `unit`, `per_grams`, `source` và `status`. Cần đọc các thuộc tính này cùng nhau để hiểu đơn vị và nguồn.

## Patient và Disease trên instance học tập riêng

Chạy toàn bộ khối sau trên instance/database demo trống tách khỏi Neo4j của Project. Hai bản ghi là ví dụ giả lập phục vụ học Cypher.

```cypher
CREATE (:Patient {id: 'DEMO_P01', display_name: 'Demo patient'});

MERGE (d:Disease {id: 'DEMO_D01'})
ON CREATE SET d.name = 'Type 2 diabetes';

MATCH (p:Patient {id: 'DEMO_P01'}), (d:Disease {id: 'DEMO_D01'})
MERGE (p)-[r:HAS_DEMO_DIAGNOSIS]->(d)
SET r.source = 'classroom_example';

MATCH (p:Patient)-[r:HAS_DEMO_DIAGNOSIS]->(d:Disease)
WHERE p.id = 'DEMO_P01'
RETURN p.display_name AS patient, d.name AS disease, r.source AS provenance;
```

`CREATE` thêm node mới mỗi lần. `MERGE` tìm pattern đã có hoặc tạo khi thiếu. `MATCH` tìm pattern, `WHERE` lọc kết quả và `SET` ghi thuộc tính. Khi làm bài thực hành cần chạy lặp, dùng `MERGE` theo khóa định danh và constraint duy nhất để tránh trùng node.

## Truy vấn read-only trên đồ thị nghiệp vụ

```cypher
MATCH (f:KGNode:Food {id: 'F_COM_GAO_LUT'})-[r:HAS_NUTRIENT]->(n:KGNode)
RETURN n.id AS nutrient, r.value AS value, r.unit AS unit,
       r.per_grams AS per_grams, r.source AS source, r.status AS status
ORDER BY nutrient;

MATCH p=(:KGNode:Food {id: 'F_COM_GAO_LUT'})-[*1..4]->(o:KGNode)
WHERE o.type IN ['GlycemicOutcome', 'EnergyOutcome']
  AND all(n IN nodes(p) WHERE n:KGNode)
  AND all(r IN relationships(p) WHERE r.relation IS NOT NULL)
RETURN [n IN nodes(p) | n.id] AS nodes,
       [r IN relationships(p) | type(r)] AS relations,
       [r IN relationships(p) | r.source] AS sources
ORDER BY length(p), nodes, relations;
```

Lượt chạy trên Neo4j Community trả đường gạo lứt → ngũ cốc nguyên hạt → chất xơ → hấp thu carbohydrate chậm → đỉnh đường huyết nhỏ hơn. Đây là đường diễn giải trong KG với provenance cục bộ trên từng cạnh. [Kết quả cypher-shell](../../evaluation/project_completion/neo4j_cypher_shell.txt)
