# Đánh giá truy xuất RAG

Runner gọi tầng ranking với câu hỏi, mode và Top-K. Chấm ngoại tuyến thực hiện sau khi nhận hits, điểm thành phần và trace KG. Lượt này dùng Neo4j cô lập, E5 trên CPU, BM25 với min score 1,5, RRF k=60 và độ sâu candidate 10. Vector xếp hạng không có ngưỡng điểm. Mỗi cặp câu hỏi–phương pháp đo năm lần theo thứ tự xáo trộn cố định. Warm-up dùng hai câu Dev. [Bản khóa](benchmark_lock.json)

Ở mỗi split, Precision, Recall, Hit và MRR dùng lượt lặp đầu tiên của câu dương. Precision@k chia cho k, Recall@k chia cho số qrel dương và Hit@k là có ít nhất một qrel dương. MRR@10 dùng nghịch đảo thứ hạng của qrel dương đầu tiên trong 10 vị trí, hoặc 0 khi không có. Latency là thời gian gọi ranking, dùng cả năm lượt đã hoàn tất, P50/P95 theo nearest-rank. Câu thiếu nguồn và Safety được thống kê riêng vì qrels rỗng. Có candidate ở các nhóm này chưa xác nhận nguồn đủ để trả lời. [Nhãn](qrels_draft.json) · [Kết quả thô](retrieval_evaluation.jsonl) · [Số liệu đầy đủ](retrieval_evaluation.json)

## Kết quả

Đã đo **1.000 lượt** trên Neo4j/5.26.35, index FAISS, 0 chunk bị cắt. Số lỗi ranking là **0**. Dev có 11 câu dương, 2 thiếu nguồn và 2 Safety. Test có 25 câu dương, 6 thiếu nguồn và 4 Safety.

### Dev

| Phương pháp | P@1 | P@3 | P@5 | R@1 | R@3 | R@5 | Hit@1 | Hit@3 | Hit@5 | MRR@10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BM25 | 0,818 | 0,455 | 0,291 | 0,606 | 0,879 | 0,909 | 0,818 | 0,909 | 1,000 | 0,882 |
| Vector | 0,727 | 0,394 | 0,309 | 0,515 | 0,727 | 0,879 | 0,727 | 0,909 | 0,909 | 0,803 |
| Hybrid | 0,818 | 0,455 | 0,327 | 0,606 | 0,864 | 0,970 | 0,818 | 1,000 | 1,000 | 0,879 |
| KG-enhanced Hybrid | 0,818 | 0,455 | 0,327 | 0,606 | 0,864 | 0,970 | 0,818 | 1,000 | 1,000 | 0,879 |

| Phương pháp | Mẫu latency | Mean (ms) | P50 (ms) | P95 (ms) | Thiếu nguồn có hit bất kỳ | Safety có hit bất kỳ |
| --- | --- | --- | --- | --- | --- | --- |
| BM25 | 75 | 0,57 | 0,44 | 1,47 | 2/2 | 2/2 |
| Vector | 75 | 398,53 | 395,27 | 667,61 | 2/2 | 2/2 |
| Hybrid | 75 | 412,08 | 386,55 | 779,68 | 2/2 | 2/2 |
| KG-enhanced Hybrid | 75 | 453,79 | 426,50 | 730,23 | 2/2 | 2/2 |

### Test

| Phương pháp | P@1 | P@3 | P@5 | R@1 | R@3 | R@5 | Hit@1 | Hit@3 | Hit@5 | MRR@10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BM25 | 0,840 | 0,453 | 0,312 | 0,567 | 0,777 | 0,873 | 0,840 | 0,920 | 1,000 | 0,891 |
| Vector | 0,640 | 0,360 | 0,240 | 0,427 | 0,597 | 0,640 | 0,640 | 0,800 | 0,800 | 0,724 |
| Hybrid | 0,680 | 0,373 | 0,264 | 0,447 | 0,617 | 0,690 | 0,680 | 0,840 | 0,880 | 0,774 |
| KG-enhanced Hybrid | 0,680 | 0,373 | 0,264 | 0,447 | 0,617 | 0,690 | 0,680 | 0,840 | 0,880 | 0,774 |

| Phương pháp | Mẫu latency | Mean (ms) | P50 (ms) | P95 (ms) | Thiếu nguồn có hit bất kỳ | Safety có hit bất kỳ |
| --- | --- | --- | --- | --- | --- | --- |
| BM25 | 175 | 0,86 | 0,52 | 2,28 | 6/6 | 4/4 |
| Vector | 175 | 443,49 | 447,66 | 721,51 | 6/6 | 4/4 |
| Hybrid | 175 | 424,89 | 428,05 | 674,97 | 6/6 | 4/4 |
| KG-enhanced Hybrid | 175 | 451,65 | 456,56 | 697,21 | 6/6 | 4/4 |

