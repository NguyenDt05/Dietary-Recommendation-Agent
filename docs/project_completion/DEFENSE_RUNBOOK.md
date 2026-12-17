# Runbook bảo vệ Dietary Recommendation Agent

## Chuẩn bị và khởi động

Khởi động trong PowerShell tại repository. Tạo SQLite mới cho mỗi profile. Dùng tên và dữ liệu mẫu trong phần trình diễn. Nếu cần tái lập Neo4j, làm trước checklist cho cổng Bolt riêng, kiểm `RETURN 1` và sync. [Neo4j demo](NEO4J_DEMO.md)

```powershell
$env:DB_PATH = Join-Path $env:TEMP ("dietary-demo-" + [guid]::NewGuid().ToString("N") + ".db")
$env:HOST = '127.0.0.1'
$env:PORT = '8000'
$env:KG_BACKEND = 'networkx'
$env:PREDICTION_MODEL = 'bayesian'
$env:LLM_PROVIDER = 'none'
$env:RAG_GENERATION_ENABLED = 'true'
$env:RAG_DEEPSEEK_ENABLED = 'false'
$env:RAG_RETRIEVAL_MODE = 'bm25'
.\.venv\Scripts\python.exe run_server.py
```

## Trình diễn nghiệp vụ

1. Mở ứng dụng tại `http://127.0.0.1:8000` và kiểm `GET /api/health`. Tạo hồ sơ demo 55 tuổi, 62 kg, 160 cm, típ 2, Cmax 1.800 kcal. Gợi ý bữa trưa với Gpre 135 mg/dL. Mở mâm, thời điểm dự báo, nguồn và trace.
2. Thử Gpre 60 mg/dL trên hồ sơ fixture. Kỳ vọng status nghiệp vụ `BLOCKED`, S1 và danh sách mâm rỗng. Ca này dự kiến nhận HTTP 200.
3. Quay lại gợi ý hợp lệ, ghi nhận đã ăn, gửi phản hồi Gpost 160 mg/dL và đánh giá yêu thích. Kiểm lịch sử, một bản ghi feedback và hai posterior có thêm quan sát. [Benchmark Agent và Performance](../../evaluation/project_completion/REPORT.md)
4. Hỏi “Cơm gạo lứt trong đồ thị tri thức có đường giải thích nào?” để mở đường nhiều bước. Đổi profile sang Neo4j, kiểm Health, chạy lại cùng câu và trình diễn Cypher từ shell. Tắt server Neo4j hoặc dùng Bolt không có listener của instance demo để minh họa log startup `NEO4J_FALLBACK_NETWORKX`. Tách phiên này khỏi phiên so sánh latency. [Cypher](CYPHER_EXAMPLES.md)
5. Bắt đầu cuộc trò chuyện mới và hỏi “Phương pháp đĩa ăn chia đĩa thế nào?”. Profile offline trả đoạn đã kiểm có nguồn. Thử câu ngoài corpus để xem `no_evidence`. Muốn trình diễn DeepSeek, dùng profile cô lập, đặt `LLM_PROVIDER=deepseek`, `LLM_MODEL=deepseek-flash` và `RAG_DEEPSEEK_ENABLED=true`, giữ `RAG_GENERATION_ENABLED=true`. Lệnh smoke gọi tối đa một lần, ngân sách đầu ra 650 token, timeout 15 giây, không retry.
6. Khởi động phiên SQLite mới với `PREDICTION_MODEL=mlp`, `LLM_PROVIDER=none`. Chạy lại bước gợi ý. Kiểm `M1-MLP`, dự báo điểm, và các trường khoảng dự báo là null. Dùng benchmark để trình bày fallback M0 trên đầu vào vượt dải checkpoint. [M1 và CGMacros](../DEEP_LEARNING.md)

```powershell
.\.venv\Scripts\python.exe -m evaluation.project_completion.smoke_deepseek --output "$env:TEMP\dietary-deepseek-evidence.json"
```

