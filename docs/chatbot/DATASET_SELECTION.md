# Chọn nguồn và dự trù số mẫu

Chọn **Taskmaster-2 food ordering** để lấy cấu trúc hội thoại và thao tác trên món. Chọn **MASSIVE v1.1 `vi-VN`** cho lời chào và mẫu ngoài phạm vi. Hai nguồn đã tải và kiểm đếm được, cùng dùng CC BY 4.0. Ghi công tác giả, nguồn, giấy phép và phần sửa đổi trong manifest của dữ liệu dẫn xuất. [Taskmaster-2](https://github.com/google-research-datasets/Taskmaster/blob/d92cb6af3005f1dc09c39e75e7daf4a04905e00b/TM-2-2020/README.md) · [MASSIVE NOTICE](https://github.com/alexa/massive/blob/main/NOTICE.md)

| Nguồn | Ứng viên đo được | Mẫu công khai kỳ vọng qua duyệt, mọi split | Quyết định và lý do |
| --- | ---: | ---: | --- |
| Taskmaster-2 food ordering | 383 lượt thuộc 294 hội thoại | 100–180 | Dịch sang tiếng Việt và chuyển sang trạng thái mâm. Duyệt ngữ cảnh, ưu tiên thêm món, sửa món và xác nhận. Một lượt nguồn sinh tối đa một mẫu nghiệp vụ chính khi lập dự toán. |
| Taskmaster-2 restaurant search | 111 lượt USER có `restaurant.menu_item` | 0 | Giữ làm tham chiếu. So sánh nhà hàng hoặc menu theo giá và vị trí khác mục đích so sánh dinh dưỡng món. |
| MASSIVE `vi-VN` | 1.433 lượt có nhãn ưu tiên | 240–360 | Giữ khoảng 12–20 lời chào sau review và cân bằng phần còn lại làm mẫu ngoài phạm vi. Danh sách 358 câu takeaway được thống kê riêng và chưa tính vào ngân sách. |
| Amazon FoodOrdering | 240 dòng dev người tạo có `NOT` hoặc `QUANTITY` | 0 | Dùng làm tham chiếu phân tích cây. Giấy phép phi thương mại và mức độ phải sửa ngữ cảnh cao. Train tổng hợp upstream nằm ngoài ngân sách v1. |
| VN-SLU | 1.229 câu thuộc hai intent gần miền | 0 | Có thể mở lại khi đã xác minh điều khoản cho dữ liệu và dẫn xuất. Ưu tiên 587 câu `đặt đồ ăn` để khảo sát slot và câu ngoài phạm vi. |
| ViWOZ | Chưa đếm được trên dữ liệu tải về | 0 | Dùng mô tả bài báo để thiết kế DST. Mở lại khi có bản phát hành và điều khoản dữ liệu từ tác giả. |
| **Hai nguồn chọn cho v1** | **1.816 lượt gốc qua bộ lọc sơ bộ** | **340–540 mẫu công khai dẫn xuất** | Đây là dự trù cho toàn bộ split. Số mẫu duyệt cuối và số mẫu train sẽ có sau tiền xử lý. |

Các khoảng là ngân sách thí điểm. Để kiểm tra mức thu hồi, duyệt hết nhóm Taskmaster hiếm và lấy mẫu theo nhóm dấu hiệu cho nhóm lớn. Kiểm cả lượt trước, đối tượng và hành động đối với mâm. Với MASSIVE, duyệt hết lời chào, phân tầng theo nhãn nguồn và split cho các mẫu ngoài phạm vi. Giữ đa dạng cách nói và hạn chế một khuôn câu chi phối. Chi tiết phép đếm có ở [khảo sát nguồn](DATASET_SURVEY.md).

## Dữ liệu đặc thù cần bổ sung

Các khoảng dưới đây tính **lượt USER gốc tổng hợp dự kiến cho phát triển**, trước biến thể có dấu/không dấu. Lập ngân sách riêng cho kiểm thử cuối. Sau khi duyệt nguồn công khai, dùng số cụm ngữ nghĩa hợp lệ và độ phủ slot/trạng thái để quyết định có cần sinh thêm. Khi nguồn công khai đã phủ trường hợp yêu cầu, ngân sách bổ sung của trường hợp đó bằng 0.

| Intent | Lượt bổ sung dự trù | Khoảng trống cần lấp |
| --- | ---: | --- |
| `MEAL_RECOMMENDATION` | 35–55 | Bữa chính/phụ, sở thích, ràng buộc món và bối cảnh cần hỏi lại |
| `FOOD_SUBSTITUTION` | 30–45 | Đổi đúng dòng món đang có, cùng vai trò mâm, tham chiếu “món đó” |
| `FOOD_ADDITION` | 0–15 | Ưu tiên Taskmaster, chỉ lấp ngữ cảnh nhiều món hoặc nhập nhằng |
| `FOOD_REMOVAL` | 25–40 | Xóa khỏi mâm hiện tại, phủ định phạm vi và tên món trùng |
| `PORTION_INCREASE` | 25–40 | Tăng theo mức rời rạc, tăng đến mốc tuyệt đối, chạm mức cao nhất |
| `PORTION_DECREASE` | 30–45 | Giảm tương đối hoặc theo mức, không còn mức nhỏ hơn |
| `PORTION_CHANGE` | 25–40 | Đặt trực tiếp mức gram, đơn vị theo món, yêu cầu mơ hồ |
| `FOOD_COMPARISON` | 30–45 | Hai món catalog, tiêu chí và cùng cơ sở khối lượng |
| `EXPLAIN_RECOMMENDATION` | 35–50 | Giải thích mâm đã gợi ý theo report, lựa chọn và nguồn chứng cứ |
| `GLUCOSE_PREDICTION` | 40–60 | Nhận diện yêu cầu dự báo, hiện trạng bữa, dữ liệu ngữ cảnh và ca thiếu slot |
| `NUTRITION_QUERY` | 35–50 | Hỏi thuộc tính món/mâm, đơn vị và trường hợp nguồn GI chưa xác minh |
| `CONFIRM_MEAL` | 0–20 | Ưu tiên Taskmaster. Bổ sung ca xác nhận đúng phiên bản mâm và xác nhận mơ hồ |
| `HEALTH_KNOWLEDGE` | 35–50 | Hỏi kiến thức chung về ăn uống/đái tháo đường và ranh giới với dự báo cá nhân |
| `GREETING` | 0 | MASSIVE đủ để khởi tạo, ưu tiên duyệt và giữ các lời chào thực |
| `OUT_OF_SCOPE` | 0 | Ưu tiên mẫu công khai. Kiểm thử riêng các câu gần miền như đặt giao hàng |
| **Tổng dự trù** | **345–555** | **Tối đa theo ngân sách từng intent, điều chỉnh giảm sau pilot** |

Chỉ sinh câu yêu cầu và trạng thái thao tác với món/khẩu phần thật trong catalog. Đối với dự báo và kiến thức sức khỏe, nhãn mô tả intent, slot và kết quả định tuyến. Không sinh giá trị đường huyết, khuyến nghị điều trị, trích dẫn hoặc kết quả huấn luyện. Tất cả trạng thái bữa do dự án dựng phải được đánh dấu rõ.

## Cách ghi nhận loại dữ liệu

| Loại | Khi nào tính | Số lượng ở giai đoạn khảo sát |
| --- | --- | ---: |
| Gốc công khai | Dòng giữ nguyên theo tệp tải hoặc lượt nguyên bản của hội thoại | 1.816 ứng viên trong hai nguồn chọn |
| Dịch trong dự án | Lượt Taskmaster được dịch mà vẫn giữ nghĩa và thông tin nguồn | 0 đã tạo. Dự trù tối đa 100–180 đầu ra được duyệt cùng luồng chuyển đổi Taskmaster |
| Chuyển đổi từ nguồn | Đổi nhãn, slot, thực thể hoặc dựng ánh xạ trạng thái từ lượt có nguồn. MASSIVE cũng chuyển nhãn dù giữ tiếng Việt gốc của bản phát hành | 0 đã tạo. Dự trù 340–540 đầu ra duy nhất, đã bao gồm nhánh Taskmaster được dịch |
| Tổng hợp upstream | Mẫu tổng hợp do bên phát hành cung cấp | 29.982 đã kiểm đếm trong Amazon, 0 chọn |
| Tổng hợp trong dự án | Câu/kịch bản mới do dự án dựng cho khoảng trống nghiệp vụ | 0 đã tạo. Dự trù 345–555 lượt cho phát triển |
| Biến thể chữ viết | Bản có dấu hoặc không dấu của cùng một mẫu | 0 đã tạo. Báo cáo theo mẫu cha và số bản bổ sung |

Dịch và chuyển đổi là hai bước có thể cùng áp dụng cho một mẫu. Chỉ cộng các `sample_id` duy nhất khi báo cáo tổng. Chuẩn bị riêng **60–90 hội thoại kiểm thử cuối** với kịch bản và cụm ngữ nghĩa độc lập, dùng đánh giá một lần sau khi đóng băng mô hình. Số hội thoại này nằm ngoài dự trù 345–555 lượt phát triển.

Xem [ánh xạ nhãn](DATASET_MAPPING.md), [quy tắc chia tập](DATA_PREPROCESSING_PLAN.md) và [thiết kế thí nghiệm](TRAINING_PLAN.md).
