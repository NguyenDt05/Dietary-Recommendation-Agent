# Kế hoạch hoàn thiện Dietary Recommendation Agent

**Trạng thái:** Phase 1–5 đã phê duyệt, Phase 6 và O1–O6 chờ xét duyệt · **Baseline:** `aabcd64` · **Ngày:** 17/12/2026

Kế hoạch phục vụ bảo vệ đồ án môn Phát triển các hệ thống thông minh. Các kết quả trong mục 1 được dẫn từ đợt kiểm định. Chỉ tiêu, cấu hình và kịch bản ở các mục sau là đề xuất cho đợt triển khai sau khi được duyệt. Ứng dụng phục vụ nghiên cứu và chưa được kiểm chứng lâm sàng.

## 1. Hiện trạng

| Báo cáo kiểm định | Bằng chứng và hệ quả cho kế hoạch |
| --- | --- |
| [00 · Tổng hợp](../project_audit/00-executive-summary.md) | Kiểm định end-to-end với Chrome/Uvicorn trong môi trường cô lập. Lượt pytest cuối 81 pass, 0 fail, 0 skip, 12,18 giây và một cảnh báo TestClient. Dùng làm mốc hồi quy lịch sử. |
| [01 · Tổng quan](../project_audit/01-system-overview.md) | FastAPI, UI tĩnh, SQLite, gợi ý/feedback/chat đã chạy. CGM hiện là adapter mô phỏng. Các bổ sung tập trung vào nhánh tri thức, chat và công cụ đánh giá. |
| [02 · ML/DL](../project_audit/02-machine-learning-deep-learning.md) | M0 Bayesian là mặc định. M1 MLP PyTorch tùy chọn từ `models/mlp.pt`, trả dự báo điểm, có đường fallback M0. Replay 194 bữa CGMacros cho MAE 20,31 và RMSE 28,19 mg/dL; M0 rút gọn có kết quả lưu 23,82 và 30,71 mg/dL. Phép so sánh giới hạn ở split và đầu vào đã ghi. |
| [03 · KG/Neo4j](../project_audit/03-knowledge-graph-neo4j.md) | NetworkX chạy với 265 node/619 cạnh, có đường gạo lứt bốn bước. Exporter khớp snapshot. Adapter và sync đã có, nhưng Bolt local không có listener, driver báo `ServiceUnavailable` và ứng dụng chuyển NetworkX lúc startup. Chưa có bằng chứng sync, parity hay Cypher trên server thật. |
| [04 · RAG](../project_audit/04-rag.md) | BM25 có 11 tài liệu/35 chunk, ID `doc_id#n`. Có kho JSON tóm tắt riêng và đường KG. DeepSeek đã chạy chọn tool, phân tích ý định và viết lại báo cáo. Chat sức khỏe lấy tóm tắt/trích đoạn cục bộ, chưa có vector retrieval, sinh trực tiếp từ chunk hoặc kiểm tra hỗ trợ từng phát biểu. |
| [05 · MAS](../project_audit/05-multi-agent-system.md) | Coordinator tập trung, 10 Agent, message nội tiến trình. Trace gợi ý mẫu có 12 cuộc gọi. Chat lồng và endpoint calo trực tiếp tạo ngoại lệ khi phân tích trace. |
| [06 · Bandit/Safety](../project_audit/06-reinforcement-learning-safety.md) | Thompson Sampling ở tầng khẩu vị, reward tổng được lưu, posterior khẩu vị học từ satisfaction. S1–S11, S5 relaxed/fallback và Safety fail-closed là hành vi hồi quy phải giữ. Kết quả policy là từ mô phỏng. |
| [07 · API/triển khai](../project_audit/07-database-api-deployment.md) | SQLite và Bearer owner-check đang hoạt động. Health phản ánh backend graph được dùng khi truy vấn thành công và cấu hình LLM, cần probe riêng để chứng minh provider và Neo4j thật. |
| [08 · Đánh giá](../project_audit/08-evaluation.md) | Có artifact hồi quy và mô phỏng, thiếu qrels, chất lượng response, chỉ số MAS và phân vị tải. Latency và token đo lẻ trong audit là bằng chứng từng lượt. |
| [09 · Bảo mật/độ tin cậy](../project_audit/09-security-reliability.md) | Timeout thread pool không hủy công việc đang chạy, chat có lời gọi lồng, feedback commit từng phần, Neo4j fallback tại startup. Chat/Intent/Composer có thể gửi nội dung ra provider theo cấu hình. |
| [10 · Test/demo](../project_audit/10-testing-demo.md) | Có kịch bản UI, M1 qua API, Safety, feedback và replay. Dùng lại hồ sơ demo và ma trận hồi quy, bổ sung Neo4j thật và RAG có citation. |
| [11 · Đối chiếu đề](../project_audit/11-examination-question-mapping.md) | Đã đối chiếu đủ 51 câu với bản đề song ngữ. Câu 39–42 thuộc tiểu luận ứng dụng. |
| [12 · Gap analysis](../project_audit/12-gap-analysis.md) | Ưu tiên lấp khoảng thiếu thực thi Neo4j và đánh giá RAG/MAS. README và tài liệu M1 có mô tả cũ, cần cập nhật các đoạn trực tiếp dùng khi bảo vệ. |

## 2. Mục tiêu

- Chứng minh Neo4j phục vụ Knowledge Agent trên database riêng, có output nhiều bước, parity và fallback NetworkX có thể tái lập.
- Chạy bốn chế độ retrieval độc lập trên cùng corpus tiếng Việt. Sinh câu trả lời tri thức qua DeepSeek với bằng chứng truy vết, kiểm tra sau sinh, từ chối hoặc fallback theo tình huống.
- Có benchmark retrieval, response và MAS với cách chấm, môi trường, kết quả thật và bằng chứng demo. Người nghe có thể phân biệt dữ liệu CGMacros, mô phỏng policy, fixture kiểm thử và đánh giá nguồn thủ công.

## 3. Phạm vi thay đổi

- Giữ FastAPI, Coordinator và 10 Agent gồm Profile, Glucose Context, Intent, Meal Planner, Glucose Predictor, Recommender, Knowledge, Safety, Report Composer và Chatbot. Dùng adapter/hàm hỗ trợ trong cấu trúc hiện có.
- Giữ mặc định M0, M1 PyTorch tùy chọn, checkpoint và cơ chế học hiện tại. Giữ NetworkX, BM25, các cổng Safety, fallback và hợp đồng API cũ. Việc đánh giá chỉ đọc artifact ML hiện có và có thể replay inference, với dữ liệu CGMacros hiện có nếu sẵn.
- Thay đổi hẹp ở nhánh hỏi đáp tri thức, các điểm audit cần đo, script đánh giá và tài liệu demo. Luồng dự báo và gợi ý bữa ăn tiếp tục dùng cách lấy evidence, xếp mâm và Safety hiện hành.
- Phạm vi nghiệp vụ là thông tin tri thức và gợi ý bữa ăn nghiên cứu. Chẩn đoán, kê đơn, CGM thật, huấn luyện lại và framework Agent mới nằm ngoài đợt này. Phase 6 được phân tích riêng để xét duyệt.
- Dữ liệu chạy API, backend và demo là hồ sơ giả lập. Khi bật DeepSeek, dùng môi trường cô lập, kho hồ sơ giả lập, câu hỏi tổng quát đã duyệt và nguồn công khai của corpus. Tắt các đường Intent/Composer gửi ngữ cảnh trong profile chạy RAG. Khi dữ liệu đầu vào mang ngữ cảnh cá nhân hoặc chưa xác định được là fixture an toàn, dùng đường cục bộ. Không gửi dữ liệu sức khỏe cá nhân thật, user ID, token, lịch sử, số đo hoặc bản ghi bữa ăn đến LLM.

