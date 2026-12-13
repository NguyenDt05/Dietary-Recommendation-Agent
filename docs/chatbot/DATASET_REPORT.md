# Dữ liệu chatbot tiếng Việt

Tập nghiên cứu có 1.052 câu gốc sau khử trùng và 1.052 biến thể bỏ dấu. Seed chia tập là 813. Câu dẫn xuất ở cùng split với câu cha. Tập kiểm hội thoại 20 lượt được khóa lúc 15:46 ngày 17/12/2026 giờ Việt Nam, trước khi huấn luyện. [Khóa hội thoại](../../evaluation/chatbot/final_lock.json) · [Manifest chia tập](../../models/chatbot/dataset_manifest.json)

| Split | Gốc | Không dấu | Nhóm | Catalog/kịch bản | MASSIVE | Taskmaster-2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Train | 741 | 741 | 280 | 1.222 | 250 | 10 |
| Validation | 141 | 141 | 65 | 212 | 66 | 4 |
| Test | 170 | 170 | 65 | 270 | 66 | 4 |
| Tổng | 1.052 | 1.052 | 410 | 1.704 | 382 | 18 |

Các cột nguồn tính cả biến thể. Manifest lưu số mẫu theo tổ hợp nguồn, intent và split, histogram từng nhóm ngữ nghĩa, SHA-256 của các tệp JSONL và dấu vết loại mẫu. Train có 226/1.482 lượt ngoài phạm vi, gồm 208 lượt từ MASSIVE và 18 lượt đối chứng gần miền do dự án soạn.

| Ý định | Train | Validation | Test |
| --- | ---: | ---: | ---: |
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

## Nguồn và rà soát

- Taskmaster-2 Food Ordering có 1.050 hội thoại, 6.576 lượt người dùng và 7.377 lượt trợ lý. Bộ lọc chọn 207 ứng viên theo ngữ cảnh. Có 43 câu đã dịch thử, 25 câu lỗi placeholder, 7 câu chờ duyệt và 164 ứng viên chưa dịch. Một lượt rà soát có AI hỗ trợ đối chiếu 11 bản dịch với lượt lân cận và hậu biên tập. Qua khử trùng còn 9 câu gốc thuộc các nhãn gợi ý, thêm món và xác nhận. [Nguồn Taskmaster-2](https://github.com/google-research-datasets/Taskmaster/blob/d92cb6af3005f1dc09c39e75e7daf4a04905e00b/TM-2-2020/README.md) · [Bản duyệt](../../scripts/chatbot_taskmaster_review.json)
- MASSIVE v1.1 vi-VN có 11.514 câu Train, 2.033 Dev và 2.974 Test trước lọc. Giữ văn bản tiếng Việt đã phát hành, gán lại 5 nhãn nguồn thành GREETING hoặc OUT_OF_SCOPE, giới hạn mẫu ngoài miền theo nhãn và bảo toàn split upstream. [MASSIVE](https://huggingface.co/datasets/AmazonScience/massive) · [Manifest nguồn](../../scripts/chatbot_sources.json)
- Kịch bản của dự án gồm 14 cấu trúc cho mỗi intent. Các câu thể hiện lệnh tường minh, lượt nối tiếp, phủ định, đơn vị, thay đổi tương đối và đối chiếu. Script chọn món, mức gram và cặp cùng nhóm từ catalog, thêm span và ghi nguồn tổng hợp riêng. Qua khử trùng có 852 câu gốc từ kịch bản. [Kịch bản](../../scripts/chatbot_scenarios.json)

Pipeline kiểm kích thước và SHA-256 hai nguồn, giữ ID, revision và giấy phép, gom theo hội thoại hoặc kịch bản cùng fingerprint văn bản chuẩn hóa. Loại 9 mẫu trùng hoặc nằm trong cụm trải qua các split upstream. Kiểm tra cuối có 0 nhóm và 0 fingerprint trùng xuyên split. Fingerprint hội thoại cuối và câu hỏi RAG dùng để loại trừ. VN-SLU, ViWOZ, qrels và câu trả lời RAG vắng mặt trong Train.

Nhóm ngữ nghĩa dựa trên họ kịch bản và fingerprint chuẩn hóa. Chưa gom paraphrase bằng n-gram gần đúng hoặc chấm chéo bởi hai người. Ngữ cảnh Taskmaster giữ ID lượt để truy về nguồn. Corpus phân loại chưa có bản dịch đầy đủ của lượt ngữ cảnh hoặc gold state trước/sau. Tỷ lệ kịch bản cao và Validation có intent chỉ hai câu gốc.

Marian EN→VI dùng revision 989c9fb9ec63987901022baf0182dcec3e149be6, giấy phép Apache-2.0. Cache bản dịch ghi hash tổng hợp của checkpoint và tokenizer là 9ce6a110588061cc8501af960a886a16e5cfec5a65b21faa61f72caf42b9f751. [Checkpoint dịch](https://huggingface.co/Helsinki-NLP/opus-mt-en-vi/tree/989c9fb9ec63987901022baf0182dcec3e149be6) · [Tái lập](DEFENSE_RUNBOOK.md)
