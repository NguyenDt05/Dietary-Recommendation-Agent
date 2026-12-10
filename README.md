# Dietary Recommendation Agent

Trợ lý thông tin về đái tháo đường và dinh dưỡng: hỏi đáp có link nguồn Vinmec, Nhà thuốc FPT Long Châu; gợi ý mâm cơm có định lượng, dự báo đường huyết 2 giờ sau ăn, giải thích bằng đồ thị tri thức và học từ phản hồi đường huyết.

Thiết kế chi tiết: [DESIGN.md](DESIGN.md). README này mô tả phần đã triển khai.

> ⚠️ Đây là sản phẩm bài tập lớn, **không phải thiết bị y tế**. Mọi số liệu dinh dưỡng, GI và tham số mô hình là ước lượng tham khảo. Không dùng để thay đổi thuốc hoặc liều insulin.

---

## 1. Chạy nhanh

Yêu cầu: Python 3.10 trở lên.

```bash
pip install -r requirements.txt
python run_server.py
```

Mở trình duyệt tại **http://127.0.0.1:8000**:
1. Vào tab **Hỏi đáp sức khỏe** để tra cứu triệu chứng, yếu tố nguy cơ, xét nghiệm, biến chứng và chăm sóc hằng ngày kèm URL nguồn.
2. Vào tab **Hồ sơ**: nhập chỉ số cơ thể, ngưỡng calo, dị ứng, khẩu vị.
3. Vào tab **Gợi ý bữa ăn**: nhập đường huyết, chọn bữa hoặc đặt câu hỏi. Sau bữa ăn có thể nhập phản hồi.

Tài liệu API tự sinh: http://127.0.0.1:8000/docs

### Truy cập dữ liệu cá nhân

`POST /api/users` trả về `access_token` một lần khi tạo hồ sơ. Các API hồ sơ, đường huyết, gợi ý, bữa ăn, phản hồi và xuất dữ liệu yêu cầu `Authorization: Bearer <access_token>` đúng người dùng. Chat kiến thức chung không cần token; chat có `user_id` cần token của người đó. `GET /api/users` chỉ liệt kê người dùng ứng với token hiện tại. Xóa người dùng sẽ thu hồi token. Giao diện web lưu token của các hồ sơ tạo trên cùng trình duyệt để giữ chức năng chuyển hồ sơ; chỉ dùng trên thiết bị tin cậy.

Hồ sơ có từ trước khi thêm xác thực cần người quản trị có quyền truy cập máy chủ cấp token bằng `python backend/issue_user_token.py <user_id>` rồi dùng token đó trong header API. Lệnh cấp lại sẽ vô hiệu hóa token cũ. Giữ token như mật khẩu; không đưa vào log hay mã nguồn.

### Hỏi đáp sức khỏe và nguồn dữ liệu

`POST /api/chat` nhận `message`, tối đa 8 lượt `history` và tùy chọn `user_id`, `meal_type`, `g_pre` khi yêu cầu dự báo hoặc gợi ý cá nhân. Chatbot Agent đi qua Coordinator hiện tại; DeepSeek chọn công cụ hợp lệ với tối đa 80 token cho bước chọn công cụ và có fallback theo luật khi lỗi. Công cụ gồm `search_health_knowledge` (BM25), `query_knowledge_graph`, `predict_glucose`, `recommend_meal`, `get_project_information`. Câu hỏi kiến thức thông thường không gọi mô hình dự báo. Tra cứu kỹ thuật chỉ đọc các file tài liệu và mã nguồn trong allowlist, không đọc `.env` hoặc file bí mật. Khi bật DeepSeek, nội dung câu hỏi được gửi tới API DeepSeek để chọn công cụ; bước này không gửi hồ sơ hoặc nội dung file. Chat không lưu câu hỏi vào SQLite.

`GET /api/knowledge/sources` trả danh mục nguồn. Có 10 mục tóm tắt từ 9 URL Vinmec và Nhà thuốc FPT Long Châu trong [`backend/data/health_sources.json`](backend/data/health_sources.json), được biên soạn và kiểm tra ngày 27/11/2026. Câu trả lời sức khỏe dựa trên nguồn đã duyệt hoặc ghi chú BM25 có tên tài liệu và trạng thái cần đối chiếu; khi thiếu bằng chứng, chatbot nói rõ chưa có dữ liệu. Nội dung chỉ phục vụ nghiên cứu, chưa được kiểm chứng lâm sàng; không chẩn đoán hoặc kê đơn.

Để bổ sung chủ đề, kiểm tra nội dung trang gốc rồi thêm mục `id`, `topic`, `title`, `publisher`, `url`, `keywords`, `summary` vào file JSON. Mỗi bản tóm tắt cần được rà soát lại khi trang nguồn thay đổi. KG món ăn dùng backend Neo4j hoặc NetworkX theo cấu hình hiện có.

