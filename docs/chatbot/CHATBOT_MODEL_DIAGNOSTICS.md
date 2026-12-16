# Chẩn đoán ba checkpoint NLP

Checkpoint BiLSTM được chốt trong lần huấn luyện lịch sử vì có điểm Validation cao nhất theo tiêu chí đã công bố. Trên Test lịch sử, Logistic Regression có Macro F1 cao nhất. Đợt kiểm định này nạp lại cả ba checkpoint, xác minh checksum của các split và tái tạo đúng từng ô của sáu ma trận nhầm lẫn Validation và Test. Các checkpoint được giữ nguyên. [Kết quả huấn luyện](../../models/chatbot/metrics.json) · [Số đo tái lập](../../evaluation/chatbot/checkpoint_diagnostics.json)

| Mô hình | Macro F1 Validation | Recall chỉnh mâm Validation | Điểm chọn cũ | Accuracy Test | Macro F1 Test | Recall chỉnh mâm Test | Ngưỡng | Tỷ lệ Test qua ngưỡng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Logistic Regression | 0,432 | 0,264 | 0,382 | 0,668 | 0,586 | 0,475 | 0,30 | 37,9% |
| MLP | 0,416 | 0,289 | 0,378 | 0,626 | 0,571 | 0,429 | 0,65 | 21,8% |
| BiLSTM | 0,497 | 0,197 | 0,407 | 0,397 | 0,280 | 0,278 | 0,80 | 44,1% |

Điểm cũ bằng 70% Macro F1 cộng 30% macro recall của sáu intent chỉnh mâm trên Validation, ưu tiên log loss Validation thấp hơn khi bằng điểm. Thành phần 70% bù được recall chỉnh mâm thấp của BiLSTM. Accuracy và F1 trong bảng chấm argmax trước ngưỡng. Ngưỡng chỉ quyết định mô hình có được đề xuất Intent trong pipeline hay không. [Mã tính điểm và chọn ngưỡng](../../scripts/train_chatbot.py)

## Dữ liệu và mất cân bằng

| Split | Câu gốc sau khử trùng | Biến thể bỏ dấu | Tổng | Nhóm ngữ nghĩa | Kịch bản catalog | MASSIVE | Taskmaster |
|---|---:|---:|---:|---:|---:|---:|---:|
| Train | 741 | 741 | 1.482 | 280 | 1.222 | 250 | 10 |
| Validation | 141 | 141 | 282 | 65 | 212 | 66 | 4 |
| Test | 170 | 170 | 340 | 65 | 270 | 66 | 4 |
| Tổng | 1.052 | 1.052 | 2.104 | 410 | 1.704 | 382 | 18 |

| Intent | Train | Validation | Test |
|---|---:|---:|---:|
| MEAL_RECOMMENDATION | 92 | 4 | 18 |
| FOOD_SUBSTITUTION | 144 | 30 | 32 |
| FOOD_ADDITION | 150 | 34 | 34 |
| FOOD_REMOVAL | 118 | 18 | 32 |
| PORTION_INCREASE | 132 | 32 | 18 |
| PORTION_DECREASE | 118 | 18 | 32 |
| PORTION_CHANGE | 118 | 32 | 32 |
| FOOD_COMPARISON | 90 | 4 | 4 |
| EXPLAIN_RECOMMENDATION | 48 | 18 | 18 |
| GLUCOSE_PREDICTION | 20 | 4 | 18 |
| NUTRITION_QUERY | 118 | 4 | 18 |
| CONFIRM_MEAL | 24 | 6 | 6 |
| HEALTH_KNOWLEDGE | 20 | 4 | 4 |
| GREETING | 64 | 8 | 6 |
| OUT_OF_SCOPE | 226 | 66 | 68 |

