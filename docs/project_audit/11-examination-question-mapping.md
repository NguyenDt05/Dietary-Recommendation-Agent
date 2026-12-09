# 11 · Đối chiếu ngân hàng câu hỏi vấn đáp

Đối chiếu nguyên văn tiếng Việt của bản song ngữ Ngan_hang_51_cau_hoi_Anh_Viet.docx. Tệp nằm bên cạnh repository. Phiên bản đọc có SHA-256 `01a261636707d679d0216c2e9559740ef5f10f451a7aa1111b7ac89c357a8581`.

## Câu 1–10 · Học máy và học sâu

| Câu | Nguyên văn tiếng Việt | Đối chiếu và chuẩn bị |
| --- | --- | --- |
| 1 | Giải thích khái niệm Học máy (Machine Learning). Phân biệt học có giám sát, học không giám sát và học tăng cường. Đưa ra một ví dụ thực tế cho mỗi phương pháp. | M0/M1 cho hồi quy có giám sát. Bandit là ví dụ học từ phản hồi. Học không giám sát thuộc phần lý thuyết. |
| 2 | Mô tả quy trình hoàn chỉnh để phát triển một mô hình dự đoán bằng Học máy. Giải thích các bước thu thập dữ liệu, tiền xử lý, xây dựng đặc trưng (feature engineering), huấn luyện mô hình, xác thực và kiểm thử. | Dùng pipeline CGMacros, tạo đặc trưng, tách tập theo cá thể, huấn luyện đã lưu và inference. |
| 3 | Phân loại (classification) và hồi quy (regression) khác nhau như thế nào? Giải thích sự khác biệt thông qua các bài toán dự đoán bệnh tiểu đường, dự đoán chứng khoán và dự đoán giá nhà. | Dự báo glucose sau ăn là hồi quy, còn dự đoán nguy cơ bệnh là bài toán phân loại. Ví dụ giá nhà/chứng khoán thuộc lý thuyết. |
| 4 | Giải thích kiến trúc của mạng nơ-ron nhân tạo (ANN). Các lớp đầu vào, lớp ẩn, lớp đầu ra, trọng số (weights) và hệ số chệch (biases) có vai trò gì? | Minh họa input, hidden, output, weights và biases từ MLP PyTorch. |
| 5 | Giải thích quá trình lan truyền xuôi (forward propagation) và lan truyền ngược (backpropagation) trong mạng nơ-ron. Gradient được tính toán và sử dụng như thế nào để cập nhật các tham số của mạng? | Giải thích forward/backprop bằng đồ thị tính toán PyTorch, trình bày mã huấn luyện hiện có. |
| 6 | Hàm mất mát (loss function) là gì? Giải thích sự khác biệt giữa sai số bình phương trung bình (MSE), Binary Cross-Entropy và Categorical Cross-Entropy. Đưa ra một ứng dụng phù hợp cho mỗi hàm. | MSE/BCE/CCE thuộc phần lý thuyết. Đối chiếu loss thực tế trong train_mlp.py khi thuyết trình. |
| 7 | Giải thích thuật toán hạ gradient (Gradient Descent) và các biến thể của nó: Batch Gradient Descent, Stochastic Gradient Descent và Mini-Batch Gradient Descent. Tốc độ học (learning rate) có vai trò gì? | Giải thích Batch, SGD, Mini-Batch và learning rate. Liên hệ DataLoader và optimizer khi phù hợp. |
| 8 | Quá khớp (overfitting) và thiếu khớp (underfitting) là gì? Giải thích cách sử dụng các tập dữ liệu huấn luyện (training), xác thực (validation) và kiểm thử (testing). Thảo luận về chính quy hóa (regularization), dropout và dừng sớm (early stopping). | Giải thích ba tập và overfitting/underfitting. Phân biệt kỹ thuật lý thuyết với kỹ thuật dùng trong train_mlp.py. |
| 9 | Bạn đánh giá một mô hình phân loại như thế nào? Giải thích accuracy (độ chính xác tổng thể), precision (độ chính xác của dự đoán dương), recall (độ bao phủ), F1-score và ma trận nhầm lẫn (confusion matrix). Tại sao accuracy có thể gây hiểu nhầm đối với các tập dữ liệu bệnh tiểu đường mất cân bằng? | Lý thuyết phân loại và mất cân bằng. MAE/RMSE dùng cho dự báo hồi quy trong repo. |
| 10 | So sánh các mô hình phân loại và hồi quy trong các ứng dụng thực tế. Giải thích những thách thức chính khi triển khai một mô hình Học sâu đã được huấn luyện dưới dạng ứng dụng web hoặc API trong thực tế. | Dùng checkpoint M1, API, fallback M0 và các ràng buộc đầu vào, độ tin cậy. |

