# 02 · Machine Learning và Deep Learning

| Thuộc tính | M0 · Bayesian linear regression | M1 · PyTorch MLP |
| --- | --- | --- |
| Loại và vai trò | Supervised ML xác suất, baseline và chế độ mặc định. Prior theo type1, type2, prediabetes là giả định thiết kế. | Deep Learning hồi quy, bật lúc khởi động bằng `PREDICTION_MODEL=mlp`. |
| Đích dự báo | Học Δ = Gpost − Gpre từ phản hồi và cộng lại Gpre. UI hướng dẫn nhập Gpost khoảng hai giờ, API feedback tiếp nhận số người dùng khai báo. | Libre GL tại bữa +120 phút, mg/dL. Huấn luyện trên Δ chuẩn hóa theo train và giải chuẩn hóa lúc inference. |
| Mẫu và nguồn | Cold start từ prior, học dần từ các bữa có feedback. Mô phỏng có tối đa 1.200 lượt lên kế hoạch mỗi policy. So sánh offline M0 rút gọn dùng train/test CGMacros cùng số mẫu như M1. | CGMacros v1.0.0 từ PhysioNet, DOI `10.13026/3z8q-x658`. 45 người, 1.706 bữa ghi nhận, 1.247 hợp lệ. |
| Đặc trưng | 9 biến, gồm bias, GL/10, xơ/5, đạm/10, béo/10, cờ sáng và tối, (Gpre−120)/50, insulin/5, thiếu liều quy về 0 ở vector. | 15 biến, gồm Gpre, kcal, carb, protein, fat, fiber, 5 cờ thiếu dinh dưỡng và 4 one-hot loại bữa. |
| Kiến trúc | Prior Gaussian chéo, likelihood Gaussian với noise SD 30/20/15 mg/dL theo type1/type2/prediabetes, posterior giải bằng precision và vector b. | 15 → 64 → 32 → 1, hai tầng ẩn ReLU và dropout 0,15, 3.137 tham số. CPU, `eval()`, `torch.inference_mode()`. |
| Huấn luyện và chọn model | Cập nhật posterior dạng đóng mỗi quan sát, tương đương Gaussian likelihood với regularization do prior. Optimizer, epoch và validation chọn checkpoint không áp dụng cho M0 online. | MSE trên Δ chuẩn hóa, Adam lr 0,001, batch 64, seed 42, tối đa 300 epoch, early stopping patience 25 dựa trên MAE validation. Chạy 103 epoch, chọn epoch 78 với MAE validation 29,91. |
| Artifact | JSON `precision`, `b`, noise, n_obs, version trong SQLite `model_state`. Có scope theo user hoặc global dùng trong đánh giá. | [models/mlp.pt](../../models/mlp.pt), 17.509 byte, `state_dict`, feature schema, scaler, Δ mean/scale, metadata splits. |
| Tích hợp | `GlucosePredictorAgent.PREDICT` cho mỗi mâm, trả mean, SD, khoảng 80% và version. `UPDATE` cập nhật M0 khi feedback đủ điều kiện. | Cùng agent, nạp mô hình một lần, `M1-MLP`, trả point estimate với confidence thấp, SD và interval null. Safety S5 chuyển relaxed nếu point nằm trong mục tiêu hoặc fallback nếu hết ứng viên phù hợp. |

