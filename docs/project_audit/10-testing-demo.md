# 10 · Kiểm thử và demo bảo vệ

## Môi trường và kết quả pytest

Kiểm định ngày 17/12/2026, Windows, `.venv` với Python 3.13.6, pytest 9.2.0, FastAPI 0.162.0, Uvicorn 0.54.0, Pydantic 2.14.1, NumPy 2.5.4, PyTorch 2.15.0, NetworkX 3.7, Neo4j driver 6.4.1 và HTTPX 0.28.1. Repository bắt đầu ở commit `aabcd64` với working tree Git sạch. Bài kiểm tra tự động dùng SQLite `:memory:`, NetworkX, mặc định Bayesian và tắt LLM bên ngoài trừ các test tiêm FakeLLM hoặc fixture lỗi. Dữ liệu tạm của pytest ở ngoài repository. [Fixture](../../tests/conftest.py#L19)

**81 passed, 0 failed, 0 skipped** ở cả hai lượt, lần lượt **11,80 giây** và **12,18 giây**. Mỗi lượt ghi một `StarletteDeprecationWarning` về HTTPX trong TestClient. Phân nhóm theo mục đích chính của file; một số ca đi qua nhiều lớp, ví dụ unit có fixture service và integration có HTTP ASGI.

| Nhóm | File và số ca được collect | Tổng |
| --- | --- | ---: |
| Unit/component | `test_units.py` 8, `test_cgmacros_preprocess.py` 5, `test_mlp.py` 4 | 17 |
| Integration/workflow | `test_chatbot_agent.py` 19, `test_flows.py` 24, `test_health_chat.py` 8, `test_knowledge_graph.py` 5, `test_m1_integration.py` 3, `test_security_integration.py` 4 | 63 |
| API end-to-end trong repo | `test_api.py` 1 | 1 |

Repo có API E2E qua TestClient. Ngoài suite, kiểm định chạy thêm một lượt browser end-to-end trên Chrome headless dùng frontend thực và Uvicorn qua HTTP. [Test API](../../tests/test_api.py#L10) · [Kịch bản lỗi](../../tests/test_flows.py#L224) · [Kho fixture](../../tests)

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'
$env:LLM_PROVIDER = 'none'
$env:KG_BACKEND = 'networkx'
$env:PREDICTION_MODEL = 'bayesian'
$env:DB_PATH = ':memory:'
$temporaryAuditPath = Join-Path $env:TEMP ("dietary-audit-pytest-" + [guid]::NewGuid())
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider --basetemp $temporaryAuditPath -ra --durations=8
.\.venv\Scripts\python.exe -B -X utf8 backend/export_kg_cypher.py --check
```

## Kết quả kiểm chứng bổ sung

| Kiểm tra | Kết quả |
| --- | --- |
| Bootstrap HTTP thật | `run_server.py` Uvicorn trên 127.0.0.1:18765, `GET /` HTTP 200 và frontend tải, `GET /api/health` HTTP 200. Chrome ghi 0 JavaScript exception trong các bước chạy. |
| Agent trace Chromium | Luồng gợi ý 200, `OK` với ba mâm, `M0-personal-v0`, mean 142,6, SD 30,0, khoảng 80% [104,1; 181,0], narrative template. Chunk của mâm đầu `note_whole_grains#2`, `note_fiber#1`, `note_cooking_methods#1`. |
| KG, Cypher export, Neo4j | NetworkX 265/619, hỏi về gạo lứt trả bốn bước. `--check` khớp snapshot. Kết nối Neo4j thật thất bại `ServiceUnavailable`; audit fallback và Health trả NetworkX. Đồng bộ và Cypher thật BLOCKED. |
| Chat/RAG và DeepSeek | Chat offline cho nguồn trên UI, có ca thiếu bằng chứng qua API. DeepSeek thật trả tool router 117 token, app trả tóm tắt/nguồn. Một lượt gợi ý với hồ sơ giả lập gọi intent và polish thành công, report 200 với cả hai trường source là `llm`. [Chi tiết](04-rag.md) |
| M1 checkpoint và API | Khớp hash input, replay MAE/RMSE trên 194 bữa. Optional startup M1 trả ba point estimate và S5 info với khoảng null. Kiểm thử checkpoint thiếu/inference lỗi xác nhận fallback M0. [Chi tiết](02-machine-learning-deep-learning.md) |
| Safety | Chrome đổi Gpre 62 → `BLOCKED`, 0 mâm. API xác nhận S1; Gpre 601 → `NEED_CONFIRMATION`, S10; Gpre 250 → `WARNING`, S2 và S5. Test có thêm dị ứng, calo, cảnh báo vận động, thuốc và fail-closed. |
| Meal log, Feedback và Learning | Chrome hiện nhận bữa, lịch sử và lời báo đã học một bữa cho M0/cập nhật khẩu vị. API 201 cho meal-log và feedback tiếp theo, reward 1,0, cả hai state version 1, gửi feedback lần hai trả 409 `ALREADY_SUBMITTED`. |
| Quyền sở hữu và xử lý lỗi | Chạy các test token 401/403, rotation, lỗi DeepSeek, timeout và bảo vệ dữ liệu kỹ thuật. Test dùng dữ liệu tạm, token kiểm thử không ghi trong báo cáo. |

Audit của lượt Chrome theo thứ tự `GET_PROFILE → BUILD_CONTEXT → PARSE_INTENT → PRE_CHECK → GENERATE → PREDICT → FILTER → RANK → EXPLAIN → TOPIC_EVIDENCE → POST_CHECK → COMPOSE`. Hai mốc audit per-agent và end-to-end sample được giải thích trong [08 · Evaluation](08-evaluation.md).

## Kịch bản bảo vệ đã chạy qua giao diện

1. Trong một PowerShell mới, dùng các biến môi trường cô lập ở trên, đặt `$env:HOST='127.0.0.1'` và `$env:PORT='18765'`. Chạy `.\.venv\Scripts\python.exe -B -X utf8 run_server.py`, mở địa chỉ loopback cùng cổng. `DB_PATH=:memory:` giữ dữ liệu trong phiên, dừng server là hết hồ sơ thử.
2. Dùng Hồ sơ tạo/tùy chỉnh tài khoản demo với tuổi 55, 62 kg, 160 cm, type2 và 1.800 kcal/ngày. Các giá trị chỉ dùng làm fixture demo. Sang Gợi ý, chọn bữa trưa, nhập Gpre 120 mg/dL và câu “Tôi muốn ăn cơm gạo lứt”. Xem mâm, model version, khoảng dự báo, đường giải thích, đoạn chứng cứ và cảnh báo. Exploratory ranking có thể đổi mâm và số giữa các lần chạy.
3. Chọn “Tôi sẽ ăn mâm này”, mở mục Phản hồi sau ăn và chọn bữa chờ. Nhập Gpost giả lập 155 mg/dL, chọn Rất thích, gửi. Xem phản hồi, reward, thông báo cập nhật hai mô hình trạng thái và Lịch sử. Việc nhập ngay là kỹ thuật trình diễn, không phải số đo thực.
4. Sang Trợ lý AI, hỏi “Triệu chứng đái tháo đường là gì?” để hiển thị nguồn, rồi hỏi “Đồ thị tri thức giải thích cơm gạo lứt thế nào?” để thấy bốn bước. Sau đó trở lại Gợi ý, nhập Gpre 62 và quan sát trạng thái BLOCKED.
5. Khi cần chứng minh Deep Learning, chạy phiên cô lập thứ hai với `PREDICTION_MODEL=mlp` và một cổng khác, tạo lại hồ sơ demo và so trường `prediction.model_version`, SD/interval và S5. Giao diện chat hiện không gửi đủ context cho dự báo cá nhân, nên dùng tab Gợi ý hoặc `POST /api/chat` kèm context và token kiểm thử riêng.

Đối với câu hỏi Neo4j trong buổi bảo vệ, bản audit có Cypher, triple NetworkX và bằng chứng fallback. Muốn trình diễn kết quả Cypher thật cần instance Neo4j dành riêng cho demo đã chạy và được phép đồng bộ dữ liệu. Phần kiểm định hiện tại chưa có output Cypher thật. [KG và Neo4j](03-knowledge-graph-neo4j.md)