Mô hình dự báo mặc định vẫn là hồi quy Bayes M0; phần mở rộng chat không thay đổi baseline này.

Profile thử nghiệm dùng `RAG_GENERATION_ENABLED=true` cho hỏi đáp tri thức. `RAG_RETRIEVAL_MODE` nhận `bm25`, `vector`, `hybrid` hoặc `kg_hybrid`. Bật thêm `RAG_DEEPSEEK_ENABLED=true` và dùng `LLM_MODEL=deepseek-flash` trên dữ liệu demo cô lập để thử sinh câu từ các đoạn nguồn đã kiểm. Cách cài E5, bật Neo4j, chạy smoke và rollback nằm trong [runbook bảo vệ](docs/project_completion/DEFENSE_RUNBOOK.md).

### Bật LLM (DeepSeek)

Không có API key, hệ thống **vẫn chạy đầy đủ**: hiểu câu hỏi bằng luật, viết báo cáo bằng mẫu câu. Để bật LLM:

```bash
cp .env.example .env        # Windows: copy .env.example .env
# mở .env, điền: DEEPSEEK_API_KEY=sk-...
python run_server.py
```

Góc trên bên phải giao diện sẽ đổi thành "LLM: deepseek". File `.env` đã nằm trong `.gitignore`, không đưa lên git.

Dùng nhà cung cấp khác tương thích chuẩn OpenAI: đổi `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL` và `LLM_MODEL` trong `.env`.

### Chạy test và đánh giá

```bash
python -m pytest tests -q
python simulation/run_evaluation.py --users 20 --days 20 --seed 7   # khoảng 2–3 phút, ghi vào evaluation/
```

---

## 2. Cấu trúc dự án

```
├── DESIGN.md                 Bản thiết kế
├── run_server.py             Chạy máy chủ
├── backend/
│   ├── app/
│   │   ├── main.py           API FastAPI + phục vụ giao diện
│   │   ├── services.py       Khởi tạo hệ thống
│   │   ├── config.py         Cấu hình, ngưỡng an toàn, trọng số phần thưởng
│   │   ├── schemas.py        Schema Pydantic (API, thông điệp, báo cáo)
│   │   ├── db.py             SQLite
│   │   ├── catalog.py        Danh mục món ăn
│   │   ├── nutrition.py      BMI, GL, MET…
│   │   ├── agents/           10 agent (xem mục 3)
│   │   ├── ml/               Hồi quy Bayes, đặc trưng, hàm phần thưởng
│   │   ├── kg/graph.py       Đồ thị tri thức (NetworkX)
│   │   ├── rag/retriever.py  Truy xuất BM25
│   │   └── llm/client.py     Kết nối DeepSeek / NullLLM
│   └── data/
│       ├── foods.json        62 món Việt (dinh dưỡng / 100 g, GI, dị ứng, khẩu phần)
│       ├── kg_triples.json   Bộ ba cơ chế cho KG
│       ├── knowledge_graph.cypher  Bản xuất KG đầy đủ để import Neo4j
│       └── corpus/           11 ghi chú y khoa có ghi nguồn (cho RAG)
├── frontend/                 Giao diện web (HTML/CSS/JS thuần, tiếng Việt)
├── simulation/               Bộ mô phỏng người dùng ảo + script đánh giá
├── evaluation/               Kết quả đánh giá (results.md, learning_curve.csv)
└── tests/                    pytest: đơn vị, luồng, an toàn, lỗi, API
```

---

## 3. Kiến trúc đa agent

Cấu trúc tập trung: mọi thông điệp đi qua **Coordinator**. Mỗi lời gọi agent có timeout, được kiểm tra loại phản hồi và ghi vào `audit_log`; xem qua `GET /api/recommendations/{id}/audit`.

| Agent | Vai trò | Kiểu | Khi lỗi |
|---|---|---|---|
| Coordinator | Điều phối luồng, timeout, fallback, audit | Code | Trả lỗi có mã |
| Profile | Hồ sơ, sở thích, sổ calo trong ngày | Code | Yêu cầu hoàn tất hồ sơ |
| Glucose Context | Nhận Gpre (tay / CGM giả lập), quy đổi mmol/L, xu hướng | Code | Yêu cầu nhập tay |
| Intent | Hiểu câu hỏi → JSON (món muốn ăn, tránh, bữa) | LLM + luật | Chuyển sang luật |
| Meal Planner | Sinh mâm ứng viên thoả dị ứng, món kiêng, calo | Code | Báo ràng buộc nào chặn |
| Glucose Predictor | Dự báo Gpost + khoảng 80%, học theo từng người (M0) | Hồi quy Bayes | Dùng mô hình quần thể, nhãn tin cậy thấp |
| Recommender | Chọn 3 mâm bằng Thompson Sampling trên tập an toàn | Bandit | Xếp hạng theo luật |
| Knowledge | Đường giải thích KG + bằng chứng RAG | KG + BM25 | Bỏ phần giải thích |
| Safety | Luật S1–S11 trước / trong / sau khi gợi ý | Code | **Chặn (fail-closed)** |
| Report Composer | Lời văn báo cáo; LLM chỉ được viết lại, có kiểm tra số liệu | Mẫu câu + LLM | Dùng mẫu câu |

