# 04 · Retrieval-Augmented Generation

Có hai kho nội dung và nhiều nhánh trả lời. DeepSeek thật được kiểm chứng ở bước chọn công cụ chat, phân tích ý định và viết lại báo cáo gợi ý. Nội dung sức khỏe của nhánh đã chạy đến từ bản tóm tắt cục bộ. Luồng giải thích mâm nối đường KG với BM25 và thường dựng phần trình bày bằng template. [Chatbot](../../backend/app/agents/chatbot_agent.py#L342) · [Knowledge](../../backend/app/agents/knowledge_agent.py#L64) · [Composer](../../backend/app/agents/report_composer.py#L54)

| Giai đoạn | Hiện trạng và bằng chứng |
| --- | --- |
| Ingestion | File `*.md` hoặc `*.txt` trong corpus, bỏ README. Đã đọc 11 tài liệu và sinh 35 chunk. `HealthChat` tải JSON tĩnh gồm 10 entry, chín URL của Vinmec và Nhà thuốc FPT Long Châu. Metadata ghi ngày rà soát 27/11/2026. Đây là metadata nội bộ; nội dung gốc và tính đúng y khoa chưa được thẩm định trong lần audit. [Corpus](../../backend/data/corpus/README.md#L1) · [Health sources](../../backend/data/health_sources.json#L1) |
| Làm sạch và chunking | Parse front matter, tách theo heading `##`, ID `doc_id#n`, lưu title, section, source, doc_type, text. Chuẩn hóa, tách token, loại stopword/chuỗi số, bỏ dấu và thêm bigram. [Retriever](../../backend/app/rag/retriever.py#L23) |
| Index và embedding | BM25 in-memory dùng TF, IDF, chiều dài và độ dài trung bình. `k1=1,5`, `b=0,75`. `HealthChat` có scorer riêng dùng (5 × số keyword khớp + overlap title + 0,25 × overlap summary). Embedding, semantic index, vector database và reranker độc lập chưa triển khai. [BM25](../../backend/app/rag/retriever.py#L66) · [Scorer tóm tắt](../../backend/app/rag/health_chat.py#L71) |
| Ranking và Top-K | `Retriever.search` mặc định k=3, min score 1,5. SEARCH_HEALTH k=2, min 2,0. Knowledge giải thích lấy tối đa 5 đường và 3 evidence mỗi mâm, tìm chunk top-1 trong doc ID trên đường với ngưỡng 0,5. TOPIC_EVIDENCE dùng truy vấn mẫu top-1. [Ranking](../../backend/app/rag/retriever.py#L109) · [Knowledge](../../backend/app/agents/knowledge_agent.py#L52) |
| Context và citations | Phiếu gợi ý có `KGPath.sources`, `Evidence` (chunk, doc, title, section, source, đoạn trích tối đa 240 ký tự và score). Chat trả URL ở nhánh tóm tắt hoặc ID ghi chú và nguồn diễn giải ở BM25, đường kèm ID nguồn ở nhánh KG. [To Evidence](../../backend/app/agents/knowledge_agent.py#L28) · [Schema](../../backend/app/schemas.py#L192) · [Chat evidence](../../backend/app/agents/chatbot_agent.py#L382) |
| Prompt, trả lời và fallback | Luật chặn một số câu y tế trước. DeepSeek chọn tool từ allowlist với tối đa 80 token; khi lỗi chọn mặc định. Nhánh có tóm tắt trả tóm tắt nguyên văn từ JSON, hoặc chuyển sang trích BM25 nếu title đủ khớp. Thiếu match nguồn ban đầu có thể trả `no_evidence` trước BM25. Ở luồng mâm, Composer tạo template rồi có thể gửi template cho LLM để viết lại. [Planner](../../backend/app/agents/chatbot_agent.py#L254) · [Chat reply](../../backend/app/agents/chatbot_agent.py#L342) · [Composer](../../backend/app/agents/report_composer.py#L83) |

## Phân loại theo luồng đã quan sát

- **VERIFIED** · Retrieval có trả văn bản trích hoặc template, và retrieval được bổ sung bằng KG. Các kết quả đi qua Coordinator trong chat và gợi ý. Truy vấn project dùng allowlist tài liệu/mã với keyword và một số kịch bản cố định. [Chat project](../../backend/app/agents/chatbot_agent.py#L273) · [Luồng gợi ý](../../backend/app/agents/coordinator.py#L292)
- **VERIFIED** · Chat có LLM làm tool router. **NOT IMPLEMENTED** · Pipeline đưa top-k chunk và đường KG vào prompt để DeepSeek trực tiếp tổng hợp câu trả lời sức khỏe có citation. Composer nhận phần **template**, có thể gồm nhãn và nội dung lời khuyên đã cấu trúc. Mã không dựng prompt riêng bằng danh sách chunk gốc để tổng hợp câu trả lời chat. [Planner prompt](../../backend/app/agents/chatbot_agent.py#L262) · [Composer template](../../backend/app/agents/report_composer.py#L54)
- **PARTIAL** · Kiểm soát hallucination dựa vào allowlist, dữ liệu soạn sẵn, kiểm tra có `chunk_id`, kiểm tra số mới/tên món khi LLM viết lại, và bỏ gợi ý hoặc giải thích theo loại lỗi. Chưa có kiểm tra entailment từng phát biểu, citation attribution, xác thực nguồn ngoài, bộ ca adversarial định lượng hay LLM judge độc lập. Nguồn chunk hợp lệ vẫn có thể lệch câu hỏi. [Safety postcheck](../../backend/app/agents/safety_agent.py#L230) · [Sanity check Composer](../../backend/app/agents/report_composer.py#L93)

## Kiểm chứng truy xuất

| Ca | Quan sát |
| --- | --- |
| BM25 trực tiếp, “tải đường huyết và chỉ số đường huyết” | Top-3 `note_gi_gl#1` 20,49, `#3` 15,62, `#2` 12,73. |
| BM25 trực tiếp, “chất xơ và ngũ cốc nguyên hạt” | Top-3 `note_whole_grains#2` 24,72, `note_fiber#3` 20,15, `note_fiber#2` 19,84. |
| Chat offline, “Đi bộ sau ăn có lợi ích gì cho người đái tháo đường?” | 200, `answered`, SEARCH_HEALTH. Top evidence `note_post_meal_walking#1` 24,48, kèm ghi chú diễn giải. |
| Chat offline, “Triệu chứng đái tháo đường là gì?” | 200, `answered`, nguồn chọn `vm_symptoms`. Evidence phụ có ghi chú hạ đường huyết và mục tiêu, ví dụ nhiễu trong BM25 không đồng nghĩa nguồn trả lời chính. |
| Chat offline về đường KG của cơm gạo lứt | 200, `query_knowledge_graph`, một đường bốn bước. |
| Chat offline, “Sao Hải Vương có bao nhiêu vệ tinh?” | 200, `no_evidence`, không phát tool call. |
| Chat với DeepSeek thật, câu hỏi triệu chứng chung | 200, nhà cung cấp trả response có choices, app gọi `search_health_knowledge` và chọn `vm_symptoms`. Usage 107 prompt, 10 completion, tổng 117 token trong lượt chọn tool. |
| Gợi ý mâm với DeepSeek thật và hồ sơ giả lập | 200, OK, ba mâm, `intent.source=llm` và `narrative_source=llm`. Provider trả 921 token cho parse intent và 886 token cho polish. Composer chấp nhận bản viết lại theo guard hiện hành. |

Các điểm BM25 là score xếp hạng nội bộ, không phải xác suất hay điểm đánh giá y khoa. Các ca trên là kiểm tra hành vi, chưa có qrels để tính Precision/Recall@K, Hit@K, MRR hay NDCG. [Tests chat](../../tests/test_chatbot_agent.py#L96) · [Tests truy xuất](../../tests/test_units.py#L63) · [Đánh giá](08-evaluation.md)
