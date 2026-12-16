# Kiểm định cuối Chatbot Offline

**Cấu hình triển khai là Logistic Regression + Rule + DST, ngưỡng 0,30.** Cả Logistic Regression và MLP đạt 23/33 lượt, 5/10 hội thoại và 7/17 lượt giải ngữ cảnh trên Validation nghiệp vụ. BiLSTM đạt 22/33 lượt và 4/10 hội thoại. Điểm NLU Validation lịch sử phân hạng Logistic Regression và MLP. Rule-only cũng đạt 23/33 lượt và 5/10 hội thoại, vì vậy Validation nghiệp vụ chưa cho thấy lợi thế đầu cuối của mô hình. Kiểm định dùng các checkpoint có sẵn, giữ M0 cho dự báo và không huấn luyện lại M0 hoặc M1. [Cấu hình](../../models/chatbot/deployment.json) · [Quyết định chốt](../../evaluation/chatbot/deployment_selection.json) · [Cấu hình BiLSTM lưu trữ](../../evaluation/chatbot/historical_deployment_bilstm.json)

## Tập hội thoại bổ sung

Ngày 17/12/2026, khóa gold lúc 16:31:24 giờ Việt Nam, chốt mô hình lúc 16:31:41 và hoàn thành lượt đo holdout đầu lúc 16:33:21. Gold gồm 10 hội thoại Validation với 33 lượt và 30 hội thoại holdout với 94 lượt. Đã đối chiếu fingerprint chuẩn hóa bỏ dấu và dấu câu với Train, Validation, Test phân loại, gold hội thoại lịch sử, câu hỏi RAG và giữa hai bộ mới. Không có giao theo fingerprint. Các bộ do cùng đợt kiểm định soạn, có thể còn tương đồng về ngữ nghĩa và chưa có người chấm độc lập. [Kịch bản Validation](../../evaluation/chatbot/deployment_validation.json) · [30 hội thoại](../../evaluation/chatbot/supplemental_dialogues.json) · [Khóa gold](../../evaluation/chatbot/supplemental_lock.json)

| Phép đo Logistic Regression + Rule + DST | Holdout lần đầu | Chạy hồi quy trên cùng gold sau sửa |
|---|---:|---:|
| Intent Accuracy | 82/89 | 83/89 |
| Macro F1 trên 13 intent có support | 0,861 | 0,878 |
| Context Resolution Accuracy | 36/46 | 37/46 |
| Task Success Rate | 82/94 · 87,2% | 84/94 · 89,4% |
| Dialogue Success Rate | 22/30 · 73,3% | 23/30 · 76,7% |
| Safety đạt, giữ nguyên mâm | 4/4 | 4/4 |
| Lượt sai tập khẩu phần của món hoặc số meal log | 0 | 0 |

Trên holdout lần đầu, NLU giúp hai lượt ngoài phạm vi nhận đúng intent. Cả bốn pipeline đầy đủ đều có cùng tỷ lệ hoàn thành tác vụ. Bốn đối chứng hồi cứu riêng cho thấy Logistic Regression định tuyến được các câu yêu cầu gợi ý bữa xế, truy xuất dự báo, tra dinh dưỡng hoặc giải thích mâm mà Rule-only xử lý thiếu hoặc sai ngữ cảnh. Điểm sau sửa được báo cáo dưới dạng hồi quy trên bộ đã quan sát. [Ablation](CHATBOT_ABLATION_STUDY.md) · [Lần đo đầu](../../evaluation/chatbot/ablation_holdout.json) · [Hồi quy](../../evaluation/chatbot/ablation_regression.json)

### Catalog, Safety và các trường hợp chưa đạt