**Luồng trước bữa ăn:**

```
Hồ sơ → Gpre → (hiểu câu hỏi) → Safety kiểm tra trước
  → Planner sinh ứng viên → Predictor dự báo → Safety lọc tập an toàn
  → Recommender chọn 3 mâm → Knowledge giải thích → Safety kiểm tra cuối → soạn báo cáo
```

**Vòng tự học sau bữa ăn:**
- Mô hình dự báo học từ **mọi bữa** đã ghi đúng món thực tế, trừ bữa báo "bỏ dở" hoặc "nôn".
- Bộ gợi ý chỉ học từ bữa ăn **đúng mâm hệ thống gợi ý**. Báo "nôn" không tính phần thưởng mà chuyển sang cảnh báo an toàn.

### KG với Neo4j và file Cypher

Mặc định KG chạy bằng NetworkX. Để truy vấn KG qua Neo4j, cấu hình các biến sau trong `.env` (xem `.env.example`) và khởi động Neo4j trước khi chạy ứng dụng:

```dotenv
KG_BACKEND=neo4j
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=<mật khẩu Neo4j>
NEO4J_DATABASE=neo4j
```

Ứng dụng xác minh kết nối, nhập các nút/cạnh từ `foods.json` và `kg_triples.json` bằng `MERGE`, rồi chạy truy vấn Cypher cho các đường giải thích. `/api/health` cho biết backend KG thực tế đang dùng. Nếu chọn `KG_BACKEND=neo4j` mà kết nối lỗi, ứng dụng ghi audit và dùng NetworkX.

File `backend/data/knowledge_graph.cypher` là bản xuất đầy đủ các nút và quan hệ để nhập thủ công khi cần.

```bash
python backend/export_kg_cypher.py           # tạo lại sau khi sửa foods.json hoặc kg_triples.json
python backend/export_kg_cypher.py --check   # kiểm tra file Cypher còn đồng bộ
cypher-shell -f backend/data/knowledge_graph.cypher  # cần Neo4j và cypher-shell đang chạy
```

File này dùng `MERGE`, nên có thể nhập lại mà không tạo nút/cạnh trùng. Chỉ đặt `KG_BACKEND=neo4j` mới chuyển runtime sang Neo4j.

---

## 4. Kết quả đánh giá (mô phỏng)

Chạy với 20 người dùng ảo típ 2, mỗi người 60 bữa (20 ngày × 3 bữa), seed 7. Bảng đầy đủ ở [evaluation/results.md](evaluation/results.md).

| Hệ thống | % bữa trong ngưỡng 80–180 | Hài lòng TB | MAE dự báo, 10 bữa đầu → 1/3 cuối (mg/dL) | GL TB | Vi phạm ràng buộc cứng |
|---|---|---|---|---|---|
| **Full** (cá nhân hoá + lọc an toàn) | 89,2% | 0,747 | 15,0 → **12,7** | 16,0 | 0 |
| B-Rule (luật: GL thấp nhất, không học) | **89,9%** | **0,749** | 16,9 → 17,2 | 11,0 | 0 |
| B-Pop (không cá nhân hoá) | 83,8% | 0,715 | 19,6 → 18,8 | 17,2 | 0 |
| B-NoSafe (tắt lọc an toàn S5) | 88,8% | 0,744 | 15,0 → 12,8 | 16,4 | 0 |

Đọc kết quả:
- **Cá nhân hoá có giá trị rõ:** so với B-Pop, Full tăng tỷ lệ bữa trong ngưỡng thêm khoảng 5 điểm phần trăm, độ hài lòng cao hơn, sai số dự báo thấp hơn khoảng 6 mg/dL.
- **Mô hình dự báo học được:** sai số giảm từ 15,0 xuống 12,7 mg/dL khi có thêm dữ liệu. B-Rule không học nên sai số giữ nguyên khoảng 17 mg/dL.
- **Bộ lọc an toàn có ích:** tắt S5 làm tỷ lệ vượt ngưỡng tăng (11,1% so với 10,6%).
- **B-Rule là baseline mạnh:** về tỷ lệ bữa trong ngưỡng và độ hài lòng, Full mới chỉ **ngang** B-Rule chứ chưa vượt. Lý do: trong mô phỏng, khai báo khẩu vị lúc onboarding đã phản ánh khá đúng khẩu vị thật, và luật "chọn GL thấp nhất" rất hiệu quả. Full chọn mâm có GL cao hơn (16 so với 11) mà không được lợi thêm về khẩu vị. Hướng cải thiện: thêm thành phần ưu tiên GL thấp trong vùng an toàn, hoặc mô phỏng dài hơn.
- Không hệ thống nào phục vụ mâm chứa chất gây dị ứng hoặc vượt calo.

