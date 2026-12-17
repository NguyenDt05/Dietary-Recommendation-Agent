# 00 · Báo cáo tổng hợp kiểm định Dietary Recommendation Agent

**Ngày 17/12/2026 · baseline Git `aabcd64`.** Ứng dụng chạy end-to-end trên Chrome và Uvicorn với cấu hình cô lập. Luồng gợi ý dùng 10 agent nghiệp vụ dưới một Coordinator tập trung, có dự báo glucose, bộ luật an toàn, bằng chứng tri thức và phản hồi cập nhật posterior. **81 test pass, 0 fail, 0 skip trong 12,18 giây ở lượt cuối**, một cảnh báo deprecation từ Starlette TestClient. Đây là hệ thống nghiên cứu chưa được kiểm chứng lâm sàng. [Kiến trúc](05-multi-agent-system.md) · [Chạy thử](10-testing-demo.md)

| Hạng mục | Kết luận kiểm định |
| --- | --- |
| M0 mặc định | **VERIFIED.** Bayesian linear regression chạy qua API và Chrome, có khoảng dự báo 80% theo giả định mô hình, cập nhật sau feedback đủ điều kiện. |
| M1 Deep Learning | **VERIFIED.** PyTorch MLP tùy chọn, có checkpoint, chạy qua cùng Predictor. Replay trên 194 bữa CGMacros tái hiện MAE **20,31** và RMSE **28,19 mg/dL**. M0 rút gọn trong artifact đạt 23,82 và 30,71 mg/dL trên cùng test. M1 chưa có khoảng dự báo hiệu chỉnh. |
| KG và Neo4j | **VERIFIED** với NetworkX 265 node, 619 edge và đường giải thích bốn bước. **BLOCKED** với Neo4j thật: cấu hình local có sẵn, driver báo `ServiceUnavailable`, app ghi audit và dùng NetworkX. Snapshot Cypher khớp exporter. |
| RAG và DeepSeek | **VERIFIED** với BM25 11 tài liệu/35 chunk, Knowledge Agent, KG và nhánh trả lời có nguồn. DeepSeek gọi thành công để chọn tool, phân tích ý định và viết lại phần diễn giải mâm. **PARTIAL** đối với RAG sinh trực tiếp từ chunk bằng LLM và kiểm tra độ trung thực từng phát biểu. |
| RL và Safety | **VERIFIED** với Contextual Bandit dùng Thompson Sampling ở tầng khẩu vị, cộng policy có dự báo glucose và Safety. Mean glucose/đích và hard constraints được kiểm tra theo nhánh thực thi. Kết quả policy đã lưu là mô phỏng, thiếu đánh giá thực trên người dùng. |
| Bảo mật và vận hành | **PARTIAL.** Có Bearer owner-check, audit, timeout và fallback. Độ tin cậy concurrent, retention, rate limit, readiness dịch vụ và kiểm chứng tải còn thiếu. |

[Mô hình](02-machine-learning-deep-learning.md) · [KG và Neo4j](03-knowledge-graph-neo4j.md) · [RAG](04-rag.md) · [Bandit và Safety](06-reinforcement-learning-safety.md) · [Security](09-security-reliability.md)

## Phạm vi bằng chứng

- Đọc mã, test, frontend, cấu hình ở mức cần thiết, dataset manifest, artifact mô phỏng, tài liệu Markdown và text báo cáo PDF/DOCX. Đối chiếu hash raw CGMacros, CSV và PDF bài báo. Chạy pytest, forward inference checkpoint, Uvicorn/Chrome, kiểm tra Cypher exporter, kết nối Neo4j local và lượt DeepSeek dùng câu hỏi chung cùng hồ sơ giả lập khi kiểm tra viết lại báo cáo. Mọi hồ sơ test và tương tác ghi thử sử dụng SQLite in-memory. [Phương pháp và demo](10-testing-demo.md)
- Tài liệu cũ có mô tả về M0-only hoặc Neo4j chưa có, cần đối chiếu với tích hợp hiện tại. Nguyên văn đề 19–42 chưa được cung cấp, nên mapping theo cụm chủ đề và giữ 39–42 ở mức chưa xác định. [Đối chiếu đề](11-examination-question-mapping.md) · [Khoảng thiếu](12-gap-analysis.md)
- Thêm **13 file Markdown** trong thư mục này. Số file hiện có được sửa hoặc xóa là **0**. Dữ liệu, checkpoint và cấu hình dự án được giữ nguyên trong kiểm định. [Môi trường](10-testing-demo.md)

## Cách đọc trạng thái

| Trạng thái | Ý nghĩa |
| --- | --- |
| VERIFIED | Tính năng hoặc hành vi đã triển khai, có bằng chứng chạy trong điều kiện được ghi. |
| IMPLEMENTED | Có mã triển khai, chưa chạy thực tế ở phạm vi đó. |
| PARTIAL | Đáp ứng một phần yêu cầu hoặc chỉ kiểm chứng một số chế độ. |
| NOT IMPLEMENTED | Không có chức năng hoặc pipeline đánh giá tương ứng trong mã. |
| BLOCKED | Thiếu dịch vụ, cấu hình, dữ liệu hay đề gốc cần thiết để kiểm chứng. |
| NOT APPLICABLE | Ngoài phạm vi bài toán hoặc chỉ số không phù hợp với loại nhiệm vụ. |

## Mục lục

1. [Tổng quan và kiến trúc](01-system-overview.md)
2. [Machine Learning và Deep Learning](02-machine-learning-deep-learning.md)
3. [Knowledge Graph và Neo4j](03-knowledge-graph-neo4j.md)
4. [Retrieval-Augmented Generation](04-rag.md)
5. [Multi-Agent System](05-multi-agent-system.md)
6. [Reinforcement Learning và Safety](06-reinforcement-learning-safety.md)
7. [Database, API và triển khai](07-database-api-deployment.md)
8. [Kết quả đánh giá](08-evaluation.md)
9. [Bảo mật và độ tin cậy](09-security-reliability.md)
10. [Kiểm thử và kịch bản demo](10-testing-demo.md)
11. [Đối chiếu ngân hàng câu hỏi thi](11-examination-question-mapping.md)
12. [Gap Analysis](12-gap-analysis.md)