## Câu 11–18 · CNN, RNN và LSTM

| Câu | Nguyên văn tiếng Việt | Đối chiếu và chuẩn bị |
| --- | --- | --- |
| 11 | Giải thích kiến trúc của mạng nơ-ron tích chập (CNN). Lớp tích chập, bộ lọc (filter), bản đồ đặc trưng (feature map), hàm kích hoạt và lớp pooling là gì? | Lý thuyết CNN, filter, feature map, activation, pooling. |
| 12 | Giải thích cách hoạt động của phép tích chập. Mô tả vai trò của kích thước kernel, bước trượt (stride), phần đệm (padding) và số lượng bộ lọc. | Lý thuyết phép tích chập, kernel, stride, padding và số filter. |
| 13 | Tại sao CNN hiệu quả trong phân loại ảnh? Giải thích cách CNN học các đặc trưng ở nhiều cấp độ khác nhau, từ các mẫu cơ bản đến các cấu trúc phức tạp. | Lý thuyết phân cấp đặc trưng ảnh trong CNN. |
| 14 | Mô tả quy trình phát triển một ứng dụng phân loại ảnh dựa trên CNN. Giải thích các bước tiền xử lý ảnh, huấn luyện, xác thực, suy luận (inference) và triển khai. | Lý thuyết pipeline huấn luyện và triển khai CNN phân loại ảnh. |
| 15 | Mạng nơ-ron hồi tiếp (RNN) là gì? Giải thích trạng thái ẩn (hidden state) của RNN và cách thông tin được truyền qua một chuỗi. | Lý thuyết RNN, hidden state và truyền thông tin theo chuỗi. |
| 16 | Hiện tượng tiêu biến gradient (vanishing gradient) và bùng nổ gradient (exploding gradient) trong RNN là gì? Tại sao những vấn đề này ảnh hưởng đến khả năng học các phụ thuộc dài hạn? | Lý thuyết gradient tiêu biến/bùng nổ và phụ thuộc dài. |
| 17 | Giải thích kiến trúc mạng bộ nhớ dài-ngắn hạn (Long Short-Term Memory – LSTM). Mô tả chức năng của cổng quên (forget gate), cổng đầu vào (input gate), cổng đầu ra (output gate), trạng thái tế bào (cell state) và trạng thái ẩn (hidden state). | Lý thuyết các cổng và cell state/hidden state của LSTM. |
| 18 | So sánh RNN, LSTM và CNN. Thảo luận về điểm mạnh, hạn chế và các ứng dụng phù hợp của chúng. Giải thích tại sao RNN hoặc LSTM có thể phù hợp với bài toán dự đoán chuỗi thời gian chứng khoán. | Lý thuyết so sánh CNN/RNN/LSTM và chuỗi thời gian. |

## Câu 19–28 · KG, Neo4j và RAG