Các cột theo intent và nguồn tính cả biến thể. Tỷ lệ giữa intent lớn nhất và nhỏ nhất là 11,3× ở Train, 16,5× ở Validation và 17× ở Test. OUT_OF_SCOPE chiếm lần lượt 15,2%, 23,4% và 20,0%. Chẳng hạn, NUTRITION_QUERY có hai nhóm ở Validation và hai nhóm ở Test, với lần lượt 4 và 18 dòng. Mỗi cặp gốc và bỏ dấu ở cùng split. Kiểm tra theo nhóm và fingerprint của pipeline đạt yêu cầu. Nhóm được xác định theo họ kịch bản, hội thoại nguồn và fingerprint, chưa có kiểm tra thủ công bao quát các paraphrase gần nghĩa. [Manifest](../../models/chatbot/dataset_manifest.json) · [Quy trình tạo dữ liệu](DATASET_REPORT.md)

## OOV và loss

| Biểu diễn | Train | Validation | Test |
|---|---:|---:|---:|
| BiLSTM, token ngoài vocab | 0/15.582 · 0,00% | 150/2.950 · 5,08% | 170/3.698 · 4,60% |
| BiLSTM, câu chứa ít nhất một token OOV | 0/1.482 | 97/282 | 129/340 |
| TF-IDF, n-gram ký tự bị bỏ | 29.267/239.468 · 12,22% | 8.746/45.680 · 19,15% | 10.622/56.448 · 18,82% |
| TF-IDF, n-gram từ bị bỏ | 3.502/28.594 · 12,25% | 1.794/5.406 · 33,19% | 2.127/6.788 · 31,33% |
| TF-IDF, vector rỗng ở cả hai kênh | 0/1.482 | 2/282 | 0/340 |

BiLSTM đo token thực tế sau giới hạn 48 token, không tính padding. Không câu nào bị cắt. Logistic Regression và MLP dùng cùng TF-IDF ký tự 2–5 gram và từ 1–2 gram. Tỷ lệ bị bỏ đếm mọi lần xuất hiện của n-gram ngoài hai vocab đã giới hạn kích thước. Hai định nghĩa có mẫu số khác nhau. BiLSTM có OOV token Test thấp hơn Validation dù Macro F1 giảm. Các số này chưa đủ để quy mức giảm F1 cho OOV. [Mã đo](../../scripts/chatbot_checkpoint_diagnostics.py) · [Số đo gốc](../../evaluation/chatbot/checkpoint_diagnostics.json)

| Mô hình | Checkpoint | Accuracy Train | Log loss Train | Log loss Validation | Log loss Test |
|---|---|---:|---:|---:|---:|
| Logistic Regression | C=1, cân bằng lớp | 0,997 | 0,421 | 1,764 | 1,615 |
| MLP | 256 nút ẩn, seed 813, epoch 4 | 0,993 | 0,136 | 1,707 | 1,522 |
| BiLSTM | 64 nút ẩn, embedding 100, seed 815, epoch 20 | 1,000 | 0,001 | 2,179 | 2,709 |

Log loss trong bảng được tính lại trên xác suất checkpoint với cùng cách chấm không trọng số. Trong log huấn luyện PyTorch, train loss là cross-entropy có trọng số theo minibatch, còn Validation loss là log loss không trọng số. Logistic Regression chỉ lưu log loss sau fit cho từng C, không có đường cong theo epoch.

| Mô hình | Epoch 1 train / val | Epoch được chọn train / val | Epoch cuối train / val |
|---|---:|---:|---:|
| MLP | 2,476 / 2,285 | 4 · 0,281 / 1,707 | 9 · 0,026 / 1,628 |
| BiLSTM | 2,424 / 2,390 | 20 · 0,002 / 2,179 | 22 · 0,002 / 2,191 |

BiLSTM đạt Validation loss thấp nhất ở epoch 5 với 1,951, sau đó loss tăng dần dù train loss tiếp tục giảm. Điểm dùng để chọn checkpoint vẫn tăng đến epoch 20. Cấu hình 64 nút có Macro F1 Validation từ 0,379 đến 0,497 qua ba seed. Đường cong, chênh lệch Train–Validation và biến động theo seed phù hợp với khả năng quá khớp và lựa chọn thiếu ổn định. Chúng chưa định lượng được ảnh hưởng riêng của quá khớp đến Test. Với MLP, loss Validation tiếp tục giảm sau epoch được chọn, còn epoch 4 thắng theo điểm có recall chỉnh mâm. [Log đầy đủ](../../models/chatbot/training_logs.json) · [Đồ thị loss](../../models/chatbot/training_loss.png)

