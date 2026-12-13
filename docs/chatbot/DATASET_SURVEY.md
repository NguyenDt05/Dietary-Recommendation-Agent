# Khảo sát dữ liệu công khai cho chatbot

Kiểm tra ngày 17/12/2026. Đã tải và đọc dữ liệu của bốn nguồn. Với ViWOZ, đã tải bài báo nhưng chưa tìm được bản phát hành dữ liệu từ tác giả. Các phép đếm bên dưới dùng tệp tải vào thư mục tạm, tách lượt người dùng khỏi lượt trợ lý và ghi rõ những số liệu chỉ có trong bài báo.

| Nguồn | Ngôn ngữ dùng | Số liệu kiểm đếm hoặc công bố | Hội thoại | Vai trò đề xuất |
| --- | --- | --- | --- | --- |
| Google Taskmaster-2 | Tiếng Anh | Food ordering có 13.953 lượt, gồm 6.576 lượt USER. Restaurant search có 66.205 lượt, gồm 29.474 lượt USER | 1.050 và 3.276 tương ứng. README công bố 17.289 cho 7 miền | Nguồn chính cho lượt tiếp nối và DST |
| Amazon FoodOrdering | Tiếng Anh | 962 mẫu do người tạo và 29.982 mẫu tổng hợp từ bản tải | 0 chuỗi hội thoại, mỗi dòng là một phát ngôn | Tham chiếu cây ngữ nghĩa và phạm vi của số lượng, kích thước, thành phần |
| VN-SLU | Tiếng Việt | 17.321 câu văn bản, gồm 13.501 train, 1.419 dev và 2.401 test | 0 chuỗi hội thoại trong ba tệp văn bản | Nguồn bổ sung có điều kiện về giấy phép |
| MASSIVE v1.1 | `vi-VN` | 16.521 câu, gồm 11.514 train, 2.033 dev và 2.974 test | 0 chuỗi hội thoại, mỗi dòng là một lệnh | Nguồn chính cho chào hỏi và ngoài phạm vi |
| ViWOZ | Tiếng Việt | 60.946 lượt có nhãn theo bài báo | 5.000 theo bài báo | Tham chiếu thiết kế DST |

## Google Taskmaster-2

