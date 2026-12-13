# Kế hoạch tiền xử lý dữ liệu

Đề xuất một CLI Python `scripts/chatbot_dataset.py` với các lệnh `download`, `inventory`, `prepare`, `validate`, `split`. CLI đọc manifest phiên bản và ruleset mapping. Tệp nguồn, bản dịch, manifest kết quả và split được ghi vào thư mục dữ liệu ngoài mã nguồn. Giai đoạn khảo sát chỉ thử tải và kiểm đếm, chưa triển khai CLI.

## Các bước và đầu ra

| Lệnh hoặc bước | Hành vi Python dự kiến | Đầu ra |
| --- | --- | --- |
| `download` | Đọc danh sách nguồn được phép từ manifest. Tải qua HTTPS bằng client có timeout, retry có giới hạn và tệp tạm. Kiểm mã HTTP, nhận diện HTML từ Drive, xác nhận kích thước và SHA-256 rồi đổi tên atomically. URL, revision, checksum, giấy phép và nguồn ghi công đều có trong manifest. | Tệp gốc bất biến, manifest tải, log lỗi theo nguồn |
| `inventory` | `json.load` cho mảng/đối tượng JSON, `json.loads` từng dòng cho JSONL cả khi đuôi là `.json`. `csv.DictReader` với dialect/encoding cấu hình cho CSV. `pyarrow.parquet.ParquetFile.iter_batches` nếu nguồn cung cấp Parquet. Dùng `tarfile.extractfile` chỉ cho thành viên MASSIVE `1.1/data/vi-VN.jsonl`. | Số dòng theo tệp, nhãn, split, vai người nói, số hội thoại, dòng lỗi và checksum |
| `prepare` — lọc | Taskmaster lọc miền, giữ lịch sử theo `conversation_id` và vai, chạy bộ lọc thăm dò rồi duyệt nghĩa câu. MASSIVE lọc locale và năm nhãn cho phép. Bỏ dòng rỗng, dữ liệu cá nhân nhận dạng được, lượt chỉ về giao hàng/thanh toán trong nhánh thao tác mâm và các record lỗi schema. | Danh sách ứng viên, lý do loại theo mã, ID nguồn ổn định |
| `prepare` — dịch và chuyển nhãn | Dịch lượt Taskmaster đã qua lọc cùng các lượt ngữ cảnh cần dùng. Thử mô hình EN→VI chạy cục bộ, chốt revision và giấy phép của checkpoint trước khi dùng. Dùng placeholder cho entity, lượng, đơn vị và kiểm số placeholder trước/sau. Kiểm phủ định, chiều chỉnh, tham chiếu và diễn đạt tiếng Việt bằng người duyệt. MASSIVE giữ văn bản tiếng Việt từ bản phát hành và đổi nhãn theo [bảng ánh xạ](DATASET_MAPPING.md). | Văn bản gốc, bản dịch và record đã ánh xạ, liên kết bởi provenance |
| `prepare` — thay entity và chuẩn đơn vị | Giải span theo alias và trạng thái, chọn thực phẩm catalog cùng vai trò ngữ nghĩa, đọc đơn vị và số đo, cập nhật mọi lần nhắc trong hội thoại. Đối chiếu `target_grams` với `portions` của món, kiểm hướng và biên. Tính lại offset tiếng Việt sau mỗi phép biến đổi. | Slot có kiểu, cờ thiếu/mơ hồ và trạng thái trước/sau hoặc hành động hỏi lại |
| `validate` | Kiểm schema, license, nhãn, text/span, số và trạng thái, tính hợp lệ theo catalog và danh sách loại trừ benchmark. Gộp trùng theo quy tắc dưới đây. Ghi quyết định và lý do duyệt hoặc cách ly. | Tập được duyệt và báo cáo chất lượng theo nguồn, intent và lý do |
| `split` | Gom cụm từ các mẫu nguồn và dẫn xuất. Gán split theo nhóm và thứ tự ưu tiên. Sinh biến thể có dấu/không dấu trong split đã gán. Chạy lại kiểm trùng xuyên split sau biến thể. | JSONL train/dev/test, manifest split, báo cáo độ phủ và giao nhóm |

Lệnh dự kiến chạy theo thứ tự tải → thống kê → chuẩn hóa → duyệt → chia tập. `prepare` có chế độ `--dry-run` in số lượng và lỗi mà không xuất mẫu. `validate` kiểm lại các tập cuối với manifest. Cùng một bộ file, catalog, ruleset, phiên bản mô hình dịch và seed phải tái lập được thứ tự dòng, ID, split và báo cáo, ngoại trừ trường thời gian ghi log. Chỉ dùng dịch đã lưu từ lần chạy được khóa để tái lập bit-for-bit.