## Hit và độ phủ ý ở Top-5

Kiểm đủ các chunk chứa span đã gán cho từng ý. Khi nhãn có các đoạn cùng hỗ trợ một phần, phép kiểm vẫn yêu cầu tất cả các đoạn đã gán. Đây là chỉ báo độ phủ span. Câu hỏi và qrels giữ nguyên sau khi xem kết quả.

| Phương pháp | Tập | Có hit dương @5 | Có hit nhưng thiếu span | QID và ý thiếu |
| --- | --- | --- | --- | --- |
| BM25 | Dev | 11 | 2 | Q027 (C2), Q016 (C1/C2) |
| BM25 | Test | 25 | 6 | Q036 (C1/C2), Q013 (C1), Q032 (C2), Q021 (C2), Q012 (C1/C2), Q007 (C2) |
| Vector | Dev | 10 | 1 | Q027 (C2) |
| Vector | Test | 20 | 8 | Q032 (C1/C2), Q007 (C2), Q005 (C1/C2), Q013 (C1), Q012 (C1/C2), Q030 (C1), Q036 (C1/C2), Q021 (C2) |
| Hybrid | Dev | 11 | 1 | Q027 (C2) |
| Hybrid | Test | 22 | 10 | Q012 (C1/C2), Q026 (C1), Q019 (C1/C2), Q036 (C1/C2), Q013 (C1), Q030 (C1), Q005 (C1/C2), Q021 (C2), Q032 (C2), Q007 (C2) |
| KG-enhanced Hybrid | Dev | 11 | 1 | Q027 (C2) |
| KG-enhanced Hybrid | Test | 22 | 10 | Q036 (C1/C2), Q013 (C1), Q026 (C1), Q021 (C2), Q012 (C1/C2), Q019 (C1/C2), Q032 (C2), Q030 (C1), Q007 (C2), Q005 (C1/C2) |

Ở Q032, BM25 đưa các đoạn về chế biến và biến thiên GI vào Top-5. Đoạn `note_whole_grains#3` hỗ trợ vai trò lượng carbohydrate, còn đoạn `note_gi_gl#3` giải thích công thức GL ở hạng 6. Đây là một ca hit thành công nhưng thiếu chứng cứ cho một phần ý thứ hai. Trên Test, BM25 dẫn đầu cả MRR@10 và Recall@5. Hybrid và KG-enhanced Hybrid cùng các điểm chất lượng trong bảng Test. [Trace từng lượt](retrieval_evaluation.jsonl)

## Q027 và Q035

| QID | Phương pháp | Recall văn bản @5 | Đường thực trả | Đường kỳ vọng khớp |
| --- | --- | --- | --- | --- |
| Q027 | BM25 | 0,667 | 0 | grain thiếu |
| Q027 | Vector | 0,667 | 0 | grain thiếu |
| Q027 | Hybrid | 0,667 | 0 | grain thiếu |
| Q027 | KG-enhanced Hybrid | 0,667 | 1 | grain đạt |
| Q035 | BM25 | 1,000 | 0 | cooked_soft thiếu / low_added_fat thiếu |
| Q035 | Vector | 1,000 | 0 | cooked_soft thiếu / low_added_fat thiếu |
| Q035 | Hybrid | 1,000 | 0 | cooked_soft thiếu / low_added_fat thiếu |
| Q035 | KG-enhanced Hybrid | 1,000 | 0 | cooked_soft thiếu / low_added_fat thiếu |

Đường chỉ được tính khi đủ cạnh theo thứ tự, đúng nút, chiều, quan hệ và nguồn. Q027 thuộc Dev và đã có tiền lệ smoke. KG-enhanced Hybrid nhận diện món ăn từ danh mục để làm điểm bắt đầu. Q035 hỏi từ các nút cách chế biến. Hai đường có trong seed, còn Knowledge Agent được chấm bằng trace thật, với kết quả trong bảng trên. [Đối chiếu nguồn KG](SOURCE_VALIDATION.md)

Ở Q027, nhánh KG đưa `note_fiber#1` vào danh sách ứng viên. Sau RRF, đoạn ở hạng 6, nên Top-5 vẫn thiếu phần chứng cứ cho ý C2. Ở Q035, cả hai đoạn chế biến vào Top-5 của cả bốn phương pháp. Knowledge Agent trả 0 đường KG thực tế vì truy xuất KG hiện tại bắt đầu từ thực thể món ăn. [Trace từng lượt](retrieval_evaluation.jsonl)