> Kết quả trên **mô phỏng** chỉ cho biết thuật toán học được trong các giả định của `simulation/simulator.py`. Nó **không** chứng minh hiệu quả lâm sàng.

---

## 5. Điểm khác so với DESIGN.md

| Hạng mục | Thiết kế | Đã triển khai | Lý do |
|---|---|---|---|
| Luật S5 | Loại mâm có cận trên khoảng 80% > T_high | Ba mức: (1) xác suất vượt ngưỡng ≤ 20%; (2) nếu không có, chỉ cần trung bình ≤ T_high, kèm thông báo; (3) nếu vẫn không có, 5 mâm dự báo thấp nhất, kèm cảnh báo, tắt khám phá | Người dùng mới, mô hình còn bất định nên luật gốc gần như loại hết mọi mâm |
| Khám phá bandit | Thompson Sampling | Thompson Sampling với hệ số thu hẹp 0,5 | Giảm cái giá của việc khám phá ở giai đoạn đầu (đo trên mô phỏng) |
| Mô hình dự báo | M0 → M1 → M2 | **M0** Bayesian mặc định, **M1** PyTorch MLP tùy chọn bằng `PREDICTION_MODEL=mlp` | M1 dùng checkpoint CGMacros hiện có và fallback về M0 khi inference lỗi |
| RAG | Embedding đa ngôn ngữ + vector store | BM25 mặc định, E5/Hybrid/KG-enhanced Hybrid tùy chọn cho chat tri thức | E5 chạy CPU với FAISS hoặc NumPy Exact Search. DeepSeek generation bật riêng |
| KG | NetworkX hoặc Neo4j | NetworkX mặc định, Neo4j tùy chọn | Có thể truy vấn Cypher qua Neo4j khi cấu hình |
| CGM | Adapter | Adapter giả lập (`MockCGMAdapter`) | Thiết bị thật nằm ngoài phạm vi |
| Thông báo nhắc nhập Gpost | Scheduler + push | Danh sách "chờ phản hồi" trên giao diện | Đơn giản hoá cho bản demo |

---

## 6. Giới hạn cần nêu trong báo cáo

- **Dữ liệu dinh dưỡng và GI là ước lượng.** Nhiều món Việt chưa có GI đo trực tiếp (`gi_est: true`). Cần đối chiếu với Bảng thành phần thực phẩm Việt Nam.
- **Kho RAG là ghi chú tóm tắt do nhóm viết**, ghi rõ nguồn gốc, không phải trích nguyên văn. Cần kiểm tra lại với tài liệu gốc (xem [backend/data/corpus/README.md](backend/data/corpus/README.md)).
- **Prior của mô hình dự báo là giả định khởi đầu**, không phải tham số lâm sàng.
- **Một điểm đo sau 2 giờ có thể bỏ sót đỉnh đường huyết.** Bữa nhiều chất béo có thể làm đường huyết tăng muộn hơn.
- **Típ 1 / dùng insulin:** nếu không ghi nhận liều insulin, dự báo bị gắn nhãn độ tin cậy thấp.
- **Đánh giá chỉ trên mô phỏng.** Chưa thử nghiệm trên người thật; việc đó cần phê duyệt đạo đức và giám sát y tế.

---

## 7. API chính

| Phương thức | Endpoint | Mô tả |
|---|---|---|
| GET | `/api/health` | Trạng thái hệ thống, LLM, KG, kho tài liệu |
| POST | `/api/users` | Tạo người dùng |
| PUT | `/api/users/{id}/profile` | Hồ sơ (nhân trắc, loại bệnh, Cmax, ngưỡng) |
| PUT | `/api/users/{id}/preferences` | Dị ứng, món kiêng, khẩu vị |
| POST | `/api/users/{id}/recommendations` | Xin gợi ý → báo cáo 4 phần |
| POST | `/api/recommendations/{rid}/meal-log` | Xác nhận món thực tế |
| POST | `/api/meal-logs/{mid}/feedback` | Gpost + đánh giá → cập nhật mô hình |
| GET | `/api/users/{id}/history` | Lịch sử dự báo và thực tế |
| GET | `/api/users/{id}/export` · DELETE `/api/users/{id}` | Xuất / xoá dữ liệu cá nhân |
