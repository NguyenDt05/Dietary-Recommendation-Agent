# 08 · Đánh giá và kết quả thực nghiệm

Có ba loại bằng chứng. **Dữ liệu nghiên cứu thực** là CGMacros để đánh giá hồi quy glucose. **Mô phỏng** là VirtualUser để khảo sát chính sách gợi ý. **Dữ liệu kiểm thử** là hồ sơ, số đo và prompt mẫu trong pytest và demo, dùng để xác nhận chức năng. Mỗi loại có đơn vị đo và giới hạn riêng. [Manifest](../../backend/data/datasets/manifest.json) · [Simulator](../../simulation/simulator.py#L48) · [Fixtures](../../tests/conftest.py#L19)

## Model evaluation trên CGMacros

| Mô hình | MAE mg/dL | RMSE mg/dL | R² | Bias mg/dL | Trạng thái |
| --- | ---: | ---: | ---: | ---: | --- |
| M1 MLP | 20,31 | 28,19 | 0,4183 | −2,35 | Có kết quả lưu MAE/RMSE/Bias, replay checkpoint tái hiện cả ba. R² được tính trong audit từ cùng 194 dự báo với công thức 1 − SSE/SST. |
| M0 đầu vào khả dụng | 23,82 | 30,71 | — | +4,14 | Có kết quả lưu. Fit M0 global trên train, prior type2, GL và liều insulin đặt 0 do thiếu. |
| Persistence | 28,48 | 38,09 | — | −23,29 | Có kết quả lưu, baseline dùng Gpre. |

Test 194 bữa của 8 người, lệch tuổi/quần thể ngoài dataset chưa kiểm tra. MAE có breakdown theo từng người. `train_mlp._metrics` có MAE/RMSE/Bias, R² chưa thành chỉ số trong mã đánh giá. M1 dùng checkpoint epoch 78 chọn bằng validation và tách người khỏi train/test. Timestamp feature chỉ trước bữa và thông tin mâm, có điều kiện loại bữa chồng lấn. Hạn chế leakage còn lại là CGM nguồn đã nội suy và chọn mẫu dựa vào bữa kế tiếp trong khung thời gian. Không có CI, validation cohort độc lập hay calibration/coverage cho M0. M1 chưa có interval. [Kết quả gốc](../../evaluation/mlp_cgmacros.json) · [Chỉ số](../../backend/app/deep_learning/train_mlp.py#L70) · [Protocol](02-machine-learning-deep-learning.md)

## Mô phỏng chính sách

Artifact ngày 29/10/2026, seed 7, 20 người dùng ảo típ 2, 20 ngày × 3 bữa, tối đa 1.200 lượt/policy. Dùng chung chuỗi Gpre/nhiễu giữa các policy. Kết quả được đọc từ artifact đã lưu. Không chạy cập nhật mô hình mô phỏng lần nữa trong kiểm định. [Mô tả run](../../evaluation/results.md#L1) · [Runner](../../simulation/run_evaluation.py#L19)

| Policy | % trong mục tiêu | % trong mục tiêu cuối kỳ | % vượt | Hài lòng TB / cuối kỳ | MAE bữa đầu / cuối kỳ | GL TB | Vi phạm cứng |
| --- | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Full | 89,2 | 89,5 | 10,6 | 0,747 / 0,752 | 15,0 / 12,7 | 16,0 | 0 |
| B-Rule | 89,9 | 89,8 | 9,5 | 0,749 / 0,751 | 16,9 / 17,2 | 11,0 | 0 |
| B-Pop | 83,8 | 83,5 | 16,2 | 0,715 / 0,718 | 19,6 / 18,8 | 17,2 | 0 |
| B-NoSafe | 88,8 | 88,0 | 11,1 | 0,744 / 0,750 | 15,0 / 12,8 | 16,4 | 0 |

Bữa đầu là 10 lượt đầu, cuối kỳ là 1/3 cuối. Mẫu số cho các tỷ lệ là bữa **được phục vụ**. Vi phạm cứng chỉ đếm dị ứng và vượt calo ở phương án chính. Full hơn B-Pop trên cả ba chỉ số MAE cuối, trong ngưỡng và hài lòng TB, nhưng B-Rule tốt hơn Full ở tỷ lệ trong ngưỡng và hài lòng TB. Đây là một seed trong môi trường ảo và các policy khác trên nhiều thành phần. Có learning curve được lưu. Runner hiện đọc `Settings()` nên khi chạy lại phải ghi rõ profile cấu hình, đặc biệt `PREDICTION_MODEL` và `KG_BACKEND`, nếu muốn so sánh tương đương. [Đếm và tóm tắt](../../simulation/simulator.py#L137) · [Kết quả](../../evaluation/results.md#L16) · [Learning curve](../../evaluation/learning_curve.csv)

## Ma trận độ phủ

| Nhóm | Chỉ số hoặc câu hỏi | Trạng thái bằng chứng |
| --- | --- | --- |
| Model | MAE, RMSE, bias, test dataset, baseline, chống leakage cơ bản | **Đã có kết quả thực nghiệm** với giới hạn trên. M0 production đầy đủ thiếu test thật đủ feature. |
| Model | R², uncertainty, khả năng tổng quát | R² M1 **đo trong audit**, mã repo chưa tính. Khoảng M0 có mã inference, **chưa có mã đánh giá coverage/calibration**. Test theo người có kết quả nội bộ, chưa có cohort ngoài. |
| Model | Accuracy/F1/AUC phân loại bệnh | **NOT APPLICABLE** với predictor hồi quy glucose. |
| Retrieval | Precision@K, Recall@K, Hit@K, MRR, NDCG | **Chưa có mã đánh giá định lượng** hoặc qrels. Có assert top evidence/chủ đề và các query kiểm tra. [Tests](../../tests/test_units.py#L63) · [Chat tests](../../tests/test_chatbot_agent.py#L96) |
| Response | Correctness, faithfulness, relevance, citation accuracy, hallucination, safety | **Có kiểm tra hành vi** về key words, nguồn, từ chối, guard số/tên món. Chưa có bộ câu gán nhãn, tỷ lệ citation đúng, Factuality/faithfulness theo phát biểu hay độc lập lâm sàng. [Tests](../../tests/test_health_chat.py#L10) · [Guard tests](../../tests/test_flows.py#L210) |
| Agent | Task success rate, failure rate, coordination success rate, consistency, fallback rate | **Có mã đo từng lời gọi và served_rate mô phỏng**, nhưng chưa có báo cáo tổng hợp cho các chỉ số agent/dịch vụ này. Có một trace 12 lời gọi thành công và test lỗi có chủ đích. [Audit](../../backend/app/agents/coordinator.py#L74) · [Served rate](../../simulation/simulator.py#L188) |
| Performance | End-to-end latency, latency từng agent, throughput, tài nguyên | **Có audit per-agent và một mẫu audit mới**, không có benchmark tải, phân vị latency, throughput hoặc CPU/RAM. Script mô phỏng có đồng hồ tổng policy, báo cáo lưu không có cột này. [Runner](../../simulation/run_evaluation.py#L40) |
| Performance | Token usage và chi phí | DeepSeek thật trả **117 token** cho một lượt chọn tool. Lượt gợi ý riêng ghi **921 token** cho parse intent và **886 token** cho polish. App chưa tổng hợp usage/cost, các mẫu trên chưa cho biết chi phí đại diện. [LLM client](../../backend/app/llm/client.py#L67) · [RAG probe](04-rag.md) |
| Reliability | Timeout, retry, exception, recovery, dependency fallback | **Đã có kết quả test hành vi** cho timeout, predictor/recommender, LLM, Safety, Neo4j startup. Fallback Neo4j quan sát thật. Chưa có soak test, kiểm chứng reconnect sau restart, fault rates hoặc ghi đè đồng thời. [Reliability](09-security-reliability.md) |
| Safety | Vi phạm cứng, input bất thường, khuyến nghị rủi ro | **Đã có kết quả mô phỏng và test kịch bản**. Kết quả 0 vi phạm chỉ gồm hai ràng buộc trên mâm chính trong mô phỏng. Chưa có thẩm định khuyến nghị hoặc phân loại rủi ro ở cohort thực. [An toàn](06-reinforcement-learning-safety.md) |

Lượt API M1 thử trong một tiến trình test, SQLite in-memory và LLM tắt, mất **380,9 ms** theo đồng hồ phía gọi. Audit tương ứng ghi PREDICT 131,00 ms, PARSE_INTENT 110,52 ms, GENERATE 14,18 ms, EXPLAIN 12,25 ms và TOPIC_EVIDENCE 54,47 ms. Đây là một lượt, gồm ảnh hưởng khởi động lạnh và không đại diện SLA. [Phương pháp test](10-testing-demo.md)