| Câu | Nguyên văn tiếng Việt | Đối chiếu và chuẩn bị |
| --- | --- | --- |
| 19 | Đồ thị tri thức (Knowledge Graph) là gì? Giải thích các khái niệm thực thể, mối quan hệ, thuộc tính (properties) và đặc tính (attributes). Đưa ra một ví dụ trong lĩnh vực bệnh tiểu đường. | Ví dụ Food, NutrientProperty và outcome, cạnh có type, đơn vị và nguồn. [Đồ thị](../../backend/app/kg/graph.py) |
| 20 | Giải thích cách biểu diễn tri thức dưới dạng đồ thị bằng các bộ ba chủ thể – vị từ – đối tượng (subject–predicate–object). Xây dựng ít nhất năm bộ ba cho một đồ thị tri thức đơn giản về bệnh tiểu đường. | Lấy tối thiểu năm bộ ba từ đường gạo lứt bốn cạnh và cạnh HAS_NUTRIENT hoặc HAS_NUTRITION_SOURCE. [Cypher](../project_completion/CYPHER_EXAMPLES.md) |
| 21 | Neo4j là gì? Giải thích mô hình đồ thị thuộc tính (property graph). Các nút, mối quan hệ và thuộc tính được lưu trữ và biểu diễn như thế nào? | Node và relationship có thuộc tính, nhãn Food/KGNode, type HAS_NUTRIENT. [Property graph](../project_completion/CYPHER_EXAMPLES.md) |
| 22 | Giải thích những kiến thức cơ bản về ngôn ngữ truy vấn Cypher. Viết các truy vấn Cypher để tạo một bệnh nhân (Patient), một bệnh (Disease) và một mối quan hệ giữa chúng. Sau đó truy xuất thông tin tương ứng. | Chạy CREATE, MERGE, MATCH, WHERE và SET với Patient/Disease demo cô lập. [Ví dụ](../project_completion/CYPHER_EXAMPLES.md) |
| 23 | Thiết kế một đồ thị tri thức đơn giản về bệnh tiểu đường. Xác định các thực thể và mối quan hệ phù hợp giữa bệnh nhân, triệu chứng, yếu tố nguy cơ, các chỉ số đo lường, bệnh lý và các khuyến nghị. | Thiết kế lý thuyết Patient–Measurement–Symptom–RiskFactor–Disease–Recommendation. Đồ thị hiện có tập trung thực phẩm, dinh dưỡng và outcome. [Schema](../../backend/app/kg/graph.py) |
| 24 | Giải thích cách Neo4j có thể hỗ trợ truy xuất tri thức và suy luận. Đưa ra một ví dụ về việc duyệt qua nhiều mối quan hệ để truy xuất thông tin liên quan. | Neo4j trả đường gạo lứt bốn bước và nguồn cạnh. [Bằng chứng](../../evaluation/project_completion/neo4j_cypher_shell.txt) |
| 25 | Sinh tăng cường bằng truy xuất (Retrieval-Augmented Generation – RAG) là gì? Giải thích tại sao hệ thống RAG kết hợp truy xuất thông tin với mô hình ngôn ngữ lớn (LLM). | Giải thích tìm bằng chứng trước khi DeepSeek chọn đoạn trả lời. [Smoke](../../evaluation/project_completion/deepseek_smoke.json) |
| 26 | Mô tả kiến trúc hoàn chỉnh của một hệ thống RAG. Giải thích các bước nạp tài liệu (document ingestion), chia nhỏ văn bản (chunking), tạo embedding, lưu trữ vector, truy xuất thông tin và sinh câu trả lời. | Parser, 35 chunk, BM25, E5 384 chiều, exact search, prompt, kiểm citation và claim. [Retrieval](../../backend/app/rag/ranking.py) |
| 27 | So sánh truy xuất theo từ khóa truyền thống, tìm kiếm theo độ tương đồng vector và truy xuất bằng đồ thị tri thức. Ưu điểm và hạn chế của từng phương pháp là gì? | So sánh tín hiệu từ BM25, vector và các quan hệ KG. Benchmark chính thức chờ chốt nhãn. [Bộ rà soát](../../evaluation/project_completion/BENCHMARK_REVIEW.md) |
| 28 | Có thể tích hợp đồ thị tri thức Neo4j và RAG vào một trợ lý thông minh về bệnh tiểu đường như thế nào? Giải thích cách hệ thống truy xuất tri thức liên quan và sinh câu trả lời có căn cứ từ tri thức đó. | Ghép Neo4j path → source → chunk, kiểm nội dung trước khi trả, từ chối khi thiếu căn cứ. [Evidence](../../evaluation/project_completion/neo4j_evidence.json) |

## Câu 29–38 · Agent, MAS và RL

