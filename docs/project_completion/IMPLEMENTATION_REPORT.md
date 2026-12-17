# Báo cáo triển khai Phase 1–5

## Kết quả và phần chờ

| Task | Kết quả | Bằng chứng |
| --- | --- | --- |
| N1–N4 | PASS | Neo4j Community 5.26.35 trên cổng loopback riêng. Probe `RETURN 1`, hai lượt sync trên database demo bắt đầu trống, unique constraint, diff rỗng và 126 ca đối chiếu đường đi. Sau restart, đọc lại đủ đồ thị trước khi sync. Driver, cypher-shell và Chrome xác nhận đường gạo lứt bốn cạnh. Startup fallback báo NetworkX, thiếu mật khẩu bị từ chối. [Driver/API](../../evaluation/project_completion/neo4j_evidence.json) · [Shell](../../evaluation/project_completion/neo4j_cypher_shell.txt) · [Chrome](../../evaluation/project_completion/ui_smoke.json) |
| R1–R4 | PASS cho code, smoke và hồi quy | 11 tài liệu, 35 chunk ID cũ. BM25, E5/Vector, Hybrid RRF và KG-enhanced Hybrid đều có entry point. E5 trên CPU, FAISS/NumPy cùng top 5 ở bốn smoke query. Nguồn ngoài corpus nằm trong provenance của đường KG. Chất lượng của bốn phương pháp có bảng chính thức trên Dev và Test. [Kết quả truy xuất](../../evaluation/project_completion/RETRIEVAL_EVALUATION.md) [Manifest](../../evaluation/project_completion/corpus_manifest.json) · [Vector smoke](../../evaluation/project_completion/vector_smoke.json) |
| G1–G3 | PASS cho pipeline và ca nghiệm thu | DeepSeek `deepseek-flash` trả lời từ `note_plate_method#1`, kiểm schema, đoạn hỗ trợ đầy đủ, ID trong context và Safety. Mock chặn ID sai, đoạn lệch, thay số/điều kiện và chạy fallback. Scope hiện tại có chín mẫu câu công khai cùng các biến thể duyệt trước. Nội dung người dùng, history và hồ sơ giữ cục bộ ở profile RAG. [DeepSeek smoke](../../evaluation/project_completion/deepseek_smoke.json) · [Cấu hình phạm vi](../../backend/app/rag/public_knowledge.json) |
| E1 | Đã khóa | Bộ 50 câu đã duyệt, gồm 15 Dev và 35 Test. Runner kiểm hash, QID, family, qrels, span và đường KG. Nhãn được AI hỗ trợ. [Bản rà](../../evaluation/project_completion/BENCHMARK_REVIEW.md) · [Khóa](../../evaluation/project_completion/benchmark_lock.json) |
| E2–E3 | Đã đo | Runtime dùng profile cục bộ với nhánh mặc định và nhánh allowlist. Retrieval chạy độc lập. RAG nghiên cứu chạy qua FastAPI, có smoke Dev và kết quả Test chính thức. [Tổng kết](../../evaluation/project_completion/FINAL_EVALUATION_SUMMARY.md) |
| A1 | PASS | Dùng audit SQLite hiện có, bổ sung mã tương quan request và call cha/con qua collector thử nghiệm. 606/606 request ghép được trace. |
| A2 | Đã đo | 606/606 tác vụ và điều phối đạt kỳ vọng trong benchmark Agent lịch sử, 0/112 vi phạm theo các ca có kiểm an toàn trực tiếp. Tách 70 ca lỗi được tạo chủ đích khỏi tỷ lệ ổn định. Phép đo RAG dùng mẫu số riêng. [Bảng Agent](../../evaluation/project_completion/REPORT.md) · [Bảng RAG](../../evaluation/project_completion/RESPONSE_EVALUATION.md) |
| A3 | PASS cho diễn tập | Chrome thật trên fixture SQLite qua Neo4j, gợi ý M0, S1, KG chat, RAG có citation và từ chối. Bộ chạy HTTP kiểm feedback, M1 và lỗi dự kiến. [Ảnh Chrome](../../evaluation/project_completion/neo4j_chat_chrome.png) · [Runbook](DEFENSE_RUNBOOK.md) |

## Kiểm thử và đối chiếu

| Mốc | Kết quả |
| --- | --- |
| Baseline `aabcd64` | 81 pass, một cảnh báo Starlette TestClient, 5,42 giây. |
| Phase 1 | 81 pass. Neo4j thật và exporter chạy ngoài suite. |
| Phase 2 | 84 pass. E5 thật và parity FAISS/NumPy chạy ngoài suite. |
| Phase 3 | 93 pass. Có smoke DeepSeek riêng. |
| Phase 4–5 | 93 pass, 0 fail, 0 skip. Lượt hồi quy gần nhất 11,23 giây. Exporter khớp 265 node/619 cạnh. |
| Nghiệm thu RAG | 96 collect, 96 pass, 0 fail, 0 skip. Có 3 test mới cho profile nghiên cứu. [Log đầy đủ](../../evaluation/project_completion/regression_run.txt) |

