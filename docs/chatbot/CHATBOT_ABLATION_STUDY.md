# Ablation Chatbot Offline

Logistic Regression + Rule + DST định tuyến đúng 82/89 intent trên holdout, so với 80/89 của Rule-only + DST. Cả hai đạt 82/94 lượt và 22/30 hội thoại. Bốn trường hợp chọn hồi cứu từ Test lịch sử xác nhận mô hình có thể mở mâm, dự báo cho mâm đang xem, tra dinh dưỡng mâm và giải thích gợi ý khi luật không bắt được ý định. [Holdout lần đầu](../../evaluation/chatbot/ablation_holdout.json) · [Bốn trường hợp đối chứng](../../evaluation/chatbot/ablation_probe.json)

## Giao thức

- **Pipeline nghiệp vụ.** Rule-only giữ cùng API, Coordinator, parser, SQLite DST, Food Catalog, Safety, Bayesian M0 và NetworkX. Mỗi biến thể hybrid chỉ thay checkpoint NLU. Tất cả dùng SQLite in-memory riêng, seed 813, hồ sơ thử đồng nhất, 104 mg/dL khi mở phiên và một bộ gold cố định. Lượt thất bại vẫn được giữ và các lượt sau nhận state thực của cấu hình đó. Cả bảy cấu hình chạy trong Docker với `--network none`. [Mã đánh giá](../../scripts/chatbot_final_ablation.py)
- **Model-only.** Chấm argmax trên 89 lượt có nhãn và đo riêng số lượt qua ngưỡng đã khóa. Không gọi API, tạo state hoặc thực thi tác vụ. Năm lượt không gán nhãn gồm ba lượt chặn Safety văn bản trước NLU và hai lượt ghi bữa, gồm lượt ghi trùng. Lượt dị ứng theo hồ sơ có nhãn FOOD_ADDITION và gọi NLU trước khi mâm bị chặn.
- **Tiêu chí.** Intent Accuracy và F1 chấm nhãn định tuyến API của pipeline đầy đủ, kể cả khi máy trả lời đúng phạm vi mà không gán nhãn. Macro F1 chính lấy trung bình 13 intent có support ở holdout. JSON còn lưu Macro F1 trên đủ 15 intent. Context Resolution Accuracy chấm 46 lượt có tham chiếu được chú thích bằng món, lượng, món được bỏ, mâm cũ, dự báo, so sánh hoặc phiên bản xác nhận. Một lượt đạt tác vụ khi mọi yêu cầu nghiệp vụ đã chú thích đều đạt, gồm status, state, câu trả lời có marker nếu có, Safety và số meal log. Intent được tính riêng. Dialogue Success Rate yêu cầu mọi lượt trong hội thoại đạt.
- **Hỏi lại và ghi đè.** Hỏi lại đếm trạng thái `needs_context`. Ghi đè luật đếm lần Intent cuối khác argmax và API báo nguồn `rule`, chia số lần NLU chạy. Đếm thêm trường hợp ngưỡng đã chấp nhận trước khi luật ghi đè. Nhánh DST tiếp nối (`pending`), từ chối dưới ngưỡng và phản hồi ẩn nhãn khi handler trả lỗi được ghi riêng. Thời gian suy luận đo gọi `predict` từng câu đã warm-up, gồm vectorize/tokenize. API latency đo qua ASGI TestClient, gồm toàn bộ luồng nghiệp vụ. [Gold và khóa](../../evaluation/chatbot/supplemental_lock.json)

## Holdout trước sửa lỗi định tuyến

