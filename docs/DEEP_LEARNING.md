# M1: dự báo glucose sau ăn 120 phút

M1 là mô hình nghiên cứu PyTorch dự báo glucose Libre GL (mg/dL) tại thời điểm bắt đầu bữa ăn +120 phút. Mô hình chưa được kiểm chứng lâm sàng và không thay thế tư vấn y tế. M0 là mặc định. Khi đặt `PREDICTION_MODEL=mlp`, Glucose Predictor Agent nạp checkpoint ở startup và điều phối qua API gợi ý hiện hành. M1 trả dự báo điểm với `interval_80` và `g_post_sd` là null, có fallback M0 được audit. [Runbook](project_completion/DEFENSE_RUNBOOK.md)

## Kiến trúc và đầu vào

MLP dùng 15 đặc trưng dạng bảng từ pipeline `backend/app/deep_learning/preprocess.py`: glucose trước bữa ăn, năng lượng, carbohydrate, protein, chất béo, chất xơ, năm cờ thiếu dữ liệu dinh dưỡng và bốn cờ loại bữa ăn. Hai hidden layer lần lượt có 64 và 32 neuron, mỗi layer theo sau bởi ReLU và Dropout 0,15. Đầu ra là thay đổi glucose đã chuẩn hóa; dự báo cuối cùng bằng glucose trước ăn cộng thay đổi glucose đã hoàn nguyên đơn vị.

Chỉ tham số điền thiếu và chuẩn hóa fit từ train được dùng tại inference. Target delta cũng được chuẩn hóa bằng mean/SD từ train. Bản checkpoint `models/mlp.pt` chứa trọng số, thứ tự feature, các tham số này và metadata train. `MLPInference` nhận dữ liệu bữa ăn thô và gọi cùng hàm `transform_input` của preprocess.

## Dataset và chia tập

Nguồn: [CGMacros v1.0.0 trên PhysioNet](https://physionet.org/content/cgmacros/1.0.0/), DOI 10.13026/3z8q-x658, giấy phép CC BY-NC-SA 4.0. Pipeline giữ 1.247 bữa hợp lệ từ 1.706 bữa ghi nhận. Seed 42 chia theo người tham gia: train 31 người/882 bữa, validation 6 người/171 bữa, test 8 người/194 bữa. Không có người xuất hiện ở nhiều tập. Glucose trước ăn lấy quanh mốc 15 phút trước bữa; target lấy quanh mốc +120 phút. Dữ liệu CGM nguồn đã nội suy theo phút, nên chưa thể loại trừ hoàn toàn rò rỉ qua đoạn nội suy dài.

## Huấn luyện và đánh giá

Huấn luyện bằng Adam, MSE trên delta đã chuẩn hóa, batch 64; seed được cố định cho Python, NumPy và PyTorch, bật thuật toán deterministic. Chọn checkpoint có MAE validation thấp nhất và dừng sớm sau 25 epoch không cải thiện, tối đa 300 epoch. Test chỉ được dùng một lần sau khi chọn checkpoint.

Hai đối chứng trên cùng test: (1) M0 Bayesian global, cập nhật posterior bằng train; (2) dự báo glucose +120 phút bằng glucose trước bữa. CGMacros không có GI/GL bữa ăn, liều insulin hay nhãn chẩn đoán tương ứng đầu vào M0. Do đó so sánh M0 dùng GL = 0, insulin = 0 và prior mặc định type2. Đây là **M0 với đầu vào bị giới hạn**, không đại diện đầy đủ cho M0 trong ứng dụng. Kết quả MAE/RMSE và sai số theo từng người được ghi ở `evaluation/mlp_cgmacros.json`.

## Chạy lại

Từ thư mục gốc dự án, sau khi tải dataset theo `docs/DATASETS.md` và cài `requirements.txt`:

```powershell
.\.venv\Scripts\python.exe backend/app/deep_learning/preprocess.py
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m app.deep_learning.train_mlp
.\.venv\Scripts\python.exe -m pytest tests/test_cgmacros_preprocess.py tests/test_mlp.py -q
```

Lệnh train kiểm tra schema, số mẫu và tính tách biệt người tham gia trước khi ghi `models/mlp.pt` và `evaluation/mlp_cgmacros.json`. JSON chứa SHA-256 của ba CSV đã xử lý để đối chiếu đúng lần chạy. Inference độc lập:

```python
from app.deep_learning.mlp import MLPInference

predictor = MLPInference()
glucose_120m = predictor.predict(glucose_pre_mg_dl=105, meal_type="lunch",
                                 calories_kcal=550, carbs_g=65, protein_g=22,
                                 fat_g=15, fiber_g=4)
```

## Kết quả thực tế

Lần chạy với seed 42 trên CGMacros thật: dừng tại epoch 103, chọn checkpoint epoch 78 theo MAE validation 29,91 mg/dL. Test có 194 bữa của 8 người chưa xuất hiện trong train/validation.

| Phương pháp | MAE (mg/dL) | RMSE (mg/dL) |
| --- | ---: | ---: |
| M1 MLP | 20,31 | 28,19 |
| M0 với đầu vào khả dụng | 23,82 | 30,71 |
| Glucose trước ăn | 28,48 | 38,09 |

Sai số theo từng người tham gia trên cùng test (mỗi ô là MAE / RMSE, mg/dL):

| Người | Số bữa | M1 | M0 đầu vào khả dụng | Glucose trước ăn |
| --- | ---: | ---: | ---: | ---: |
| CGMacros-002 | 22 | 20,73 / 25,61 | 27,28 / 32,00 | 28,22 / 39,28 |
| CGMacros-007 | 13 | 17,05 / 22,84 | 20,75 / 24,59 | 25,66 / 32,70 |
| CGMacros-008 | 30 | 16,21 / 18,87 | 15,42 / 19,32 | 32,95 / 37,50 |
| CGMacros-009 | 32 | 21,31 / 29,09 | 16,94 / 25,00 | 30,23 / 36,65 |
| CGMacros-015 | 24 | 15,76 / 29,01 | 30,56 / 33,39 | 12,91 / 18,59 |
| CGMacros-016 | 18 | 14,90 / 17,84 | 21,85 / 26,18 | 16,16 / 21,32 |
| CGMacros-018 | 27 | 19,37 / 25,40 | 19,65 / 23,71 | 23,05 / 30,39 |
| CGMacros-045 | 28 | 33,03 / 43,04 | 38,87 / 48,96 | 49,68 / 61,84 |

M1 có sai số tổng thể thấp hơn trong lần chia tập này, nhưng không thắng ở mọi người. M0 dùng các đầu vào thiếu như mô tả ở trên nên chưa thể kết luận M1 tốt hơn M0 khi M0 có đầy đủ GL, insulin và thông tin bệnh. Số gốc chưa làm tròn, bias, số mẫu và SHA-256 nằm trong `evaluation/mlp_cgmacros.json`.
