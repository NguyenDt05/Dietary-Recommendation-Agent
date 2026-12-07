# Kết quả đánh giá trên người dùng ảo

Sinh tự động bởi `simulation/run_evaluation.py` lúc 2026-10-29 22:03.
Cấu hình: 20 người dùng ảo (típ 2), 20 ngày × 3 bữa = 60 bữa/người, seed 7.
Mọi hệ thống dùng chung một tập người dùng ảo, cùng chuỗi đường huyết trước ăn và cùng nhiễu (common random numbers).

> Đây là kết quả trên **mô phỏng** với các giả định trong `simulation/simulator.py`. Nó chỉ cho biết thuật toán học được trong các giả định đó, **không** chứng minh hiệu quả lâm sàng.

## Các hệ thống so sánh

- **Full**: Hệ thống đầy đủ: dự báo cá nhân hoá + Thompson Sampling cá nhân + lọc an toàn S5
- **B-Rule**: Luật cố định: chọn mâm GL thấp nhất trong nhóm hợp khẩu vị, không học
- **B-Pop**: Bandit và dự báo dùng chung cho mọi người (không cá nhân hoá)
- **B-NoSafe**: Như Full nhưng tắt bộ lọc an toàn S5 (chỉ dùng trong mô phỏng)

## Kết quả

| Hệ thống | % bữa trong ngưỡng | % trong ngưỡng (1/3 cuối) | % vượt ngưỡng trên | Hài lòng TB (0–1) | Hài lòng (1/3 cuối) | MAE dự báo 10 bữa đầu (mg/dL) | MAE 1/3 cuối (mg/dL) | GL TB | Vi phạm ràng buộc cứng |
|---|---|---|---|---|---|---|---|---|---|
| Full | 89.2% | 89.5% | 10.6% | 0.747 | 0.752 | 15.0 | 12.7 | 16.0 | 0 |
| B-Rule | 89.9% | 89.8% | 9.5% | 0.749 | 0.751 | 16.9 | 17.2 | 11.0 | 0 |
| B-Pop | 83.8% | 83.5% | 16.2% | 0.715 | 0.718 | 19.6 | 18.8 | 17.2 | 0 |
| B-NoSafe | 88.8% | 88.0% | 11.1% | 0.744 | 0.750 | 15.0 | 12.8 | 16.4 | 0 |

Ghi chú cột:
- *% bữa trong ngưỡng*: Gpost thật (do người dùng ảo sinh ra) nằm trong khoảng mục tiêu 80–180 mg/dL.
- *Hài lòng*: mức hài lòng thật (không nhiễu) của người dùng ảo với mâm được phục vụ.
- *MAE*: sai số tuyệt đối trung bình giữa dự báo và Gpost thật.
- *Vi phạm ràng buộc cứng*: số mâm chứa chất gây dị ứng hoặc vượt lượng calo còn lại (mục tiêu = 0).

Đường cong học theo từng bữa được lưu ở `learning_curve.csv`.