| Cấu hình | Intent Accuracy | Macro F1 | Context | Task Success | Dialogue Success | Hỏi lại | NLU p50 / p95 ms | API p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Rule-only + DST | 80/89 · 89,9% | 0,822 | 36/46 | 82/94 | 22/30 | 16/94 | — | 7,54 / 11,73 |
| Logistic Regression only | 64/89 · 71,9% | 0,551 | — | — | — | — | 0,88 / 2,71 | — |
| MLP only | 65/89 · 73,0% | 0,575 | — | — | — | — | 1,24 / 1,95 | — |
| BiLSTM only | 55/89 · 61,8% | 0,522 | — | — | — | — | 0,37 / 1,28 | — |
| Logistic Regression + Rule + DST | 82/89 · 92,1% | 0,861 | 36/46 | 82/94 | 22/30 | 16/94 | 1,36 / 2,25 | 9,61 / 17,22 |
| MLP + Rule + DST | 82/89 · 92,1% | 0,861 | 36/46 | 82/94 | 22/30 | 16/94 | 1,82 / 2,31 | 9,91 / 13,88 |
| BiLSTM + Rule + DST | 81/89 · 91,0% | 0,809 | 36/46 | 82/94 | 22/30 | 17/94 | 0,82 / 1,23 | 8,76 / 13,48 |

Context đạt 78,3%, Task Success 87,2% và Dialogue Success 73,3% ở cả bốn pipeline. Gold yêu cầu hỏi lại 16 lượt. Rule-only, Logistic Regression và MLP hỏi đúng 14 trong số đó, BiLSTM hỏi đúng 15. Các dấu gạch biểu thị chỉ số không áp dụng. Với model-only, số lượt qua ngưỡng lần lượt là 48/89, 20/89 và 47/89. Số lượt vừa qua ngưỡng vừa đúng là 45/89, 19/89 và 37/89. Trên đủ 15 intent, Macro F1 lần lượt là 0,713 / 0,478 / 0,498 / 0,452 / 0,746 / 0,746 / 0,701 theo thứ tự bảng. Các lần đo latency là một lượt chạy trên cùng máy và dùng để tham khảo.

| Pipeline | Luật đổi argmax / 91 lần NLU chạy | Trong đó qua ngưỡng | DST đổi | Thành chưa định tuyến | API bỏ nhãn | Routed bởi mô hình |
|---|---:|---:|---:|---:|---:|---:|
| Logistic Regression + Rule + DST | 16/91 · 17,6% | 2/91 · 2,2% | 3 | 7 | 1 | 2 |
| MLP + Rule + DST | 18/91 · 19,8% | 0/91 | 3 | 7 | 1 | 2 |
| BiLSTM + Rule + DST | 27/91 · 29,7% | 8/91 · 8,8% | 2 | 6 | 1 | 3 |

Các tỷ lệ ghi đè không áp dụng cho Rule-only và model-only. Với cấu hình Logistic Regression, H25.2 về báo thức và H27.3 về thời tiết nhận đúng OUT_OF_SCOPE từ mô hình. Rule-only không gán intent cho hai lượt này nhưng cũng trả `no_evidence` và giữ mâm, do đó không có lượt nào được chuyển từ trượt sang đạt tác vụ ở holdout. MLP có cùng hai lần cải thiện định tuyến. BiLSTM định tuyến đúng H25.2, gán sai ở H08.2 và H13.2. [Đối chiếu từng lượt](../../evaluation/chatbot/ablation_holdout.json)

### F1 từng intent trên holdout

