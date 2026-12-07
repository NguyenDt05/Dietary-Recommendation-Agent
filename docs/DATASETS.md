# Nguồn dữ liệu nghiên cứu

## CGMacros v1.0.0

| Thuộc tính | Thông tin |
| --- | --- |
| Nguồn chính | [PhysioNet: CGMacros v1.0.0](https://physionet.org/content/cgmacros/1.0.0/) |
| DOI phiên bản | [10.13026/3z8q-x658](https://doi.org/10.13026/3z8q-x658) |
| Công bố | 28-01-2025; cố định phiên bản 1.0.0 |
| Quyền truy cập | Open access; PhysioNet cho phép mọi người tải theo điều kiện giấy phép |
| Giấy phép dữ liệu | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/): ghi công, phi thương mại, chia sẻ tương tự khi phân phối bản phái sinh |
| Kích thước | 627,9 MB chưa nén theo trang PhysioNet; ZIP chính khoảng 626,7 MB |
| Nơi lưu | `backend/data/datasets/cgmacros/raw/` |
| Manifest | `backend/data/datasets/manifest.json` ghi URL và SHA-256 chính thức |

Theo [mô tả của PhysioNet](https://physionet.org/content/cgmacros/1.0.0/), bộ dữ liệu có 45 người tham gia (15 không mắc đái tháo đường, 16 tiền đái tháo đường, 14 đái tháo đường típ 2), ghi nhận khoảng 10 ngày mỗi người. Đã kiểm tra ZIP thực tế: có thư mục gốc `CGMacros/`, 45 thư mục `CGMacros-###/` (mỗi thư mục có CSV cùng tên và `photos/`), cùng ba CSV gốc `bio.csv`, `gut_health_test.csv`, **`microbes.csv`**. Mô tả cấu trúc trên PhysioNet có chỗ ghi `microbs.csv`; tên trong ZIP là `microbes.csv`. Mỗi CSV theo người tham gia có chuỗi glucose từ hai CGM, tín hiệu hoạt động, thời điểm bữa ăn, năng lượng và carbohydrate/protein/chất béo/chất xơ. Các tệp `DataDictionary*.csv` và `DataDictionary.pdf` ở ngoài ZIP giải thích các trường dữ liệu. Dữ liệu glucose trong CSV đã được nội suy về khoảng một phút; ngày tháng và ảnh đã được dịch thời gian theo mô tả nguồn. Vẫn cần quản lý dữ liệu như thông tin sức khỏe nhạy cảm.

Mục đích ở dự án này: làm nguồn dữ liệu thật cho nghiên cứu dự báo phản ứng glucose sau bữa ăn và đánh giá mô hình Deep Learning PyTorch trong phase sau của [kế hoạch nâng cấp](UPGRADE_PLAN.md). Trước khi huấn luyện phải xác định biến đích, chia tập theo người tham gia/thời gian, kiểm tra rò rỉ do nội suy và đánh giá độc lập so với Bayesian M0. Dữ liệu không chứng minh tính phù hợp lâm sàng của hệ thống.

## Pipeline dự báo glucose sau ăn 120 phút

Chạy từ gốc dự án, với môi trường Python đã cài các dependency của dự án:

```powershell
.\.venv\Scripts\python.exe backend/app/deep_learning/preprocess.py
.\.venv\Scripts\python.exe -m pytest tests/test_cgmacros_preprocess.py -q
```

`backend/app/deep_learning/preprocess.py` đọc trực tiếp ZIP gốc và ghi `train.csv`, `validation.csv`, `test.csv`, `metadata.json` vào `backend/data/datasets/cgmacros/processed/glucose_120m/` (thư mục được Git bỏ qua). Có thể chỉ định `--archive`, `--output`, `--seed`. Bước này **không huấn luyện mô hình** và không thay đổi Bayesian M0 hay API.

Kiểm tra schema thực tế trên 45 CSV người tham gia: mỗi file có `Timestamp`, `Libre GL`, `Dexcom GL`, `Meal Type`, `Calories`, `Carbs`, `Protein`, `Fat`, `Fiber`; tên cột `Amount Consumed` đôi khi có dấu cách cuối. Một số file có `METs`, số khác có `Intensity`, `Steps` hoặc `RecordIndex`. `Meal Type` khác chữ hoa/thường và có `Snack`, `Snacks`, `snack 1`. Pipeline chuẩn hóa tên cột và nhãn bữa ăn; không dùng các cột hoạt động thiếu nhất quán. ZIP có 687.580 dòng thời gian và 1.706 dòng có bữa ăn.

**Định nghĩa mẫu:** dùng riêng `Libre GL` để không trộn thang đo của hai cảm biến. Glucose trước ăn là giá trị gần nhất trong 5 phút trước hoặc tại mốc **15 phút trước bữa ăn**. Mốc lùi 15 phút nhằm giảm nguy cơ giá trị nội suy ở ngay lúc ăn phụ thuộc vào lần đo sau ăn. Target `target_glucose_120m_mg_dl` là `Libre GL` gần nhất trong ±5 phút quanh thời điểm bắt đầu bữa ăn +120 phút, đơn vị mg/dL. Không lấy CGM sau bữa ăn làm feature. Loại cả hai bữa nếu chúng cách nhau dưới 120 phút; các bữa trùng chính xác 120 phút được giữ.

**Feature:** `glucose_pre_mg_dl`, `calories_kcal`, `carbs_g`, `protein_g`, `fat_g`, `fiber_g`; cờ thiếu cho từng trường năng lượng/chất dinh dưỡng; one-hot `meal_breakfast`, `meal_lunch`, `meal_dinner`, `meal_snack`. Những giá trị này cần có tại lúc nhập bữa ăn để dự báo. Không dùng `Amount Consumed`, ảnh, hoạt động sau ăn, glucose sau ăn, hay kết quả xét nghiệm cá nhân trong feature. Các cột số được điền thiếu bằng median từ train rồi chuẩn hóa bằng mean và độ lệch chuẩn **chỉ fit trên train**; các cờ thiếu và one-hot giữ 0/1. Target giữ nguyên mg/dL. Glucose thiếu/ngoài 40–400 mg/dL hoặc không khớp cửa sổ thời gian bị loại; chất dinh dưỡng không thể phân tích hoặc ngoài giới hạn nghiên cứu (Calories 0–3000 kcal, Carbs/Protein/Fat 0–500 g, Fiber 0–100 g) bị loại. Chất dinh dưỡng trống được điền thiếu sau khi chia tập.

Chia tập theo **người tham gia** với seed 42, khoảng 70/15/15 người, không chia theo từng bữa. Kết quả chạy trên ZIP hiện có:

| Tập | Người tham gia | Mẫu |
| --- | ---: | ---: |
| Train | 31 | 882 |
| Validation | 6 | 171 |
| Test | 8 | 194 |

Giữ 1.247/1.706 bữa; loại 459 bữa: 435 chồng lấn dưới 120 phút, 16 chất dinh dưỡng ngoài giới hạn, 7 thiếu/không hợp lệ glucose +120 phút, 1 thiếu/không hợp lệ glucose trước ăn. Metadata ghi đầy đủ feature, target, người tham gia từng tập, tham số điền thiếu/chuẩn hóa và lý do loại. Test kiểm tra chia tập không trùng người, tham số chỉ lấy từ train, target không xuất hiện trong feature, dữ liệu sau bữa không làm glucose trước ăn và quy tắc loại bữa chồng lấn.

**Giới hạn:** CGM trong ZIP đã được nguồn nội suy về từng phút; không có cờ chỉ điểm đo gốc, nên không thể loại trừ hoàn toàn rò rỉ qua đoạn nội suy dài. Giá trị dinh dưỡng là ước lượng tại thời điểm ghi bữa, phụ thuộc chất lượng nhập liệu. Dữ liệu và pipeline chỉ phục vụ nghiên cứu, chưa được kiểm chứng lâm sàng.

## Bài báo đi kèm

[Das và cộng sự, *CGMacros: a pilot scientific dataset for personalized nutrition and diet monitoring*, Scientific Data 12, 1557 (2025)](https://www.nature.com/articles/s41597-025-05851-7), DOI [10.1038/s41597-025-05851-7](https://doi.org/10.1038/s41597-025-05851-7). Bài báo xuất bản 25-09-2025, sau khi trang PhysioNet v1.0.0 được công bố, vì vậy trang PhysioNet vẫn ghi “under review”. Bài báo open access theo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); giấy phép này áp dụng cho bài báo, **không thay thế** giấy phép CC BY-NC-SA 4.0 của dữ liệu. PDF chính thức: `https://www.nature.com/articles/s41597-025-05851-7.pdf`; lưu cục bộ tại `backend/data/papers/cgmacros_scientific_data_2025.pdf` nếu tải thành công.

## Tải và kiểm tra

Chạy tại gốc dự án (Python 3.9+):

```powershell
python backend/download_cgmacros.py
python backend/download_cgmacros.py --verify-only
```

Script dùng URL phiên bản cố định trong manifest, xác minh SHA-256 do [PhysioNet công bố](https://physionet.org/files/cgmacros/1.0.0/SHA256SUMS.txt), bỏ qua tệp đã đúng checksum và tiếp tục tải từ tệp `.part` nếu máy chủ hỗ trợ HTTP Range. Tệp sai checksum không được đổi thành tệp hoàn chỉnh. ZIP được giữ nguyên, chưa giải nén hay biến đổi. PDF được kiểm tra chữ ký `%PDF-`, dấu kết thúc và SHA-256 của bản đã tải; checksum PDF trong manifest do dự án ghi nhận, **không phải** checksum do nhà xuất bản công bố. Có thể dùng `--skip-paper` để chỉ kiểm tra/tải dữ liệu.
Có thể dùng `--skip-archive` để tải/kiểm tra các tệp từ điển và giấy phép trước khi tải ZIP lớn.
Riêng `LICENSE.txt`, mirror S3 do PhysioNet chuyển hướng hiện trả tệp rỗng; script dùng endpoint `?inline=` của chính PhysioNet và vẫn kiểm SHA-256.

Nếu máy này không truy cập được nguồn, mở [trang tải chính thức](https://physionet.org/content/cgmacros/1.0.0/) bằng trình duyệt, tải `CGMacros_dateshifted365.zip`, `DataDictionary.pdf`, bốn tệp `DataDictionary_*.csv` và [LICENSE.txt qua endpoint inline](https://physionet.org/files/cgmacros/1.0.0/LICENSE.txt?inline=) vào `backend/data/datasets/cgmacros/raw/`; tải PDF từ [trang bài báo](https://www.nature.com/articles/s41597-025-05851-7) vào `backend/data/papers/` với đúng tên ở trên. Sau đó chạy `--verify-only`. Không đưa dữ liệu, ảnh, PDF hoặc bản trích xuất lên Git. Khi sử dụng, trích dẫn cả bản ghi PhysioNet v1.0.0 và bài báo.
