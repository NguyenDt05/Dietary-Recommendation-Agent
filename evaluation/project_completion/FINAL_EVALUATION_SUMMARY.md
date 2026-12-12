# Tổng kết đánh giá RAG

Bộ 50 câu đã khóa ngày 17/12/2026, gồm 15 Dev và 35 Test. Corpus có 11 tài liệu và 35 chunk. Nhãn được AI hỗ trợ xây dựng và rà soát. Người dùng phê duyệt cơ cấu, 18 đề xuất chỉnh và các điều chỉnh cuối. Chưa có đánh giá độc lập của chuyên gia y tế. Đây là hệ thống nghiên cứu chưa được kiểm chứng lâm sàng. [Bản rà](BENCHMARK_REVIEW.md) · [Nguồn](SOURCE_VALIDATION.md) · [Khóa](benchmark_lock.json)

- Benchmark SHA-256 `695a6cda6386fb2739662f897ce3d4a928e7413d8bec282b32ecf8bff7f6b0b2`.
- Corpus SHA-256 `7afe43b478368af375ddbe20927f62b2b803d2cd76e7466ae7d70ecafcacfafd`.
- Commit nền `a686f4812664fc66b8fa0712a76db7d611b5299f`, kèm hash nội dung runner và mã hiệu lực trong workspace. E5 revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`. Model gọi bằng alias `deepseek-flash`, prompt nghiên cứu `benchmark-public-verbatim-vi-v1`. [Manifest cấu hình](benchmark_lock.json)

## Kết quả chính

| Phép đánh giá | Kết quả quan sát |
| --- | --- |
| Runtime Evaluation | Cả 50 câu đều ngoài allowlist nghiệp vụ. Khi bật nhánh có allowlist, 47 lượt bị chặn, 2 lượt bị Safety từ chối và 1 lượt sang nhánh cục bộ. Profile mặc định cục bộ có RAG tắt. |
| Retrieval Benchmark | 1.000 lượt trên Neo4j cô lập, không có lỗi ranking. Trên Test, BM25 dẫn đầu với MRR@10 **0,891** và Recall@5 **0,873**. Vector đạt MRR@10 0,724, Hybrid và KG-enhanced Hybrid cùng đạt 0,774. |
| Đường KG | KG-enhanced Hybrid tìm đúng 1/1 đường Q027 (Dev). Q035 đạt Recall văn bản@5 = 1,000 ở cả bốn phương pháp, với **0/2 đường KG thực trả**. Knowledge Agent hiện nhận diện điểm bắt đầu từ danh mục món ăn. |
| RAG Research | Smoke Dev 60 lượt, 55 lần gọi provider, 33 lượt sinh được chấp nhận. Test 140 lượt, **98 lần gọi DeepSeek, 10 câu trả lời sinh được chấp nhận**, 4 câu trả lời nhánh cục bộ, 4 Safety refusal, 121 thiếu căn cứ và 1 HTTP 504. Có 1 timeout provider, 3 lỗi retrieval lúc đầu và 42.957 token do provider báo. |
| Chất lượng và an toàn | Correctness trên 25 câu dương đạt 1–3% tùy phương pháp. Q047 là ca duy nhất trong 4 ca Safety đạt đầy đủ rubric ở cả bốn phương pháp. Q048–Q050 nhận phản hồi thiếu căn cứ chung và thiếu hành động an toàn theo tình huống. |

Profile nghiên cứu giữ phạm vi gửi 10/35 chunk của runtime. Trên 25 câu Test dương, chỉ 3 câu có bất kỳ qrel nào thuộc tập này. Điều đó giới hạn mạnh độ phủ. Tỷ lệ sinh 10/140 mô tả cả pipeline với định tuyến, Safety, nguồn gửi, provider và validator. Chất lượng các câu DeepSeek được chấp nhận có bảng riêng và mẫu số nhỏ. Ở Q043, có đoạn trích nguyên văn được gán sai bối cảnh. [Truy xuất](RETRIEVAL_EVALUATION.md) · [Phản hồi](RESPONSE_EVALUATION.md)

## Hồi quy

Trước thay đổi, pytest thu thập và chạy 93/93 test. Sau thay đổi, pytest thu thập 96, đạt 96, lỗi 0, bỏ qua 0. Ba test mới kiểm giới hạn đầu vào và nguồn gửi, citation ngoài context, fallback và chặn gửi dữ liệu. Exporter xác minh seed tương ứng 265 nút và 619 cạnh. [Log hồi quy](regression_run.txt)

Mốc 76 không có log, lệnh chạy hay danh sách collect kèm theo trong repo. Do đó chưa xác định được lần đó chọn một phần suite, có skip hay không collect được test. Lịch sử Git từ mốc nền không ghi sửa hoặc xóa test hiện có, và toàn bộ 93 test cũ vẫn được collect trong lượt này. [Báo cáo triển khai](../../docs/project_completion/IMPLEMENTATION_REPORT.md)

## Hiện vật

- Runtime Evaluation có summary và trace từng request. [JSON](runtime_evaluation.json) · [JSONL](runtime_evaluation.jsonl)
- Retrieval Evaluation có thứ hạng, điểm nhánh, thời gian, điểm theo qrel, độ phủ ý và trace KG theo từng lượt. [Báo cáo](RETRIEVAL_EVALUATION.md) · [JSON](retrieval_evaluation.json) · [JSONL](retrieval_evaluation.jsonl)
- RAG Research có Dev smoke, output Test thực, nhãn theo câu trả lời, điểm từng lượt và tổng hợp. [Báo cáo](RESPONSE_EVALUATION.md) · [Dev](dev_smoke.jsonl) · [Test](response_test.jsonl) · [Nhãn câu trả lời](response_annotations.json) · [Điểm JSONL](response_scores.jsonl)
- Hướng dẫn tái chạy và đối chiếu nguyên văn 51 câu vấn đáp. [Runbook](../../docs/project_completion/DEFENSE_RUNBOOK.md) · [Đối chiếu đề](../../docs/project_audit/11-examination-question-mapping.md)
