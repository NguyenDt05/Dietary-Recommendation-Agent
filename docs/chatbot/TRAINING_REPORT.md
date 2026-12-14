# Huấn luyện NLU cục bộ

Ba bộ phân loại chạy trên CPU Windows, Python 3.13, torch 2.15.0+cpu, NumPy 2.5.4 và scikit-learn 1.10.0. Tất cả dùng cùng split, label map, chuẩn hóa NFC và giao thức đánh giá. Từ vựng, TF-IDF và trọng số lớp học từ Train. Tập Test được chấm sau khi ghi manifest triển khai. [Môi trường và kết quả](../../models/chatbot/metrics.json)

| Mô hình | Không gian tìm kiếm | Checkpoint được chọn trong họ |
| --- | --- | --- |
| TF-IDF + Logistic Regression | Ký tự 2–5, từ 1–2, tối đa 8.000 feature, C bằng 0,1 / 1 / 10, cân bằng lớp | C=1, seed 813. [Trọng số](../../models/chatbot/logreg/weights.npz) |
| TF-IDF + PyTorch MLP | Hidden 128/256, ReLU, dropout 0,2, AdamW | Hidden 256, seed 813. [Checkpoint](../../models/chatbot/mlp/weights.pt) |
| Embedding + PyTorch BiLSTM | Embedding 100/200, hidden 64/128 mỗi chiều, dropout 0,2, tối đa 48 token | Embedding 100, hidden 64, 891 mục từ, seed 815. [Checkpoint](../../models/chatbot/bilstm/weights.pt) |

Hai mô hình PyTorch dùng cross-entropy có trọng số, chạy 3 seed 813/814/815 cho mỗi cấu hình, giới hạn 22 epoch và chờ 5 epoch khi Validation không cải thiện. Checkpoint lưu tensor PyTorch và được mở với chế độ weights-only. TF-IDF lưu vocabulary và IDF trong JSON, hệ số hồi quy nằm ở NPZ.

Mỗi thư mục lưu label map, cấu hình, ngưỡng và checksum. Log JSON lưu loss, macro F1 và recall chỉnh mâm theo epoch và seed. Logistic Regression ghi log loss của nghiệm hội tụ. [Nhật ký](../../models/chatbot/training_logs.json) · [Manifest triển khai](../../models/chatbot/deployment.json)

![Training và Validation loss theo epoch, đường dọc chỉ checkpoint](../../models/chatbot/training_loss.png)

Training loss PyTorch có trọng số lớp. Validation báo cáo log loss chuẩn. Hướng dẫn chạy lại nằm trong [runbook](DEFENSE_RUNBOOK.md).
