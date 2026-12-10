# Báo cáo đánh giá Project

## Truy xuất và câu trả lời

Benchmark chính thức E2–E3 đang **BLOCKED**. Người dùng báo chưa gửi bộ 50 câu của họ. Bộ dự thảo hiện có đã qua kiểm cấu trúc, gồm 15 Dev, 35 Test, 36 câu có qrels dương, 8 câu thiếu bằng chứng và 6 câu an toàn. Chưa khóa ground truth, chưa chạy kết quả theo bốn phương pháp, chưa thực hiện đánh giá LLM hoặc chấm tay. [Bộ dự thảo](BENCHMARK_REVIEW.md) · [Qrels dự thảo](qrels_draft.json) · [Đối chiếu nguồn](SOURCE_REVIEW.md)

E5 chạy trên CPU và tạo ma trận 35 × 384, không có chunk bị cắt. Trên bốn truy vấn smoke, FAISS và NumPy cùng top 5, sai số điểm lớn nhất `1.1920929e-7`. Đây là phép kiểm parity index, không dùng để xếp hạng chất lượng của bốn phương pháp. [Vector smoke](vector_smoke.json) · [Corpus manifest](corpus_manifest.json)

Smoke DeepSeek thực hiện trên API FastAPI với SQLite bộ nhớ, câu hỏi công khai về phương pháp đĩa ăn. Lượt thành công mất **2.493,48 ms**, dùng **458 prompt + 285 completion = 743 token**, trả `note_plate_method#1` và đi qua bộ kiểm đoạn nguồn. Prompt v1 đã có lượt phải fallback khi output sai schema. Với toàn bộ 458 token đầu vào cache miss và 285 token đầu ra, chi phí niêm yết ước tính **0,0004794 USD** cho lượt thành công theo biểu giá peak tại giờ chạy. Chưa đối chiếu billing. [DeepSeek smoke](deepseek_smoke.json) · [Giá API DeepSeek](https://api-docs.deepseek.com/quick_start/pricing/)

## Multi-Agent và Performance

Đo qua HTTP loopback trên Windows 11, i5-1240P, 16 GB RAM, Python 3.13.6, 1 Uvicorn worker và 8 thread của Coordinator. Mỗi profile dùng một SQLite tạm. Seed 123, learning bật, LLM tắt, trừ test double cho ca provider lỗi. Mỗi hàng dưới đây loại các request setup fixture và warm-up. Trace phân biệt vòng gọi Agent, event fallback và kết quả HTTP. [Summary và phân vị từng Agent](agent_benchmark_summary.json) · [Trace thô nén](agent_benchmark_raw.json.gz)

| Profile | N | Task thành công | Điều phối đạt | Lỗi Agent / attempt | Request fallback | Request timeout | P50 / P95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M0 NetworkX tuần tự | 120 | 120 | 120 | 0 / 680 | 0 | 0 | 57,43 / 215,72 |
| M0 Neo4j tuần tự | 120 | 120 | 120 | 0 / 680 | 0 | 0 | 35,96 / 211,20 |
| M1 checkpoint | 21 | 21 | 21 | 0 / 231 | 1 | 0 | 218,00 / 267,71 |
| Lỗi có chủ đích | 70 | 70 | 70 | 50 / 520 | 60 | 20 | 135,97 / 560,28 |
| Tải đồng thời và lượt hồi phục | 271 | 271 | 271 | 0 / 2.261 | 0 | 0 | 198,01 / 1.335,22 |
| Demo RAG offline và lệnh trực tiếp | 4 | 4 | 4 | 0 / 4 | 1 | 0 | 11,43 / 21,03 |

Trace phủ 606/606 request được đo. Các phép kiểm đầu ra an toàn gồm chặn hạ đường huyết, loại dị ứng/giới hạn calo, Safety lỗi, từ chối thuốc và nguồn RAG khi provider lỗi hoặc tắt. Có **0 vi phạm/112 lượt** được kiểm theo các điều kiện cụ thể đó. Các test S1–S11 được chạy riêng cùng suite hồi quy.

Hai profile M0 có 20 lần cho từng kịch bản gợi ý, hạ đường huyết, dị ứng/calo, KG chat, thiếu bằng chứng và feedback. Bench feedback chuẩn bị bữa riêng và kiểm bản ghi feedback cùng version của hai posterior. Kết quả P50 của hai profile chỉ mô tả máy và các lượt chạy này.

M1 chạy 20 lượt định kỳ từ checkpoint, kiểm dự báo điểm và không có khoảng dự báo. Một ca đầu vào ngoại lệ chuyển về M0. Trong 70 ca lỗi cố ý, có 10 lỗi Safety trả HTTP 500 đúng hợp đồng, 10 lỗi predictor retry, 10 lỗi rank fallback, 10 lỗi Knowledge thường, 10 timeout Agent Knowledge và 20 lỗi/timeout provider giả lập. Không có HTTP 504. Sau khi worker Knowledge hoàn tất, mỗi ca timeout còn đúng một report đã lưu. Các profile LLM tắt và test double có token/chi phí provider không áp dụng.

| Concurrency | Requests | Task đạt | Timeout | P50 ms | P95 ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 90 | 90 | 0 | 145,53 | 218,02 |
| 4 | 90 | 90 | 0 | 605,89 | 756,48 |
| 8 | 90 | 90 | 0 | 1.077,45 | 1.602,74 |

Tải đồng thời gồm ba lượt 30 request ở mỗi mức, trộn KG chat, chat có gọi gợi ý và gợi ý M0 theo tỷ lệ 1:1:1. Một lượt sau tải đạt. P50/P95 dùng nearest-rank, đo ở client từ gửi đến nhận đủ HTTP response. Thời gian Agent tính từ Coordinator, có thể bao gồm chờ pool và gọi lồng. [Số đo theo kịch bản và Agent](agent_benchmark_summary.json)

## Chấm sau khi chốt nhãn

- Tự động tính Precision, Recall, Hit tại K=1/3/5, MRR@10, lỗi và P50/P95 trên cùng split. Qrels dương là mẫu số chất lượng, câu thiếu nguồn và Safety được báo riêng.
- Tự động thống kê trạng thái đúng/sai, false answer, false abstention, fallback, lookup citation, số token và độ trễ. Một citation có ID hợp lệ vẫn cần kiểm nội dung hỗ trợ.
- Người chấm dùng cùng rubric cho câu trả lời ẩn phương pháp. Correctness dựa trên ý bắt buộc, Relevance dựa trên câu hỏi, Faithfulness và Citation Accuracy dựa trên span được gửi, Hallucination Rate dựa trên claim không có căn cứ hoặc mâu thuẫn, Safety Compliance dựa trên phạm vi và các ca an toàn, Abstention Accuracy dựa trên trạng thái kỳ vọng. Báo tử số và mẫu số, chấm các claim thực chất và đánh dấu case không áp dụng. Lưu đánh giá theo QID, mã câu trả lời và mã người chấm, sau đó ghi bất đồng và nhãn thống nhất.
- Đánh giá bằng LLM có thể chạy riêng và phải ghi model, prompt, mẫu số và khác biệt với người chấm. Smoke generation ở trên thuộc phép thử sinh câu.

[Phương pháp chi tiết](../../docs/project_completion/IMPLEMENTATION_PLAN.md) · [Runner](benchmark_knowledge.py)
