# Tiến độ triển khai

| Mốc | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Baseline `aabcd64` | PASS | Windows 11, Python 3.13.6 từ `.venv`, 81 test đạt trong 5,42 giây, một cảnh báo Starlette TestClient. Exporter hiện hành 265 node và 619 cạnh. |
| N1 | PASS | Neo4j 5.26.35 Community chạy loopback với JDK 21, TCP, driver và `RETURN 1` trên database `neo4j` của instance cô lập. |
| N2 | PASS | Hai lượt sync trên DB sạch, diff rỗng, unique constraint trên `KGNode.id`, 0 cạnh `HAS_GI_LEVEL`. Restart và đọc lại không ghi vẫn có cùng đồ thị. |
| N3 | PASS | 126 so sánh path, truy vấn gạo lứt bốn cạnh từ driver/cypher-shell và ảnh Chrome. |
| N4 | PASS | Health, trace `QUERY_GRAPH`/ `EXPLAIN`, NetworkX chủ động, fallback startup và thiếu mật khẩu. |
| R1 | PASS | Catalog chung 11 tài liệu, 35 chunk, manifest hash và hồi quy BM25. |
| R2 | PASS | E5 trên CPU, 35 × 384, không cắt chunk. FAISS và NumPy cùng top 5 trên 4 smoke query, sai số tối đa 1,20 × 10⁻⁷. |
| R3 | PASS | RRF depth 10, hằng số 60, test tie, bảng rỗng và top-k. |
| R4 | PASS cho mã và test | Trace gạo lứt có 4 cạnh provenance, ca không có thực thể dùng ranking hybrid; kiểm thử vector lỗi chuyển BM25. |
| G1 | PASS smoke | `deepseek-flash` sinh câu trả lời từ public context, 743 token do provider báo. Chế độ vẫn opt-in. |
| G2 | PASS cho kiểm thử | Kiểm schema, đủ ý, ID trong context, văn bản canonical và đoạn được duyệt cho câu hỏi. Prompt v1 có lượt phải fallback vì sai schema. |
| G3 | PASS cho kiểm thử | Kiểm lại Safety với cả đầu ra và fallback, từ chối khi thiếu căn cứ. Suite sau Phase 3 đạt 93 test. |
| E1 | Đã khóa | 50 câu đã duyệt, gồm 15 Dev và 35 Test. Runner đối chiếu mã câu, nhãn, span và đường KG. Nhãn được AI hỗ trợ. [Khóa benchmark](../../evaluation/project_completion/benchmark_lock.json) |
| E2–E3 | Đã đo | Ba chế độ đánh giá có kết quả riêng. Bốn phương pháp retrieval và bốn profile phản hồi dùng cùng split và cấu hình đã khóa. [Tổng kết](../../evaluation/project_completion/FINAL_EVALUATION_SUMMARY.md) |
| A1 | PASS | Collector thử nghiệm nối request, call cha/con và task ID. Phủ 606/606 request đo. |
| A2 | Đã đo | M0 NetworkX/Neo4j, M1, lỗi tiêm và tải 1/4/8 đã chạy. Phép đo DeepSeek hàng loạt có riêng số lượt sinh, fallback, token và E2E latency. [Đánh giá phản hồi](../../evaluation/project_completion/RESPONSE_EVALUATION.md) |
| A3 | PASS cho kịch bản đã chạy | Chrome qua Neo4j, M0, S1, citation và no_evidence. Feedback/M1 qua benchmark HTTP. DeepSeek trực tuyến và fallback Neo4j có artifact riêng. |

[Neo4j demo](NEO4J_DEMO.md) · [Kết quả Neo4j](../../evaluation/project_completion/neo4j_evidence.json)

Sau Phase 1 chạy 81 test. Sau Phase 2 chạy 84 test. [Corpus manifest](../../evaluation/project_completion/corpus_manifest.json) · [Vector smoke](../../evaluation/project_completion/vector_smoke.json)

[DeepSeek smoke](../../evaluation/project_completion/deepseek_smoke.json)

[Câu hỏi và nhãn đã duyệt](../../evaluation/project_completion/BENCHMARK_REVIEW.md) · [Qrels đã khóa](../../evaluation/project_completion/qrels_draft.json) · [Đối chiếu 51 câu thi](../project_audit/11-examination-question-mapping.md)

Sau Phase 4 và Phase 5 chạy lại suite 93 test. Lượt nghiệm thu bộ RAG thu thập và chạy 96 test, gồm ba ca mới của profile nghiên cứu. [Log hồi quy](../../evaluation/project_completion/regression_run.txt) · [Benchmark Agent/Performance](../../evaluation/project_completion/REPORT.md) · [Chrome](../../evaluation/project_completion/ui_smoke.json)
