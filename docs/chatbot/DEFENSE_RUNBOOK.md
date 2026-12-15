# Chạy demo và tái lập

Profile bảo vệ đồ án dùng **Logistic Regression + Rule + DST**, ngưỡng **0,30**, Food Catalog hiện tại, Safety và dự báo Bayesian M0. Quyết định lấy từ Validation nghiệp vụ trước khi chạy 30 hội thoại holdout. Có thể mở bốn probe hồi cứu để trình bày những yêu cầu được mô hình định tuyến khi luật chưa bao phủ. [Kết quả cuối](CHATBOT_FINAL_EVALUATION.md) · [Ablation](CHATBOT_ABLATION_STUDY.md) · [Chẩn đoán checkpoint](CHATBOT_MODEL_DIAGNOSTICS.md)

## Demo trên Windows

Chạy trong thư mục gốc và dùng hồ sơ thử có quyền truy cập.

```powershell
.venv/Scripts/python.exe -m pip install -r requirements-chatbot.txt
$env:CHATBOT_OFFLINE='true'
$env:LLM_PROVIDER='none'
$env:RAG_DEEPSEEK_ENABLED='false'
$env:RAG_GENERATION_ENABLED='false'
$env:KG_BACKEND='networkx'
$env:PREDICTION_MODEL='bayesian'
$env:CHATBOT_MODEL_DIR=(Join-Path (Get-Location).Path 'models/chatbot')
.venv/Scripts/python.exe run_server.py
```

Mở ứng dụng tại địa chỉ máy chủ in ra. Tạo hồ sơ thử, nhập thông tin cơ bản và đi tới tab Hỏi đáp sức khỏe. Chọn bữa phụ, nhập đường huyết trước ăn 104 mg/dL cho kịch bản nghiên cứu và gửi “Gợi ý bữa phụ có ổi”. Gửi tiếp “Thay ổi bằng thanh long”, “Chỉnh khẩu phần món đó thành 100 g”, “Dự báo đường huyết cho phần vừa chỉnh” và “Chốt mâm”. Kiểm mâm, dinh dưỡng, dự báo, phiên bản và trạng thái đã chốt. Mở một phiên khác để kiểm cách ly.

Ở API, gửi Bearer cho người dùng và chuyển tiếp conversation_id cùng plan_version của phản hồi vừa nhận. Để thử phiên bản cũ, gửi version trước lần sửa với câu xác nhận. Để thử Safety, dùng câu mô phỏng dấu hiệu lơ mơ hoặc dị ứng trong hồ sơ giả lập.

Để minh họa giới hạn catalog, dùng một phiên bữa phụ có bưởi và đổi trái cây sang chuối. Chuối có mức 100 g. Hỏi dùng nửa quả để xem chatbot giải thích và hỏi lại. Trong phiên riêng, thử đưa hai trái cây thay thế để kiểm mâm giữ nguyên cho đến khi chọn rõ. Chốt mâm, sau đó gửi yêu cầu ghi nhận đã ăn riêng. Yêu cầu lặp phải giữ đúng một bản ghi. Để minh họa mô hình thực sự định tuyến, nhập “tư vấn đồ ăn cho một bữa xế” cùng hồ sơ, loại bữa và đường huyết trước ăn. Kiểm `intent_source=model` và mâm được tạo.

## Chuẩn bị dữ liệu và huấn luyện lại

```powershell
.venv/Scripts/python.exe scripts/chatbot_dataset.py download
.venv/Scripts/python.exe scripts/chatbot_dataset.py inventory
.venv/Scripts/python.exe scripts/chatbot_dataset.py prepare --dry-run
.venv/Scripts/python.exe -c "from huggingface_hub import snapshot_download; snapshot_download('Helsinki-NLP/opus-mt-en-vi',revision='989c9fb9ec63987901022baf0182dcec3e149be6',allow_patterns=['*.json','*.spm','pytorch_model.bin','README.md'],local_dir='backend/data/datasets/chatbot/raw/translator')"
.venv/Scripts/python.exe scripts/chatbot_dataset.py prepare --translate
.venv/Scripts/python.exe scripts/chatbot_dataset.py validate --stage prepared
.venv/Scripts/python.exe scripts/chatbot_dataset.py split --seed 813
.venv/Scripts/python.exe scripts/chatbot_dataset.py validate --stage splits
.venv/Scripts/python.exe scripts/train_chatbot.py --output models/chatbot-reproduction
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe backend/export_kg_cypher.py --check
```

