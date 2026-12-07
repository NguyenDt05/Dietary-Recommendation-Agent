# Nguyên lý hoạt động của Dietary Recommendation Agent

> **Tóm tắt một câu:** Trước bữa ăn, hệ thống lọc ra các mâm cơm an toàn, dự đoán mỗi mâm làm đường huyết tăng bao nhiêu, rồi chọn mâm vừa hợp khẩu vị vừa giữ đường huyết trong ngưỡng. Sau bữa ăn, người dùng báo lại đường huyết thật và mức hài lòng, hệ thống dùng thông tin đó để gợi ý chính xác hơn cho lần sau.

---

## 1. Hình dung đơn giản

Hệ thống giống một **nhóm chuyên gia** làm việc dưới sự điều phối của một **trưởng nhóm**:

| Thành viên | Việc làm | File |
|---|---|---|
| 🧑‍💼 Trưởng nhóm (Coordinator) | Giao việc theo đúng thứ tự, kiểm tra kết quả, xử lý khi có thành viên gặp lỗi | `agents/coordinator.py` |
| 📋 Thư ký hồ sơ | Biết tuổi, cân nặng, dị ứng, khẩu vị, hôm nay đã ăn bao nhiêu calo | `agents/profile_agent.py` |
| 🩸 Người đo đường huyết | Nhận chỉ số trước ăn, đổi mmol/L sang mg/dL | `agents/glucose_agent.py` |
| 💬 Người nghe hiểu | Hiểu câu hỏi như "trưa nay muốn ăn bún" | `agents/intent_agent.py` |
| 👩‍🍳 Đầu bếp | Ghép các mâm cơm (tinh bột + đạm + rau) vừa với lượng calo còn lại | `agents/meal_planner.py` |
| 🔮 Người dự báo | Đoán đường huyết 2 giờ sau ăn cho từng mâm | `agents/predictor.py` |
| 🎯 Người chọn món | Chọn ra 3 mâm tốt nhất | `agents/recommender.py` |
| 📚 Người giải thích | Nói vì sao chọn mâm đó, kèm trích dẫn tài liệu | `agents/knowledge_agent.py` |
| 🛡️ Nhân viên an toàn | Chặn mọi thứ nguy hiểm, có quyền phủ quyết | `agents/safety_agent.py` |
| ✍️ Người viết báo cáo | Viết lời văn dễ đọc cho người dùng | `agents/report_composer.py` |

Các file đều nằm trong `backend/app/`.

---

## 2. Luồng xử lý trước bữa ăn

```mermaid
flowchart LR
    A["Người dùng nhập<br/>đường huyết + bữa ăn"] --> B{"🛡️ Kiểm tra an toàn"}
    B -->|"Đường huyết < 70"| X["Dừng gợi ý<br/>Hướng dẫn xử trí hạ đường huyết"]
    B -->|"Bình thường"| C["👩‍🍳 Ghép mâm cơm<br/>(tối đa 150 mâm)"]
    C --> D["🔮 Dự báo đường huyết<br/>cho từng mâm"]
    D --> E{"🛡️ Lọc mâm an toàn"}
    E --> F["🎯 Chọn 3 mâm tốt nhất"]
    F --> G["📚 Giải thích + trích dẫn"]
    G --> H{"🛡️ Kiểm tra lần cuối"}
    H --> I["✍️ Báo cáo cho người dùng"]
```

Ví dụ với câu hỏi *"Trưa nay muốn ăn bún, đường huyết 135"*:

1. **Hiểu câu hỏi:** người dùng muốn bún, cho bữa trưa.
2. **Ghép mâm:** bún + các món đạm + các loại rau, bỏ món dị ứng, không vượt calo còn lại.
3. **Dự báo:** mâm A khoảng 150 mg/dL, mâm B khoảng 175 mg/dL, …
4. **Lọc:** chỉ giữ những mâm có khả năng vượt ngưỡng thấp (xác suất vượt ≤ 20%).
5. **Chọn:** mâm có điểm cao nhất, cộng thêm 2 phương án dự phòng.
6. **Giải thích:** "Bún gạo lứt → GI thấp → đường hấp thu chậm → đường huyết tăng ít", kèm trích dẫn tài liệu.

---

## 3. Hệ thống tự học như thế nào?

Sau bữa ăn 2 giờ, người dùng nhập **đường huyết thật** và **chấm điểm món ăn**. Hai mô hình sẽ học từ đó:

### 🔮 Mô hình dự báo đường huyết (hồi quy tuyến tính Bayes)