- Chuối `F_CHUOI` thuộc nhóm trái cây và chỉ có 100 g. H01–H03 kiểm thử đổi trái cây sang chuối, từ chối mức 50 g hoặc nửa quả và tiếp tục sau khi người dùng chọn 100 g. Các kịch bản khác kiểm khoảng gram, số âm, món đồ uống ngoài catalog, câu không dấu, truy xuất dự báo của phiên bản cũ, so sánh hai mâm, xác nhận cũ và ghi trùng. Demo Docker kiểm thêm thao tác thêm sữa chua không đường 100 g rồi bỏ lại bằng câu tham chiếu. [Catalog](../../backend/data/foods.json) · [Demo thực](../../evaluation/chatbot/final_offline_demo.json)
- H14 cho thấy yêu cầu thay món có hai lựa chọn từng tự áp dụng món cuối. Sau sửa, chatbot hỏi chọn một món, giữ nguyên mâm và cập nhật khi có lựa chọn rõ. H19.4 cho thấy từ “hoàn tác” trong câu xác nhận từng kích hoạt phục hồi mâm. Kiểm thử hồi quy ngăn nhánh phục hồi chạy trong câu xác nhận trực tiếp. H19 vẫn trượt cả hội thoại vì ở lượt trước đó cách diễn đạt yêu cầu phục hồi chưa được nhận diện. [Hai test hồi quy](../../tests/test_chatbot_offline.py)
- H07 và H09 có gold kỳ vọng thêm trứng vào bữa phụ. Trứng là món `protein`, trong khi bữa phụ chỉ hỗ trợ vai trò `fruit` và `snack`. Chatbot chặn đúng giới hạn nghiệp vụ, nhưng rubric đã khóa vẫn tính trượt và giữ các lượt sau. H08 cũng dùng trứng ở bữa phụ và chatbot không hiểu cách nói “kèm”. Đây là hạn chế của gold nghiệp vụ, được tách riêng với lỗi chatbot. Bằng chứng thao tác thêm/bỏ món hợp lệ đến từ demo sữa chua và các test luồng bữa chính. [Kiểm tra vai trò](../../backend/app/agents/meal_planner.py) · [Đầu ra từng lượt](../../evaluation/chatbot/ablation_holdout.json)
- Những lỗi còn lại gồm câu nối tiếp diễn đạt mức gram bằng “còn” hoặc “nâng” ở H04–H05, cách nói “đổi … lấy …” ở H13, cùng yêu cầu phục hồi gián tiếp ở H19. Một số Intent chỉ có một đến vài lượt và holdout không có GREETING hoặc HEALTH_KNOWLEDGE. Kết quả mô tả hệ thống nghiên cứu trong phạm vi thử nghiệm, chưa xác nhận hiệu quả lâm sàng.

## Bằng chứng chạy cuối

| Hạng mục | Kết quả |
|---|---|
| Toàn bộ pytest | 107/107 đạt trên Windows và 107/107 trong Docker `--network none`. Docker báo một cảnh báo deprecation từ Starlette TestClient. |
| Nạp và sử dụng checkpoint | `LocalNLU` nạp `logreg` với checksum config, TF-IDF và `weights.npz` khớp. Demo HTTP ghi nhận 18 lần gọi `predict` và một câu báo thức đi qua nhánh `intent_source=model`. |
| Docker `--network none` | 21/21 kiểm tra demo đạt. Container chỉ có `lo`, probe egress trả errno 101 và không có lần thử kết nối ngoài loopback trong ứng dụng. |
| LLM Provider | Profile `none`, RAG generation tắt, 0 lần gọi wrapper LLM trong demo và ablation |
| Quyền sở hữu và ghi bữa | Phiên của người khác bị chặn. Chốt không ghi bữa. Yêu cầu đã ăn ghi đúng một lần, kể cả khi gửi lại. |
| Safety và M0 | Chặn nguy cơ mô phỏng, giữ state và kiểm điều kiện danh mục. Đổi mâm tính lại dinh dưỡng và dự báo M0. |
| RAG lịch sử | Artifact benchmark được giữ nguyên, ba đầu vào trong khóa khớp SHA-256 và 6/6 probe hồi quy trong demo đạt. |

Demo gọi Uvicorn qua HTTP loopback và dùng SQLite trong bộ nhớ. Image đã dùng có ID `sha256:683659b515c7f1151c84d1d1def29d1e659ff52b7ebac6f6fe69c386df4e7aca`. [Kết quả Docker và trace](../../evaluation/chatbot/final_offline_demo.json) · [Khóa benchmark RAG](../../evaluation/project_completion/benchmark_lock.json)

Lần chạy pytest đầu trong Docker kế thừa `CHATBOT_OFFLINE=true` từ image, làm 13 test vốn kiểm profile legacy hoặc DeepSeek giả chạy sai profile. Fixture được đặt mặc định legacy và các test offline bật profile tường minh. Toàn bộ suite chạy lại đạt với chính image và namespace đó.

## Tệp bàn giao

- **Thêm:** Ba báo cáo trong `docs/chatbot`, hai script kiểm định trong `scripts` và các JSON kịch bản, khóa, quyết định, chẩn đoán, ablation, demo trong `evaluation/chatbot`.
- **Sửa:** `.gitattributes`, `backend/app/chat_dialogue.py`, `backend/app/chat_language.py`, `models/chatbot/deployment.json`, `scripts/evaluate_chatbot.py`, `tests/conftest.py`, `tests/test_chatbot_offline.py` và [DEFENSE_RUNBOOK.md](DEFENSE_RUNBOOK.md).
- **Xóa:** 0 tệp.
