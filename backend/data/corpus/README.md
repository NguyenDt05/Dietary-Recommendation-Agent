# Kho tài liệu cho RAG

Mỗi file `note_*.md` là **ghi chú tóm tắt do nhóm phát triển tự viết**, diễn giải lại ý chính của tài liệu gốc ghi trong trường `source`. Đây **không phải trích dẫn nguyên văn**.

Trước khi dùng trong báo cáo hay demo chính thức:

1. Đối chiếu từng ghi chú với bản mới nhất của tài liệu gốc.
2. Có thể thay hoặc bổ sung bằng tài liệu gốc (dạng `.md` hoặc `.txt`) theo cùng định dạng front matter bên dưới.

Định dạng một file:

```
---
id: note_xxx                 # id duy nhất, dùng làm nguồn cho cạnh KG
title: Tiêu đề hiển thị
source: Tài liệu gốc (tác giả, tên, năm/phiên bản)
type: Ghi chú tóm tắt (diễn giải)
---
## Tiêu đề mục 1
Nội dung...

## Tiêu đề mục 2
Nội dung...
```

Mỗi mục `## ...` được tách thành một đoạn (chunk) riêng để truy xuất. Chunk có id `<id>#<số thứ tự>`.

File README này không được nạp vào kho.
