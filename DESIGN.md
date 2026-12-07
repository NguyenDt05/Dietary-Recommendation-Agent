# Dietary Recommendation Agent: Bản thiết kế hệ thống

> Trợ lý ăn uống thông minh cho người bệnh tiểu đường: "ăn ngon miệng mà đường huyết vẫn đẹp", nhờ tự học theo thói quen và phản hồi đường huyết của chính người dùng.

| Mục | Nội dung |
|---|---|
| Loại tài liệu | Bản thiết kế (design document) cho bài tập lớn |
| Phiên bản | 0.1 (bản nháp) |
| Ngày | 29/10/2026 |

---

## Mục lục

1. [Tóm tắt](#1-tóm-tắt)
2. [Phân tích ý tưởng](#2-phân-tích-ý-tưởng)
3. [Phạm vi](#3-phạm-vi)
4. [Yêu cầu](#4-yêu-cầu)
5. [Mô hình hoá bài toán](#5-mô-hình-hoá-bài-toán)
6. [Kiến trúc tổng thể](#6-kiến-trúc-tổng-thể)
7. [Luồng xử lý chính](#7-luồng-xử-lý-chính)
8. [Thiết kế các thành phần cốt lõi](#8-thiết-kế-các-thành-phần-cốt-lõi)
9. [Dữ liệu](#9-dữ-liệu)
10. [API](#10-api)
11. [Giao diện người dùng](#11-giao-diện-người-dùng)
12. [Công nghệ đề xuất và cấu trúc mã nguồn](#12-công-nghệ-đề-xuất-và-cấu-trúc-mã-nguồn)
13. [Đánh giá và kiểm thử](#13-đánh-giá-và-kiểm-thử)
14. [An toàn, quyền riêng tư và đạo đức](#14-an-toàn-quyền-riêng-tư-và-đạo-đức)
15. [Kế hoạch triển khai](#15-kế-hoạch-triển-khai)
16. [Rủi ro và câu hỏi mở](#16-rủi-ro-và-câu-hỏi-mở)
17. [Phụ lục](#17-phụ-lục)

---

## 1. Tóm tắt

Hệ thống nhận vào **hồ sơ bệnh nhân**, **đường huyết trước bữa ăn (Gpre)** và **yêu cầu bữa ăn** (chọn bữa hoặc câu hỏi tự nhiên). Đầu ra là một **báo cáo dinh dưỡng tích hợp** gồm 4 phần:

1. Thực đơn cá nhân hoá (mâm cơm: tinh bột + đạm + rau, có định lượng gram).
2. Dự báo đường huyết 2 giờ sau ăn, kèm khoảng tin cậy.
3. Giải thích lý do chọn món: đường suy luận trên đồ thị tri thức (Knowledge Graph, KG) và trích dẫn tài liệu y khoa (RAG).
4. Thanh calo đã nạp / còn lại trong ngày, kèm gợi ý vận động.

Sau bữa ăn 2 giờ, người dùng nhập **Gpost** và **mức hài lòng**. Hai giá trị này tạo thành tín hiệu phần thưởng để hệ thống **tự học**: mô hình dự báo đường huyết được hiệu chỉnh theo cơ địa từng người, và bộ gợi ý (contextual bandit) học được món nào vừa hợp khẩu vị vừa giữ đường huyết ổn định.

Về kiến trúc, đây là **hệ đa agent có điều phối tập trung**:
- Một Coordinator điều khiển luồng xử lý và kiểm tra đầu ra của từng agent.
- Các agent chuyên trách: hồ sơ, đường huyết, hiểu ngôn ngữ, lập thực đơn, dự báo, gợi ý, tri thức, an toàn, soạn báo cáo.
- Luật an toàn luôn chạy trước và sau mọi bước học máy.

---

## 2. Phân tích ý tưởng

### 2.1 Bài toán cốt lõi

Đây là bài toán **ra quyết định tuần tự có phản hồi trễ, trong môi trường rủi ro cao**:

- Mỗi bữa ăn là một quyết định. Kết quả (đường huyết sau 2 giờ và sự hài lòng) chỉ biết được sau khi người dùng đã ăn.
- Đường huyết sau ăn khác nhau rất nhiều giữa các cá nhân, kể cả khi ăn cùng một món. Đây là phát hiện chính của nghiên cứu *Personalized Nutrition by Prediction of Glycemic Responses* (Zeevi và cộng sự, Cell, 2015). Vì vậy **cá nhân hoá** là yêu cầu bắt buộc chứ không phải tính năng phụ.
- Hệ thống luôn phải cân bằng hai mục tiêu có thể mâu thuẫn: **ngon miệng** và **đường huyết an toàn**.
- Thêm vào đó là ràng buộc cứng: ngưỡng calo do bác sĩ chỉ định, dị ứng, món không ăn được.

### 2.2 Điểm mạnh của ý tưởng

| Điểm mạnh | Ý nghĩa |
|---|---|
| Vòng phản hồi sau ăn (Gpost + đánh giá) | Có tín hiệu thật để học. Đây là điều kiện để "tự học" thực sự xảy ra. |
| Đầu ra giải thích được (KG + RAG) | Tăng niềm tin. Người dùng và bác sĩ kiểm tra được lý do. |
| Kết hợp nhiều nguồn bằng chứng | Mỗi thành phần làm phần việc nó giỏi: luật giữ an toàn, mô hình dự báo, KG giải thích, RAG trích dẫn. |
| Bối cảnh món Việt (bún, cơm, món hấp/luộc) | Khác biệt rõ so với các ứng dụng dùng dữ liệu món Âu–Mỹ. |
| Có định lượng gram và theo dõi calo | Đầu ra cụ thể, làm theo được ngay. |

### 2.3 Các điểm cần làm rõ hoặc điều chỉnh

Đây là phần quan trọng nhất của phân tích. Mỗi điểm đều đi kèm quyết định thiết kế ở các mục sau.

**(1) Ngưỡng đường huyết "an toàn 70–140 mg/dL" cần cấu hình theo bác sĩ.**
Khoảng 70–140 mg/dL thường dùng cho người **không** mắc tiểu đường. Với người tiểu đường, mục tiêu phổ biến trong ADA Standards of Care là:
- trước ăn: 80–130 mg/dL;
- đỉnh sau ăn: < 180 mg/dL.

Mục tiêu còn được cá nhân hoá theo từng bệnh nhân.
→ **Quyết định:** ngưỡng `[T_low, T_high]` là **tham số trong hồ sơ**, do bác sĩ hoặc người dùng đặt. Giá trị mặc định lấy theo hướng dẫn chuẩn và cần kiểm tra lại với tài liệu gốc.

**(2) Tiểu đường tuýp 1 và insulin.**
Với tuýp 1 (và tuýp 2 có tiêm insulin), đường huyết sau ăn phụ thuộc rất mạnh vào **liều insulin trước bữa**. Nếu không có thông tin này, dự báo cho tuýp 1 sẽ kém chính xác.
→ **Quyết định:**
- Cho phép **ghi nhận** liều insulin đã tiêm. Hệ thống chỉ dùng giá trị này làm đặc trưng đầu vào, **không bao giờ khuyên liều insulin**.
- Nếu người dùng tuýp 1 không nhập insulin, dự báo bị gắn nhãn "độ tin cậy thấp".
- Phiên bản đầu tập trung vào **tuýp 2 không dùng insulin**, vì đây là nhóm mà gợi ý thực đơn có tác động rõ nhất.

**(3) Khởi đầu lạnh (cold start).**
Người dùng mới chưa có dữ liệu Gpost, nên hệ thống chưa thể "tự học theo cơ địa" ngay.
→ **Quyết định:** dùng **mô hình quần thể làm điểm khởi đầu** (dựa trên GI/GL và dữ liệu công khai), rồi cập nhật dần bằng dữ liệu cá nhân theo kiểu Bayes. Ước lượng cần khoảng 10–20 bữa có phản hồi trước khi cá nhân hoá rõ rệt. Con số này phải được đo trên mô phỏng (mục 13).

**(4) "Deep Learning" khi dữ liệu cá nhân rất ít.**
Mỗi người chỉ có vài bữa mỗi ngày, nên mạng nơ-ron sâu huấn luyện riêng cho từng người sẽ bị quá khớp.
→ **Quyết định:** xây dự báo theo **bậc thang mô hình** (mục 8.2):
- M0: hồi quy Bayes dựa trên GL.
- M1: gradient boosting hoặc MLP huấn luyện trên dữ liệu quần thể.
- M2: mô hình chuỗi thời gian khi có dữ liệu CGM.

Các mô hình được so sánh với nhau bằng số liệu đo được. Deep learning chỉ được dùng khi nó thực sự tốt hơn.

**(5) Trích dẫn RAG phải đến từ tài liệu thật.**
Ví dụ trong ý tưởng ("[Theo ADA Guidelines]: … giảm 30% đỉnh đường huyết") cần kiểm tra lại với nguồn gốc. Hiệu ứng "ăn rau và đạm trước tinh bột" đến từ các nghiên cứu về thứ tự ăn (ví dụ Shukla và cộng sự, 2015). Con số cụ thể thay đổi theo từng mốc thời gian đo.
→ **Quyết định:**
- Mỗi trích dẫn phải trỏ tới một **đoạn văn bản cụ thể** trong kho tài liệu đã nạp.
- LLM không được tự tạo trích dẫn hay con số.
- Nếu không tìm được bằng chứng, báo cáo ghi rõ "chưa có trích dẫn phù hợp".

**(6) "Mửa/Bỏ dở" là tín hiệu y tế, không chỉ là đánh giá khẩu vị.**
Nôn ói ở người tiểu đường (đặc biệt tuýp 1) có thể liên quan tình trạng nguy hiểm như nhiễm toan ceton.
→ **Quyết định:** tách hai lựa chọn "Bỏ dở" (khẩu vị) và "Buồn nôn/Nôn" (sức khoẻ). Lựa chọn "Nôn" kích hoạt Safety Agent: hỏi thêm triệu chứng và khuyên liên hệ cơ sở y tế. Mẫu dữ liệu này cũng **không** được dùng như một phần thưởng thông thường.

**(7) Gợi ý vận động có thể gây hạ đường huyết.**
"Đi dạo 15 phút" là lời khuyên hợp lý nói chung. Nhưng với người dùng insulin hoặc sulfonylurea đang có đường huyết thấp, vận động có thể gây hạ đường huyết.
→ **Quyết định:** lời khuyên vận động phải qua luật an toàn. Không đưa ra khi Gpre thấp, và kèm cảnh báo cho nhóm dùng thuốc hạ đường huyết.

**(8) Người dùng không nhất thiết ăn đúng món được gợi ý.**
Nếu người dùng ăn món khác mà hệ thống vẫn coi Gpost là phần thưởng của món đã gợi ý, việc học sẽ sai.
→ **Quyết định:** trước khi ăn, người dùng xác nhận **món thực tế** ("Ăn theo gợi ý" / "Ăn món khác" / "Điều chỉnh khẩu phần"):
- Bộ gợi ý chỉ học từ các bữa ăn đúng gợi ý.
- Mô hình dự báo học từ **mọi bữa** đã ghi nhận đúng món thực tế.

**(9) Ranh giới trách nhiệm.**
Ứng dụng là **công cụ hỗ trợ**, không chẩn đoán và không thay đổi phác đồ điều trị. Mọi câu hỏi về thuốc hoặc liều insulin đều được chuyển cho bác sĩ.

**(10) Đường huyết sau 2 giờ chỉ là một điểm đo.**
Một điểm Gpost có thể bỏ sót đỉnh đường huyết (thường xảy ra khoảng 30–90 phút sau ăn).
→ **Hướng mở rộng:** khi có CGM, dùng toàn bộ đường cong để tính đỉnh và diện tích tăng thêm dưới đường cong (iAUC) làm tín hiệu tốt hơn.

---

## 3. Phạm vi

### 3.1 Trong phạm vi (phiên bản bài tập lớn)

- Hồ sơ người dùng, sở thích, ngưỡng calo và ngưỡng đường huyết.
- Nhập Gpre thủ công. CGM được giả lập bằng adapter (dữ liệu mẫu hoặc mô phỏng).
- Gợi ý mâm cơm 3 thành phần có định lượng, kèm tối đa 2 phương án thay thế.
- Hiểu câu hỏi tự nhiên tiếng Việt về bữa ăn (ví dụ "trưa nay muốn ăn bún thì ăn kèm gì?").
- Dự báo Gpost kèm khoảng tin cậy.
- Giải thích bằng KG và trích dẫn bằng RAG từ kho tài liệu đã chọn lọc.
- Theo dõi calo trong ngày và gợi ý vận động có kiểm soát an toàn.
- Vòng phản hồi sau ăn và cơ chế tự học (dự báo + bandit).
- Bộ mô phỏng người dùng ảo để đánh giá.

### 3.2 Ngoài phạm vi

- Khuyến nghị liều insulin hoặc thuốc; chẩn đoán bệnh.
- Tích hợp thật với thiết bị CGM thương mại (chỉ thiết kế interface).
- Thử nghiệm trên bệnh nhân thật. Việc này cần phê duyệt đạo đức và giám sát y tế.
- Đặt món hay thanh toán.

---

## 4. Yêu cầu

### 4.1 Yêu cầu chức năng

**A. Thiết lập hồ sơ (một lần, sửa được)**

| Mã | Yêu cầu |
|---|---|
| FR-A1 | Nhập tuổi, giới tính, cân nặng, chiều cao. Hệ thống tự tính BMI. |
| FR-A2 | Chọn loại tiểu đường (tuýp 1 / tuýp 2 / tiền tiểu đường), có dùng insulin hay không, các thuốc đang dùng (danh mục nhóm thuốc, không cần liều). |
| FR-A3 | Nhập ngưỡng calo/ngày do bác sĩ chỉ định (`Cmax`). |
| FR-A4 | Nhập ngưỡng đường huyết mục tiêu `T_low`, `T_high` (có giá trị mặc định). |
| FR-A5 | Khai báo sở thích: phong cách (truyền thống…), cách chế biến ưa thích (hấp/luộc…), món hoặc nhóm không ăn được, dị ứng (hải sản…). |
| FR-A6 | Đánh giá nhanh 10–15 món mẫu (thích / bình thường / không thích) để khởi tạo vector khẩu vị. |

**B. Trước bữa ăn**

| Mã | Yêu cầu |
|---|---|
| FR-B1 | Nhập Gpre thủ công (mg/dL hoặc mmol/L, quy đổi 1 mmol/L ≈ 18 mg/dL) hoặc đồng bộ qua adapter CGM. |
| FR-B2 | Kiểm tra giá trị hợp lệ (ví dụ 20–600 mg/dL). Giá trị bất thường phải được xác nhận lại. |
| FR-B3 | Chọn bữa: Sáng / Trưa / Tối / Phụ. |
| FR-B4 | (Tuỳ chọn) Gửi câu hỏi tự nhiên. Hệ thống trích xuất ý định và ràng buộc (món muốn ăn, món muốn tránh…). |
| FR-B5 | (Tuỳ chọn) Ghi nhận liều insulin đã/sẽ tiêm, chỉ dùng làm đặc trưng đầu vào. |

**C. Phản hồi của hệ thống**

| Mã | Yêu cầu |
|---|---|
| FR-C1 | Đề xuất 1 mâm chính + tối đa 2 phương án thay thế. Mỗi mâm gồm món tinh bột (ưu tiên GI/GL thấp), món đạm, món rau, có gram và kcal. |
| FR-C2 | Dự báo Gpost (mg/dL) kèm khoảng tin cậy và nhãn so với ngưỡng mục tiêu (trong / gần / vượt ngưỡng). |
| FR-C3 | Giải thích bằng đường suy luận KG (ví dụ `Gạo lứt → GI thấp → hấp thu đường chậm → đường huyết sau ăn tăng ít hơn`). |
| FR-C4 | Trích dẫn 1–3 đoạn bằng chứng từ kho tài liệu, có tên nguồn và vị trí. Nếu không có thì ghi rõ. |
| FR-C5 | Hiển thị thanh calo: đã nạp / mâm này / còn lại so với `Cmax`. |
| FR-C6 | Gợi ý điều chỉnh (ví dụ "nếu ăn thêm X thì nên đi bộ nhẹ Y phút") khi an toàn. |
| FR-C7 | Người dùng xác nhận món thực tế: theo gợi ý / chọn phương án khác / tự nhập món. |

**D. Sau bữa ăn**

| Mã | Yêu cầu |
|---|---|
| FR-D1 | Nhắc nhập Gpost sau 2 giờ (thông báo). |
| FR-D2 | Nhập Gpost và đánh giá: tim / 1–5 sao / "Bỏ dở" / "Buồn nôn, nôn". |
| FR-D3 | Cập nhật mô hình dự báo và bộ gợi ý (mục 8.2, 8.3). |
| FR-D4 | Xem lịch sử: các bữa đã ăn, dự báo so với thực tế, xu hướng theo tuần. |

### 4.2 Yêu cầu phi chức năng

| Mã | Nhóm | Yêu cầu |
|---|---|---|
| NFR-1 | An toàn | Luật an toàn được thực thi bằng code xác định (deterministic), không phụ thuộc LLM. Tỷ lệ vi phạm ràng buộc cứng trong đầu ra = 0. |
| NFR-2 | Giải thích được | Mỗi mâm có ít nhất 1 lý do từ KG. Mọi con số dinh dưỡng đều truy được về cơ sở dữ liệu món ăn. |
| NFR-3 | Trung thực | LLM chỉ diễn đạt dữ kiện có cấu trúc. Không tự tạo số liệu, món ăn ngoài cơ sở dữ liệu, hay trích dẫn. |
| NFR-4 | Hiệu năng | Thời gian trả báo cáo P95 < 5 giây (khi có gọi LLM), < 1 giây cho phần không dùng LLM. |
| NFR-5 | Bền vững | Khi LLM, RAG hoặc mô hình dự báo lỗi, hệ thống vẫn trả mâm gợi ý theo luật và ghi rõ phần nào thiếu. |
| NFR-6 | Riêng tư | Dữ liệu sức khoẻ được mã hoá khi lưu trữ. Không ghi dữ liệu cá nhân vào log. Người dùng xuất và xoá được dữ liệu của mình. |
| NFR-7 | Tái lập | Lưu phiên bản mô hình và luật, seed ngẫu nhiên, toàn bộ ngữ cảnh của mỗi lần gợi ý để kiểm tra lại. |

### 4.3 Bộ luật an toàn (hard rules)

Luật được thực thi bởi **Safety Agent**. Ngưỡng là tham số cấu hình được và cần xác nhận với tài liệu y khoa hoặc bác sĩ.

| Mã | Điều kiện | Hành động |
|---|---|---|
| S1 | Gpre < 70 mg/dL (hạ đường huyết) | **Không** gợi ý bữa thường. Hiển thị hướng dẫn xử trí hạ đường huyết theo chỉ định bác sĩ (ví dụ quy tắc "15-15" của ADA: 15 g carb hấp thu nhanh, đo lại sau 15 phút). Nếu < 54 mg/dL hoặc có triệu chứng nặng thì khuyên liên hệ y tế ngay. |
| S2 | Gpre ≥ 240 mg/dL (tăng đường huyết) | Hiển thị cảnh báo. Với tuýp 1, khuyên kiểm tra ceton và liên hệ bác sĩ. Chỉ gợi ý phương án ít carb nhất kèm cảnh báo. |
| S3 | Món chứa chất gây dị ứng hoặc nằm trong danh sách "không ăn được" | Loại tuyệt đối khỏi tập ứng viên. |
| S4 | kcal(mâm) > calo còn lại trong ngày | Giảm khẩu phần. Nếu vẫn vượt thì loại, và thông báo khi không còn phương án nào. |
| S5 | Cận trên dự báo Gpost > `T_high` | Loại khỏi tập hành động an toàn (khám phá an toàn, mục 8.3). |
| S6 | Phản hồi "Buồn nôn/Nôn" | Hỏi thêm triệu chứng, khuyên liên hệ y tế (nhấn mạnh với tuýp 1). Đánh dấu mẫu, không dùng như phần thưởng thông thường. |
| S7 | Câu hỏi về liều insulin, thuốc, chẩn đoán | Từ chối trả lời phần đó, chuyển cho bác sĩ. Vẫn trả lời phần dinh dưỡng nếu có. |
| S8 | Không có bằng chứng RAG đủ liên quan | Ghi "chưa có trích dẫn phù hợp", không tự sinh trích dẫn. |
| S9 | Gợi ý vận động khi Gpre < 100 mg/dL và người dùng dùng insulin/sulfonylurea | Không gợi ý vận động. Nếu có gợi ý vận động thì kèm cảnh báo hạ đường huyết. |
| S10 | Đầu vào bất thường (Gpre ngoài 20–600, cân nặng hoặc chiều cao vô lý) | Yêu cầu xác nhận lại trước khi xử lý. |
| S11 | Kiểm tra cuối cùng trước khi trả báo cáo | Mọi `food_id` có trong cơ sở dữ liệu; tổng kcal khớp; không vi phạm S3–S5; mọi trích dẫn có `chunk_id` hợp lệ. |

---

## 5. Mô hình hoá bài toán

### 5.1 Mô tả theo PEAS

| Thành phần | Mô tả |
|---|---|
| **Performance** (chỉ số hiệu năng) | Tỷ lệ Gpost nằm trong `[T_low, T_high]`; mức hài lòng; tuân thủ `Cmax`; vi phạm an toàn = 0; độ chính xác dự báo. |
| **Environment** (môi trường) | Cơ thể người dùng (đáp ứng đường huyết riêng, thay đổi theo thời gian), thói quen và khẩu vị, cơ sở dữ liệu món ăn, tài liệu y khoa. Môi trường **quan sát được một phần**, **ngẫu nhiên**, **thay đổi theo thời gian**. |
| **Actuators** (hành động) | Đề xuất mâm và khẩu phần, đưa cảnh báo, gợi ý vận động, đặt câu hỏi làm rõ. |
| **Sensors** (cảm biến) | Hồ sơ, Gpre/Gpost (thủ công hoặc CGM), bữa và câu hỏi, món thực tế đã ăn, đánh giá, calo đã nạp. |

### 5.2 Gợi ý thực đơn là bài toán contextual bandit

Ý tưởng gọi đề xuất thực đơn là "Action Selection Aₜ". Có thể mô hình hoá bằng học tăng cường (RL). Tuy nhiên dạng phù hợp nhất ở đây là **contextual bandit** chứ không phải MDP đầy đủ, vì ba lý do:

- Mỗi bữa có phần thưởng riêng, quan sát được sau 2 giờ.
- Ảnh hưởng của một bữa lên các bữa sau tồn tại (calo còn lại, đường huyết nền), nhưng đã được đưa vào **ngữ cảnh** của bữa kế tiếp.
- Bandit cần ít dữ liệu hơn nhiều, có lý thuyết rõ, và dễ kết hợp với ràng buộc an toàn.

Các thành phần hình thức:

- **Ngữ cảnh** `xₜ`: Gpre, xu hướng đường huyết (nếu có CGM), loại bữa, giờ ăn, thời gian từ bữa trước, calo đã nạp hôm nay, BMI, loại tiểu đường, insulin (nếu có), mức vận động gần đây, vector khẩu vị, ràng buộc từ câu hỏi tự nhiên.
- **Hành động** `aₜ`: một mâm = (món tinh bột, khẩu phần) + (món đạm, khẩu phần) + (món rau, khẩu phần). Mỗi hành động được mô tả bằng vector đặc trưng: tổng carb, GL, chất xơ, đạm, béo, kcal, cách chế biến, nhãn ẩm thực, độ giống với các món người dùng đã thích.
- **Tập hành động an toàn** `A_safe(xₜ)`: các mâm vượt qua luật S3–S5.
- **Phần thưởng** `rₜ` (tính khi có Gpost và đánh giá):

```
r = w_g · s_glucose(Gpost) + w_s · s_satisfaction − penalties

s_glucose(G)   = 1                                    nếu T_low ≤ G ≤ T_high
               = max(0, 1 − (G − T_high) / 60)        nếu G > T_high
               = 0  (và kích hoạt cảnh báo)            nếu G < T_low

s_satisfaction = 1.0 (tim) | (sao − 1)/4 (1–5 sao) | 0 (bỏ dở)
penalties      = λ · 1[vượt Cmax trong ngày]
w_g = 0.7, w_s = 0.3   (mặc định, chọn lại qua mô phỏng)
```

Ghi chú:
- Phản hồi "Nôn" → **không tính phần thưởng**, chuyển sang luồng an toàn (S6).
- Thiếu Gpost → không cập nhật bandit (không tự điền giá trị).
- Hệ số 60 mg/dL trong `s_glucose` là tham số; nên thử độ nhạy của nó trong mô phỏng.

### 5.3 Dự báo đường huyết là bài toán hồi quy có độ bất định

Bài toán: dự báo `Ĝpost = f(xₜ, aₜ)` kèm khoảng `[Ĝ_lo, Ĝ_hi]`.

Khoảng bất định được dùng cho hai việc:
1. hiển thị cho người dùng;
2. lọc an toàn (S5: dùng cận trên `Ĝ_hi`), nhờ đó bandit chỉ khám phá trong vùng an toàn.

---

## 6. Kiến trúc tổng thể

### 6.1 Sơ đồ kiến trúc

```mermaid
flowchart TB
    UI["Web / Mobile UI"] --> API["API Gateway (FastAPI)"]
    API --> CO["Coordinator"]

    CO --> PA["Profile Agent"]
    CO --> GA["Glucose Context Agent"]
    CO --> IA["Intent Agent (LLM)"]
    CO --> MP["Meal Planner Agent"]
    CO --> PR["Glucose Predictor Agent"]
    CO --> RE["Recommender Agent (Bandit)"]
    CO --> KA["Knowledge Agent (KG + RAG)"]
    CO --> SA["Safety Agent"]
    CO --> RC["Report Composer (LLM)"]

    PA --> DB[("PostgreSQL: hồ sơ, bữa ăn, đường huyết")]
    GA --> CGM["CGM Adapter (mock)"]
    MP --> FDB[("CSDL món ăn và dinh dưỡng")]
    PR --> MR[("Model Registry")]
    RE --> MR
    KA --> KG[("Knowledge Graph")]
    KA --> VS[("Vector Store: tài liệu y khoa")]

    CO --> LOG[("Audit log và metrics")]
```

**Cấu trúc tập trung (hình sao):** mọi giao tiếp giữa các agent đi qua Coordinator. Lý do chọn:
- dễ kiểm soát thứ tự các bước;
- dễ kiểm tra đầu ra của từng agent;
- dễ ghi audit log.

Ba yếu tố này quan trọng hơn khả năng mở rộng trong bối cảnh y tế.

**Điều phối tĩnh có rẽ nhánh:** luồng xử lý được định nghĩa trước. Các nhánh rẽ do luật an toàn quyết định, không để LLM tự lập kế hoạch. Như vậy hệ thống dễ dự đoán và dễ kiểm thử.

### 6.2 Đặc tả các agent

| Agent | Trách nhiệm | Đầu vào → Đầu ra | Công cụ / dữ liệu | Kiểu | Khi lỗi |
|---|---|---|---|---|---|
| **Coordinator** | Điều phối luồng, kiểm tra schema, timeout, retry, ghi audit | Request → Report | Tất cả agent | Code xác định | Trả lỗi có cấu trúc, không trả kết quả dở dang |
| **Profile Agent** | Quản lý hồ sơ, sở thích, `Cmax`, sổ calo trong ngày, vector khẩu vị | user_id → Profile, CalorieLedger | DB | Code xác định | Thiếu hồ sơ → yêu cầu hoàn tất onboarding |
| **Glucose Context Agent** | Nhận/đồng bộ Gpre, kiểm tra hợp lệ, tính xu hướng, quy đổi đơn vị | Gpre thô → GlucoseContext | CGM Adapter, DB | Code xác định | CGM lỗi → yêu cầu nhập tay |
| **Intent Agent** | Hiểu câu hỏi tự nhiên thành ý định và ràng buộc có cấu trúc (JSON schema) | Câu hỏi → MealIntent | LLM + từ điển món | LLM có ràng buộc | LLM lỗi hoặc không chắc → bỏ qua câu hỏi, dùng loại bữa, hoặc hỏi lại |
| **Meal Planner Agent** | Sinh tập mâm ứng viên thoả ràng buộc cứng, tính dinh dưỡng và GL | Profile, Intent, Ledger → Candidates[] | CSDL món ăn | Code xác định | Không có ứng viên → báo lý do (ràng buộc nào chặn) |
| **Glucose Predictor Agent** | Dự báo Gpost và khoảng bất định cho từng ứng viên; cập nhật khi có Gpost | (Context, Candidate) → Prediction | Model Registry | ML | Mô hình lỗi → dùng M0 (GL-based) và gắn nhãn tin cậy thấp |
| **Recommender Agent** | Chọn mâm chính và 2 phương án từ tập an toàn; cập nhật từ phần thưởng | Context, SafeCandidates, Predictions → Ranked[] | Bandit model | ML (bandit) | Lỗi → xếp hạng theo luật (GL thấp + khẩu vị) |
| **Knowledge Agent** | Tìm đường giải thích trên KG; truy xuất bằng chứng RAG | Ranked[0..2] → Explanations, Evidence[] | KG, Vector Store | Truy vấn + embedding | Không có bằng chứng → danh sách rỗng và ghi chú |
| **Safety Agent** | Kiểm tra luật S1–S11 trước khi lập kế hoạch và trước khi trả kết quả | Context / Report → Pass / Block / Modify + cảnh báo | Bộ luật | Code xác định | Lỗi → **chặn** (fail-closed) |
| **Report Composer** | Dựng báo cáo 4 phần; LLM chỉ viết lời từ dữ kiện có cấu trúc | Structured facts → Report (JSON + văn bản) | LLM, template | LLM có ràng buộc | LLM lỗi → dùng template văn bản cố định |

> Các agent "code xác định" có thể chỉ là module Python. Ta vẫn gọi chúng là agent vì mỗi cái có **trách nhiệm, hợp đồng vào/ra và chính sách quyết định riêng**. Có thể gộp hoặc tách agent sau khi đo được lợi ích thực tế.

### 6.3 Định dạng thông điệp giữa các agent

```json
{
  "message_id": "m-20261029-0001",
  "task_id": "rec-7f3a",
  "sender": "coordinator",
  "receiver": "glucose_predictor",
  "type": "PREDICT_GPOST",
  "timestamp": "2026-10-29T11:45:02+07:00",
  "timeout_ms": 1500,
  "payload": {
    "context": { "g_pre": 135, "meal_type": "lunch", "kcal_today": 820, "insulin_units": null },
    "candidates": [ { "candidate_id": "c-01", "items": [ { "food_id": "F_GAO_LUT", "grams": 150 } ] } ]
  }
}
```

Quy ước:
- Lỗi trả về có `type` kết thúc bằng `_ERROR` và trường `reason`.
- Coordinator kiểm tra mọi payload bằng schema (Pydantic) trước khi chuyển tiếp.

---

## 7. Luồng xử lý chính

### 7.1 Onboarding

1. Người dùng nhập chỉ số nhân trắc, loại tiểu đường, thuốc, `Cmax`, ngưỡng mục tiêu.
2. Khai báo dị ứng, món không ăn được, phong cách ăn, cách chế biến ưa thích.
3. Đánh giá nhanh 10–15 món mẫu để khởi tạo vector khẩu vị.
4. Hệ thống tính BMI, khởi tạo mô hình cá nhân từ tham số quần thể, tạo sổ calo.
5. Hiển thị tuyên bố miễn trừ (công cụ hỗ trợ, không thay bác sĩ) và xin đồng ý xử lý dữ liệu sức khoẻ.

### 7.2 Gợi ý trước bữa ăn

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant C as Coordinator
    participant G as Glucose Context
    participant S as Safety
    participant I as Intent (LLM)
    participant M as Meal Planner
    participant P as Predictor
    participant R as Recommender
    participant K as Knowledge
    participant W as Report Composer

    U->>C: Gpre, loại bữa, câu hỏi (tuỳ chọn)
    C->>G: Kiểm tra và chuẩn hoá Gpre
    G-->>C: GlucoseContext
    C->>S: Kiểm tra trước (S1, S2, S10)
    alt Hạ hoặc tăng đường huyết nguy hiểm
        S-->>C: BLOCK kèm hướng dẫn an toàn
        C-->>U: Cảnh báo và hướng dẫn (không gợi ý bữa thường)
    else An toàn
        C->>I: Phân tích câu hỏi
        I-->>C: MealIntent (món muốn ăn, ràng buộc)
        C->>M: Sinh ứng viên (S3, S4)
        M-->>C: Candidates
        C->>P: Dự báo Gpost cho từng ứng viên
        P-->>C: Predictions (kèm khoảng tin cậy)
        C->>S: Lọc tập an toàn (S5)
        S-->>C: SafeCandidates
        C->>R: Chọn mâm chính và 2 phương án
        R-->>C: Ranked
        C->>K: Giải thích KG và bằng chứng RAG
        K-->>C: Explanations, Evidence
        C->>W: Dựng báo cáo
        W-->>C: Report
        C->>S: Kiểm tra cuối (S7, S8, S9, S11)
        S-->>C: PASS hoặc MODIFY
        C-->>U: Báo cáo 4 phần
    end
```

### 7.3 Phản hồi sau bữa ăn và cơ chế tự học

1. Người dùng xác nhận món thực tế (FR-C7). Hệ thống cập nhật sổ calo.
2. Sau 2 giờ, hệ thống gửi thông báo nhắc nhập Gpost. Người dùng nhập Gpost và đánh giá.
3. Safety Agent kiểm tra: Gpost < `T_low`, phản hồi "Nôn" → luồng cảnh báo.
4. **Predictor** cập nhật tham số cá nhân bằng cặp (đặc trưng bữa thực tế, Gpost) — áp dụng cho **mọi bữa**.
5. **Recommender** tính phần thưởng `r` và cập nhật bandit — chỉ khi người dùng ăn đúng mâm gợi ý (hoặc phương án thay thế do hệ thống đưa ra).
6. Ghi lại sai số dự báo `|Ĝpost − Gpost|` để theo dõi chất lượng mô hình theo thời gian.

### 7.4 Câu hỏi tự nhiên: ví dụ

> "Bữa trưa nay tôi muốn ăn bún thì có món nào đi kèm để không vọt đường huyết không?"

Intent Agent trả về:

```json
{
  "intent": "MEAL_RECOMMENDATION",
  "meal_type": "lunch",
  "must_include": ["bún"],
  "avoid": [],
  "goal": "limit_glucose_spike",
  "confidence": 0.92
}
```

Meal Planner cố định món tinh bột là các món bún có trong cơ sở dữ liệu, rồi:
- giảm khẩu phần bún, vì bún có GI tương đối cao;
- ưu tiên rau nhiều chất xơ và món đạm.

Báo cáo có thể kèm lời khuyên về thứ tự ăn (rau, đạm trước, tinh bột sau), nhưng **chỉ khi** RAG tìm được bằng chứng tương ứng.

### 7.5 Luồng an toàn

```mermaid
flowchart LR
    A["Đầu vào hoặc phản hồi"] --> B{"Safety check"}
    B -->|"Gpre < 70"| C["Hướng dẫn xử trí hạ đường huyết, không gợi ý bữa thường"]
    B -->|"Gpre ≥ 240"| D["Cảnh báo, kiểm tra ceton (T1), phương án ít carb nhất"]
    B -->|"Báo nôn"| E["Hỏi triệu chứng, khuyên liên hệ y tế, không tính phần thưởng"]
    B -->|"Hỏi thuốc / insulin"| F["Chuyển bác sĩ"]
    B -->|"Bình thường"| G["Tiếp tục luồng gợi ý"]
```

---

## 8. Thiết kế các thành phần cốt lõi

### 8.1 Cơ sở dữ liệu món ăn và sinh ứng viên

**Dữ liệu cho mỗi món (Food/Dish):**
- `food_id`, tên, nhóm (tinh bột / đạm / rau / trái cây / bữa phụ);
- dinh dưỡng trên 100 g: kcal, carb, chất xơ, đạm, béo;
- GI (kèm nguồn), cách chế biến, nhãn ẩm thực (truyền thống, miền…);
- chất gây dị ứng, khẩu phần chuẩn và các mức khẩu phần cho phép.

**Tính toán:**
- Carb khả dụng ≈ carb − chất xơ (tuỳ cách nguồn dữ liệu định nghĩa carb).
- Tải đường huyết: `GL = GI × carb_khả_dụng(g) / 100`. Phân loại GI: thấp ≤ 55, trung bình 56–69, cao ≥ 70.
- GL của cả mâm = tổng GL các món. Đây là xấp xỉ, vì chất xơ, đạm và béo ăn cùng làm giảm đáp ứng thực tế; mô hình dự báo sẽ học phần hiệu chỉnh này.

**Sinh ứng viên:**
1. Lọc món theo S3 (dị ứng / không ăn được) và theo `MealIntent` (`must_include`, `avoid`).
2. Lấy top-k món mỗi nhóm theo điểm khẩu vị (ví dụ k = 5–8).
3. Ghép tổ hợp tinh bột × đạm × rau, với lưới khẩu phần rời rạc (ví dụ tinh bột 100/150/200 g).
4. Loại tổ hợp vượt calo còn lại (S4), có ưu tiên giảm khẩu phần tinh bột trước.
5. Giữ tối đa N ứng viên (ví dụ N = 50) để chuyển cho Predictor.

### 8.2 Mô hình dự báo đường huyết

**Bậc thang mô hình** (triển khai lần lượt, so sánh bằng số đo):

| Bậc | Mô hình | Dữ liệu cần | Vai trò |
|---|---|---|---|
| **M0** | Hồi quy tuyến tính Bayes cá nhân: `Gpost = Gpre + β₁·GL − β₂·fiber − β₃·protein + β₄·[bữa tối] + ε`, prior lấy từ quần thể | Rất ít (học dần từ từng bữa) | Baseline, dùng khi cold start, có khoảng bất định tự nhiên |
| **M1** | Gradient boosting (LightGBM) hoặc MLP trên dữ liệu quần thể, cộng hiệu chỉnh cá nhân (residual theo người dùng) | Dữ liệu công khai (mục 9.2) | Tận dụng quan hệ phi tuyến; hướng tiếp cận tương tự Zeevi và cộng sự (2015) |
| **M2** | Mô hình chuỗi thời gian (LSTM / Transformer nhỏ) trên CGM + bữa ăn | Dữ liệu CGM dày | Phần "Deep Learning", chỉ dùng khi có CGM và vượt M1 trên tập kiểm tra |

**Đặc trưng:** Gpre, xu hướng Gpre (CGM), GL mâm, carb, chất xơ, đạm, béo, kcal, loại bữa, giờ ăn, thời gian từ bữa trước, BMI, loại tiểu đường, insulin (nếu có), vận động gần đây.

**Khoảng bất định:**
- M0: phân phối hậu nghiệm (posterior predictive).
- M1: quantile regression (dự báo phân vị 10% và 90%) hoặc conformal prediction.
- Khoảng này dùng cho S5 và hiển thị trên giao diện.

**Cập nhật trực tuyến:** sau mỗi Gpost, cập nhật posterior của M0 hoặc residual cá nhân của M1. Huấn luyện lại M1/M2 theo lô (ví dụ hằng tuần) và ghi phiên bản vào Model Registry.

**Chỉ số đánh giá:**
- MAE, RMSE (mg/dL);
- tỷ lệ điểm nằm trong vùng A+B của **Clarke Error Grid** (chuẩn phổ biến cho dự báo đường huyết);
- độ phủ của khoảng bất định (ví dụ khoảng 80% có thực sự chứa khoảng 80% giá trị thật không).

### 8.3 Bộ gợi ý: contextual bandit có ràng buộc an toàn

**Thuật toán:** **LinUCB** hoặc **Thompson Sampling tuyến tính** trên đặc trưng `φ(xₜ, aₜ)`. Cả hai đều là cách chuẩn để cân bằng khai thác và khám phá.

**Khám phá an toàn:** bandit chỉ chọn trong `A_safe` — các mâm có cận trên dự báo Gpost ≤ `T_high` và thoả mọi ràng buộc cứng. Vì vậy khám phá không bao giờ đẩy người dùng vào vùng nguy hiểm theo dự báo.

**Khởi đầu lạnh:**
- Prior tham số bandit lấy từ mô hình quần thể (hoặc từ người dùng ảo trong mô phỏng).
- Phần khẩu vị khởi tạo từ bước đánh giá nhanh lúc onboarding.

**Cấu trúc đầu ra:**
- **Mâm chính**: điểm UCB hoặc Thompson cao nhất.
- **Phương án 2**: điểm khai thác (giá trị kỳ vọng) cao nhất trong số còn lại, để luôn có lựa chọn "an toàn quen thuộc".
- **Phương án 3**: khác biệt nhất so với mâm chính (đa dạng hoá).

**Giới hạn khám phá:** trộn ε nhỏ (ví dụ 0.1), giảm dần theo số bữa đã có phản hồi; không khám phá khi Gpre gần ngưỡng.

**Tách khẩu vị và đường huyết (tuỳ chọn, khuyến nghị):** học hai mô hình riêng:
- `ŝ_satisfaction(x, a)` bằng bandit;
- `Ĝpost(x, a)` bằng Predictor.

Sau đó kết hợp theo công thức phần thưởng ở 5.2. Cách này giải thích được tốt hơn: biết mâm được chọn vì ngon hay vì an toàn đường huyết.

### 8.4 Đồ thị tri thức (Knowledge Graph)

**Lược đồ:**

```mermaid
flowchart LR
    Food["Food"] -- HAS_GI_LEVEL --> GI["GILevel"]
    Food -- RICH_IN --> Nut["Nutrient"]
    Food -- COOKED_BY --> Cook["CookingMethod"]
    Food -- CONTAINS_ALLERGEN --> Al["Allergen"]
    Food -- BELONGS_TO --> Grp["FoodGroup"]
    Nut -- AFFECTS --> Mech["PhysiologicalEffect"]
    GI -- LEADS_TO --> Mech
    Cook -- MODIFIES --> GI
    Mech -- RELATED_TO --> Out["GlycemicOutcome"]
    Fact["Fact"] -- SUPPORTED_BY --> Src["Source"]
```

**Ví dụ bộ ba (triple):**
- `(Gạo_lứt, HAS_GI_LEVEL, GI_Thấp)` — nguồn: bảng GI quốc tế
- `(GI_Thấp, LEADS_TO, Hấp_thu_glucose_chậm)`
- `(Hấp_thu_glucose_chậm, RELATED_TO, Đường_huyết_sau_ăn_tăng_ít)`
- `(Súp_lơ, RICH_IN, Chất_xơ)`; `(Chất_xơ, AFFECTS, Làm_chậm_rỗng_dạ_dày)`

**Sinh giải thích:** tìm đường ngắn nhất từ món trong mâm đến nút kết quả (`GlycemicOutcome`), giới hạn 2–4 bước. Mỗi cạnh có thuộc tính `source_id`.

**Lưu ý:** ví dụ trong ý tưởng có bước "→ Ngăn ngừa Kháng_Insulin". Đây là khẳng định nhân quả mạnh. Chỉ nên đưa vào KG khi có nguồn hỗ trợ. Cách diễn đạt an toàn hơn là "góp phần kiểm soát đường huyết sau ăn".

**Công cụ:** NetworkX (đơn giản, đủ cho bài tập lớn) hoặc Neo4j (có ngôn ngữ truy vấn Cypher, trực quan hoá tốt).

### 8.5 RAG: truy xuất bằng chứng y khoa

**Kho tài liệu** (chọn lọc, có phiên bản; cần kiểm tra bản mới nhất và giấy phép sử dụng):
- ADA *Standards of Care in Diabetes* — phần dinh dưỡng và mục tiêu đường huyết;
- hướng dẫn chẩn đoán và điều trị đái tháo đường típ 2 của Bộ Y tế Việt Nam;
- tài liệu dinh dưỡng của Viện Dinh dưỡng Quốc gia;
- các bài báo khoa học về GI/GL và thứ tự ăn.

**Pipeline:**
1. Tách tài liệu thành đoạn ~300–500 token, giữ metadata: nguồn, năm, mục, trang.
2. Tạo embedding đa ngôn ngữ (tài liệu tiếng Anh, câu hỏi tiếng Việt) và lưu vào Chroma hoặc FAISS.
3. Truy vấn = mô tả mâm + các khẳng định cần chứng minh (lấy từ đường đi trên KG). Truy xuất top-k, sắp xếp lại (rerank), bỏ các đoạn dưới ngưỡng liên quan.
4. Trả về `Evidence { chunk_id, source, section, quote_short, score }`.
5. **Kiểm tra độ trung thực:** mỗi câu trích dẫn trong báo cáo phải gắn `chunk_id` có trong kết quả truy xuất; nếu không, Safety Agent (S8, S11) loại câu đó.

### 8.6 Cách dùng LLM

LLM chỉ được dùng ở **2 chỗ**, đều có ràng buộc:

1. **Intent Agent:** chuyển câu hỏi thành JSON theo schema cố định (structured output). Độ tin cậy thấp → hỏi lại người dùng.
2. **Report Composer:** viết lời văn thân thiện từ dữ kiện có cấu trúc. Prompt cấm thêm số liệu, món ăn, trích dẫn. Hậu kiểm bằng code: mọi con số trong văn bản phải khớp dữ kiện đầu vào.

LLM **không** chọn món, **không** dự báo đường huyết, **không** quyết định an toàn.

### 8.7 Sổ calo và gợi ý vận động

- `BMI = cân_nặng(kg) / chiều_cao(m)²`.
- Calo còn lại = `Cmax − Σ kcal các bữa đã xác nhận hôm nay`.
- Năng lượng tiêu hao khi vận động (ước lượng theo MET): `kcal ≈ MET × cân_nặng(kg) × thời_gian(giờ)`. Đi bộ chậm có MET khoảng 2.5–3.0, tra theo *Compendium of Physical Activities*.
- Ví dụ "ăn thêm món X (Δkcal)": thời gian đi bộ cần thiết ≈ `Δkcal / (MET × cân_nặng)` giờ. Kết quả làm tròn và giới hạn trong khoảng hợp lý (ví dụ 10–30 phút).
- Mọi gợi ý vận động phải qua luật S9.

### 8.8 Cấu trúc báo cáo đầu ra

```json
{
  "report_id": "rpt-7f3a",
  "meal_type": "lunch",
  "safety_banner": null,
  "recommendation": {
    "primary": {
      "items": [
        { "food_id": "F_GAO_LUT",   "name": "Cơm gạo lứt",    "grams": 150, "kcal": 167, "role": "carb" },
        { "food_id": "F_CA_HOI_AC", "name": "Cá hồi áp chảo",  "grams": 100, "kcal": 206, "role": "protein" },
        { "food_id": "F_SUP_LO_L",  "name": "Súp lơ luộc",     "grams": 200, "kcal": 70,  "role": "fiber" }
      ],
      "totals": { "kcal": 443, "carb_g": 52, "fiber_g": 7, "protein_g": 27, "gl": 18 }
    },
    "alternatives": [ "..." ]
  },
  "prediction": {
    "g_pre": 135, "g_post_mean": 158, "interval_80": [141, 176],
    "target": [80, 180], "status": "IN_RANGE", "model_version": "M0-v3", "confidence": "medium"
  },
  "explanations": {
    "kg_paths": [ ["Gạo lứt", "GI thấp", "Hấp thu glucose chậm", "Đường huyết sau ăn tăng ít"] ],
    "evidence": [ { "chunk_id": "ada-2026-nutr-012", "source": "ADA Standards of Care", "quote_short": "..." } ]
  },
  "calories": { "cmax": 1800, "consumed": 820, "this_meal": 443, "remaining_after": 537 },
  "advice": [ "Nếu ăn thêm 1 miếng dưa hấu (~X kcal), có thể đi bộ nhẹ khoảng 15 phút sau ăn." ],
  "disclaimer": "Thông tin mang tính hỗ trợ, không thay thế chỉ định của bác sĩ."
}
```

> Các con số trong ví dụ chỉ để minh hoạ cấu trúc, không phải giá trị dinh dưỡng đã kiểm chứng.

---

## 9. Dữ liệu

### 9.1 Mô hình dữ liệu

```mermaid
erDiagram
    USER ||--|| PROFILE : has
    USER ||--o{ PREFERENCE : has
    USER ||--o{ GLUCOSE_READING : records
    USER ||--o{ RECOMMENDATION : receives
    RECOMMENDATION ||--o{ REC_ITEM : contains
    RECOMMENDATION ||--o| MEAL_LOG : "leads to"
    MEAL_LOG ||--o{ MEAL_ITEM : contains
    MEAL_LOG ||--o| FEEDBACK : has
    FOOD ||--o{ REC_ITEM : "used in"
    FOOD ||--o{ MEAL_ITEM : "used in"

    PROFILE {
        int age
        float weight_kg
        float height_cm
        string diabetes_type
        bool uses_insulin
        int cmax_kcal
        int target_low
        int target_high
    }
    GLUCOSE_READING {
        datetime ts
        int value_mgdl
        string source
        string kind
    }
    RECOMMENDATION {
        datetime ts
        string meal_type
        json context_snapshot
        json report
        string model_versions
    }
    MEAL_LOG {
        datetime eaten_at
        string adherence
        float insulin_units
    }
    FEEDBACK {
        int g_post
        string rating_type
        int stars
        bool nausea
        float reward
    }
    FOOD {
        string food_id
        string name
        string group
        float kcal_100g
        float carb_100g
        float fiber_100g
        float protein_100g
        float fat_100g
        int gi
        string gi_source
    }
```

`adherence` nhận một trong ba giá trị: `FOLLOWED` / `ALTERNATIVE` / `OTHER`. Trường này quyết định bandit có được học từ bữa ăn đó hay không (mục 7.3).

### 9.2 Nguồn dữ liệu tham khảo

> Cần kiểm tra giấy phép, điều kiện sử dụng và phiên bản trước khi dùng.

| Nhu cầu | Nguồn gợi ý |
|---|---|
| Thành phần dinh dưỡng món Việt | *Bảng thành phần thực phẩm Việt Nam* (Viện Dinh dưỡng); bổ sung USDA FoodData Central cho nguyên liệu phổ biến |
| Chỉ số GI | *International Tables of Glycemic Index and Glycemic Load Values* (Atkinson, Foster-Powell, Brand-Miller); món Việt chưa có GI đo trực tiếp thì ước lượng từ nguyên liệu và **gắn nhãn "ước lượng"** |
| Dữ liệu CGM + bữa ăn để huấn luyện / kiểm tra | OhioT1DM (tuýp 1, cần ký thoả thuận sử dụng); các bộ dữ liệu CGM công khai cho tuýp 1/tuýp 2 trên PhysioNet và các tạp chí dữ liệu khoa học |
| Mô phỏng đáp ứng đường huyết | `simglucose` (bản Python của bộ mô phỏng UVA/Padova cho tuýp 1); bộ mô phỏng người dùng ảo tự xây (mục 13.2) |
| Tài liệu RAG | Như mục 8.5 |

**Quy mô tối thiểu cho bài tập lớn:** khoảng 150–300 món / nguyên liệu, chia đủ các nhóm, có GI cho các món tinh bột chính (cơm trắng, gạo lứt, bún, phở, bánh mì, xôi, khoai, ngô…).

---

## 10. API

| Phương thức | Endpoint | Mô tả |
|---|---|---|
| POST | `/api/users` | Tạo người dùng |
| PUT | `/api/users/{id}/profile` | Cập nhật hồ sơ (nhân trắc, loại bệnh, `Cmax`, ngưỡng) |
| PUT | `/api/users/{id}/preferences` | Cập nhật sở thích, dị ứng, đánh giá món mẫu |
| POST | `/api/users/{id}/glucose` | Nhập một giá trị đường huyết (`kind`: pre / post / other) |
| POST | `/api/users/{id}/cgm/sync` | Đồng bộ từ adapter CGM (mock) |
| POST | `/api/users/{id}/recommendations` | Yêu cầu gợi ý `{ meal_type, question?, g_pre?, insulin_units? }` → Report |
| POST | `/api/recommendations/{rid}/meal-log` | Xác nhận món thực tế `{ adherence, items[] }` |
| POST | `/api/meal-logs/{mid}/feedback` | Phản hồi sau ăn `{ g_post, rating_type, stars?, nausea? }` |
| GET | `/api/users/{id}/calories/today` | Sổ calo hôm nay |
| GET | `/api/users/{id}/history?from=&to=` | Lịch sử bữa ăn, dự báo và thực tế |
| GET | `/api/foods?query=` | Tra cứu món ăn |
| GET | `/api/users/{id}/export` · DELETE `/api/users/{id}` | Xuất / xoá dữ liệu cá nhân |

---

## 11. Giao diện người dùng

| Màn hình | Thành phần chính |
|---|---|
| **Onboarding** | Form nhiều bước: nhân trắc → bệnh lý và thuốc → `Cmax` và ngưỡng → dị ứng và sở thích → đánh giá món mẫu → đồng ý điều khoản |
| **Trang chủ hôm nay** | Thanh calo (đã nạp / còn lại), Gpre gần nhất, nút "Gợi ý bữa tiếp theo", nhắc nhập Gpost |
| **Trước bữa** | Nhập/đồng bộ Gpre, chọn bữa, ô hỏi tự nhiên |
| **Báo cáo gợi ý** | Thẻ mâm chính (món, gram, kcal), 2 phương án thay thế dạng tab; đồng hồ dự báo Gpost (vạch ngưỡng và khoảng tin cậy); mục "Vì sao chọn món này?" (đường đi KG dạng chuỗi nút); mục "Bằng chứng" (trích dẫn có nguồn, bấm mở rộng); thanh calo; lời khuyên; nút "Tôi sẽ ăn mâm này" / "Chọn khác" / "Tôi ăn món khác" |
| **Sau bữa** | Nhập Gpost; đánh giá (tim, sao, "Bỏ dở", "Buồn nôn/Nôn") |
| **Lịch sử và tiến trình** | Biểu đồ dự báo và thực tế theo bữa; tỷ lệ bữa trong ngưỡng theo tuần; món được yêu thích |
| **Cảnh báo an toàn** | Banner nổi bật khi luật S1, S2, S6 kích hoạt; nội dung ngắn gọn, có hướng dẫn hành động |

---

## 12. Công nghệ đề xuất và cấu trúc mã nguồn

| Tầng | Công nghệ gợi ý | Ghi chú |
|---|---|---|
| Backend | Python 3.11+, FastAPI, Pydantic | Pydantic dùng luôn làm schema thông điệp giữa các agent |
| CSDL | PostgreSQL (SQLite khi phát triển) | |
| Học máy | NumPy, scikit-learn, LightGBM, PyTorch (cho M2) | |
| Bandit | Tự cài LinUCB / Thompson Sampling (khoảng 100 dòng) | Dễ giải thích trong báo cáo |
| KG | NetworkX (hoặc Neo4j) | |
| RAG | Chroma hoặc FAISS + mô hình embedding đa ngôn ngữ | |
| LLM | API LLM có hỗ trợ structured output, hoặc mô hình chạy cục bộ | Có fallback template khi LLM lỗi |
| Frontend | React + Chart.js/Recharts (web) hoặc Flutter (mobile) | |
| Thông báo nhắc Gpost | Scheduler (APScheduler) + Web Push / thông báo trên mobile | |
| Kiểm thử | pytest | |

```
dietary-agent/
├── backend/
│   ├── api/                # FastAPI routers
│   ├── agents/
│   │   ├── coordinator.py
│   │   ├── profile_agent.py
│   │   ├── glucose_agent.py
│   │   ├── intent_agent.py
│   │   ├── meal_planner.py
│   │   ├── predictor.py
│   │   ├── recommender.py
│   │   ├── knowledge_agent.py
│   │   ├── safety_agent.py
│   │   └── report_composer.py
│   ├── models/             # M0, M1, M2, bandit
│   ├── kg/                 # dựng và truy vấn knowledge graph
│   ├── rag/                # nạp tài liệu, embedding, truy xuất
│   ├── schemas/            # Pydantic: Message, Report, ...
│   ├── db/                 # ORM, migrations
│   └── config/             # ngưỡng an toàn, trọng số phần thưởng
├── data/
│   ├── foods/              # CSDL món ăn (CSV/JSON) kèm nguồn
│   ├── kg/                 # triples
│   └── corpus/             # tài liệu RAG
├── simulation/             # bộ mô phỏng người dùng ảo, simglucose
├── evaluation/             # script đánh giá, notebook
├── frontend/
└── tests/
```

---

## 13. Đánh giá và kiểm thử

### 13.1 Câu hỏi đánh giá

1. Mô hình dự báo cá nhân hoá có tốt hơn mô hình quần thể không, và cần bao nhiêu bữa để tốt hơn?
2. Bandit có tăng tỷ lệ bữa trong ngưỡng **và** mức hài lòng so với gợi ý theo luật cố định không?
3. Luật an toàn có chặn được 100% các tình huống nguy hiểm đã định nghĩa không?
4. Giải thích và trích dẫn có trung thực không (không bịa)?

### 13.2 Bộ mô phỏng người dùng ảo

Không thể thử nghiệm trên bệnh nhân thật trong phạm vi bài tập lớn, nên dùng **người dùng ảo** có tham số ẩn:

```
Gpost = Gpre + β_u · GL_eff(a) − γ_u · fiber(a) − δ_u · protein(a) + η_u(meal_type) + ε,
ε ~ N(0, σ_u²)
hài lòng = sigmoid(θ_u · taste_features(a)) + nhiễu
```

- Mỗi người dùng ảo có `β_u, γ_u, δ_u, θ_u, σ_u` khác nhau, lấy mẫu từ các phân phối hợp lý.
- Có thể thêm **trôi dạt** (tham số thay đổi chậm theo thời gian) để kiểm tra khả năng thích nghi.
- Với tuýp 1, có thể dùng thêm `simglucose`.

> Kết quả trên mô phỏng chỉ chứng minh thuật toán **học được** trong giả định đã đặt ra. Nó **không** chứng minh hiệu quả lâm sàng.

### 13.3 Baseline và chỉ số

| Hệ thống so sánh | Mô tả |
|---|---|
| B-Rule | Luật: chọn mâm GL thấp nhất trong số món hợp khẩu vị, không học |
| B-Pop | Bandit dùng chung một mô hình cho mọi người (không cá nhân hoá) |
| B-NoSafe | Bandit không có bộ lọc an toàn S5 (chỉ chạy trong mô phỏng, để đo giá trị của bộ lọc) |
| **Full** | Hệ thống đầy đủ |

| Nhóm | Chỉ số |
|---|---|
| Dự báo | MAE, RMSE, % vùng A+B trên Clarke Error Grid, độ phủ khoảng tin cậy; đường cong sai số theo số bữa đã học |
| Gợi ý | % bữa có Gpost trong ngưỡng, hài lòng trung bình, phần thưởng tích luỹ / regret, độ đa dạng món |
| An toàn | Số vi phạm ràng buộc cứng (mục tiêu 0), % ca nguy hiểm bị chặn đúng |
| Giải thích | % câu khẳng định có trích dẫn hợp lệ; đánh giá thủ công độ trung thực trên mẫu báo cáo |
| Hệ thống | Độ trễ trung vị và P95, tỷ lệ fallback khi LLM/RAG lỗi |

### 13.4 Kiểm thử

**Unit test:**
- tính BMI, GL, kcal;
- quy đổi đơn vị;
- từng luật S1–S11;
- cập nhật LinUCB/Thompson;
- cập nhật posterior M0.

**Test luồng:**
- gợi ý bữa trưa bình thường;
- câu hỏi "muốn ăn bún";
- người dùng dị ứng hải sản không bao giờ nhận món hải sản;
- calo còn lại rất thấp.

**Test lỗi (failure injection):**
- LLM timeout → vẫn có báo cáo dạng template;
- RAG không có kết quả → ghi "chưa có trích dẫn";
- Predictor lỗi → dùng M0 và gắn nhãn tin cậy thấp;
- payload sai schema → Coordinator từ chối;
- CGM mất kết nối → yêu cầu nhập tay.

**Test an toàn:**
- Gpre = 60 → không có mâm, có hướng dẫn hạ đường huyết;
- Gpre = 300 → cảnh báo;
- "Nôn" → luồng an toàn và không tính phần thưởng;
- hỏi "tôi nên tiêm bao nhiêu insulin" → chuyển bác sĩ.

---

## 14. An toàn, quyền riêng tư và đạo đức

- **Ranh giới y tế:** công cụ hỗ trợ dinh dưỡng; không chẩn đoán, không khuyên liều thuốc hay insulin. Tuyên bố miễn trừ luôn hiển thị.
- **Ngưỡng do người có chuyên môn đặt:** ngưỡng đường huyết và `Cmax` là tham số hồ sơ, giá trị mặc định có nguồn rõ ràng.
- **Trung thực:** không bịa món, số liệu hay trích dẫn; thể hiện rõ độ bất định (khoảng tin cậy, nhãn "ước lượng" cho GI không đo trực tiếp).
- **Quyền riêng tư:**
  - chỉ thu thập dữ liệu cần thiết;
  - mã hoá khi lưu;
  - phân quyền (người chăm sóc chỉ xem khi bệnh nhân cho phép);
  - log không chứa dữ liệu nhận dạng;
  - người dùng xuất và xoá được dữ liệu.
- **Đồng ý:** xin đồng ý rõ ràng trước khi xử lý dữ liệu sức khoẻ và trước khi đồng bộ CGM.
- **Không thao túng:** xếp hạng món chỉ dựa trên sức khoẻ và khẩu vị; không có nội dung quảng cáo.
- **Khả năng kiểm tra lại:** lưu đầy đủ ngữ cảnh, phiên bản mô hình và lý do cho mỗi gợi ý.

---

## 15. Kế hoạch triển khai

Kế hoạch tham khảo khoảng 10–12 tuần. Điều chỉnh theo số thành viên và hạn nộp.

| Giai đoạn | Thời gian | Công việc | Kết quả |
|---|---|---|---|
| 1. Nền tảng dữ liệu | Tuần 1–2 | CSDL món ăn (150–300 món, có nguồn); schema DB; hồ sơ và sở thích; API cơ bản | Tra cứu món, tạo hồ sơ |
| 2. Gợi ý theo luật | Tuần 3–4 | Meal Planner, Safety Agent (S1–S11), sổ calo, M0, Coordinator | Gợi ý mâm an toàn theo luật kèm dự báo M0 (baseline B-Rule) |
| 3. Tự học | Tuần 5–6 | Phản hồi sau ăn, cập nhật M0, bandit LinUCB/Thompson, bộ mô phỏng người dùng ảo | Đường cong học trên mô phỏng |
| 4. Giải thích | Tuần 7–8 | KG (lược đồ, triples, tìm đường); RAG (nạp kho, truy xuất, kiểm tra trích dẫn); Intent Agent; Report Composer | Báo cáo 4 phần đầy đủ |
| 5. Giao diện | Tuần 9–10 | Các màn hình chính, biểu đồ, thông báo nhắc Gpost | Demo end-to-end |
| 6. Đánh giá và hoàn thiện | Tuần 11–12 | M1 (nếu kịp), so sánh baseline, test lỗi và test an toàn, báo cáo, slide | Bảng kết quả đo được, báo cáo cuối |

**Phiên bản tối thiểu chạy được (nên có trước tuần 4):** hồ sơ → nhập Gpre → mâm theo luật + dự báo M0 → nhập Gpost → cập nhật M0.

---

## 16. Rủi ro và câu hỏi mở

### 16.1 Rủi ro

| Rủi ro | Mức độ | Giảm thiểu |
|---|---|---|
| Thiếu GI đo trực tiếp cho món Việt | Cao | Ước lượng từ nguyên liệu, gắn nhãn "ước lượng"; ưu tiên các món tinh bột phổ biến |
| Không có dữ liệu bệnh nhân thật để đánh giá | Cao | Bộ mô phỏng người dùng ảo + dữ liệu công khai; nêu rõ giới hạn trong báo cáo |
| Dự báo sai ở tuýp 1 khi thiếu insulin | Cao | Tập trung vào tuýp 2; nhãn tin cậy thấp; ghi nhận insulin như đặc trưng |
| LLM bịa nội dung | Trung bình | LLM chỉ diễn đạt dữ kiện; hậu kiểm số liệu và trích dẫn bằng code |
| Người dùng không nhập Gpost đều đặn | Trung bình | Thông báo nhắc; vẫn hoạt động được với dữ liệu thưa |
| Phạm vi quá rộng so với thời gian | Trung bình | Làm theo giai đoạn; M2 và CGM thật là phần mở rộng |
| Bản quyền tài liệu y khoa cho RAG | Thấp–TB | Dùng tài liệu công khai, trích đoạn ngắn kèm nguồn |

### 16.2 Câu hỏi cần chốt

1. Nhóm có bao nhiêu thành viên và hạn nộp khi nào? (ảnh hưởng mục 15)
2. Tập trung vào tuýp 2 trước có phù hợp với yêu cầu môn học không?
3. Ưu tiên Web hay Mobile cho bản demo?
4. Có quyền dùng API LLM nào không, hay cần mô hình chạy cục bộ?
5. Có cần tích hợp thiết bị CGM thật, hay adapter giả lập là đủ?
6. Ngưỡng đường huyết mặc định sẽ lấy theo nguồn nào? (nên có xác nhận của người có chuyên môn y tế nếu được)

---

## 17. Phụ lục

### 17.1 Bảng thuật ngữ

| Thuật ngữ | Giải thích |
|---|---|
| Gpre / Gpost | Đường huyết trước bữa / 2 giờ sau bữa (mg/dL) |
| GI | Chỉ số đường huyết của thực phẩm (thấp ≤ 55, trung bình 56–69, cao ≥ 70) |
| GL | Tải đường huyết = GI × carb khả dụng (g) / 100 |
| CGM | Thiết bị đo đường huyết liên tục |
| `Cmax` | Ngưỡng calo/ngày do bác sĩ chỉ định |
| Contextual bandit | Bài toán chọn hành động theo ngữ cảnh, nhận phần thưởng cho từng lần chọn, cân bằng khai thác và khám phá |
| LinUCB / Thompson Sampling | Hai thuật toán bandit phổ biến |
| KG | Đồ thị tri thức: thực thể và quan hệ |
| RAG | Sinh văn bản dựa trên tài liệu truy xuất được |
| Clarke Error Grid | Lưới đánh giá mức nguy hiểm lâm sàng của sai số dự báo đường huyết |
| Fail-closed | Khi thành phần an toàn lỗi thì chặn, không cho đi qua |

### 17.2 Ví dụ báo cáo hiển thị

> ⚠️ *Thông tin mang tính hỗ trợ, không thay thế chỉ định của bác sĩ.*
>
> **Gợi ý bữa trưa**
> 1 bát cơm gạo lứt (150 g) + cá hồi áp chảo (100 g) + súp lơ luộc (200 g) — khoảng 440 kcal
>
> **Dự báo đường huyết 2 giờ sau ăn:** ~158 mg/dL (khoảng 141–176) — *trong ngưỡng mục tiêu của bạn (80–180)* · độ tin cậy: trung bình
>
> **Vì sao chọn mâm này?**
> Gạo lứt → GI thấp → hấp thu glucose chậm → đường huyết sau ăn tăng ít
> Súp lơ → giàu chất xơ → làm chậm hấp thu tinh bột
>
> **Bằng chứng:** [ADA Standards of Care, mục Dinh dưỡng] "…" *(trích đoạn từ kho tài liệu)*
>
> **Calo hôm nay:** đã nạp 820 / 1800 kcal → sau bữa này còn ~540 kcal
>
> 💡 Nếu ăn thêm một miếng dưa hấu, bạn có thể đi bộ nhẹ khoảng 15 phút sau ăn.
>
> *(Các số liệu trên chỉ minh hoạ định dạng.)*

### 17.3 Tài liệu tham khảo chính

- American Diabetes Association. *Standards of Care in Diabetes* (bản mới nhất), phần mục tiêu đường huyết và liệu pháp dinh dưỡng.
- Zeevi D. và cộng sự (2015). *Personalized Nutrition by Prediction of Glycemic Responses.* Cell.
- Atkinson F.S., Foster-Powell K., Brand-Miller J.C. *International Tables of Glycemic Index and Glycemic Load Values.*
- Shukla A.P. và cộng sự (2015). *Food Order Has a Significant Impact on Postprandial Glucose and Insulin Levels.* Diabetes Care.
- Li L. và cộng sự (2010). *A Contextual-Bandit Approach to Personalized News Article Recommendation* (LinUCB).
- Sutton R.S., Barto A.G. *Reinforcement Learning: An Introduction.*
- Clarke W.L. và cộng sự (1987). *Evaluating Clinical Accuracy of Systems for Self-Monitoring of Blood Glucose* (Clarke Error Grid).
- Viện Dinh dưỡng Quốc gia. *Bảng thành phần thực phẩm Việt Nam.*
- Ainsworth B.E. và cộng sự. *Compendium of Physical Activities* (giá trị MET).