| Câu | Nguyên văn tiếng Việt | Đối chiếu và chuẩn bị |
| --- | --- | --- |
| 29 | Tác tử thông minh (Intelligent Agent) là gì? Giải thích các khái niệm môi trường, nhận thức (perception), trạng thái, hành động, mục tiêu và ra quyết định. | Mô tả mục tiêu và quyết định của Agent qua ví dụ Recommender. |
| 30 | Mô tả kiến trúc tổng quát của một tác tử thông minh. Đầu vào, quá trình xử lý nội bộ, tri thức, cơ chế ra quyết định và đầu ra của tác tử có vai trò gì? | Dùng Message, tri thức, handler và kết quả của Knowledge Agent. [Vai trò Agent](05-multi-agent-system.md) |
| 31 | Phân biệt hệ thống đơn tác tử (single-agent) với hệ thống đa tác tử (Multi-Agent System – MAS). Những bài toán nào có thể được giải quyết hiệu quả hơn thông qua nhiều tác tử hợp tác với nhau? | Giải thích phân nhiệm MAS qua workflow, đối chứng Single-Agent chưa thực hiện. |
| 32 | Giải thích kiến trúc của một hệ thống đa tác tử. Mô tả vai trò của các tác tử, cơ chế giao tiếp, điều phối, hợp tác và phân bổ nhiệm vụ. | Dùng 10 Agent, Coordinator, thứ tự thông điệp và phân bổ công việc trong workflow. |
| 33 | Kiến trúc đa tác tử tập trung (centralized), phi tập trung (decentralized) và phân cấp (hierarchical) khác nhau như thế nào? Thảo luận về ưu điểm và nhược điểm của từng kiến trúc. | Hệ tập trung có Coordinator. So sánh lý thuyết ưu nhược của tập trung, phi tập trung và phân cấp. |
| 34 | Giải thích cách các tác tử có thể giao tiếp và trao đổi thông tin. Mô tả cơ chế giao tiếp dựa trên thông điệp, chia sẻ tri thức và ủy quyền nhiệm vụ. | Minh họa Message nội tiến trình, SQLite, tri thức chia sẻ và cơ chế giao việc. |
| 35 | Học tăng cường (Reinforcement Learning) là gì? Giải thích các khái niệm trạng thái, hành động, phần thưởng, chính sách (policy) và môi trường. Một tác tử có thể học thông qua tương tác như thế nào? | Dùng contextual bandit và feedback để giải thích state/context, hành động, thưởng và cập nhật chính sách. |
| 36 | Mô tả quá trình quyết định Markov (Markov Decision Process – MDP). Giải thích không gian trạng thái, không gian hành động, xác suất chuyển trạng thái, hàm phần thưởng và chính sách. | Lý thuyết MDP gồm S, A, P(s′|s,a), R, chính sách và hệ số chiết khấu. Không bổ sung Q-learning hay MARL. |
| 37 | Tác tử AI khác với một thành phần phần mềm truyền thống như thế nào? Thảo luận về tính tự chủ, hành vi hướng mục tiêu, khả năng suy luận, sử dụng công cụ và tương tác với các tác tử khác. | Đối chiếu quyền tự chủ cục bộ ở Intent/Recommender/Chatbot với handler phần mềm thông thường. |
| 38 | Giải thích những thách thức chính trong phát triển hệ thống đa tác tử. Thảo luận về điều phối, giao tiếp, các quyết định xung đột, độ tin cậy, bảo mật và đánh giá hiệu năng. | Bàn về điều phối, xung đột và điểm lỗi, kiểm chứng bằng trace và phép đo Phase 5. |

## Câu 39–42 · Ứng dụng tiểu luận

| Câu | Nguyên văn tiếng Việt | Đối chiếu và chuẩn bị |
| --- | --- | --- |
| 39 | Giải thích ứng dụng dự đoán bệnh tiểu đường của bạn. Bạn đã sử dụng tập dữ liệu nào? Các đặc trưng đầu vào, biến mục tiêu, kiến trúc Học sâu và kết quả dự đoán là gì? | Bài tiểu luận về phân loại bệnh. Repo có hồi quy glucose sau bữa bằng CGMacros, đối chiếu đặc trưng/đích/MAE/RMSE ở phần tương ứng. |
| 40 | Giải thích cách bạn đã phát triển và triển khai ứng dụng dự đoán bệnh tiểu đường. Mô tả sự tương tác giữa giao diện người dùng, backend, mô hình đã huấn luyện và dịch vụ dự đoán. | Phần tương ứng là UI → FastAPI → Coordinator → M1 inference trong Project. Triển khai ứng dụng phân loại thuộc tiểu luận. |
| 41 | So sánh ứng dụng dự đoán bệnh tiểu đường của bạn với các ứng dụng dự đoán giá cổ phiếu và dự đoán giá nhà. Giải thích sự khác biệt về dữ liệu đầu vào, mục tiêu dự đoán, đầu ra của mô hình và các chỉ số đánh giá. | So sánh phân loại nguy cơ và các bài toán hồi quy theo dữ liệu, mục tiêu, đầu ra, chỉ số. Giá cổ phiếu và giá nhà thuộc tiểu luận. |
| 42 | Trình diễn cách một mẫu đầu vào mới được xử lý bởi một trong các ứng dụng Học sâu mà bạn đã triển khai. Trình bày toàn bộ quá trình từ đầu vào của người dùng đến kết quả dự đoán. | Dùng request giả lập qua API M1 để minh họa chuỗi đầu vào → đặc trưng → checkpoint → dự báo → Safety. |

## Câu 43–51 · Bảo vệ Project