## Giải thích chênh lệch và lỗi lớn nhất

- **BiLSTM 0,497 xuống 0,280.** F1 của EXPLAIN_RECOMMENDATION giảm từ 0,973 xuống 0,000, NUTRITION_QUERY từ 0,800 xuống 0,000, GLUCOSE_PREDICTION từ 0,750 xuống 0,190. Trên Test, 29/32 FOOD_REMOVAL sai, trong đó 12 bị đoán là FOOD_ADDITION. PORTION_DECREASE sai 28/32, trong đó 12 bị đoán là PORTION_INCREASE. FOOD_ADDITION sai 24/34, trong đó 13 bị đoán là PORTION_CHANGE. PORTION_INCREASE, NUTRITION_QUERY và EXPLAIN_RECOMMENDATION đều sai 18/18.
- **Logistic Regression đạt 0,586.** Trên Test, F1 của MEAL_RECOMMENDATION và GLUCOSE_PREDICTION đều là 1,000, EXPLAIN_RECOMMENDATION 0,947, FOOD_ADDITION 0,744 và FOOD_SUBSTITUTION 0,692. Trên 270 dòng kịch bản catalog, mô hình đúng 159 dòng, so với 145 của MLP và 67 của BiLSTM. Trên 82 câu có số, ba mô hình đúng lần lượt 47, 39 và 16 câu. Điều này phù hợp với giả thuyết đặc trưng n-gram giữ được tín hiệu từ vựng hữu ích. MLP dùng cùng đặc trưng và đạt 0,571, nên dữ liệu hiện có chưa cô lập được tác động riêng của biểu diễn và bộ phân loại. Logistic Regression vẫn sai 32/32 PORTION_DECREASE, 21/32 FOOD_REMOVAL, 18/18 PORTION_INCREASE, và 16/18 NUTRITION_QUERY.
- **MLP đạt 0,571.** Các lỗi nhiều nhất là PORTION_DECREASE 32/32, FOOD_REMOVAL 23/32, PORTION_INCREASE 18/18, NUTRITION_QUERY 16/18. FOOD_REMOVAL thường thành FOOD_ADDITION (16), còn NUTRITION_QUERY thường thành PORTION_CHANGE (16). Trên 70 dòng có nguồn công khai, cả ba cùng đúng 68, nên chênh lệch accuracy Test tổng đến từ phần catalog/kịch bản trong lần đo này.
- **Khác biệt giữa split đã quan sát.** Khoảng cách Jensen–Shannon cơ số 2 giữa phân bố intent Validation và Test là 0,206, giữa phân bố nguồn là 0,043. Tỷ trọng nguồn và support theo intent thay đổi, đồng thời các nhóm kịch bản tách theo split. Mỗi nhãn có ít nhóm ở Validation, nên Macro F1 nhạy với việc một mẫu câu đại diện được làm đúng hay sai. Tập Test có 170 cặp gốc/bỏ dấu. Khoảng cách phân bố, đường loss và lát dữ liệu đều là chẩn đoán quan sát. Cần thí nghiệm riêng để quy nguyên nhân cho mẫu câu, nguồn, mất cân bằng, kiến trúc hoặc quá khớp. [Số đo và lỗi từng nhãn](../../evaluation/chatbot/checkpoint_diagnostics.json)

## Ma trận nhầm lẫn Test

Hàng là nhãn thật. Cột là nhãn dự đoán argmax. Mã 01–15 theo đúng thứ tự của bảng intent ở trên. Ma trận Validation và precision, recall, F1 từng nhãn của cả hai split nằm trong kết quả gốc. [Sáu ma trận và chỉ số từng intent](../../models/chatbot/metrics.json)


<details>
<summary>Logistic Regression</summary>

