# Báo cáo kiểm chứng Deep Learning M1

Phạm vi: mã và artifact hiện có tại thời điểm rà soát; **không huấn luyện lại**. M1 là mô hình nghiên cứu dự báo `Libre GL` tại 120 phút sau lúc bắt đầu bữa ăn (mg/dL), chưa được kiểm chứng lâm sàng. Bayesian M0 vẫn là baseline và là cấu hình chạy mặc định.

## 1. Dataset và vị trí file

Chỉ có **1 dataset thực tế** dùng cho M1: **CGMacros v1.0.0**, nguồn [PhysioNet](https://physionet.org/content/cgmacros/1.0.0/), DOI [10.13026/3z8q-x658](https://doi.org/10.13026/3z8q-x658), giấy phép CC BY-NC-SA 4.0. Bài báo mô tả: [Das và cộng sự, *Scientific Data* (2025)](https://www.nature.com/articles/s41597-025-05851-7). `backend/data/datasets/manifest.json` ghi URL và SHA-256; đã kiểm tra checksum của ZIP và các PDF dưới đây khớp manifest.

| Loại | Vị trí trong dự án |
| --- | --- |
| Dữ liệu gốc | `backend/data/datasets/cgmacros/raw/CGMacros_dateshifted365.zip` (45 CSV người tham gia trong ZIP); cùng thư mục có `DataDictionary.pdf`, bốn `DataDictionary_*.csv`, `LICENSE.txt` |
| Dữ liệu đã xử lý | `backend/data/datasets/cgmacros/processed/glucose_120m/train.csv`, `validation.csv`, `test.csv`, `metadata.json` |
| PDF bài báo | `backend/data/papers/cgmacros_scientific_data_2025.pdf` ([PDF nhà xuất bản](https://www.nature.com/articles/s41597-025-05851-7.pdf)) |
| Kết quả đánh giá | `evaluation/mlp_cgmacros.json`; checkpoint `models/mlp.pt` |

Bài báo nguồn ghi **45 người**: 15 không mắc đái tháo đường, 16 tiền đái tháo đường, 14 đái tháo đường típ 2. ZIP thực tế có 45 CSV người tham gia. `metadata.json` ghi **1.706 dòng bữa ăn**, giữ **1.247 mẫu bữa ăn hợp lệ**, loại 459 (435 bữa chồng lấn trong 120 phút, 16 dinh dưỡng ngoài giới hạn, 7 thiếu/không hợp lệ glucose đích, 1 thiếu/không hợp lệ glucose trước ăn). Đây là số mẫu bữa ăn của pipeline, không phải số dòng CGM từng phút.

## 2. Đầu vào, đầu ra và kiến trúc

Thứ tự **15 đặc trưng** được khóa trong `backend/app/deep_learning/preprocess.py` (`FEATURES`) và lưu lại trong `metadata.json`/checkpoint:

| # | Đặc trưng | Ý nghĩa |
| ---: | --- | --- |
| 1 | `glucose_pre_mg_dl` | Libre GL trước bữa ăn, mg/dL; lấy gần mốc 15 phút trước bữa |
| 2 | `calories_kcal` | Năng lượng bữa ăn, kcal |
| 3 | `carbs_g` | Carbohydrate, g |
| 4 | `protein_g` | Protein, g |
| 5 | `fat_g` | Chất béo, g |
| 6 | `fiber_g` | Chất xơ, g |
| 7 | `calories_kcal_missing` | 1 nếu thiếu năng lượng gốc, ngược lại 0 |
| 8 | `carbs_g_missing` | 1 nếu thiếu carbohydrate gốc |
| 9 | `protein_g_missing` | 1 nếu thiếu protein gốc |
| 10 | `fat_g_missing` | 1 nếu thiếu chất béo gốc |
| 11 | `fiber_g_missing` | 1 nếu thiếu chất xơ gốc |
| 12 | `meal_breakfast` | 1 nếu bữa sáng |
| 13 | `meal_lunch` | 1 nếu bữa trưa |
| 14 | `meal_dinner` | 1 nếu bữa tối |
| 15 | `meal_snack` | 1 nếu bữa phụ |

Sáu đặc trưng số được chuẩn hóa; 5 cờ thiếu và 4 cờ loại bữa giữ 0/1. Đích `target_glucose_120m_mg_dl` là Libre GL gần nhất trong ±5 phút quanh mốc bắt đầu bữa +120 phút. Mô hình học **delta glucose chuẩn hóa** rồi cộng lại glucose trước ăn khi suy luận.

`GlucoseMLP` tại `backend/app/deep_learning/mlp.py:16`: **15 → 64 → 32 → 1**, gồm 3 lớp `Linear` (2 hidden layer), ReLU và Dropout 0,15 sau mỗi hidden layer. Số tham số học được: lớp 1 = 1.024, lớp 2 = 2.080, lớp ra = 33; **tổng 3.137**. Checkpoint đã nạp và đếm đúng 3.137 tham số.

## 3. Preprocessing, chia tập và training

`extract_meals` (`preprocess.py:65`) đọc CSV người tham gia trực tiếp từ ZIP, chỉ dùng `Libre GL`, chuẩn hóa nhãn bữa ăn, loại bữa chồng lấn dưới 120 phút, giá trị glucose ngoài 40–400 mg/dL hoặc không đủ cửa sổ thời gian, và dinh dưỡng ngoài giới hạn mã định nghĩa. Glucose trước bữa lấy trong cửa sổ 5 phút trước hoặc tại mốc bữa −15 phút. Không dùng glucose/hoạt động sau ăn, ảnh hoặc dữ liệu sức khỏe cá nhân làm feature.

`split_participants` (`preprocess.py:140`) xáo người tham gia bằng seed 42 rồi chia khoảng 70/15/15 **theo người**, không chia bữa ngẫu nhiên. `fit_preprocessor` (`preprocess.py:152`) lấy median để điền thiếu cho 5 biến dinh dưỡng, mean và độ lệch chuẩn cho 6 biến số **chỉ trên train**; `transform_input` (`preprocess.py:178`) áp cùng tham số cho validation, test và inference. Glucose trước bữa bắt buộc có; cờ thiếu được lập trước khi điền median.

| Tập | Người tham gia | Mẫu bữa ăn |
| --- | ---: | ---: |
| Train | 31 | 882 |
| Validation | 6 | 171 |
| Test | 8 | 194 |
| Tổng | 45 | 1.247 |

`load_splits` (`train_mlp.py:44`) kiểm tra schema, số mẫu và người tham gia không giao nhau. Đã đối chiếu số dòng, người và SHA-256 của cả ba CSV với `evaluation/mlp_cgmacros.json`: đều khớp. `run` (`train_mlp.py:93`) cố định seed Python/NumPy/PyTorch và thuật toán deterministic; chuẩn hóa delta bằng mean/SD **train**, tối ưu Adam (`lr=0,001`), MSE, batch 64, tối đa 300 epoch. Chọn checkpoint theo **MAE validation** thấp nhất, early stopping patience 25. Lần chạy được ghi: 103 epoch, checkpoint tốt nhất epoch 78, MAE validation 29,91 mg/dL. Test được tính sau khi chọn checkpoint.

Biện pháp hạn chế leakage: tách người tham gia trước khi fit preprocessing, chỉ fit scaler/median/target delta trên train, không dùng target hoặc glucose sau ăn làm đầu vào, loại bữa gần nhau trong 120 phút. **Giới hạn còn lại:** CGM nguồn đã được nội suy từng phút; pipeline không có dấu mốc đo gốc để loại trừ hoàn toàn ảnh hưởng của khoảng nội suy dài.

## 4. Kết quả trên cùng tập test

`evaluation/mlp_cgmacros.json` ghi kết quả trên **194 bữa của 8 người test** (mg/dL):

| Mô hình | MAE | RMSE |
| --- | ---: | ---: |
| M1 MLP | **20,31** | **28,19** |
| Bayesian M0 với đầu vào khả dụng | 23,82 | 30,71 |
| Giữ nguyên glucose trước ăn | 28,48 | 38,09 |

M1 thấp hơn M0 **3,51 mg/dL MAE** và **2,52 mg/dL RMSE** trong lần chia tập này. Đã tính lại M1 từ `models/mlp.pt` trên CSV test: MAE 20,30891276057874 và RMSE 28,192792464866937, khớp JSON; **không train lại**. Số M0 lấy từ artifact đánh giá và quy trình `train_mlp.py:82–145`: posterior M0 global được cập nhật trên cùng train rồi dự báo cùng test. CGMacros không cung cấp GI/GL bữa, liều insulin và nhãn chẩn đoán tương ứng, nên phép so sánh dùng GL=0, insulin=0 và prior type2 mặc định. Vì vậy đây là **M0 giảm đầu vào**, không đại diện đầy đủ cho M0 khi chạy với dữ liệu ứng dụng. M1 không tốt hơn ở mọi người tham gia (xem `by_participant` trong JSON).

## 5. Checkpoint và luồng Agent gọi M1

`models/mlp.pt` chứa `state_dict`, thứ tự 15 feature, median/mean/scale train, mean/scale delta, dropout và metadata training/split. Metadata checkpoint khớp JSON đánh giá và SHA-256 ba CSV. `MLPInference.__init__` (`mlp.py:30`) nạp checkpoint ở CPU; `MLPInference.predict` (`mlp.py:43`) gọi `transform_input`, chạy `torch.inference_mode()` và hoàn nguyên đơn vị mg/dL.

Luồng mã đang có:

```text
Coordinator.recommend                 backend/app/agents/coordinator.py:218
  → call("glucose_predictor", "PREDICT", pred_payload, task_id)
GlucosePredictorAgent.predict         backend/app/agents/predictor.py:55
  → _predict_mlp                     backend/app/agents/predictor.py:70
  → self.deep_predictor.predict(...) backend/app/agents/predictor.py:79
MLPInference.predict                  backend/app/deep_learning/mlp.py:43
```

Đoạn gọi thực tế trong Agent:

```python
mean = self.deep_predictor.predict(
    glucose_pre_mg_dl=g_pre, meal_type=meal_type,
    calories_kcal=totals.kcal, carbs_g=totals.carb_g,
    protein_g=totals.protein_g,
    fat_g=totals.fat_g, fiber_g=totals.fiber_g,
)
```

`build_services` (`backend/app/services.py:72–87`) chỉ tạo một `DeepLearningPredictor` khi `PREDICTION_MODEL=mlp`. Giá trị mặc định trong `backend/app/config.py:76` là `bayesian`. Khi không nạp được checkpoint hoặc đầu vào M1 lỗi, `GlucosePredictorAgent.predict` ghi audit `M1_FALLBACK_M0` và dùng Bayesian M0. Phản hồi bữa ăn tiếp tục cập nhật M0 (`backend/app/agents/coordinator.py:593–606`). M1 hiện trả dự báo điểm, không trả độ lệch chuẩn hay khoảng dự báo; Agent gắn mức tin cậy `thấp`.

## 6. Kiểm chứng và vấn đề còn lại

- Đã xác minh: checksum ZIP/PDF theo manifest; 45 CSV người tham gia; số mẫu và checksum ba split; metadata checkpoint; số tham số; tính lại metric M1 từ checkpoint. Các test liên quan `test_cgmacros_preprocess.py`, `test_mlp.py`, `test_m1_integration.py`: **12 passed**. Không thay đổi mã hoặc huấn luyện.
- Cần trình bày rõ khi bảo vệ: phép so sánh M0 bị giới hạn đầu vào; tập test chỉ có 8 người; CGM nội suy; M1 chưa kiểm chứng lâm sàng và không có khoảng bất định dự báo.