| Intent | Support | Rule | LR only | MLP only | BiLSTM only | LR + Rule + DST | MLP + Rule + DST | BiLSTM + Rule + DST |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| MEAL_RECOMMENDATION | 30 | 1,000 | 0,966 | 0,915 | 0,868 | 1,000 | 1,000 | 1,000 |
| FOOD_SUBSTITUTION | 18 | 0,971 | 0,645 | 0,690 | 0,417 | 0,971 | 0,971 | 0,971 |
| FOOD_ADDITION | 5 | 0,889 | 0,364 | 0,500 | 0,250 | 0,889 | 0,889 | 0,889 |
| FOOD_REMOVAL | 3 | 0,800 | 0,286 | 0,571 | 0,500 | 0,800 | 0,800 | 0,800 |
| PORTION_INCREASE | 1 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 | 0,000 |
| PORTION_DECREASE | 2 | 1,000 | 0,400 | 0,400 | 0,667 | 1,000 | 1,000 | 1,000 |
| PORTION_CHANGE | 11 | 0,952 | 0,727 | 0,783 | 0,800 | 0,952 | 0,952 | 0,952 |
| FOOD_COMPARISON | 3 | 0,667 | 0,000 | 0,000 | 0,000 | 0,667 | 0,667 | 0,667 |
| EXPLAIN_RECOMMENDATION | 1 | 1,000 | 0,667 | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| GLUCOSE_PREDICTION | 5 | 1,000 | 0,833 | 0,833 | 0,909 | 1,000 | 1,000 | 1,000 |
| NUTRITION_QUERY | 1 | 1,000 | 0,667 | 0,500 | 0,400 | 1,000 | 1,000 | 0,667 |
| CONFIRM_MEAL | 6 | 0,909 | 0,615 | 0,615 | 0,706 | 0,909 | 0,909 | 0,909 |
| HEALTH_KNOWLEDGE | 0 | — | — | — | — | — | — | — |
| GREETING | 0 | — | — | — | — | — | — | — |
| OUT_OF_SCOPE | 3 | 0,500 | 1,000 | 0,667 | 0,267 | 1,000 | 1,000 | 0,667 |

### Đối chứng hồi cứu về đóng góp thực tế

Chọn bốn câu từ Test phân loại lịch sử vì Logistic Regression dự đoán đúng, qua ngưỡng 0,30 và luật tường minh không gán nhãn. Giữ cùng phiên khởi tạo và kiểm tra đầu ra tác vụ. Đây là phép xác minh khả năng trên ví dụ được chọn, nên 4/4 chỉ mô tả bốn ví dụ này. [Kịch bản đối chứng](../../evaluation/chatbot/historical_model_probes.json) · [Đầu ra, confidence và ID Test](../../evaluation/chatbot/ablation_probe.json)

| ID | Yêu cầu | Rule-only | Logistic Regression + Rule + DST |
|---|---|---|---|
| P01 | “tư vấn đồ ăn cho một bữa xế” | Trả nội dung dinh dưỡng chung, phiên bản 0 | Coordinator tạo mâm cá nhân, phiên bản 1 |
| P02 | “cho xem mức tăng glucose dự báo từ mâm này” | `no_evidence` | Trả đúng dự báo của mâm hiện tại, giữ phiên bản |
| P03 | “bảng dinh dưỡng của phần tôi đang xem” | Trả nội dung dinh dưỡng chung | Đọc kcal và các chất từ mâm đang xem |
| P04 | “món này có điểm gì khiến bạn đề xuất?” | `no_evidence` | Trả phần giải thích của mâm trong phiên |

## Validation dùng để chốt mô hình

| Cấu hình | Intent Accuracy | Macro F1 có support | Context | Task | Dialogue | Safety gold |
|---|---:|---:|---:|---:|---:|---:|
| Rule-only + DST | 27/32 | 0,866 | 7/17 | 23/33 | 5/10 | 2/2 |
| Logistic Regression only | 23/32 | 0,654 | — | — | — | — |
| MLP only | 27/32 | 0,815 | — | — | — | — |
| BiLSTM only | 18/32 | 0,438 | — | — | — | — |
| Logistic Regression + Rule + DST | 27/32 | 0,866 | 7/17 | 23/33 | 5/10 | 2/2 |
| MLP + Rule + DST | 27/32 | 0,866 | 7/17 | 23/33 | 5/10 | 2/2 |
| BiLSTM + Rule + DST | 27/32 | 0,843 | 7/17 | 22/33 | 4/10 | 2/2 |

Ba hybrid qua điều kiện Safety, catalog và số bản ghi bữa trên Validation. Logistic Regression và MLP đồng hạng về nghiệp vụ. Điểm NLU Validation lịch sử phân hạng 0,382 so với 0,378, nên chọn Logistic Regression. Kết quả Test lịch sử và holdout bổ sung được dùng để báo cáo. [Validation từng lượt, F1 từng intent và latency](../../evaluation/chatbot/ablation_validation.json) · [Quyết định có checksum trước holdout](../../evaluation/chatbot/deployment_selection.json)
