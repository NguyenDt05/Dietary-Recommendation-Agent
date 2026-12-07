# Kết quả thực nghiệm và kiểm chứng

## 1. Nguồn và khả năng tái lập

Kết quả mô phỏng dưới đây được **đọc lại**, không chạy huấn luyện mới hay thay số, từ `evaluation/results.md` (sinh ngày 29/10/2026 22:03) và `evaluation/learning_curve.csv`. Mã tạo: `simulation/run_evaluation.py`, môi trường giả lập: `simulation/simulator.py`. Thiết kế: 20 người dùng ảo đái tháo đường típ 2, 20 ngày × 3 bữa = 60 bữa/người, seed 7; bốn chính sách dùng chung người dùng, chuỗi Gpre và nhiễu (common random numbers). Tổng theo thiết kế là 1.200 bữa/chính sách.

## 2. Bảng kết quả lưu trong project

| Chính sách | Trong 80–180 mg/dL | Trong ngưỡng 1/3 cuối | Vượt ngưỡng trên | Hài lòng TB | Hài lòng 1/3 cuối | MAE 10 bữa đầu → 1/3 cuối (mg/dL) | GL TB | Vi phạm cứng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Full (cá nhân hóa + bandit + S5) | 89,2% | 89,5% | 10,6% | 0,747 | 0,752 | 15,0 → 12,7 | 16,0 | 0 |
| B-Rule (luật cố định) | 89,9% | 89,8% | 9,5% | 0,749 | 0,751 | 16,9 → 17,2 | 11,0 | 0 |
| B-Pop (mô hình chung) | 83,8% | 83,5% | 16,2% | 0,715 | 0,718 | 19,6 → 18,8 | 17,2 | 0 |
| B-NoSafe (tắt S5 trong mô phỏng) | 88,8% | 88,0% | 11,1% | 0,744 | 0,750 | 15,0 → 12,8 | 16,4 | 0 |

**Diễn giải đúng:** Full có MAE dự báo cuối kỳ thấp hơn B-Rule 4,5 mg/dL, nhưng **B-Rule cao hơn Full** 0,7 điểm phần trăm ở chỉ số trong ngưỡng và 0,002 ở hài lòng trung bình. B-Pop kém Full 5,4 điểm phần trăm ở tỷ lệ trong ngưỡng và 0,032 điểm hài lòng. B-NoSafe chỉ vô hiệu hóa S5; S3/S4 vẫn hoạt động, nên cột vi phạm cứng bằng 0 không chứng minh S5 thừa. GL thấp hơn ở B-Rule theo chính sách chọn mâm GL thấp. Không có khoảng tin cậy/kiểm định ý nghĩa thống kê được lưu nên không kết luận khác biệt có ý nghĩa.

Các chỉ số là kết quả của **người dùng ảo** theo giả định mô phỏng. Chúng không đo hiệu quả trên bệnh nhân, không phải Accuracy/Precision/Recall/F1 của phân loại nguy cơ, và không đánh giá độ đúng của lời khuyên y khoa.

## 3. Kiểm thử phần mềm và demo hiện tại

Ngày 05/11/2026: `.venv\Scripts\python.exe -m pytest tests -q` cho **32 passed, 1 StarletteDeprecationWarning** trong 2,90 giây. Server Uvicorn/FastAPI chạy với `DB_PATH=docs/verification_demo.db`, `LLM_PROVIDER=none`; health check `ok`, 62 thực phẩm, 85 nút/153 cạnh KG, 11 tài liệu/35 chunk. Demo từ trình duyệt: tạo người dùng/hồ sơ tạm, nhập Gpre 130 mg/dL, yêu cầu gợi ý bữa trưa; API trả 2 lựa chọn, 3 evidence chunk, 12 audit event, `narrative_source=template`. Ảnh: [trang chủ](demo_home.jpeg), [báo cáo](demo_recommendation.jpeg).

Một Gpost được hiển thị khoảng 153,4 mg/dL chỉ là **đầu ra dự báo cho ví dụ** với 0 bữa cá nhân trước đó, không phải đo thực hay kết quả kiểm định. Không gọi LLM bên ngoài, không kết nối CGM thực. Bộ test không thay thế đánh giá lâm sàng hoặc kiểm tra toàn bộ các tình huống ngoại lệ.

## 4. Lệnh tái lập phần kiểm thử

```powershell
cd 'C:\Documents\PTIT\PTHTTM\Dietary Recommendation Agent'
& '.\.venv\Scripts\python.exe' -m pytest tests -q
$env:LLM_PROVIDER = 'none'
$env:DB_PATH = 'docs/verification_demo.db'
& '.\.venv\Scripts\python.exe' run_server.py
```

Mở `http://127.0.0.1:8000/` để xem frontend; `http://127.0.0.1:8000/api/health` để kiểm tra. File `verification_demo.db` chỉ là dữ liệu giả của lượt kiểm chứng; cấu hình mặc định tiếp tục dùng `dietary_agent.db` khi không đặt `DB_PATH`.