Nguồn triển khai. [M0 features và prior](../../backend/app/ml/features.py#L8) · [Posterior](../../backend/app/ml/bayes_linear.py#L17) · [Predictor](../../backend/app/agents/predictor.py#L27) · [M1](../../backend/app/deep_learning/mlp.py#L16) · [Huấn luyện](../../backend/app/deep_learning/train_mlp.py#L93) · [Manifest](../../backend/data/datasets/manifest.json#L1)

## Tiền xử lý CGMacros và phân tập

Pipeline đọc ZIP CSV theo người, chuẩn hóa loại bữa, lấy `Libre GL` quanh mốc +120 phút trong ±5 phút và Gpre ở cửa sổ chỉ lùi về trước mốc −15 phút, lọc glucose ngoài 40–400 mg/dL và loại bữa chồng lấn. Metadata ghi 459 mẫu loại, gồm 435 chồng lấn, 16 ngoài miền dinh dưỡng, 7 thiếu hoặc không hợp lệ ở nhãn và 1 ở Gpre. Gán cờ thiếu trước khi điền median. Median cho dinh dưỡng và mean/SD cho sáu biến số đều fit trên train rồi áp sang validation/test và inference. Chia theo người với seed 42, Train 31 người/882 bữa, validation 6/171, test 8/194. `load_splits` kiểm tra người giữa các tập không giao nhau. Nguồn CGM đã nội suy từng phút, hạn chế việc kiểm tra khoảng nội suy dài. [Tiền xử lý](../../backend/app/deep_learning/preprocess.py#L53) · [Chia tập](../../backend/app/deep_learning/preprocess.py#L140) · [Kiểm tra splits](../../backend/app/deep_learning/train_mlp.py#L44)

Đã kiểm tra đủ bảy hash file gốc cùng hash PDF bài báo theo manifest, ba hash CSV theo artifact đánh giá và tham số tiền xử lý giữa metadata và checkpoint. Hash SHA-256 checkpoint đọc trong kiểm định là `67214988f8a0a5036ef9bee08a8969ef2c4bfd9d5c4029ecfcb6ee2b0e0a7396`. Tái chấm checkpoint theo biến đổi ngược của mã huấn luyện, chạy forward trên CSV hiện có.

| Cùng test 194 bữa | MAE mg/dL | RMSE mg/dL | Bias dự báo − đo | Bằng chứng |
| --- | ---: | ---: | ---: | --- |
| M1 MLP | 20,31 | 28,19 | −2,35 | VERIFIED, khớp số đã lưu đến độ chính xác hiển thị. R² mới từ replay là 0,4183. |
| M0 đầu vào khả dụng | 23,82 | 30,71 | +4,14 | Kết quả lưu. Prior type2 và posterior global fit từ train, GL/liều insulin đặt 0 vì dataset thiếu đầu vào tương ứng. |
| Persistence, Gpost = Gpre | 28,48 | 38,09 | −23,29 | Kết quả lưu. |

M1 có MAE thấp hơn M0 rút gọn trên 6/8 người và thấp hơn persistence trên 7/8 người, theo breakdown đã lưu. Kết quả phụ thuộc đợt chia tập và phiên bản dataset. Khả năng tổng quát trên cohort độc lập, trên type1 và trong các mâm thực của ứng dụng còn thiếu đánh giá. [Metrics và breakdown](../../evaluation/mlp_cgmacros.json) · [Baseline offline](../../backend/app/deep_learning/train_mlp.py#L134)

## Chạy trong Agent và giới hạn

- **VERIFIED · M0 qua Chrome:** mâm đầu cho hồ sơ demo và Gpre 120 có mean 142,6, SD 30,0, khoảng 80% [104,1; 181,0] mg/dL. Đây là một kết quả chạy trên dữ liệu kiểm thử, tách khỏi metrics nghiên cứu. [Chi tiết demo](10-testing-demo.md)
- **VERIFIED · M1 qua API:** cùng ngữ cảnh mẫu, trả `M1-MLP` với ba point estimate 128,0 / 127,1 / 128,9 mg/dL, `interval_80=null`, notice S5 và template. Feedback vẫn tăng n_obs của **M0** lên 1, giữ posterior fallback hoạt động. [Predictor](../../backend/app/agents/predictor.py#L71) · [Feedback](../../backend/app/agents/coordinator.py#L590)
- **VERIFIED · Fallback trong test:** checkpoint thiếu, inference lỗi hoặc non-finite dẫn đến audit `LOAD_M1`/`M1_FALLBACK_M0` theo tình huống. Nếu lệnh dự báo qua Coordinator lỗi, Coordinator gọi lại với `learning=False`; tham số này tắt đọc posterior M0, trong chế độ MLP adapter vẫn có thể được gọi lại trước M0. [Nạp M1](../../backend/app/services.py#L72) · [Fallback predictor](../../backend/app/agents/predictor.py#L56) · [Retry nghiệp vụ](../../backend/app/agents/coordinator.py#L218) · [Tests](../../tests/test_m1_integration.py#L13)
- **NOT IMPLEMENTED · Phân loại nguy cơ mắc bệnh:** bài toán đó cần nhãn chẩn đoán/biến cố và đầu ra xác suất hoặc lớp. Hai mô hình hiện dùng thông tin bữa và Gpre để ước lượng glucose liên tục. M0 và M1 kiểm tra được bằng MAE/RMSE/Bias, còn AUC/F1 cho bệnh không áp dụng. [Schema dự báo](../../backend/app/schemas.py#L173) · [Đích M1](../../backend/app/deep_learning/preprocess.py#L202)
- **PARTIAL · Bất định:** M0 dùng phương sai posterior và nhiễu giả định, nới khi thiếu liều trong nhóm liên quan. Chưa có coverage/calibration đo được. M1 phục vụ point estimate. Tùy chọn đổi model ở cấp service, hiện chưa có route chọn từng request hay huấn luyện online M1. [M0 khoảng dự báo](../../backend/app/agents/predictor.py#L111) · [Cấu hình](../../backend/app/config.py#L74)
