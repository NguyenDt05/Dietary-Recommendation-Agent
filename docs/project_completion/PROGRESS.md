# Tiến độ triển khai

| Mốc | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Baseline `aabcd64` | PASS | Windows 11, Python 3.13.6 từ `.venv`, 81 test đạt trong 5,42 giây, một cảnh báo Starlette TestClient. Exporter hiện hành 265 node và 619 cạnh. |
| N1 | PASS | Neo4j 5.26.35 Community chạy loopback với JDK 21, TCP, driver và `RETURN 1` trên database `neo4j` của instance cô lập. |
| N2 | PASS | Hai lượt sync kiểm toàn bộ nhãn, thuộc tính và cạnh, diff rỗng. Unique constraint trên `KGNode.id`, 0 cạnh `HAS_GI_LEVEL`. |
| N3 | PASS cho driver/shell | 126 so sánh path, truy vấn Cypher gạo lứt bốn cạnh ghi từ driver và cypher-shell. |
| N4 | PASS | Health, trace `QUERY_GRAPH`/ `EXPLAIN`, NetworkX chủ động, fallback startup và thiếu mật khẩu. |
| R1 | PASS | Catalog chung 11 tài liệu, 35 chunk, manifest hash và hồi quy BM25. |
| R2 | PASS | E5 trên CPU, 35 × 384, không cắt chunk. FAISS và NumPy cùng top 5 trên 4 smoke query, sai số tối đa 1,20 × 10⁻⁷. |
| R3 | PASS | RRF depth 10, hằng số 60, test tie, bảng rỗng và top-k. |
| R4 | PASS cho mã và test | Trace gạo lứt có 4 cạnh provenance, ca không có thực thể dùng ranking hybrid; kiểm thử vector lỗi chuyển BM25. |
| G1 | PASS smoke | `deepseek-flash` sinh câu trả lời từ public context, 743 token do provider báo. Chế độ vẫn opt-in. |
| G2 | PASS cho kiểm thử | Kiểm schema, đủ ý, ID trong context, văn bản canonical và đoạn được duyệt cho câu hỏi. Hai lượt với prompt v1 bị đưa về fallback vì sai schema. |
| G3 | PASS cho kiểm thử | Kiểm lại Safety với cả đầu ra và fallback, từ chối khi thiếu căn cứ. Suite sau Phase 3 đạt 93 test. |
| E1 | DRAFT / BLOCKED | Bộ dự thảo do agent soạn có 50 câu, kiểm tự động 15 Dev/35 Test và toàn bộ chunk. Người dùng báo bộ câu hỏi của họ chưa được gửi. Chờ tiếp nhận và rà soát trước khi khóa nhãn. |
| E2–E3 | BLOCKED | Runner và cách tính đã chuẩn bị. Chưa chấm tập Test, chưa chạy DeepSeek hàng loạt, chưa có chấm tay. |

[Neo4j demo](NEO4J_DEMO.md) · [Kết quả Neo4j](../../evaluation/project_completion/neo4j_evidence.json)

Sau Phase 1 chạy 81 test. Sau Phase 2 chạy 84 test. [Corpus manifest](../../evaluation/project_completion/corpus_manifest.json) · [Vector smoke](../../evaluation/project_completion/vector_smoke.json)

[DeepSeek smoke](../../evaluation/project_completion/deepseek_smoke.json)

[Câu hỏi và đáp án dự thảo](../../evaluation/project_completion/BENCHMARK_REVIEW.md) · [Qrels dự thảo](../../evaluation/project_completion/qrels_draft.json) · [Đối chiếu đề thi](../project_audit/11-examination-question-mapping.md)