```text
     01 02 03 04 05 06 07 08 09 10 11 12 13 14 15
01   18  0  0  0  0  0  0  0  0  0  0  0  0  0  0
02    0 18  1  2  0 10  0  0  1  0  0  0  0  0  0
03    0  0 32  1  0  0  1  0  0  0  0  0  0  0  0
04    0  0  6 11  0  5  0  0  0  0  0 10  0  0  0
05    0  0 12  0  0  0  0  6  0  0  0  0  0  0  0
06    0  0  0  0 20  0 12  0  0  0  0  0  0  0  0
07    0  0  0  0  0  0 32  0  0  0  0  0  0  0  0
08    0  1  0  0  0  0  0  1  1  0  0  0  0  0  1
09    0  0  0  0  0  0  0  0 18  0  0  0  0  0  0
10    0  0  0  0  0  0  0  0  0 18  0  0  0  0  0
11    0  0  0  0  0  0 16  0  0  0  2  0  0  0  0
12    0  0  0  1  0  0  0  0  0  0  0  5  0  0  0
13    0  0  0  0  0  0  2  0  0  0  0  0  2  0  0
14    0  1  0  0  0  0  0  0  0  0  0  1  0  4  0
15    0  0  1  0  0  0  0  1  0  0  0  0  0  0 66
```

</details>


<details>
<summary>MLP</summary>

```text
     01 02 03 04 05 06 07 08 09 10 11 12 13 14 15
01   16  1  0  1  0  0  0  0  0  0  0  0  0  0  0
02    0 18  0  2  0 12  0  0  0  0  0  0  0  0  0
03    0  0 27  0  0  0  7  0  0  0  0  0  0  0  0
04    0  0 16  9  0  6  1  0  0  0  0  0  0  0  0
05    0  1 17  0  0  0  0  0  0  0  0  0  0  0  0
06    0  0  0  0 20  0 12  0  0  0  0  0  0  0  0
07    0  0  0  0  0  0 30  2  0  0  0  0  0  0  0
08    0  0  0  0  0  0  0  1  2  0  0  0  0  0  1
09    0  0  0  0  0  0  0  0 18  0  0  0  0  0  0
10    0  0  0  0  1  0  0  0  0 16  0  0  0  0  1
11    0  0  0  0  0  0 16  0  0  0  2  0  0  0  0
12    0  0  0  1  0  0  1  0  0  0  0  4  0  0  0
13    0  1  0  0  0  0  1  0  1  0  0  0  1  0  0
14    0  1  0  0  0  0  0  0  0  0  0  0  0  5  0
15    0  0  1  0  0  0  0  1  0  0  0  0  0  0 66
```

</details>


<details>
<summary>BiLSTM</summary>

```text
     01 02 03 04 05 06 07 08 09 10 11 12 13 14 15
01    4  1  9  0  0  0  0  0  0  0  0  0  0  0  4
02    0 22  4  0  1  1  0  0  4  0  0  0  0  0  0
03    1  5 10  1  1  0 13  0  0  0  0  0  1  0  2
04    1  1 12  3  0  0  0  0  0  0  0  8  0  5  2
05    0  0 11  0  0  1  1  0  0  0  5  0  0  0  0
06    0  6  1  2 12  4  5  1  0  0  0  1  0  0  0
07    2  0  1  0  8  5 15  0  0  1  0  0  0  0  0
08    0  1  0  0  0  0  0  1  0  0  2  0  0  0  0
09    1  0  2  0  0  0  0  2  0  0  1  6  0  0  6
10    0  0  0  0  0  0  0  0  0  2  2  0  8  0  6
11    0  0  0  0  0  0 16  0  0  0  0  2  0  0  0
12    0  0  0  1  0  0  0  0  0  0  0  5  0  0  0
13    0  0  0  0  0  0  0  2  1  0  0  0  1  0  0
14    0  0  1  0  0  0  0  0  0  0  0  0  0  5  0
15    2  0  2  0  0  0  0  0  0  0  0  0  1  0 63
```

</details>