Bản ngân hàng thi song ngữ đánh số 1–51 đã được đọc nguyên văn. Câu 36 là MDP lý thuyết. Câu 39–42 thuộc tiểu luận ứng dụng và chỉ đối chiếu các phần trực tiếp liên quan đến repo. [Mapping nguyên văn](../project_audit/11-examination-question-mapping.md) · [Bảng kế hoạch đã cập nhật](IMPLEMENTATION_PLAN.md)

## Manifest thay đổi

- **Thêm mã và test** gồm `backend/app/rag/ranking.py`, `backend/app/rag/generation.py`, `backend/app/rag/public_knowledge.json`, `backend/app/telemetry.py`, `requirements-retrieval.txt`, `tests/test_retrieval_ranking.py` và `tests/test_rag_generation.py`.
- **Thêm tài liệu** gồm `PROGRESS.md`, `IMPLEMENTATION_REPORT.md`, `NEO4J_DEMO.md`, `CYPHER_EXAMPLES.md`, `DEFENSE_RUNBOOK.md` trong `docs/project_completion/`.
- **Thêm công cụ, dữ liệu nhãn dự thảo và bằng chứng** trong `evaluation/project_completion/` gồm các runner `verify_neo4j.py`, `smoke_deepseek.py`, `benchmark_knowledge.py`, `benchmark_agents.py`, `ui_smoke.py`, các manifest, qrels, báo cáo, JSON kết quả, trace nén, output shell và ảnh Chrome.
- **Sửa** `.env.example`, `README.md`, `docs/DEEP_LEARNING.md`, `docs/project_completion/IMPLEMENTATION_PLAN.md`, `docs/project_audit/11-examination-question-mapping.md`, `backend/app/config.py`, `db.py`, `main.py`, `services.py`, `agents/chatbot_agent.py`, `agents/coordinator.py`, `agents/knowledge_agent.py`, `kg/graph.py`, `kg/neo4j_graph.py`, `llm/client.py` và `rag/retriever.py`. Kế hoạch và mapping có sẵn trong workspace ở dạng untracked trước triển khai, nay được ghi vào commit Phase 4.
- **Xóa** 0 file.

Các commit triển khai theo thứ tự `c7a55de` Neo4j, `235c6b1` retrieval, `1b8a77f` RAG, `14483cd` chuẩn bị benchmark và mapping, `bc6f0d6` instrumentation. Bằng chứng nghiệm thu và tài liệu demo nằm trong commit kế tiếp trên nhánh local.

## Tệp nghiệm thu benchmark RAG

- Thêm bản khóa, adapter nghiên cứu chỉ dùng trong evaluator, công cụ chấm ngoại tuyến, log hồi quy và ba test. [Bản khóa](../../evaluation/project_completion/benchmark_lock.json) · [Adapter](../../evaluation/project_completion/research_rag.py) · [Chấm offline](../../evaluation/project_completion/score_benchmark_responses.py) · [Test](../../tests/test_benchmark_research.py)
- Hoàn thiện bộ câu hỏi JSONL, qrels, bảng duyệt và kiểm chứng nguồn. Thêm ba báo cáo đánh giá và các tệp JSON/JSONL của runtime, retrieval, Dev smoke, Test response và chấm từng lượt. [Tổng kết và chỉ mục tệp](../../evaluation/project_completion/FINAL_EVALUATION_SUMMARY.md)
- Sửa runner, báo cáo Project, tiến độ, báo cáo triển khai, runbook và đối chiếu 51 câu thi. Số tệp xóa là 0. Mã runtime, Agent, corpus, KG nghiệp vụ và M0/M1 giữ nguyên theo commit nền.

## Giới hạn và rollback

Kết quả chỉ áp dụng cho corpus nhỏ và hồ sơ fixture. Ghi chú corpus là diễn giải. Sinh câu sử dụng một tập nguồn duyệt trước, kiểm digest và sao chép đoạn đầy đủ để giữ điều kiện và số liệu. Các câu ngoài phạm vi có thể được từ chối. Bảng RAG có token do API báo theo phương pháp và điểm ngoại tuyến do AI hỗ trợ. Chưa có số tiền billing đối chiếu hoặc đánh giá độc lập của chuyên gia y tế.

Để quay về baseline runtime, tắt hai flag RAG, dùng BM25, NetworkX và Bayesian M0. Đặt `LLM_PROVIDER=none` khi cần phiên cục bộ. Dùng commit theo phase nếu cần lùi mã. [Cách chạy và rollback](DEFENSE_RUNBOOK.md)
