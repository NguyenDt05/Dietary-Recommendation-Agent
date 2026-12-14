# So sánh ba mô hình NLU

Điểm chọn là 0,70 × macro F1 Validation + 0,30 × recall macro của sáu intent chỉnh mâm trên Validation. Dùng log loss Validation khi đồng điểm. Hai cấu hình PyTorch được so theo điểm trung bình qua seed trước khi chọn checkpoint. Chọn ngưỡng qua độ đúng khi chấp nhận và phạt gán nhầm intent chỉnh mâm trên Validation.

| Mô hình | F1 Dev | Recall chỉnh mâm Dev | Ngưỡng | Accuracy Test | Precision macro | Recall macro | F1 Test | Recall chỉnh mâm Test |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistic Regression | 0,432 | 0,264 | 0,30 | 0,668 | 0,672 | 0,612 | 0,586 | 0,475 |
| MLP PyTorch | 0,416 | 0,289 | 0,65 | 0,626 | 0,698 | 0,562 | 0,571 | 0,429 |
| BiLSTM PyTorch | 0,497 | 0,197 | 0,80 | 0,397 | 0,311 | 0,340 | 0,280 | 0,278 |

BiLSTM đạt điểm chọn 0,407 trên Validation. Logistic Regression đạt 0,382 và MLP đạt 0,378. Checkpoint triển khai được chốt trước phép đo Test. Logistic Regression có macro F1 Test cao nhất. BiLSTM có recall thấp nhất ở nhóm chỉnh mâm trên cả Validation và Test. Coverage Test qua ngưỡng của BiLSTM là 44,1%.

| Mô hình | Log loss Dev | Log loss Test | Artifact (byte) | p50 CPU (ms) | p95 CPU (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Logistic Regression | 1,764 | 1,615 | 1.071.932 | 0,951 | 1,971 |
| MLP | 1,707 | 1,522 | 8.581.935 | 1,222 | 1,923 |
| BiLSTM | 2,179 | 2,709 | 722.099 | 0,511 | 1,739 |

Độ trễ đo trên 96 lần suy luận câu đơn đã làm nóng trên CPU Windows và gồm tokenize/vectorize. JSON chứa precision, recall, F1 và support theo intent, các lát theo nguồn/dấu/số và ba ma trận nhầm lẫn. [Kết quả thô](../../models/chatbot/metrics.json)

![Ma trận nhầm lẫn Test của BiLSTM](../../models/chatbot/confusion_matrix.png)

Trong 340 record Test có 170 cặp văn bản gốc và bỏ dấu. BiLSTM đạt 0,382 accuracy trên câu gốc, 0,412 trên câu bỏ dấu và 0,195 trên 82 câu có số. Điểm public cao chịu ảnh hưởng của hai nhãn MASSIVE. Mức chênh Validation–Test và support thấp ở một số intent hạn chế kết luận về năng lực tổng quát.
