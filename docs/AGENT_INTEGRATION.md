# Tích hợp M1 vào hệ thống agent

Hệ thống này phục vụ nghiên cứu và chưa được kiểm chứng lâm sàng. M1 dự báo glucose 120 phút sau bữa ăn theo CGMacros. Chọn `PREDICTION_MODEL=mlp` trong `.env` để dùng M1; mặc định `bayesian` giữ M0. M1 dùng giá trị điểm và **chưa có khoảng dự báo được hiệu chỉnh**.

## Luồng thực thi

`Coordinator.recommend()` → `Coordinator.call("glucose_predictor", "PREDICT", ...)` → `GlucosePredictorAgent.predict()` → `GlucosePredictorAgent._predict_mlp()` → `DeepLearningPredictor.predict()` → `GlucoseMLP.forward()`.

| Bước | File | Hàm | Vai trò |
| --- | --- | --- | --- |
| Khởi tạo | `backend/app/services.py` | `build_services` | Đọc cấu hình, tạo một `DeepLearningPredictor` và đưa vào agent. Nếu không tải được, ghi audit rồi giữ M0. |
| Điều phối | `backend/app/agents/coordinator.py` | `Coordinator.recommend`, `Coordinator.call` | Tạo payload và gọi agent qua message `PREDICT`; ghi audit cho lời gọi. |
| Chọn mô hình | `backend/app/agents/predictor.py` | `GlucosePredictorAgent.predict` | Gọi M1 trực tiếp khi được chọn; lỗi đầu vào hoặc inference được audit và chuyển sang `_predict_bayesian`. |
| Ánh xạ bữa ăn | `backend/app/agents/predictor.py` | `GlucosePredictorAgent._predict_mlp` | Chuyển `Candidate.totals` sang kcal, carb tổng, protein, chất béo, chất xơ và glucose trước ăn. |
| Tiền xử lý | `backend/app/deep_learning/preprocess.py` | `transform_input` | Dùng feature, median điền khuyết, mean và scale đúng theo artifact huấn luyện. |
| Inference | `backend/app/deep_learning/mlp.py` | `DeepLearningPredictor.predict` (kế thừa `MLPInference.predict`), `GlucoseMLP.forward` | Tải `models/mlp.pt` bằng PyTorch ở lúc tạo services; chạy `eval()` và `torch.inference_mode()`. |

Đoạn code đang chạy trong `build_services`:

```python
if settings.prediction_model == "mlp":
    try:
        from .deep_learning.mlp import DeepLearningPredictor
        deep_predictor = DeepLearningPredictor()
    except (ImportError, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        db.audit("startup", "services", "glucose_predictor", "LOAD_M1", False, 0, type(exc).__name__)
```

Đoạn gọi M1 trong `_predict_mlp`:

```python
mean = self.deep_predictor.predict(
    glucose_pre_mg_dl=g_pre, meal_type=meal_type,
    calories_kcal=totals.kcal, carbs_g=totals.carb_g,
    protein_g=totals.protein_g, fat_g=totals.fat_g, fiber_g=totals.fiber_g,
)
```

Artifact `models/mlp.pt` chứa `features`, `preprocessor`, `delta_mean`, `delta_scale` và `state_dict`. `MLPInference.__init__` kiểm tra danh sách feature trước khi dựng mạng. `MLPInference.predict` gọi `transform_input` rồi tính `glucose_pre_mg_dl + delta_mean + delta_scale * standardized_delta`. Đây là chuẩn hóa và phép đảo chuẩn hóa của lần huấn luyện, không fit lại lúc phục vụ.

`Prediction.g_post_sd` và `Prediction.interval_80` là `null` với M1. `SafetyAgent.filter` chỉ áp dụng điều kiện xác suất khi có độ lệch chuẩn; `RecommenderAgent.rank` không lấy mẫu nhiễu glucose cho M1. Báo cáo và giao diện ghi rõ chưa có khoảng dự báo được hiệu chỉnh. M0 vẫn cập nhật từ phản hồi và được dùng khi M1 thiếu hoặc đầu vào không hợp lệ; sự kiện `LOAD_M1` và `M1_FALLBACK_M0` có trong audit log.

Integration test: `tests/test_m1_integration.py`; kiểm tra tải một lần, luồng Coordinator với artifact thật, fallback khi thiếu model và đầu vào ngoài miền M1.