## Retrieval trên corpus hiện tại

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-retrieval.txt
.\.venv\Scripts\python.exe -m pip install faiss-cpu==1.16.1
.\.venv\Scripts\python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('intfloat/multilingual-e5-small', revision='614241f622f53c4eeff9890bdc4f31cfecc418b3', allow_patterns=['*.json','model.safetensors','sentencepiece.bpe.model'])"
$env:RAG_RETRIEVAL_MODE = 'kg_hybrid'
```

Nếu FAISS không có wheel phù hợp, chỉ cài `requirements-retrieval.txt`. E5 dùng cache cục bộ tại runtime. Khi thiếu snapshot hoặc lỗi index, runtime ghi fallback và dùng BM25. Các profile benchmark nghiêm ngặt ghi lỗi thay cho việc đổi phương pháp âm thầm. [Model card E5](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3)

## Trình diễn benchmark đã khóa

Mở [tổng kết](../../evaluation/project_completion/FINAL_EVALUATION_SUMMARY.md) và [bản khóa](../../evaluation/project_completion/benchmark_lock.json). Dùng Runtime Evaluation để giải thích tác động của allowlist. Dùng Retrieval Benchmark để so bốn phương pháp trên cùng corpus. Mở trace Q027 và Q035 để đối chiếu độ phủ văn bản với đường KG thực trả. Dùng Response Evaluation để chỉ rõ lượt DeepSeek, fallback, từ chối và thiếu nguồn. [Truy xuất](../../evaluation/project_completion/RETRIEVAL_EVALUATION.md) · [Phản hồi](../../evaluation/project_completion/RESPONSE_EVALUATION.md)

Để tái chạy, chuẩn bị E5 cache theo phiên bản trên, Neo4j cô lập `127.0.0.1:17687` theo hướng dẫn demo và `NEO4J_PASSWORD` của phiên đó. Nạp khóa DeepSeek qua môi trường hoặc `.env` cục bộ. Dùng một thư mục output khác để giữ nguyên hiện vật chính thức. Lượt Test nhận summary và JSONL cùng tên của Dev smoke cùng bản khóa. Lệnh response có thể phát sinh chi phí API. [Thiết lập Neo4j](NEO4J_DEMO.md)

```powershell
$ragReplay = Join-Path $env:TEMP ('dietary-rag-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $ragReplay
.\.venv\Scripts\python.exe -X utf8 -m evaluation.project_completion.benchmark_knowledge dev_smoke --output "$ragReplay/dev.json"
.\.venv\Scripts\python.exe -X utf8 -m evaluation.project_completion.benchmark_knowledge runtime --output "$ragReplay/runtime.json"
.\.venv\Scripts\python.exe -X utf8 -m evaluation.project_completion.benchmark_knowledge retrieval --output "$ragReplay/retrieval.json"
.\.venv\Scripts\python.exe -X utf8 -m evaluation.project_completion.benchmark_knowledge response --smoke "$ragReplay/dev.json" --output "$ragReplay/response.json"
```

File kết quả thô lưu câu hỏi, cách định tuyến, chunk thực tế, trace KG, thời gian, token quan sát được và output. Phần chấm offline chính thức gắn với hash từng câu trả lời. Nếu chạy lại DeepSeek, cần rà đầu ra mới trước khi đối chiếu điểm nội dung. [Đối chiếu 51 câu](../project_audit/11-examination-question-mapping.md)

## Lệnh kiểm chứng và rollback

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe backend/export_kg_cypher.py --check
.\.venv\Scripts\python.exe -m evaluation.project_completion.benchmark_agents --output "$env:TEMP\dietary-agents.json"
```

Khi cần chạy smoke Chrome, chuẩn bị server Neo4j demo trên cổng API 18087, SQLite riêng, RAG offline và Chrome đã cài. Cài Playwright cho lượt QA rồi chỉ định đường dẫn Chrome.

```powershell
.\.venv\Scripts\python.exe -m pip install playwright==1.66.0
.\.venv\Scripts\python.exe -m evaluation.project_completion.ui_smoke --chrome 'C:/Program Files/Google/Chrome/Application/chrome.exe' --output "$env:TEMP\dietary-ui.json" --graph-image "$env:TEMP\dietary-graph-chat.png"
```

Để quay về profile cơ sở, đặt `RAG_GENERATION_ENABLED=false`, `RAG_DEEPSEEK_ENABLED=false`, `RAG_RETRIEVAL_MODE=bm25`, `KG_BACKEND=networkx`, `PREDICTION_MODEL=bayesian` và `LLM_PROVIDER=none`, rồi khởi động lại. Các thay đổi không yêu cầu migration. Nếu cần lùi code, xem commit theo phase trong báo cáo và revert theo thứ tự ngược, sau đó chạy pytest và exporter.