- **Nguồn gốc và giấy phép** — Google LLC, Bill Byrne và cộng sự. Hội thoại hai người thu theo Wizard-of-Oz, với lời USER được chép lại và lời ASSISTANT phát bằng TTS. CC BY 4.0 theo README của TM-2. [README tại revision đã thử](https://github.com/google-research-datasets/Taskmaster/blob/d92cb6af3005f1dc09c39e75e7daf4a04905e00b/TM-2-2020/README.md)
- **Tải và schema** — Tải được hai mảng JSON và hai ontology từ GitHub Raw tại revision `d92cb6af3005f1dc09c39e75e7daf4a04905e00b`. Mỗi hội thoại có `conversation_id`, `instruction_id`, `utterances[]`. Mỗi lượt có `index`, `speaker`, `text` và có thể có `segments[]`. Segment giữ offset, văn bản và `annotations[].name`. [Food ordering JSON](https://raw.githubusercontent.com/google-research-datasets/Taskmaster/d92cb6af3005f1dc09c39e75e7daf4a04905e00b/TM-2-2020/data/food-ordering.json) · [Restaurant search JSON](https://raw.githubusercontent.com/google-research-datasets/Taskmaster/d92cb6af3005f1dc09c39e75e7daf4a04905e00b/TM-2-2020/data/restaurant-search.json)
- **Intent và slot** — Miền food ordering có tiền tố `food_order` với 16 loại annotation trong ontology, gồm `name.item`, `other_description.item`, `num.people`, `type.food`, `type.meal` và thông tin nhận đơn. Restaurant search có nhóm `restaurant` và `restaurant_reservation`, gồm `menu_item`, `type.food`, khu vực, giá và số khách. Không có intent thao tác ở cấp lượt hoặc nhãn chuẩn cho thay đổi gram. `num.people` đếm người. Kích thước và topping có thể nằm trong câu hoặc mô tả món. Annotation từ nhiều người có thể lặp cùng span. [Ontology food ordering](https://github.com/google-research-datasets/Taskmaster/blob/d92cb6af3005f1dc09c39e75e7daf4a04905e00b/TM-2-2020/ontology/food-ordering.json) · [Ontology restaurant search](https://github.com/google-research-datasets/Taskmaster/blob/d92cb6af3005f1dc09c39e75e7daf4a04905e00b/TM-2-2020/ontology/restaurant-search.json)
- **Độ phù hợp và chi phí** — Cao cho cấu trúc hội thoại tiếp nối. Có 1.931 lượt USER gắn `food_order.name.item` thuộc 1.032 hội thoại. Bộ lọc thăm dò ở cuối tài liệu thu được **383 lượt trong 294 hội thoại**, với 195 chuỗi văn bản khác nhau sau NFC, casefold và gộp khoảng trắng. Cần đọc ngữ cảnh, bỏ chi tiết mua hàng, dịch, thay món và dựng lại trạng thái. Restaurant search có 111 lượt USER mang nhãn `restaurant.menu_item`, chủ yếu thuộc tác vụ tìm nhà hàng nên ngân sách v1 là 0 từ nhánh này.

## Amazon FoodOrdering

- **Nguồn gốc và giấy phép** — Amazon Science, Rubino và cộng sự, công bố cùng Cross-TOP năm 2022. Đơn thực đơn được thu qua Mechanical Turk và gán cây ngữ nghĩa. Subset pizza đến từ bộ PIZZA. Cả kho FoodOrdering và bộ PIZZA ghi CC BY-NC 4.0. [Cross-TOP](https://aclanthology.org/2022.deeplo-1.6/) · [Giấy phép FoodOrdering](https://github.com/amazon-science/food-ordering-semantic-parsing-dataset/blob/82df0797d254637a06153aae13470ac14a88bf77/LICENSE) · [Bộ PIZZA](https://github.com/amazon-science/pizza-semantic-parsing-dataset)
- **Tải và schema** — Đọc được 8 tệp dữ liệu tại revision `82df0797d254637a06153aae13470ac14a88bf77`. Tệp có đuôi `.json` nhưng là JSON Lines. Dev gồm `SRC`, `EXR`. Train gồm `SRC`, `TOPALIAS`. `schema.json` và thư mục alias mô tả grammar, constructor và giá trị. Một dòng có thể chứa nhiều cây order. [README và cấu trúc tệp](https://github.com/amazon-science/food-ordering-semantic-parsing-dataset/blob/82df0797d254637a06153aae13470ac14a88bf77/README.md)

| Miền | Dev người tạo, đếm tệp | Train tổng hợp upstream, đếm tệp | Intent / slot / giá trị, theo README |
| --- | ---: | ---: | --- |
| Burger | 161 | 0 | 3 / 9 / 44 |
| Burrito | 191 | 9.982 | 7 / 12 / 34 |
| Coffee | 101 | 0 | 1 / 10 / 43 |
| Pizza | 348 | 10.000 | 2 / 11 / 166 |
| Sub | 161 | 10.000 | 3 / 8 / 62 |
| **Tổng mẫu** | **962** | **29.982** | |

README ghi 162 dòng dev của sub. Tệp tại revision đã thử có 161 dòng JSON hợp lệ, nên tổng kiểm đếm là 962 so với 963 theo README.

- **Intent và slot** — Ví dụ `MAIN_DISH_ORDER`, `SIDE_ORDER`, `DRINK_ORDER`, `BURRITO_ORDER`, `SANDWICH_ORDER`, `PIZZAORDER`. Slot gồm `NUMBER`, `SIZE`, `TOPPING`, `MAIN_FILLING`, `RICE_FILLING`, `DRINK_TYPE`. Cây lồng `NOT`, `COMPLEX`, `QUANTITY` thể hiện phạm vi bổ nghĩa hoặc phủ định. `NUMBER` thường đếm số phần hoặc số đơn vị order.
- **Độ phù hợp và chi phí** — Cao cho tham chiếu parser, thấp cho DST. Trong dev có **240/962** dòng EXR chứa `NOT` hoặc `QUANTITY` (7 burger, 13 burrito, 6 coffee, 206 pizza, 8 sub). Có thể khảo sát nhóm này như tập ứng viên cho phân tích slot nếu mở thí nghiệm phi thương mại riêng. Cần parse cây, dịch, bỏ thực đơn không tương thích và gán lại hành động theo ngữ cảnh. “Không hành” khi gọi món không tự chứng minh người dùng muốn xóa một món đang có trong mâm. Ngân sách v1 là **0 mẫu** từ nguồn này.

## VN-SLU

- **Nguồn gốc** — Tuyen Tran và cộng sự, Đại học Bách khoa Hà Nội và Naver, Interspeech 2024. 17.321 phát ngôn từ 240 người nói qua quy trình thu và kiểm tra nhãn theo kịch bản SmartHome và VirtualAssistant. Bài báo mô tả 28 intent và 57 giá trị entity trong thiết kế. [Bài báo VN-SLU](https://www.isca-archive.org/interspeech_2024/tran24b_interspeech.html)
- **Tải và giấy phép** — Ba file JSONL từ Drive hiện hành đều trả HTTP 200 và parse được, với 17.321 ID phân biệt. Chỉ tải file văn bản cho tác vụ này. Bản lưu Zenodo v0.0.1 ghi CC BY 4.0 cho bản ghi loại Software. Tag GitHub được bản ghi dẫn chiếu chỉ chứa README và trỏ đến thư mục Drive cũ, trả HTTP 404 trong lần thử. README hiện hành và bài báo chưa nêu giấy phép cho ba JSONL trong thư mục mới. Cần xác nhận phạm vi giấy phép đối với các tệp này trước khi đưa chúng vào bộ huấn luyện hoặc phân phối dẫn xuất. [Kho nguồn](https://github.com/tuyen-tran1/VN-SLU) · [Thư mục tải](https://drive.google.com/drive/folders/1BDKK8vg-tByTY2EUWi6aYDjqG1NIFG8H?usp=sharing) · [Bản lưu Zenodo](https://zenodo.org/records/12734274) · [Tag GitHub v0.0.1](https://github.com/tuyen-tran1/VN-SLU/tree/v0.0.1)
- **Schema và nhãn** — `id`, `sentence`, `intent`, `sentence_annotation`, `entities[]` với `type` và `filler`, cùng `file` trỏ đến WAV. Có 28 nhãn intent và 58 chuỗi `entities[].type` phân biệt trong bản tải, tính nguyên dạng cả biến thể và lỗi gõ. Con số sau đo tên trường thực tế theo dòng, khác với số giá trị entity mô tả trong bài. Các nhãn gần miền nhất là `đặt đồ ăn` (352/105/130) và `tra công thức nấu ăn` (371/110/161), theo thứ tự train/dev/test. Slot phù hợp để khảo sát gồm `dish_name`, `meal`, `ingredient`, `number_of_serving` và `number_of_servings`. Tệp văn bản không có `conversation_id` hoặc trạng thái xuyên lượt.
- **Độ phù hợp và chi phí** — **1.229** ứng viên theo hai nhãn, trong đó **587** câu đặt đồ ăn và **642** câu tra công thức. Có lợi thế về tiếng Việt tự nhiên. Cần chuẩn hóa tên slot và cách đánh dấu span, bỏ địa chỉ hoặc thông tin đặt hàng, phân biệt đặt đồ ăn với thêm món vào mâm, và xác minh món cùng đơn vị theo catalog. Số được chọn v1 là **0** trong khi điều khoản sử dụng chưa rõ.

## MASSIVE

- **Nguồn gốc và giấy phép** — Amazon Alexa AI, FitzGerald và cộng sự, bản địa hóa văn bản SLURP bằng người dịch. Giấy phép CC BY 4.0, giữ ghi công MASSIVE và SLURP theo NOTICE. Tập `vi-VN` là tiếng Việt do nhà phát hành bản địa hóa. [Bài báo MASSIVE](https://aclanthology.org/2023.acl-long.235/) · [NOTICE](https://github.com/alexa/massive/blob/main/NOTICE.md)
- **Tải và schema** — API Parquet của tập HF trả HTTP 501 trong lần thử. Tải được archive v1.1 chính thức từ S3, đọc trực tiếp thành viên `1.1/data/vi-VN.jsonl`, 16.521 ID phân biệt. Schema thực tế có `id`, `locale`, `partition`, `scenario`, `intent`, `utt`, `annot_utt`, `worker_id`, `slot_method`, `judgments`. Slot được đánh dấu trong `annot_utt` dạng `[type : value]`. Dùng `partition` từ JSONL thay cho suy luận từ tên tệp. [Dataset card](https://huggingface.co/datasets/AmazonScience/massive) · [Archive v1.1 đã tải](https://amazon-massive-nlu-dataset.s3.amazonaws.com/amazon-massive-dataset-1.1.tar.gz)
- **Intent và slot** — Bản `vi-VN` có 18 scenario, 60 intent và 55 tên slot phân biệt. Nhóm `takeaway_order` có 177 câu, `takeaway_query` có 181 câu. Slot liên quan gồm `food_type`, `order_type`, `business_name`, `meal_type`, `time` và ít mẫu `ingredient`. Giữ `general_greet` và bốn intent ngoài miền `alarm_query`, `alarm_remove`, `alarm_set`, `weather_query` làm ứng viên v1.
- **Độ phù hợp và chi phí** — **1.433** ứng viên theo năm nhãn nói trên, gồm 28 greeting và 1.405 ngoài miền. Trước review có 25 chuỗi greeting và 1.297 chuỗi ngoài miền phân biệt khi chuẩn hóa văn bản trong từng nhóm. Một số `general_greet` thực tế hỏi giờ, ngày hoặc báo thức, nên cần đọc câu. Nhóm takeaway có **358** ứng viên tham khảo, ưu tiên giữ làm câu đối chứng ranh giới đặt hàng và gợi ý bữa. Chi phí thấp cho năm nhãn đã chọn. Bản địa hóa lại hoặc chuyển trực tiếp takeaway thành nghiệp vụ sẽ tăng chi phí kiểm nhãn.

## ViWOZ

- **Nguồn gốc và số lượng** — Phi Nguyen Van và cộng sự, nhóm VNU-UET. Tiếng Việt, dịch và hậu biên tập từ MultiWOZ, bản địa hóa ontology. Phần đầu preprint nhắc MultiWOZ 2.1, còn phương pháp và mô tả lấy mẫu chỉ rõ MultiWOZ 2.3. Bảng 2 ghi 4.014/493/493 hội thoại và 48.944/5.936/6.066 lượt cho train/dev/test. [Preprint và Bảng 2](https://arxiv.org/pdf/2203.07742#page=3)
- **Schema, intent và slot theo mô tả** — Có utterance USER/SYSTEM, mục tiêu hội thoại, dialogue act, slot đã bản địa hóa và belief state. Bảng 1 mô tả tập huấn luyện có 7 miền, 25 slot và 4.510 giá trị. Bài báo ghi 75.852 thực thể được ánh xạ và 30.475 dialogue state. Nhà hàng có act kiểu `Restaurant-Name-Inform`, thực thể gắn với tìm hoặc đặt nhà hàng. Các miền khác có khách sạn, điểm tham quan và giao thông. Chưa xác minh tên khóa và định dạng lưu của bản phát hành.
- **Khả năng tải, giấy phép và phù hợp** — Đã tải PDF arXiv, rà preprint, bản Research Square, trang tác giả và tìm theo tên trên GitHub/Hugging Face. Chưa tìm được URL tải corpus chính thức hoặc giấy phép cấp cho tệp dữ liệu. Giấy phép CC BY 4.0 hiển thị trên bản thảo Research Square áp dụng cho văn bản công bố. Có giá trị tham chiếu cho cập nhật belief state, giữ nhóm hội thoại và đo DST. Cần bản phát hành và điều khoản để kiểm dữ liệu, ánh xạ slot nhà hàng và ước lượng chi phí chuyển đổi. **0 mẫu** vào kế hoạch v1. [Bản Research Square](https://doi.org/10.21203/rs.3.rs-2711150/v1) · [Trang công bố của đồng tác giả](https://nmd2k.github.io/publications/)

## Dấu vết thử tải và phép đếm

| Tệp đã kiểm | Kích thước byte | SHA-256 |
| --- | ---: | --- |
| Taskmaster `food-ordering.json` | 5.376.675 | `0a042e566a816a5d0abebe6f7e8cfd6abaa89729ffc42f433d327df7342b12f8` |
| Taskmaster `restaurant-search.json` | 21.472.680 | `fb9735f89e7ebc7c877f976da4c30391af6a6277991b597c0755564657ff8f47` |
| Amazon FoodOrdering `data/sub/dev.json` | 41.817 | `94a4f2d54b47e497f2676a6f9302b4def0d2f385cf4db659ca8c290bf33989db` |
| VN-SLU `train.jsonl`, Drive ID `1XHQPddYzcNa8iSsoRI4AdWnCYe5jPbjP` | 5.168.518 | `5be44a8b85867ac5cbee7fd1b3dadfacb2da70d99b348a2060137fb3bd7576d9` |
| VN-SLU `dev.jsonl`, Drive ID `1nsr7S050mMZvIk5ZL1K41IQh0fdzHyC7` | 604.017 | `0ca254e970cead1cba81e48c80882bd11f9e599982ed57296546edf8ad2097ea` |
| VN-SLU `test.jsonl`, Drive ID `1SU0j995v8Ue_0BRYSac3wMdryctlSrU-` | 1.084.071 | `920b1a31acebe04668153a74ea43d19f02c01c45141f4971ffc2b8fd5292b36c` |
| Archive MASSIVE v1.1 | 40.251.390 | `4cba5faa11c71437928e17cb1b9b3d8b8e727e7ea363a3a9a8045e19c0491577` |

Bộ lọc Taskmaster thăm dò chỉ đếm lượt USER sau khi đã gặp `food_order.name.item` ở bất kỳ lượt trước đó trong cùng hội thoại. Chuẩn hóa NFC, casefold, gộp khoảng trắng rồi chọn mẫu regex đầu tiên khớp trong bảng. Cột nhãn chỉ mô tả dấu hiệu tìm kiếm. Cần đối chiếu trạng thái mâm, phủ định và đối tượng trước khi gán nhãn nghiệp vụ.

| Thứ tự | Dấu hiệu | Regex Python | Lượt |
| ---: | --- | --- | ---: |
| 1 | Thay | <code>\b(?:instead\|swap\|substitut\w*\|replace)\b</code> | 3 |
| 2 | Bỏ | <code>\b(?:remove\|leave off\|take off\|hold the\|without)\b</code> | 4 |
| 3 | Tăng | <code>\b(?:larger\|bigger\|increase\|make it large)\b</code> | 2 |
| 4 | Giảm | <code>\b(?:smaller\|decrease\|reduce\|make it small)\b</code> | 0 |
| 5 | Đổi | <code>\b(?:change (?:it\|that\|the size) to\|make (?:it\|that) (?:a )?medium)\b</code> | 2 |
| 6 | Thêm | <code>\b(?:add\|also get\|also have\|in addition)\b</code> | 142 |
| 7 | So sánh | <code>\b(?:compare\|difference between\|which (?:one )?is better)\b</code> | 0 |
| 8 | Xác nhận | <code>^(?:yes[, ]+)?(?:that(?:'s\| is) (?:right\|correct\|all)\|(?:yes[, ]+)?(?:go ahead\|confirm))(?:[.! ]\|$)</code> | 230 |

Xem [quyết định chọn nguồn](DATASET_SELECTION.md), [ánh xạ nghiệp vụ](DATASET_MAPPING.md) và [quy trình tiền xử lý](DATA_PREPROCESSING_PLAN.md).
