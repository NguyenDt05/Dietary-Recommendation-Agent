# Kiểm chứng ngoại tuyến

Demo chạy Uvicorn qua HTTP tại 127.0.0.1 trên Docker Linux WSL2, với `--network none`, `CHATBOT_OFFLINE=true`, `LLM_PROVIDER=none`, `RAG_DEEPSEEK_ENABLED=false` và NetworkX. Container chỉ có giao diện `lo`. Phép thử kết nối địa chỉ kiểm chứng 192.0.2.1 trả lỗi 101, Network is unreachable. Audit Python ghi 0 lần ứng dụng mở kết nối hoặc phân giải tên ngoài loopback. Mô hình BiLSTM nạp từ checkpoint có SHA-256 xác minh. Image chạy không có thư viện Hugging Face hay các tệp mô hình dịch được nạp vào inference. [Log demo](../../evaluation/chatbot/offline_demo.json) · [Cách tái lập](DEFENSE_RUNBOOK.md)

| Kiểm chứng | Quan sát |
| --- | --- |
| Chatbot, Intent Agent và Report Composer | Cả ba báo provider none và unavailable. |
| Runtime Intent Agent | 2 lượt PARSE_INTENT thành công bằng luật. |
| Report Composer | 5 lượt COMPOSE thành công với mẫu cục bộ. |
| Luồng sửa mâm | BUILD_DRAFT, Predictor và Safety thực thi lại. |
| Tri thức | Truy vấn Knowledge Graph thành công qua NetworkX. |
| Cô lập | Người dùng khác bị chặn, hai phiên riêng, xác nhận cũ bị từ chối. |
| Kiểm hồi quy riêng từ RAG | Q041, Q043, Q047, Q048, Q049 và Q050 đều đạt rubric đã nêu. |

| Lượt demo | Mâm có 200 g sữa đậu nành không đường và | Tổng kcal ước tính | Gpost dự báo (mg/dL) |
| --- | --- | ---: | ---: |
| Gợi ý bữa phụ | 100 g ổi | 134 | 111,8 |
| Đổi trái cây | 150 g thanh long | 156 | 124,2 |
| Chỉnh khẩu phần | 100 g thanh long | 126 | 120,9 |
| Hỏi dự báo theo mâm vừa sửa | 100 g thanh long | 126 | 120,9 |

Checkpoint triển khai ghi trong manifest có SHA-256 `adf95b5a073829f8a649bcafe378bef07b85dea577928fdc92cdff71fd1acb36`. Docker image cho bằng chứng này có digest `sha256:683659b515c7f1151c84d1d1def29d1e659ff52b7ebac6f6fe69c386df4e7aca`. Bước chuẩn bị image, tải dữ liệu công khai và tải checkpoint dịch dùng mạng trước khi đưa chatbot vào namespace cô lập. [Khóa và kết quả hội thoại](MULTITURN_EVALUATION.md)
