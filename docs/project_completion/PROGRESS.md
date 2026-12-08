# Tiến độ triển khai

| Mốc | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Baseline `aabcd64` | PASS | Windows 11, Python 3.13.6 từ `.venv`, 81 test đạt trong 5,42 giây, một cảnh báo Starlette TestClient. Exporter hiện hành 265 node và 619 cạnh. |
| N1 | PASS | Neo4j 5.26.35 Community chạy loopback với JDK 21, TCP, driver và `RETURN 1` trên database `neo4j` của instance cô lập. |
| N2 | PASS | Hai lượt sync kiểm toàn bộ nhãn, thuộc tính và cạnh, diff rỗng. Unique constraint trên `KGNode.id`, 0 cạnh `HAS_GI_LEVEL`. |
| N3 | PASS cho driver/shell | 126 so sánh path, truy vấn Cypher gạo lứt bốn cạnh ghi từ driver và cypher-shell. |
| N4 | PASS | Health, trace `QUERY_GRAPH`/ `EXPLAIN`, NetworkX chủ động, fallback startup và thiếu mật khẩu. |

[Neo4j demo](NEO4J_DEMO.md) · [Kết quả Neo4j](../../evaluation/project_completion/neo4j_evidence.json)