Khi tái lập từ cache bản dịch đúng checksum, chạy `prepare` không truyền `--translate`. Giữ khóa bộ hội thoại đã có và các tệp câu hỏi RAG nguyên bản để kiểm fingerprint. Một tập Test hội thoại mới cần khóa riêng trước khi dùng cho vòng nghiên cứu sau.

Đợt kiểm định cuối dùng các split đã tạo và cả ba checkpoint lưu sẵn. Để tái tạo chẩn đoán mà không huấn luyện lại mô hình, chạy `.venv/Scripts/python.exe -X utf8 scripts/chatbot_checkpoint_diagnostics.py`. Nếu tái tạo huấn luyện lịch sử, giữ đầu ra ở `models/chatbot-reproduction`. Manifest chốt BiLSTM trong lần huấn luyện cũ lưu cùng bằng chứng lịch sử. [Cấu hình BiLSTM lịch sử](../../evaluation/chatbot/historical_deployment_bilstm.json)

## Kiểm chứng chặn Internet

Chuẩn bị image qua mạng, sau đó chạy với namespace mạng chỉ có loopback. Lệnh dùng bốn thư mục dự án chỉ đọc và ghi bằng chứng vào thư mục đích. File .env riêng nằm ngoài các mount.

```powershell
Get-Content scripts/chatbot-offline.Dockerfile | docker build --tag dietary-chatbot-offline -
$root = (Get-Location).Path
$mounts = @()
foreach ($name in 'backend','models','scripts','evaluation') {
  $mounts += @('--mount', "type=bind,src=$root\$name,dst=/workspace/$name,readonly")
}
$out = Join-Path $root 'evaluation\chatbot'
docker run --rm --network none @mounts --mount "type=bind,src=$out,dst=/results" dietary-chatbot-offline python scripts/evaluate_chatbot.py final-demo --require-isolation --output /results/final_offline_demo_reproduction.json
```

Lệnh demo chạy Uvicorn và HTTP client trên cùng loopback. Kiểm `checkpoint.kind=logreg`, `prediction_calls`, `checks`, `network.interfaces=["lo"]` và `llm_calls=[]`. File `final_offline_demo.json` là lần chạy chính thức của cấu hình cuối. Hai file `offline_demo.json` và `locked_results.json` lưu bằng chứng BiLSTM lịch sử.

Để chạy lại bộ 30 hội thoại trên **mã hiện tại**, dùng chế độ hồi quy. Mount thêm câu hỏi gốc để kiểm fingerprint, và ghi ra thư mục riêng để giữ bằng chứng đã khóa. Có thể thay `regression` bằng `probe` để chạy bốn đối chứng hồi cứu, hoặc `validation` để kiểm lại tiêu chí chọn mô hình dưới mã hiện tại. Lần đánh giá holdout đầu sử dụng parser/luồng định tuyến trước hai sửa lỗi và được lưu theo SHA-256. Phép chạy trên mã hiện tại dùng cho hồi quy.

```powershell
$replay = Join-Path $root 'evaluation/chatbot/reproduction'
New-Item -ItemType Directory -Force -Path $replay | Out-Null
$source = Join-Path $root 'RAG_50_questions_draft.jsonl'
docker run --rm --network none @mounts --mount "type=bind,src=$source,dst=/workspace/RAG_50_questions_draft.jsonl,readonly" --mount "type=bind,src=$replay,dst=/results" dietary-chatbot-offline python scripts/chatbot_final_ablation.py regression --require-isolation --output-dir /results
```
