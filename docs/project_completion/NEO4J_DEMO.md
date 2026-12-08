# Neo4j Community trên Windows

Phiên kiểm chứng dùng Neo4j Community 5.26.35, Corretto JDK 21.0.13 và Python 3.13.6. Docker CLI có sẵn, daemon chưa chạy. Bản ZIP chạy trong thư mục tạm riêng với data directory mặc định của bản giải nén. Bolt và HTTP lắng nghe trên `127.0.0.1` ở cổng 17687 và 17474. Bolt dùng xác thực trên loopback, không bật TLS cho instance cục bộ này. [Bằng chứng driver và API](../../evaluation/project_completion/neo4j_evidence.json) · [Kết quả cypher-shell](../../evaluation/project_completion/neo4j_cypher_shell.txt)

1. Giải nén Neo4j Community 5.26.35 vào thư mục dành riêng cho Project. Chọn JDK 21 và đặt `JAVA_HOME` cho phiên hiện tại. Chỉnh các mục tương ứng trong `conf/neo4j.conf`.

   ```properties
   server.default_listen_address=127.0.0.1
   server.bolt.listen_address=127.0.0.1:17687
   server.bolt.advertised_address=127.0.0.1:17687
   server.http.listen_address=127.0.0.1:17474
   server.http.advertised_address=127.0.0.1:17474
   dbms.usage_report.enabled=false
   ```

2. Nhập mật khẩu demo vào biến môi trường `NEO4J_PASSWORD`. Chạy `bin\neo4j-admin.bat dbms set-initial-password $env:NEO4J_PASSWORD` trước lần khởi động đầu. Chạy `bin\neo4j.bat console`. Kiểm tra `Test-NetConnection 127.0.0.1 -Port 17687` từ cửa sổ khác.
3. Tại repository, đặt cùng mật khẩu và chạy kiểm chứng. Chỉ chỉ định database của instance demo đã xác nhận. Runner từ chối ghi nếu database đã có nội dung khác đồ thị demo.

   ```powershell
   $env:NEO4J_URI = 'bolt://127.0.0.1:17687'
   $env:NEO4J_USER = 'neo4j'
   $env:NEO4J_DATABASE = 'neo4j'
   .\.venv\Scripts\python.exe backend/export_kg_cypher.py --check
   .\.venv\Scripts\python.exe -m evaluation.project_completion.verify_neo4j --isolated-uri $env:NEO4J_URI --isolated-database $env:NEO4J_DATABASE --output "$env:TEMP\dietary-neo4j-evidence.json"
   ```

4. Chạy `bin\cypher-shell.bat -a bolt://127.0.0.1:17687 -u neo4j -d neo4j`. Dùng truy vấn gạo lứt trong tài liệu ví dụ. `/api/health` của phiên Neo4j báo `kg_backend: neo4j`. Runner cũng kiểm phiên NetworkX chủ động, fallback startup khi Bolt không có listener và lỗi thiếu mật khẩu. [Ví dụ Cypher](CYPHER_EXAMPLES.md) · [Cài đặt Neo4j trên Windows](https://neo4j.com/docs/operations-manual/current/installation/windows/)