```text
python scripts/chatbot_dataset.py download  --manifest <manifest> --work-dir <work-dir>
python scripts/chatbot_dataset.py inventory --manifest <manifest> --work-dir <work-dir>
python scripts/chatbot_dataset.py prepare   --manifest <manifest> --catalog backend/data/foods.json --work-dir <work-dir> --dry-run
python scripts/chatbot_dataset.py prepare   --manifest <manifest> --catalog backend/data/foods.json --work-dir <work-dir>
python scripts/chatbot_dataset.py validate  --manifest <manifest> --stage prepared --work-dir <work-dir>
python scripts/chatbot_dataset.py split     --manifest <manifest> --seed 813 --work-dir <work-dir>
python scripts/chatbot_dataset.py validate  --manifest <manifest> --stage splits --work-dir <work-dir>
```

Khung Python đề xuất cho bước `prepare`. Adapter chuẩn hóa record nguồn và giữ nguyên ID. Các hàm kiểm duyệt và xuất dữ liệu là phần cần triển khai sau khảo sát.

```python
def prepare_public(manifest, catalog, adapters, review_queue):
    for source in manifest.selected_sources():
        adapter = adapters[source.adapter]
        for record in adapter.read_verified_records(source):
            candidate = adapter.select_candidate(record)
            if candidate is None:
                continue
            sample = adapter.map_to_vietnamese(candidate, catalog)
            review_queue.add(
                sample=sample,
                provenance=adapter.provenance(record, source),
                issues=validate_intent_slots_and_state(sample, catalog),
            )


def build_splits(approved, exclusions, seed):
    eligible = apply_holdout_exclusions(approved, exclusions)
    groups = cluster_parent_dialogue_and_semantics(eligible)
    splits = assign_grouped_splits(groups, seed, respect_upstream=True)
    for partition in splits.values():
        add_reviewed_accent_variants(partition)
    return validate_partition_isolation(splits)
```

## Hợp đồng record và provenance

| Trường | Yêu cầu |
| --- | --- |
| `sample_id`, `parent_id`, `group_id` | ID từ namespace nguồn, revision, khóa record và bước chuyển đổi. Ví dụ logic khóa Taskmaster là conversation ID và turn index. MASSIVE dùng locale và ID nguồn. Mỗi biến thể giữ ID cha và cùng group. |
| `source` | Dataset, URL, revision hoặc checksum, giấy phép, đường dẫn tệp/thành viên, split upstream, số dòng hoặc ID/bộ chỉ số lượt và ghi công. Ghi người tạo upstream là `human`, `upstream_synthetic` hoặc `unknown` theo bản công bố. |
| `text_original`, `text_vi`, `history` | Giữ văn bản nguồn ở vùng dữ liệu gốc và dẫn chiếu bằng ID trong bản dùng để train nếu cần. Lịch sử có vai và thứ tự. Với mẫu tại lượt t, chỉ có dữ liệu trước t và câu t. |
| `intent`, `slots`, `expected_action` | Ghi nhãn nguồn song song với nhãn đích. Slot gồm vai, surface, offset [start,end), đơn vị gốc, giá trị chuẩn và nguồn giải slot. `expected_action` phân biệt thực thi, hỏi lại, từ chối và định tuyến chỉ đọc. |
| `state_before`, `state_after` | Snapshot mâm đã rút gọn cho mẫu DST, gồm món/gram, món được nhắc, phiên bản, trạng thái xác nhận. Ghi cờ nếu cấu trúc trạng thái do dự án dựng từ hội thoại công khai. |
| `transforms[]`, `review`, `split` | Dấu thời gian, phiên bản và tham số của dịch, đổi entity, đổi nhãn, chuẩn đơn vị hoặc sinh accent variant. Gắn catalog hash, rule ID, seed, checkpoint ID nếu dùng, trạng thái duyệt, lý do loại và split cuối. |

Để đếm loại dữ liệu, giữ nguồn tạo ban đầu độc lập với các bước `translate`, `relabel`, `entity_replace`, `state_projection`, `unit_normalize`, `accent_variant`. Câu dựng mới trong dự án phải ghi ID template hoặc kịch bản và lý do khoảng trống nguồn. Trạng thái dựng để chuyển một lượt thực của Taskmaster vẫn mang ID hội thoại gốc và đánh dấu phần trạng thái là dữ liệu dựng.