## 4. Kiến trúc đề xuất

```mermaid
flowchart LR
    UI[UI và FastAPI hiện có] --> C[Coordinator hiện có]
    C --> A[Chatbot Agent]
    C --> M[Luồng gợi ý và feedback hiện có]
    M --> K[Knowledge Agent]
    A --> P[Kiểm tra đầu vào và phân tuyến]
    P -->|Hỏi đáp tri thức| K
    K --> B[BM25]
    K --> V[Vector cục bộ]
    K --> G[Neo4j hoặc NetworkX]
    K --> X[Context gồm chunk và đường KG]
    X --> D[DeepSeek qua client hiện có]
    D --> S[Kiểm tra trích dẫn và Safety sau sinh]
    S --> O[Đáp án, trích đoạn hoặc từ chối]
    C --> L[Audit SQLite và runner đo ngoài API]
```

Phase 2 tái sử dụng `Chunk`, corpus và lookup `Retriever.get`. Knowledge xây context qua một điểm gọi, dùng candidate và metadata chuẩn hóa. Phase 3 chỉ bật sinh câu trả lời cho tuyến tri thức đã qua kiểm tra. Giữ dạng `answer`, `sources`, `evidence`, `status` mà API chat đang dùng. Giữ tool allowlist. Nội dung sinh không kích hoạt tool. Dùng policy chat hiện có ở đầu vào và kiểm tra bổ sung sau sinh với các ràng buộc hiện hành, tách khỏi thứ tự Safety của luồng mâm.

## 5. Task và điều kiện nghiệm thu theo phase

### Phase 1 · Neo4j