| Câu | Nguyên văn tiếng Việt | Đối chiếu và chuẩn bị |
| --- | --- | --- |
| 43 | Trình bày kiến trúc tổng thể của dự án Phát triển hệ thống đa tác tử cho bệnh tiểu đường (Multi-Agent Development for Diabetes) của bạn. Giải thích các thành phần chính và mối quan hệ giữa chúng. Tại sao bạn chọn hệ thống đa tác tử thay vì kiến trúc đơn tác tử? | Mô tả kiến trúc, lý do phân nhiệm và giới hạn bằng chứng so sánh Single-Agent. [Kiến trúc](05-multi-agent-system.md) |
| 44 | Xác định các tác tử trong hệ thống đa tác tử về bệnh tiểu đường của bạn. Đối với mỗi tác tử, hãy giải thích trách nhiệm, đầu vào, đầu ra và cách tương tác với các tác tử khác. | Trình bày ma trận 10 Agent, hợp đồng message và trace. [Vai trò](05-multi-agent-system.md) |
| 45 | Giải thích cách mô hình Học sâu dự đoán bệnh tiểu đường của bạn được tích hợp vào hệ thống đa tác tử. Tác tử nào gọi mô hình dự đoán? Kết quả dự đoán được truyền đến các tác tử khác như thế nào? | Glucose Predictor Agent gọi M1 và chuyển dự báo cho Recommender, Safety và Report Composer qua Coordinator. M1 dự báo glucose sau ăn. [Mô hình](02-machine-learning-deep-learning.md) |
| 46 | Giải thích cách đồ thị tri thức và Neo4j được sử dụng trong dự án về bệnh tiểu đường của bạn. Bạn đã triển khai những thực thể và mối quan hệ nào? Trình diễn một ví dụ về truy vấn Cypher được sử dụng trong hệ thống của bạn. | Dùng đồ thị dinh dưỡng, adapter và kết quả driver/shell thật. [Demo](../project_completion/NEO4J_DEMO.md) |
| 47 | Giải thích cách RAG được tích hợp vào trợ lý về bệnh tiểu đường của bạn. Hệ thống truy xuất thông tin liên quan và sinh câu trả lời dựa trên cơ sở tri thức của nó như thế nào? Bạn làm thế nào để giảm các câu trả lời thiếu căn cứ hoặc thông tin do mô hình bịa đặt (hallucination)? | Bốn phương pháp retrieval, context, DeepSeek, kiểm claim, citation, Safety, từ chối và fallback. [Smoke](../../evaluation/project_completion/deepseek_smoke.json) |
| 48 | Mô tả toàn bộ luồng thực thi của hệ thống đa tác tử khi người dùng đặt một câu hỏi về bệnh tiểu đường. Giải thích vai trò của tác tử điều phối (coordinator agent), tác tử dự đoán (prediction agent), tác tử truy xuất tri thức (knowledge retrieval agent) và tác tử phản hồi (response agent), nếu các thành phần này có trong hệ thống bạn đã triển khai. | Trình bày riêng luồng Chatbot/Knowledge và luồng gợi ý có Predictor, Safety, Composer khi câu hỏi cần dự báo. |
| 49 | Trình diễn hệ thống đa tác tử đã hoàn thành của bạn trên máy tính xách tay. Chọn một kịch bản sử dụng thực tế và giải thích các bước xử lý, sự tương tác giữa các tác tử, tri thức được truy xuất và câu trả lời cuối cùng. | Dùng kịch bản M0/gợi ý, graph chat, RAG, feedback và M1. [Diễn tập](../project_completion/DEFENSE_RUNBOOK.md) |
| 50 | Bạn đánh giá hệ thống đa tác tử của mình như thế nào? Thảo luận về việc đánh giá mô hình Học sâu, chất lượng truy xuất tri thức, độ chính xác của câu trả lời, sự điều phối giữa các tác tử, thời gian phản hồi và độ tin cậy tổng thể của hệ thống. | Phân biệt kết quả M1 đã lưu, benchmark retrieval/response, trace MAS và latency. [Báo cáo](../../evaluation/project_completion/REPORT.md) |
| 51 | Thảo luận về những hạn chế và rủi ro tiềm ẩn của hệ thống đa tác tử về bệnh tiểu đường của bạn. Bạn sẽ cải thiện kiến trúc, sự điều phối giữa các tác tử, chất lượng tri thức, bảo mật và việc triển khai như thế nào trong phiên bản tương lai? | Công bố dữ liệu nghiên cứu, chất lượng nguồn, ranh giới Safety, bảo mật và giới hạn tải. [Hạn chế](12-gap-analysis.md) |