## Trùng lặp, chất lượng và chia tập

1. Chuẩn hóa NFC, casefold và khoảng trắng để phát hiện trùng, giữ nguyên bản gốc để truy vết. Với lượt tiếp nối ngắn, so cả vai trò, các lượt tiền tố cần thiết và trạng thái trước. Hai câu “đổi món đó” có thể khác nghĩa khi mâm khác nhau. Trùng cùng ngữ cảnh nhưng khác nhãn đi vào hàng chờ duyệt.
2. Nhóm theo hợp liên thông của `conversation_id`, ID nguồn/cha, template hoặc kịch bản, cụm paraphrase và chữ ký ngữ nghĩa. Chữ ký thay tên món/số hợp lệ bằng vai tương ứng, giữ hướng tăng/giảm, phủ định, quan hệ tham chiếu và mẫu trạng thái. Dùng n-gram để tìm câu gần trùng rồi xác nhận cụm. Giữ các lớp đặc biệt hiếm trong báo cáo, vì ghép cụm theo ngữ nghĩa có thể làm tỷ lệ chia thực tế thay đổi.
3. Tôn trọng split chính thức trong nguồn đã chọn, đặc biệt MASSIVE `partition=dev/test` giữ nguyên vai trò, và VN-SLU nếu được mở lại. Khi một cụm trùng xuyên partition upstream, giữ record hợp lệ cho phần đánh giá có mức bảo vệ cao hơn và loại bản trùng hoặc nguồn dẫn xuất khỏi Train. Dùng phân tầng theo nhóm cho Taskmaster và dữ liệu đặc thù chưa có split, mục tiêu 70/15/15 theo lượt, seed 813. Ghi số lượt và nhóm thực tế, tỷ lệ lệch và lớp còn thiếu.
4. Sau khi chốt nhóm, sinh bản bỏ dấu bằng `strip_accents` hiện có, kể cả `đ` → `d`. Cập nhật offset từ chính chuỗi kết quả. Nếu mất dấu làm đổi nghĩa hoặc không xác định được món, giữ biến thể với hành vi hỏi lại đã duyệt hoặc loại. Dùng biến thể của dev/test để đo độ bền theo nhóm, không tăng số mẫu gốc. Khử trùng lần cuối sau biến thể và kiểm giao tập trên ID, hash, template và cụm.
5. Khóa bộ hội thoại kiểm thử cuối bằng manifest/hash riêng trước khi huấn luyện. Nhóm giữ test chỉ cung cấp fingerprint loại trừ cho người phát triển. Không đưa hội thoại, template, câu dịch, bản sửa hoặc biến thể của chúng vào Train/Validation. Test cuối dùng một lần sau khi chốt mô hình và ngưỡng.
6. Loại khỏi mọi đầu vào huấn luyện phần benchmark RAG đã khóa theo [benchmark_lock.json](../../evaluation/project_completion/benchmark_lock.json), gồm câu hỏi, qrels, bản nháp nguồn câu hỏi, paraphrase, mục tiêu và câu trả lời/chấm điểm sinh từ benchmark. Đối chiếu fingerprint trong bước kiểm loại trừ riêng. Dùng catalog và KG chỉ để xác thực món, đơn vị và runtime, không lấy câu benchmark làm prompt, mẫu hoặc nguồn sinh.

Kiểm chất lượng tự động cho toàn bộ record và duyệt thủ công tất cả mẫu ánh xạ nghiệp vụ làm thay đổi trạng thái, mẫu dịch có phủ định hoặc số, cùng mẫu có xung đột nhãn. Hai người có thể duyệt chéo tập stratified theo intent và chưa thống nhất thì cách ly. Báo cáo số mẫu theo nguồn, split, trạng thái license, intent/slot, loại biến đổi, lỗi và tỷ lệ qua duyệt. Yêu cầu mọi mẫu có provenance đầy đủ, mọi cặp món–gram thực thi hợp lệ và giao nhóm Train/Dev/Test bằng 0.

Sinh mẫu đặc thù sau khi nhận diện khoảng trống thực tế theo [ngân sách từng intent](DATASET_SELECTION.md). Dùng quy tắc/kịch bản độc lập với câu hỏi benchmark và test cuối. Mẫu sinh mới gán nhóm theo kịch bản trước khi phân tập, không điền câu trả lời lâm sàng, thông số dự báo hoặc kết quả thực nghiệm.