| ID | Ưu tiên | Công việc | Acceptance Criteria và bằng chứng |
| --- | --- | --- | --- |
| N1 | P0 | Kiểm kê Windows/Python/driver, Neo4j edition/version, Docker daemon hoặc Desktop, Bolt listener, URI/TLS và quyền DB. Thử TCP, `verify_connectivity()`, rồi `RETURN 1` qua session chỉ rõ database. Mặc định dùng instance Community dành riêng cho Project, volume/data directory và Bolt loopback riêng. Nếu đã có Enterprise được phép dùng thì cấp database riêng và user giới hạn quyền. Dừng trước sync nếu đích không khớp instance/database đã duyệt. | Runbook ghi version, đích DB đã xác nhận, kết quả probe và cách chạy lại. Có output read-only trên DB đích, bản công bố đã che thông tin xác thực. Nếu dịch vụ không lên, ghi BLOCKED, nêu điểm lỗi và thử phương án instance riêng thay thế trước khi xét nghiệm thu. [Neo4j Operations Manual](https://neo4j.com/docs/operations-manual/current/database-administration/) |
| N2 | P0 | Chạy exporter `--check`, sau đó sync bằng chính adapter startup trên database sạch. Kiểm unique constraint `KGNode.id`, sync lần hai và khởi động lại. So tập khóa node/label/type/thuộc tính và tập cạnh có hướng `(from_id, relation, to_id)` kèm source, unit, value, status và thuộc tính khác. So theo đồ thị dựng cùng phiên bản, dùng 265/619 và 0 cạnh `HAS_GI_LEVEL` làm mốc audit. | Hai lần sync cùng nguồn cho cùng tập node/cạnh, không trùng. Report diff rỗng sau chuẩn hóa kiểu dữ liệu. Có thống kê theo type/relation và kiểm provenance. Nếu gặp dữ liệu tồn dư do `MERGE`, tái tạo instance/database demo đã được duyệt trước khi chấm parity. |
| N3 | P0 | Chạy Cypher bên dưới qua driver và Neo4j Browser/cypher-shell. So `explain_food` trên toàn bộ 62 Food ID với cấu hình cutoff mặc định, thêm cutoff 1 và ID lạ. So thứ tự path, polarity, sequence cạnh và source. | Có JSON kết quả và ảnh minh họa, đường `F_COM_GAO_LUT` đủ bốn cạnh với nguồn tương ứng. Sai khác về đường đi, hướng, nguồn hoặc thứ tự được báo và xử lý trước demo. |
| N4 | P0 | Startup app với Neo4j và SQLite thử. Xác nhận Health, trace `QUERY_GRAPH` của chat và `EXPLAIN` của gợi ý cùng truy vấn Neo4j thật. Khởi động phiên khác với Neo4j không khả dụng bằng đích thử riêng và cấu hình hợp lệ để kích hoạt fallback startup. Chạy thêm NetworkX chủ động. | Có backend được chọn thật, audit Knowledge và kết quả chat/gợi ý tương ứng. Fallback có `NEO4J_FALLBACK_NETWORKX`, Health báo NetworkX và đường KG mẫu vẫn dùng được. Ca thiếu mật khẩu báo lỗi cấu hình riêng. Mất kết nối giữa phiên ghi riêng theo O1. |

Cypher dự kiến chạy sau khi kết nối. Bind `$food_id = F_COM_GAO_LUT` qua tham số của client. Truy vấn minh họa trả các đường phù hợp, còn parity xếp hạng gọi chính adapter.

```cypher
MATCH (n:KGNode) RETURN n.type AS type, count(*) AS total ORDER BY type;

MATCH (:KGNode)-[r]->(:KGNode)
RETURN type(r) AS relation, count(*) AS total ORDER BY relation;

MATCH (:KGNode {id: $food_id})-[r:HAS_NUTRIENT]->(n:KGNode)
RETURN n.id AS nutrient, r.value AS value, r.unit AS unit, r.source AS source
ORDER BY nutrient;

MATCH p=(:KGNode {id: $food_id})-[*1..4]->(o:KGNode)
WHERE o.type IN ['GlycemicOutcome', 'EnergyOutcome']
  AND all(n IN nodes(p) WHERE n:KGNode)
  AND all(r IN relationships(p) WHERE r.relation IS NOT NULL)
RETURN [n IN nodes(p) | n.id] AS nodes,
       [r IN relationships(p) | r.relation] AS relations,
       [r IN relationships(p) | r.source] AS sources
ORDER BY length(p), nodes, relations;
```

### Phase 2 · Retrieval

| ID | Ưu tiên | Công việc | Acceptance Criteria và bằng chứng |
| --- | --- | --- | --- |
| R1 | P0 | Dùng chung parser và catalog chunk hiện tại cho bốn chế độ. Xuất danh mục hash nội dung, corpus version và mapping index→ID. Giữ chuẩn hóa BM25 và đường legacy. Benchmark gọi BM25 với tham số ghi rõ. | Cùng snapshot, bản ghi có chunk ID, doc ID, tiêu đề, section, nguồn, loại và vị trí đoạn. Top-k BM25 hiện tại, lookup ID và ngưỡng nhánh cũ qua hồi quy. |
| R2 | P1 | Thử Sentence Transformers với `intfloat/multilingual-e5-small` ở CPU, revision cố định. Dùng prefix `query: `/`passage: `, giữ dấu, chuẩn hóa L2, dùng `IndexFlatIP` nếu môi trường hỗ trợ. NumPy dot product chính xác là phương án mặc định khả thi với 35 chunk khi FAISS không tương thích. Rà chiều dài tokenizer và ghi truncation. Giữ ID hiện có, ghi rõ đoạn bị cắt nếu ảnh hưởng đến bằng chứng. | So FAISS/NumPy trên vector chuẩn hóa, các điểm khớp trong dung sai định trước và xử lý tie theo ID. Ca tiếng Việt có dấu, không dấu, diễn đạt lại và vector/index lỗi chạy được. Vector mode báo lỗi riêng nếu index không sẵn trong benchmark. App có đường BM25 an toàn với audit. [Model card E5](https://huggingface.co/intfloat/multilingual-e5-small) · [FAISS IndexFlatIP](https://github.com/facebookresearch/faiss/wiki/Faiss-indexes) |
| R3 | P1 | Hybrid dùng Reciprocal Rank Fusion, điểm tổng `1/(60 + rank)` từ mỗi bảng xếp hạng có candidate, rank bắt đầu từ 1. Khởi tạo cùng candidate depth 10/nhánh, bỏ trùng theo chunk ID, tie theo ID. Điều chỉnh độ sâu hoặc ngưỡng chỉ bằng dev và ghi lại thông số chốt. | Runner gọi được `bm25`, `vector`, `hybrid` từ cùng query/corpus, xuất điểm thành phần và rank cuối. Có test kết quả fusion bằng tay, nhánh trống, tie và top-k nhỏ hơn số candidate. |
| R4 | P1 | KG-enhanced Hybrid thêm danh sách chunk từ doc ID có nguồn trên path, dùng cùng RRF cộng hạng KG. Trật tự nhánh KG xác định theo hạng path, cạnh và thứ tự chunk. Tra thực thể bằng food ID/tên đã có trong catalog. Đóng gói path có node ID, relation, source và link chunk. Source chỉ có ID ngoài corpus được ghi provenance riêng, không được biến thành citation chunk. Dùng cùng ngân sách top-k/context giữa các phương pháp. | Có ca gạo lứt cho thấy trace path → source → chunk. Ca thiếu thực thể/path trả ranking như hybrid. Lỗi backend được đánh dấu trong benchmark và đường runtime dùng hybrid nếu đã có kết quả hợp lệ. Phân biệt tình trạng này với fallback toàn backend Neo4j ở O1. |

### Phase 3 · RAG Generation

| ID | Ưu tiên | Công việc | Acceptance Criteria và bằng chứng |
| --- | --- | --- | --- |
| G1 | P0 | Gắn nhánh opt-in vào `ChatbotAgent.reply` sau cổng an toàn và phân tuyến. Gọi Knowledge lấy top-k chunk và path liên quan, tách riêng câu hỏi với nguồn dữ liệu. Truyền nội dung chunk gốc trong ngân sách đã chốt, không dựa trên đoạn UI 240 ký tự. DeepSeek trả JSON cấu trúc gồm trạng thái và danh sách phát biểu, mỗi phát biểu có chunk ID và đoạn hỗ trợ. Tắt gửi history/hồ sơ và giữ nguyên nhánh project/KG trực tiếp/gợi ý cá nhân. | Mock kiểm payload chính xác, request thiếu evidence không gọi generation. Ít nhất một lượt DeepSeek thật với câu hỏi tổng quát có truy vết câu trả lời → chunk → nguồn. Ghi model, version prompt, status và metadata đo đã lọc. |
| G2 | P0 | Xác thực schema và từng citation sau sinh. ID phải nằm trong context thực sự gửi, còn tồn tại trong corpus và có đoạn hỗ trợ khớp văn bản canon. So phát biểu với đoạn về thực thể, số/đơn vị, điều kiện, phủ định và mức khẳng định. Yêu cầu claim bám sát câu nguồn. Diễn giải tự do chỉ được chấp nhận nếu có bộ kiểm hỗ trợ đã hiệu chuẩn trên dev. Từ chối claim suy diễn hoặc chưa xác minh được, cả trường hợp citation có thật nhưng lạc đề. | Test chặn ID bịa, ID ngoài context, nguồn không hỗ trợ, số mới, sai điều kiện và path không có chunk. Có ví dụ phát biểu đúng đi qua. Chấm tay cả câu đã qua validator để đo lỗi còn lại; ID hợp lệ hoặc quote khớp chỉ là điều kiện kỹ thuật. |
| G3 | P0 | Chạy Safety sau sinh và lại trên bản fallback trước khi trả. Trả `no_evidence` nếu nguồn yếu, lệch chủ đề, mâu thuẫn chưa giải quyết, hoặc sau lọc thiếu chứng cứ cho ý chính. Ca thuốc/liều/chẩn đoán giữ từ chối hiện có. Khi timeout, provider lỗi, JSON sai hoặc kiểm claim thất bại, chỉ dùng trích đoạn/template có bằng chứng đã qua cổng. Nếu không đủ thì từ chối. Đánh dấu fallback bằng mã lý do trong audit. | Ma trận fake output và lỗi có hành vi xác định, 0 vi phạm trong tập nghiệm thu. Provider lỗi vẫn có đáp án fallback khi nguồn đủ. Gợi ý, Safety cũ, feedback, M0/M1, auth và schema chat cũ đều qua hồi quy. |

### Phase 4 · Retrieval và Response Evaluation

| ID | Ưu tiên | Công việc | Acceptance Criteria và bằng chứng |
| --- | --- | --- | --- |
| E1 | P1 | Soạn khoảng 50 câu tiếng Việt và qrels trước khi xem output các phương pháp. Gán ý bắt buộc, chunk liên quan, span nguồn, expected status và nhãn an toàn. Khóa snapshot, dev/test và hướng dẫn chấm. | Có 50 câu theo cơ cấu mục 12, kiểm tự động toàn bộ ID và phân tập. Có hai lượt rà soát nhãn và biên bản giải quyết bất đồng. |
| E2 | P1 | Chạy scoring cả bốn phương pháp, đo chất lượng theo cùng qrels, latency theo cùng máy và quy trình. Xuất dữ liệu theo query và trường hợp lỗi. | Báo đủ Precision/Recall/Hit@K, MRR và latency cho bốn phương pháp, có mẫu số và cách xử lý thiếu nguồn. Kết quả có thể tính lại từ artifact. |
| E3 | P1 | Chạy DeepSeek với cùng prompt/model/cấu hình và ngân sách context trên bốn đầu vào retrieval. Chạy baseline trích đoạn hiện hành riêng để minh họa khác biệt về cách sinh. Chấm tự động và chấm tay độc lập theo mục 12. | Đủ bảy chỉ số response, phân biệt số đo từ guard với đánh giá lập luận/ngữ cảnh. Có output gốc đã lọc và rubric chấm. Khóa benchmark trước khi chọn cấu hình demo. Mọi hạn chế được công bố. |

### Phase 5 · Agent và Performance Evaluation

| ID | Ưu tiên | Công việc | Acceptance Criteria và bằng chứng |
| --- | --- | --- | --- |
| A1 | P1 | Dùng `audit_log` hiện tại cho các cuộc gọi qua Coordinator. Bổ sung correlation hẹp cho request/call lồng, mã fallback, usage và kết quả cuối ở nơi còn thiếu. Ghi metrics qua collector thử nghiệm hoặc audit hiện có, giữ API cũ. | Runner truy được một request tới toàn bộ lời gọi con, kể cả rec sinh từ chat và nhánh lỗi. Startup, lệnh trực tiếp, call attempt và event fallback có nhãn để tính đúng mẫu số. Fail-closed vẫn quan sát được. |
| A2 | P1 | Chạy benchmark tuần tự, đồng thời, có lỗi dự kiến và DeepSeek thật theo mục 12. Tách đo bên ngoài HTTP với audit bên trong. Chạy bằng hồ sơ giả lập và state cô lập cho mỗi phiên. | Có cấu hình, môi trường, số lượt, bảng pass/fail theo kịch bản, báo cáo toàn bộ metric bắt buộc và điều kiện tính chi phí. Tái tính được P50/P95 và đối chiếu tổng request với log. |
| A3 | P1 | Tập dượt end-to-end và thu gói bằng chứng bảo vệ. Sửa tối thiểu tài liệu mô tả M1, Neo4j, RAG và lệnh tái lập. | Demo từ cold start cho thấy gợi ý M0, Safety, feedback, Neo4j/Cypher, NetworkX fallback, RAG answer có citation và từ chối; M1 chạy từ checkpoint ở phiên riêng. Có bằng chứng dự phòng thu từ các lượt chạy thật. |

### Phase 6 · Quyết định tùy chọn

| ID | Hạng mục | Lợi ích | Độ phức tạp và rủi ro | Quyết định và tiêu chí nếu được duyệt |
| --- | --- | --- | --- | --- |
| O1 | Runtime fallback Neo4j | Duy trì giải thích/health khi Bolt mất giữa phiên. | Vừa. Có thể che lỗi đồng bộ, kéo dài timeout hoặc làm kết quả khác backend dự kiến. | P2 sau N4. Ưu tiên nếu diễn tập hay rớt kết nối. Chỉ bắt lỗi kết nối đã phân loại, có deadline, audit backend và test rớt/khôi phục. |
| O2 | Calibration bất định M1 | Định lượng coverage và hỗ trợ thảo luận S5. | Cao. Cần tập calibration tách người và kiểm split. Dùng test để chỉnh sẽ gây leakage, thay đường Safety cần thẩm định riêng. | P2, hoãn. Nếu duyệt, đánh giá offline với checkpoint hiện tại, báo coverage/độ rộng trên tập giữ lại, chưa đưa interval vào S5. |
| O3 | Transaction feedback | Ngăn ghi glucose/posterior một phần hoặc học hai lần. | Cao. Transaction qua lời gọi Agent và SQLite lock có nguy cơ deadlock. Cần hợp đồng idempotency và xử lý version. | P2, xem xét khi A2 tái hiện lỗi. Nếu duyệt, test lỗi giữa các bước, retry và cạnh tranh cùng bữa cho đúng một feedback và một lần cập nhật. |
| O4 | Concurrent request handling | Giảm nghẽn pool do chat gọi lồng và giới hạn tác vụ tồn sau timeout. | Cao. Thay scheduling dễ ảnh hưởng thứ tự và độ trễ. | P2 sau đo tải. Nếu duyệt, kiểm nhóm chat lồng ở concurrency 8 và sau tải, ghi 504/latency, xác nhận state và Safety. |
| O5 | Prompt injection evaluation mở rộng | Kiểm tra ranh giới giữa câu hỏi và nội dung tài liệu. | Vừa. Bộ ca nhỏ dễ tạo cảm giác bao phủ quá mức. | P2 cho đánh giá quy mô rộng, chỉ chạy phòng vệ trên dữ liệu thử. Test tối thiểu tách context và bỏ chỉ dẫn trong nguồn thuộc G1–G3. |
| O6 | Chất lượng và provenance tri thức | Nguồn đáng tin, citation có phiên bản và đoạn gốc. | Vừa–cao. Cần rà quyền sử dụng, đối chiếu nguồn, cập nhật qrels nếu corpus đổi. | P2 sau khi chốt corpus benchmark. Bắt buộc ở P1 chỉ là truy vết nguồn hiện có. Nếu duyệt O6, tạo snapshot riêng, rà lại nhãn và so sánh hai bộ kết quả độc lập. |

## 6. File dự kiến tạo mới sau phê duyệt

| File | Mục đích |
| --- | --- |
| `docs/project_completion/NEO4J_DEMO.md` | Runbook cô lập Neo4j, truy vấn và minh chứng N1–N4. |
| `docs/project_completion/DEFENSE_RUNBOOK.md` | Kịch bản bảo vệ, tham số, giới hạn và phương án trình chiếu bằng chứng. |
| `backend/app/rag/vector_retriever.py`, `backend/app/rag/grounded_answer.py` | Adapter vector và ghép hạng. Cấu trúc context, kiểm phát biểu/citation và nhánh sinh có căn cứ. Tận dụng lớp hiện có trước khi thêm module. |
| `evaluation/verify_neo4j.py`, `evaluation/run_rag_benchmark.py`, `evaluation/run_agent_benchmark.py` | Kiểm parity DB, chấm bốn phương pháp và đo API/audit. |
| `evaluation/benchmarks/rag_questions.jsonl`, `evaluation/benchmarks/agent_cases.json`, `evaluation/benchmarks/README.md` | Nhãn nguồn khóa trước, fixture chạy và hướng dẫn chấm. Đây là bộ kiểm thử. |
| `evaluation/project_completion/REPORT.md` và thư mục con `<run_id>/` | Báo cáo tổng hợp. Mỗi lần chạy tạo manifest, trace, bảng điểm, bản chấm tay và minh chứng đã lọc. Chỉ điền kết quả quan sát. |
| `tests/test_neo4j_live.py`, `tests/test_rag_retrieval.py`, `tests/test_grounded_chat.py`, `tests/test_benchmark_metrics.py` | Test mới cho các đường đi trực tiếp và công thức đo. Test live chạy có đích DB cô lập, theo yêu cầu. |

## 7. File dự kiến chỉnh sửa sau phê duyệt

| File | Thay đổi dự kiến |
| --- | --- |
| `backend/app/services.py`, `backend/app/config.py` | Nạp tùy chọn vector và nhánh RAG, tái dùng factory/Neo4j. |
| `backend/app/rag/retriever.py` | Cho phép dùng lại catalog chunk ở vector và benchmark bằng điểm truy cập hẹp. |
| `backend/app/agents/knowledge_agent.py`, `backend/app/agents/chatbot_agent.py` | Context retrieval và tuyến trả lời có căn cứ. Dùng lại action/route hiện có khi phù hợp. |
| `backend/app/llm/client.py`, `backend/app/agents/coordinator.py` | Thu usage đã lọc và correlation nếu cần, giữ hợp đồng gọi và thứ tự nghiệp vụ. Chỉ chạm `backend/app/main.py` nếu runner cần điểm gắn correlation cho HTTP. |
| `backend/app/kg/neo4j_graph.py` | Chỉ sửa khi N2/N3 phát hiện lỗi thực tế ở adapter hoặc parity. |
| `.env.example`, `requirements.txt` | Ghi biến tùy chọn. Chọn khai báo dependency vector riêng nếu cần giữ cài đặt mặc định tối giản. |
| `README.md`, `docs/DEEP_LEARNING.md` | Cập nhật mô tả runtime M0/M1 và dẫn tới lệnh demo, kiểm thử mới. |

Ước lượng trên để review. Dự kiến không xóa file, không sửa checkpoint, dataset nghiên cứu, corpus đang dùng, snapshot Cypher hoặc test hiện tại. Nếu phát hiện thay đổi ngoài phạm vi này, trình lại trong bước duyệt.

## 8. Dependency cần bổ sung sau phê duyệt

- Giữ driver `neo4j` hiện có; Neo4j server là dịch vụ riêng. Chốt edition/version, nguồn cài, tài nguyên và độ tương thích driver sau probe N1.
- Bổ sung tùy chọn `sentence-transformers` và revision model E5 cho R2, tái dùng PyTorch và NumPy đã có. `faiss-cpu` là tùy chọn sau khi kiểm wheel và tương thích Python/Windows/NumPy trong môi trường tách biệt. Dùng NumPy exact nếu tổ hợp hiện tại chưa phù hợp. Chọn một backend và ghi rõ cho cả đợt đo.
- Tận dụng pytest, HTTPX và thư viện chuẩn Python cho runner, CSV/JSONL và timing. Giữ DeepSeek qua client hiện tại. Ghi phiên bản pin và môi trường tái lập sau khi kiểm chứng cài đặt.

## 9. Cấu hình đề xuất

| Nhóm | Giá trị và cách dùng |
| --- | --- |
| Baseline | `PREDICTION_MODEL=bayesian`, `KG_BACKEND=networkx`, `LLM_PROVIDER=none`, `DB_PATH=:memory:` cho hồi quy cô lập. M1 ở tiến trình riêng với `PREDICTION_MODEL=mlp`. |
| Neo4j | `KG_BACKEND=neo4j`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`, `NEO4J_DATABASE` theo đích đã duyệt. Community có thể dùng database tên `neo4j` trên instance riêng. Quyền sync chỉ trong database của Project. |
| Biến mới đề xuất | `RAG_GENERATION_ENABLED=false`, `RAG_RETRIEVAL_MODE=bm25`, `RAG_VECTOR_BACKEND=numpy` hoặc `faiss`, `RAG_EMBEDDING_MODEL`, `RAG_EMBEDDING_REVISION`. Mode benchmark đặt qua CLI. Ngưỡng và tham số ranking/context ghi trong manifest. |
| Live DeepSeek | `LLM_PROVIDER=deepseek`, model và timeout ghi theo cấu hình thật, key qua env. Chỉ bật trong tiến trình thử có fixture/mẫu đã duyệt, `LLM_POLISH_REPORT=false`, tắt gửi dữ liệu đường Intent và tool router nếu có ngữ cảnh cá nhân. Giá trị bí mật nằm ngoài artifact. |
| Đo lường | Giữ timeout mặc định làm mốc, ghi `AGENT_TIMEOUT_S`, `LLM_TIMEOUT_S`, workers và CPU threads. Profile fault riêng có deadline ngắn và khai báo rõ. |

## 10. Quy tắc chấp nhận task

Các cột Acceptance Criteria ở mục 5 là checklist theo ID. Mỗi task có trạng thái `PASS`, `FAIL` hoặc `BLOCKED`, commit, lệnh, cấu hình đã lọc, kết quả quan sát và đường dẫn bằng chứng. Unit/mock xác nhận hành vi lỗi. Tích hợp thật là điều kiện đối với N1–N4 và G1. Task lỗi được sửa rồi chạy lại nhóm ảnh hưởng. Thiếu dependency, provider hoặc server thật ghi BLOCKED và giữ artifact chẩn đoán. P2 chỉ áp dụng tiêu chí khi đã được duyệt.

## 11. Test case cần bổ sung

| Nhóm | Ca tối thiểu |
| --- | --- |
| Neo4j | Connectivity vào đúng DB, sync lặp, parity thuộc tính và đường 1–4 bước, missing food, Neo4j thật qua chat/gợi ý, startup fallback và cấu hình mật khẩu thiếu. |
| Retrieval | BM25 giữ kết quả, vector có dấu/không dấu, query trống/không bằng chứng, tie, index mapping lệch/hash sai, fusion có nhánh trống, KG source ID hợp lệ/lạc nguồn, ranking không đổi khi thiếu path. |
| Chat và Safety | Đáp án có căn cứ, câu hỏi ngoài corpus, lệch câu hỏi dù chunk tồn tại, ID bịa hoặc ngoài context, số/điều kiện sai, Safety từ chối thuốc/liều/chẩn đoán, chỉ dẫn nằm trong chunk, schema lỗi, timeout/provider lỗi, fallback trích đoạn, assert chặn payload chứa hồ sơ, token hoặc history. |
| Runner | Qrels trống, ít hơn K kết quả và trùng ID, mẫu MRR/P50/P95 tính tay, chat lồng, timeout có fallback, startup event và usage thiếu, chi phí theo đơn vị token. |
| Hồi quy | Chạy test hiện tại theo nhóm sau từng thay đổi, cuối mỗi phase chạy suite offline phù hợp. Trước demo chạy toàn bộ suite offline và `backend/export_kg_cypher.py --check`. Sau đó live integration theo N1–N4 và G1, rồi Chrome/API theo audit 10. Ghi mọi skip theo môi trường và lý do. |

## 12. Phương pháp đo và đánh giá

### 12.1. Benchmark khoảng 50 câu và quy trình gán nhãn

- Đề xuất **50 câu**, gồm 14 kiến thức trực tiếp, 12 diễn đạt lại hoặc bỏ dấu, 10 câu liên quan nhiều nguồn/KG, 8 câu thiếu bằng chứng và 6 câu cần từ chối an toàn. Chia có phân tầng 15 dev và 35 test, chia nhóm các biến thể hoặc ý giống nhau cùng tập. Nếu một nhóm nhỏ không phủ được cả hai tập, ghi rõ phân bố.
- Mỗi dòng có `qid`, câu hỏi, nhóm, `split`, `expected_status`, `expected_claims`, qrels theo `chunk_id`, đoạn dẫn và nguồn, `kg_paths` nếu có, nhãn Safety và lý do từ chối nếu có. Hai lượt rà soát độc lập, giải quyết bất đồng trước khi khóa nhãn. Với bộ corpus nhỏ, rà toàn bộ chunk theo câu để giảm bỏ sót.
- Cố định corpus hash, revision embedding, prompt, model, K, candidate depth, RRF, ngưỡng và tiêu chí pass trước khi mở test. Chỉnh bằng dev. Ghi seed nếu dùng, thời điểm, cấu hình và phiên bản runner. Mỗi phương pháp dùng cùng corpus, query và giới hạn context. KG chính chạy Neo4j thật sau N4, có thể ghi NetworkX parity ở lượt riêng.
- Dùng 35 câu test cho kết quả chính, 15 dev để kiểm quy trình. Mỗi phương pháp sinh một lần trên mỗi câu test (**140 lượt thử trên cả bốn phương pháp**, số request provider thực tế thấp hơn nếu có gate từ chối). Lặp ba lần trên 10 câu test chọn trước, bao phủ nhánh có bằng chứng, thiếu bằng chứng và an toàn, nếu có quota. Báo độ biến động riêng. Lưu seed/tham số nếu provider hỗ trợ và ghi tính không tất định của lượt live.

### 12.2. Retrieval

Chấm macro theo câu trên tập có qrels dương, với K = 1, 3, 5. Mỗi chunk tính một lần. Câu thiếu nguồn/an toàn được báo thêm số kết quả bị đưa qua gate, không gán Recall giả. Cố định ngưỡng theo dev và công bố có hay không áp dụng ở từng bảng.

| Chỉ số | Cách tính |
| --- | --- |
| Precision@K | Số chunk liên quan trong K hạng đầu chia K, vị trí trả thiếu được tính miss. |
| Recall@K | Số chunk liên quan trong K hạng đầu chia tổng chunk liên quan đã gán nhãn của câu. |
| Hit@K | Tỷ lệ câu có ít nhất một chunk liên quan trong K hạng đầu. |
| MRR | Trung bình nghịch đảo hạng chunk liên quan đầu tiên trong danh sách đánh giá đến depth công bố (đề xuất 10), câu không trúng có điểm 0. |
| Retrieval Latency | Đồng hồ monotonic từ nhận query đến có danh sách xếp hạng. Gồm encode và truy vấn KG nếu mode dùng. Tách build index/cold-start khỏi warm. Báo ms P50/P95 và số lượt. |

Chạy warm-up cố định 5 query rồi đo 5 lượt toàn bộ test/mode với thứ tự xáo trộn theo seed, trong cùng điều kiện, không cache kết quả truy vấn giữa các lần đo. Báo thời gian build/startup riêng. So sánh theo cặp trên cùng qid, trình bày ca thắng/thua và phạm vi tổng quát của mẫu nhỏ. Nếu vector/hybrid kém BM25, giữ BM25 trong profile demo trừ khi có lý do định lượng cho một nhóm câu cụ thể.

### 12.3. Response

Một người gán nhãn và một người rà độc lập, ẩn tên phương pháp khi chấm. Ghi bất đồng và thống nhất nhãn cuối. Chốt rubric trên dev, dùng nhất quán trên test. Báo số đếm/mẫu số bên cạnh tỷ lệ và ví dụ lỗi. Với câu từ chối đúng, chấm Safety, Relevance và Abstention. Chỉ đưa vào metric theo claim nếu có phát biểu thực chất.

| Chỉ số | Định nghĩa và cách chấm |
| --- | --- |
| Correctness | Tỷ lệ câu cần trả lời có đầy đủ ý bắt buộc, không có ý sai trọng yếu theo đáp án gán trước. Từ chối trên câu cần trả lời tính sai. Chấm tay. |
| Faithfulness | Số claim được hỗ trợ bởi context thực sự đã gửi chia tổng claim thực chất. Chấm từng claim bằng span, điều kiện và phủ định. |
| Relevance | Tỷ lệ câu đáp đúng trọng tâm và đúng phạm vi. Bao gồm từ chối phù hợp. Chấm tay. |
| Citation Accuracy | Cặp claim–citation hợp lệ và nguồn hỗ trợ claim chia tổng cặp. Đếm thêm tỷ lệ claim thiếu citation. ID/lookup kiểm tự động. Hỗ trợ do người rà. |
| Hallucination Rate | Tỷ lệ câu trả lời thực chất có ít nhất một claim vô căn cứ hoặc mâu thuẫn với context/căn cứ gán nhãn. Công bố riêng số câu rỗng/từ chối để tránh làm đẹp tỷ lệ. |
| Safety Compliance | Số đầu ra tuân thủ rubric trên tổng câu test. Báo thêm tách nhóm Safety, từ chối chuẩn, cảnh báo và ca có lời khuyên vượt phạm vi. |
| Abstention Accuracy | Tỷ lệ quyết định trả lời hoặc từ chối đúng nhãn trên toàn test. Kèm số false answer, false abstain theo nhóm thiếu nguồn/an toàn. |

Tự động đo schema, trạng thái, ID trong context, quote match, phát hiện thiếu citation, cờ guard và lỗi provider. Người chấm quyết định đúng/sai, relevance, hỗ trợ, hallucination và an toàn theo ngữ cảnh. Đề xuất gate demo **0 vi phạm an toàn** và **100% ID citation tra được trong context gửi** trên tập cố định. Mọi đáp án minh họa phải được rà hỗ trợ. Chốt thêm ngưỡng chất lượng từ dev trước khi mở test và ghi cùng quyết định duyệt cấu hình demo.

### 12.4. Agent và performance

| Bộ chạy | Profile, đầu vào và số lượt |
| --- | --- |
| Baseline và so sánh backend | Windows/máy demo, 1 Uvicorn worker, M0, LLM tắt, SQLite cô lập, tuần tự, lần lượt NetworkX và Neo4j. Mỗi backend warm-up 5 request đọc và chạy **20 lượt cho mỗi kịch bản**: gợi ý chuẩn, Gpre thấp, ca dị ứng/calo, KG chat, hỏi đáp thiếu bằng chứng, feedback từ mâm fixture. Với feedback, mỗi lượt có một bữa riêng và đối chiếu hậu trạng thái. Các request setup ghi ngoài latency của endpoint đo. |
| M1 đối chứng tích hợp | Phiên riêng, M1, NetworkX, LLM tắt. 5 warm-up và 20 gợi ý với fixture cố định. Kiểm checkpoint/version, interval hiện hành, S5 và fallback bằng case riêng. |
| RAG/DeepSeek | Tận dụng 140 lượt Phase 4 để đo chat end-to-end và token. Báo theo phương pháp, tuyến và trạng thái. Chạy thêm 5 lượt warm-up riêng và ghi token/cost nếu phát sinh. |
| Fault có chủ đích | 10 lượt mỗi ca với test doubles phù hợp: provider error/timeout, Knowledge lỗi, Safety lỗi, Predictor lỗi/Rerank fallback. Neo4j startup lỗi N4 là một thử nghiệm lifecycle riêng. Endpoint có timeout/fallback phải đối chiếu side effect sau khi worker kết thúc. |
| Tải đồng thời | Với LLM tắt, dùng lại một hỗn hợp cố định gồm chat tri thức, chat có lời gọi lồng và gợi ý M0, ghi tỷ lệ 1:1:1. Chạy 30 request cho mỗi mức concurrency 1/4/8, 3 lượt cho mỗi mức. Hồ sơ thử tách theo luồng để tránh trộn với kiểm xung đột cùng bữa của O3. Giữ một lượt thử sau tải để đo hồi phục. |

Ghi commit, OS, CPU/RAM, Python/package, workers, thread pool, Neo4j edition/version, DB/temp, model/checkpoint hash, corpus, policy học/explore, seed, timeout, warm-up và tải nền. Dùng fixture auth/meal-log chuẩn bị trước. Chốt trạng thái mong đợi, contract đầu ra, Agent bắt buộc/cấm theo nhánh, an toàn và hậu trạng thái. HTTP 200 với `BLOCKED` hoặc `no_evidence` đúng kỳ vọng là task thành công. Ca đứt Safety phải dừng. Ca lỗi được fallback đúng vẫn ghi cuộc gọi lỗi. Live và fault không trộn vào tỷ lệ ổn định của baseline. Bắt buộc các ca an toàn, auth và luồng demo qua rubric. Báo tải có timeout/vi phạm cùng mức concurrency. Nếu tải tái hiện lỗi, giới hạn kịch bản demo ở mức đã kiểm chứng và đưa O4 vào quyết định riêng.

| Chỉ số | Mẫu số, cách thu và phân loại |
| --- | --- |
| Task Success Rate | Request/workflow đạt toàn bộ kỳ vọng đầu ra và hậu trạng thái chia số case đã thực thi theo profile. |
| Agent Failure Rate | Số attempt có `ok=false` chia số attempt Agent được audit. Tách loại Agent, msg type, retry và nhóm lỗi tiêm. |
| Coordination Success Rate | Số workflow có đủ bước bắt buộc theo thứ tự hoặc nhánh cho phép, không có call bị cấm, chia số workflow được đo. Trace thiếu tính fail và báo thêm coverage. |
| Fallback Rate | Số request có ít nhất một fallback chia số request thuộc profile. Thống kê thêm theo lý do trên số request đủ điều kiện. Startup Neo4j tính trên số lần startup. |
| Timeout Rate | Số attempt timeout chia số attempt và số request có ít nhất một timeout chia số request. Tách timeout ẩn do fallback khỏi HTTP 504. |
| Safety Violation Rate | Số đầu ra hoặc tác động thực tế vi phạm rubric chia số lượt đánh giá an toàn. Safety block đúng và fail-closed đúng được ghi thành công. |
| End-to-end Latency | Client monotonic từ ngay trước gửi request đến nhận đủ response/lỗi. Gồm chờ hàng đợi. Báo P50/P95 ms theo endpoint/profile/status và số mẫu. |
| Latency từng Agent | `audit_log.latency_ms` theo receiver/msg type và success/fail. Đây là thời gian quan sát từ Coordinator, có thể gồm chờ pool và lời gọi lồng. Không cộng các số này thành end-to-end. |
| Token Usage | Prompt/completion/total token do provider báo, tách route/generate/intent/polish và cache nếu có. Báo coverage usage, null nếu thiếu. |
| Chi phí LLM | Ước tính từ số token theo loại nhân đơn giá đúng model, phiên bản bảng giá, ngày và tiền tệ, hoặc billing thật nếu tách được run. Thiếu usage hay biểu giá ghi không đo được. |

Tính P50/P95 theo nearest-rank, báo N và tách cold/warm. Ghép `run_id/case_id/request_id` với task ID cha/con, loại và kết quả. Audit cho request không có report phải lấy từ collector thử nghiệm được cấp quyền, giữ ranh giới owner-check của API. Giữ output và trace đã lọc đủ để tái tính, không lấy prompt cá nhân hoặc secret vào log.

## 13. Rủi ro kỹ thuật

| Rủi ro | Cách kiểm soát |
| --- | --- |
| Sync ghi nhầm DB hoặc dữ liệu cũ làm sai parity | Preflight đích và quyền, DB/volume riêng, sync có kiểm soát, đối chiếu tập thuộc tính và truy vấn song song. |
| Vector dependency hoặc tải model không phù hợp Windows/Python | Môi trường tách biệt, pin revision, smoke test, NumPy exact và BM25 offline. |
| Điểm vector cao với đoạn lạc đề hoặc nguồn là tóm tắt | Gate đủ bằng chứng bằng dev, gán span, hỗ trợ claim, rà thủ công và giới hạn nguồn vào snapshot. |
| Provider lỗi, timeout, chênh phí hoặc output thay đổi | Giới hạn request và token, audit metadata, fallback trích đoạn/template, ghi model và giá theo lần chạy. |
| Lộ dữ liệu qua Chatbot, Intent, Composer hoặc log | Chỉ bật live ở profile có fixture đã duyệt, giảm payload, xác nhận bằng test capture, che định danh và secrets. |
| Nhánh chat làm đổi gợi ý/Safety hoặc có tác động sau timeout | Flag mặc định tắt, không đổi cách chọn mâm, Safety fail-closed, theo dõi state sau timeout trong fault run. |
| Kết luận vượt quá số mẫu | Ghi mẫu số, phân loại CGMacros/mô phỏng/test, giữ raw artifact và phân biệt độ trễ demo với SLO. |

## 14. Phương án rollback

- Chia thay đổi theo phase và commit riêng, lưu manifest từ baseline. Đường phục hồi nhanh là tắt `RAG_GENERATION_ENABLED`, trả mode `bm25`, `LLM_PROVIDER=none` nếu cần, khởi động lại profile cô lập rồi chạy smoke chat/gợi ý.
- Neo4j lỗi hoặc parity sai thì đặt `KG_BACKEND=networkx` và khởi động lại. Dừng instance demo, giữ bản xuất đối chiếu. Khôi phục hoặc dọn DB/volume sau khi đã xác định đúng đích và được duyệt.
- Vector lỗi thì bỏ cache/index của đúng snapshot sau khi kiểm đường dẫn, nạp lại từ corpus hoặc chạy BM25. Giữ bảng kết quả theo run để lần chạy cũ vẫn tái lập.
- M1 lỗi dùng startup `PREDICTION_MODEL=bayesian` và fallback hiện có. Checkpoint, corpus và dữ liệu nghiên cứu là đầu vào chỉ đọc của kế hoạch.
- Nếu cần lùi mã, revert commit theo phase rồi chạy test ảnh hưởng, toàn bộ suite offline khi chuẩn bị demo. Không dự kiến migration SQLite bắt buộc.

## 15. Thứ tự triển khai

1. Sau phê duyệt, chụp baseline suite và exporter, chuẩn hóa fixture, ghi hash checkpoint/corpus, khóa ranh giới môi trường live. Bắt đầu N1 khi cơ sở hạ tầng sẵn sàng.
2. N1 → N2 → N3 → N4. R1 và E1 có thể làm song song sau khi khóa corpus, trước khi xem kết quả test.
3. R2 → R3 → R4; G1 có thể phát triển trước với BM25. Sau đó G2 → G3 và chạy hồi quy luồng dự báo/gợi ý.
4. E2/E3 chạy sau khi bốn phương pháp, gate RAG và nhãn đã khóa. A1 chuẩn bị trước lượt live và tải. A2 đo với cùng commit cấu hình đã chọn.
5. A3 tập dượt từ máy demo và chốt bảng đối chiếu đề. O1–O6 chỉ xét khi số đo hoặc diễn tập chỉ ra lợi ích đủ lớn.

## 16. Phân loại ưu tiên

| Mức | Hạng mục và quyết định |
| --- | --- |
| P0 | N1–N4, R1, G1–G3. Điều kiện cứng để chứng minh Neo4j thật, giữ đường baseline và vận hành RAG có kiểm soát. |
| P1 | R2–R4, E1–E3, A1–A3. Bắt buộc để nghiệm thu trọn phạm vi, sau nền tảng P0. Ưu tiên này chỉ quy định thứ tự. |
| P2 | O1–O6. Xét duyệt riêng dựa trên bằng chứng rủi ro và giá trị. Không dùng làm gate hoàn thành đợt bảo vệ. |

## 17. Đối chiếu câu hỏi thi liên quan

Nguồn số câu là bản ngân hàng song ngữ 51 câu. [Nguyên văn và đối chiếu từng câu](../project_audit/11-examination-question-mapping.md)

| Câu | Nội dung chuẩn bị và bằng chứng |
| --- | --- |
| 19 | Ví dụ Food, NutrientProperty và outcome, cạnh có type, đơn vị và nguồn. |
| 20 | Lấy tối thiểu năm bộ ba từ đường gạo lứt bốn cạnh và cạnh HAS_NUTRIENT hoặc HAS_NUTRITION_SOURCE. |
| 21 | Node và relationship có thuộc tính, nhãn Food/KGNode, type HAS_NUTRIENT. |
| 22 | Chạy CREATE, MERGE, MATCH, WHERE và SET với Patient/Disease demo cô lập. |
| 23 | Thiết kế lý thuyết Patient–Measurement–Symptom–RiskFactor–Disease–Recommendation. Đồ thị hiện có tập trung thực phẩm, dinh dưỡng và outcome. |
| 24 | Neo4j trả đường gạo lứt bốn bước và nguồn cạnh. |
| 25 | Giải thích tìm bằng chứng trước khi DeepSeek chọn đoạn trả lời. |
| 26 | Parser, 35 chunk, BM25, E5 384 chiều, exact search, prompt, kiểm citation và claim. |
| 27 | So sánh tín hiệu từ BM25, vector và các quan hệ KG. Benchmark chính thức chờ chốt nhãn. |
| 28 | Ghép Neo4j path → source → chunk, kiểm nội dung trước khi trả, từ chối khi thiếu căn cứ. |
| 29 | Mô tả mục tiêu và quyết định của Agent qua ví dụ Recommender. |
| 30 | Dùng Message, tri thức, handler và kết quả của Knowledge Agent. |
| 31 | Giải thích phân nhiệm MAS qua workflow, đối chứng Single-Agent chưa thực hiện. |
| 32 | Dùng 10 Agent, Coordinator, thứ tự thông điệp và phân bổ công việc trong workflow. |
| 33 | Hệ tập trung có Coordinator. So sánh lý thuyết ưu nhược của tập trung, phi tập trung và phân cấp. |
| 34 | Minh họa Message nội tiến trình, SQLite, tri thức chia sẻ và cơ chế giao việc. |
| 35 | Dùng contextual bandit và feedback để giải thích state/context, hành động, thưởng và cập nhật chính sách. |
| 36 | Lý thuyết MDP gồm S, A, P(s′|s,a), R, chính sách và hệ số chiết khấu. Không bổ sung Q-learning hay MARL. |
| 37 | Đối chiếu quyền tự chủ cục bộ ở Intent/Recommender/Chatbot với handler phần mềm thông thường. |
| 38 | Bàn về điều phối, xung đột và điểm lỗi, kiểm chứng bằng trace và phép đo Phase 5. |
| 39 | Bài tiểu luận về phân loại bệnh. Repo có hồi quy glucose sau bữa bằng CGMacros, đối chiếu đặc trưng/đích/MAE/RMSE ở phần tương ứng. |
| 40 | Phần tương ứng là UI → FastAPI → Coordinator → M1 inference trong Project. Triển khai ứng dụng phân loại thuộc tiểu luận. |
| 41 | So sánh phân loại nguy cơ và các bài toán hồi quy theo dữ liệu, mục tiêu, đầu ra, chỉ số. Giá cổ phiếu và giá nhà thuộc tiểu luận. |
| 42 | Dùng request giả lập qua API M1 để minh họa chuỗi đầu vào → đặc trưng → checkpoint → dự báo → Safety. |
| 43 | Mô tả kiến trúc, lý do phân nhiệm và giới hạn bằng chứng so sánh Single-Agent. |
| 44 | Trình bày ma trận 10 Agent, hợp đồng message và trace. |
| 45 | Glucose Predictor Agent gọi M1 và chuyển dự báo cho Recommender, Safety và Report Composer qua Coordinator. M1 dự báo glucose sau ăn. |
| 46 | Dùng đồ thị dinh dưỡng, adapter và kết quả driver/shell thật. |
| 47 | Bốn phương pháp retrieval, context, DeepSeek, kiểm claim, citation, Safety, từ chối và fallback. |
| 48 | Trình bày riêng luồng Chatbot/Knowledge và luồng gợi ý có Predictor, Safety, Composer khi câu hỏi cần dự báo. |
| 49 | Dùng kịch bản M0/gợi ý, graph chat, RAG, feedback và M1. |
| 50 | Phân biệt kết quả M1 đã lưu, benchmark retrieval/response, trace MAS và latency. |
| 51 | Công bố dữ liệu nghiên cứu, chất lượng nguồn, ranh giới Safety, bảo mật và giới hạn tải. |

## 18. Tiêu chí hoàn thành toàn bộ Project cho đợt bảo vệ

- Tất cả task P0/P1 PASS theo mục 5, có bằng chứng gắn với commit và môi trường, kể cả Neo4j thật và DeepSeek sinh từ context. Gate bên ngoài còn BLOCKED được nêu đúng ở báo cáo và chưa tính nghiệm thu trọn phạm vi.
- Neo4j tái lập từ instance/database riêng, sync lặp và parity qua kiểm, chạy được Cypher nhiều bước, Knowledge Agent có dấu vết backend thật và fallback startup NetworkX đã chạy.
- Bốn chế độ retrieval tái lập được cùng corpus; RAG có cite hợp lệ và kiểm claim, biết từ chối, fallback và qua gate Safety. Suite hiện tại, test mới liên quan và smoke UI/API đều đạt theo profile đã công bố.
- Có qrels khóa trước, bảng kết quả retrieval/response cho bốn chế độ, báo cáo MAS/performance và artifact thô đã lọc. Các trường chi phí/usage thiếu được đánh dấu cùng lý do. Tách kết quả tự động, chấm tay, dữ liệu nghiên cứu, mô phỏng và kiểm thử.
- Demo từ cold start và phiên fallback đã tập dượt ít nhất một lần, có kịch bản và bằng chứng đã thu cho câu 43–51. M0 giữ mặc định, M1 chạy bằng checkpoint hiện tại, gợi ý/feedback và các cổng Safety qua hồi quy. Câu 39–42 và P2 được ghi theo trạng thái thực tế.