- **Lúc đầu:** dùng một công thức chung cho mọi người. Ví dụ: tải đường huyết (GL) càng cao thì đường huyết tăng càng nhiều; chất xơ và đạm thì làm giảm mức tăng.
- **Mỗi bữa có phản hồi:** so sánh dự báo với thực tế rồi chỉnh các hệ số **cho riêng người đó**. Ví dụ: "người này ăn tinh bột thì đường huyết tăng mạnh hơn trung bình".
- **Kèm độ chắc chắn:** dự báo luôn đi cùng một khoảng (ví dụ 125–190). Khoảng này hẹp dần khi có thêm dữ liệu.

### 🎯 Bộ chọn món (Thompson Sampling)

Mỗi mâm được chấm điểm:

```
Điểm = 70% × điểm đường huyết  +  30% × độ hợp khẩu vị  −  phạt
```

- **Điểm đường huyết:** 1 nếu dự báo nằm trong ngưỡng (ví dụ 80–180), giảm dần khi vượt ngưỡng.
- **Độ hợp khẩu vị:** ban đầu lấy từ phần khai báo sở thích, sau đó học dần từ số sao người dùng chấm.
- **Phạt:** vượt calo của bữa, lặp lại món vừa ăn, hoặc dự báo quá sát ngưỡng.

Thompson Sampling giúp **cân bằng giữa món quen và món mới**: thỉnh thoảng hệ thống thử một món chưa chắc người dùng thích để học thêm, nhưng **chỉ thử trong các mâm đã qua lọc an toàn**.

### Học từ bữa nào?

| Tình huống | Mô hình dự báo | Bộ chọn món |
|---|---|---|
| Ăn đúng mâm được gợi ý | ✅ học | ✅ học |
| Tự ăn món khác | ✅ học | ❌ không (vì không phải lựa chọn của hệ thống) |
| Bỏ dở bữa ăn | ❌ không (ăn không hết) | ✅ học (người dùng không thích) |
| Buồn nôn / nôn | ❌ không | ❌ không. Chuyển sang cảnh báo sức khoẻ |

---

## 4. An toàn được đảm bảo thế nào?

Nhân viên an toàn chạy **ba lần** trong mỗi lần gợi ý (trước, giữa, sau). Toàn bộ luật được viết bằng code cố định, **không phụ thuộc AI**:

| Tình huống | Hệ thống làm gì |
|---|---|
| Đường huyết < 70 mg/dL | Không gợi ý bữa ăn, hướng dẫn quy tắc 15-15 |
| Đường huyết ≥ 240 mg/dL | Cảnh báo, chỉ đưa mâm ít tinh bột nhất |
| Món có chất gây dị ứng | Loại tuyệt đối |
| Vượt calo còn lại trong ngày | Loại hoặc giảm khẩu phần |
| Hỏi về liều insulin / thuốc | Không trả lời, chuyển cho bác sĩ |
| Giá trị nhập vô lý (ví dụ 700) | Yêu cầu xác nhận lại |
| Nhân viên an toàn gặp lỗi | **Chặn luôn**, không đưa gợi ý nào |

---

## 5. AI (DeepSeek) làm gì?

AI **chỉ làm hai việc**:

1. **Hiểu câu hỏi:** chuyển câu tự nhiên thành dữ liệu có cấu trúc. Ví dụ "muốn ăn bún, không ăn cá" thành `{muốn: bún, tránh: cá}`.
2. **Viết lại lời văn** báo cáo cho tự nhiên hơn. Nếu AI thêm hoặc sửa bất kỳ con số nào, bản viết lại bị loại và hệ thống dùng mẫu câu gốc.

AI **không** chọn món, **không** dự báo đường huyết, **không** quyết định an toàn. Nếu AI lỗi hoặc không có API key, hệ thống vẫn chạy: hiểu câu hỏi bằng luật, viết báo cáo bằng mẫu câu.

---

## 6. Phần giải thích lấy từ đâu?

- **Đồ thị tri thức (Knowledge Graph):** một mạng nối các khái niệm, ví dụ `Món ăn → GI thấp → Hấp thu chậm → Đường huyết tăng ít`. Hệ thống tìm đường đi từ món ăn tới kết quả để giải thích (`kg/graph.py`, `data/kg_triples.json`).
- **RAG (truy xuất tài liệu):** tìm đoạn tài liệu y khoa liên quan nhất trong kho ghi chú để làm bằng chứng. Mỗi trích dẫn phải tồn tại thật trong kho (`rag/retriever.py`, `data/corpus/`).

---

## 7. Dữ liệu được lưu ở đâu?

Toàn bộ nằm trong một file SQLite (`dietary_agent.db`): hồ sơ, đường huyết, bữa ăn, phản hồi, và **trạng thái mô hình riêng của từng người dùng**. Vì vậy hệ thống vẫn nhớ những gì đã học sau khi tắt máy và mở lại.

---

> ⚠️ Đây là sản phẩm bài tập lớn, chỉ hỗ trợ dinh dưỡng, **không thay thế bác sĩ**. Số liệu dinh dưỡng và tham số mô hình là ước lượng tham khảo.
