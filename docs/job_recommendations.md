# Gợi ý tìm kiếm và việc làm trên JobRadar

## Mục tiêu của bản pilot

Giúp người dùng đi từ vài ký tự tới một truy vấn có tin tuyển dụng, rồi tìm lại việc phù hợp trên trang Tổng quan. Hai điểm chạm dùng dữ liệu tin đang mở từ ITviec, TopCV và VietnamWorks. Bản phát hành dùng PostgreSQL, FastAPI và Next.js trên hạ tầng miễn phí hiện có.

## Kế hoạch triển khai và nghiệm thu

| Bước | Phần việc | Điều kiện nghiệm thu |
|---|---|---|
| 1. Thống nhất dữ liệu | Dùng chung điều kiện đang mở, ngày đăng, hạn tuyển, cấp độ và địa điểm với danh sách việc làm. Đọc tiêu đề gốc, chức danh chuẩn, kỹ năng và công ty. | Tin đóng, hết hạn, đăng trong tương lai, Demo và nguồn ngoài phạm vi vắng mặt trong cả hai luồng gợi ý. |
| 2. Gợi ý khi gõ | Đếm số tin phân biệt cho từng thuật ngữ và lọc theo giá trị đang chọn ngay trong biểu mẫu. Xử lý tiếng Việt có hoặc thiếu dấu và giữ các ký tự của tên công nghệ. | Cả ô tìm toàn trang và ô ở trang Việc làm đều chọn được bằng chuột, cảm ứng và bàn phím. Chọn xong mở URL mang nguyên bộ lọc. |
| 3. Gợi ý trên dashboard | Đọc lượt tìm gần nhất trong thẻ đang mở. Áp bộ lọc, chấm điểm, chọn nhiều doanh nghiệp, hiện lý do và liên kết tin gốc. | Người mới có danh sách khởi đầu. Người đã tìm nhận gợi ý đúng điều kiện. Xóa lựa chọn đưa dashboard về danh sách khởi đầu. |
| 4. Kiểm thử | So thứ tự xếp hạng với thứ tự theo ngày trên truy vấn có nhãn. Chạy kiểm thử PostgreSQL, hành trình trình duyệt, bộ kiểm tra kiểu và CI của dự án. | Từ khóa hiếm, C++, công ty, tiếng Việt, kết quả rỗng, lỗi API, retry, tải lại và thay đổi bộ lọc đều có cách xử lý xác định. |
| 5. Phát hành | Gộp vào nhánh hosted sau CI. Triển khai API Render trước, gọi hai endpoint qua tên miền công khai, sau đó phát hành Vercel và chạy lại hành trình tìm kiếm. | API trả dữ liệu phù hợp và trang chính thức hiển thị được cả danh sách mặc định lẫn danh sách cá nhân hóa. |

## Hợp đồng và luồng dữ liệu

| Điểm vào | Đầu vào | Đầu ra |
|---|---|---|
| `GET /api/discovery/suggestions` | `query` từ 2 ký tự, tùy chọn `level`, `location` | Tối đa 6 mục gồm `term`, `kind` và `jobs`. Số tin đếm theo ID tin có nhãn tương ứng. Tìm kiếm đầy đủ có thể trả thêm tin có từ khóa trong mô tả. |
| `GET /api/discovery/jobs` | `query`, `level`, `location` tùy chọn và `limit` 1–12, mặc định 4 | Danh sách `{job, reason}`. Mỗi tin dùng cấu trúc JobSummary và liên kết nguồn hiện có. Danh sách rỗng là một kết quả hợp lệ. |
| `GET /api/jobs` | Bộ lọc và con trỏ phân trang hiện có | Danh sách tìm kiếm theo ngày đăng. Các chức danh chuẩn trong gợi ý cũng tra được tại đây. |

Hai ô tìm chờ 250 ms sau lần nhập cuối và hủy yêu cầu cũ. Trình duyệt gửi truy vấn qua proxy cùng tên miền tới FastAPI. PostgreSQL lọc trên toàn bộ tin hợp lệ trước khi xếp hạng. Gợi ý thuật ngữ ưu tiên trùng hoàn toàn, tiếp đến trùng tiền tố rồi mới xét chuỗi con. Trong cùng mức, thuật ngữ xuất hiện ở nhiều tin hơn được ưu tiên.

Dashboard lấy danh sách khởi đầu khi máy chủ dựng trang. Chỉ bộ lọc của lần gửi biểu mẫu cuối được lưu trong `sessionStorage` của thẻ trình duyệt. Khi có bộ lọc, dashboard lấy danh sách cá nhân hóa từ API. Người dùng có thể xóa lựa chọn ngay tại mục gợi ý. Tính năng hoạt động cho khách và dùng cùng cơ chế cho người đã đăng nhập. Chức năng đối chiếu CV và kỹ năng của tài khoản vẫn nằm ở trang Hồ sơ.

## Cách xếp hạng và các giới hạn

- Khu vực và cấp độ là điều kiện bắt buộc. Với từ khóa, từng từ phải xuất hiện trong tiêu đề, chức danh chuẩn, kỹ năng, công ty hoặc mô tả. Tên công nghệ được so theo ranh giới từ. Ví dụ, tìm Java không tự ghép với JavaScript. Các trường có cấu trúc hỗ trợ tiếng Việt thiếu dấu.
- Cụm khớp chức danh được cộng 6 điểm, kỹ năng 5, công ty 4. Với truy vấn nhiều từ, mỗi từ khớp chức danh được cộng 3, khớp kỹ năng được cộng 2. Mô tả giúp tìm ứng viên nhưng không tự cộng điểm. Hiển thị lý do dựa trên trường thực sự khớp. Nếu hơn 10 từ phân biệt, hệ thống so cả cụm để giới hạn chi phí truy vấn.
- Hai tin bằng điểm được sắp theo ngày đăng mới nhất rồi ID. Trong 120 ứng viên đầu, giữ tối đa hai tin mỗi công ty và loại bản trùng công ty, tiêu đề, địa điểm. Vì thế dashboard có thể trả ít hơn bốn tin dù còn tin khác của cùng một doanh nghiệp. Khi chưa có lịch sử, áp dụng quy tắc đa dạng hóa trên danh sách mới đăng.
- Bộ hồi quy trong `tests/integration/test_job_discovery.py` dùng 10 truy vấn có đáp án cố định. Với mỗi truy vấn, tin đúng vai trò có mức liên quan 3, tin chỉ nhắc từ khóa có mức 1. Đối chứng sắp cùng tập ứng viên theo ngày đăng. nDCG@3 đo việc đưa tin có nhãn cao lên đầu. Bản này đạt nDCG@3 1,000 và đối chứng đạt 0,710 trên dữ liệu dựng sẵn.
- Chi phí hiện tại gồm lượt gõ đã dừng và lượt tải mục gợi ý. Hai endpoint dùng hạn mức sẵn có của API theo danh tính hoặc IP và metric thời gian theo đường dẫn. Gợi ý từ khóa tổng hợp trực tiếp, chi phí tăng theo kích thước tập tin đang mở.

## Đo hiệu năng thử nghiệm

PostgreSQL 16 cục bộ chứa 3.200 tin tổng hợp cùng 3 tin mẫu CI. Mỗi tin tổng hợp có mô tả khoảng 1.600 ký tự, phân bổ qua 50 doanh nghiệp. Mỗi trường hợp chạy tuần tự một lần làm nóng và 13 lần đo từ đầu hàm API đến khi nhận danh sách, gồm thời gian truy vấn. Đơn vị là mili giây.

| Trường hợp | p50 | p95 |
|---|---:|---:|
| Gợi ý tiền tố `py` | 52 | 59 |
| Gợi ý không có thuật ngữ khớp | 52 | 55 |
| Dashboard chưa có lựa chọn | 17 | 60 |
| Dashboard tìm Python | 77 | 83 |
| Dashboard tìm Python Backend, Middle, Hà Nội | 105 | 120 |

Các số đo trên dùng một người gọi và DB cùng máy. Độ trễ người dùng trên hosted còn có mạng, proxy và thời gian khởi động Render.

## Cải tiến sau khi thu được dữ liệu pilot

| Mục tiêu | Phép đo hoặc thử nghiệm | Điều kiện ra quyết định |
|---|---|---|
| Kiểm tra độ liên quan trên dữ liệu thật | Hai người chấm độc lập ít nhất 50 truy vấn Việt/Anh theo kỹ năng, chức danh, công ty và tổ hợp khu vực/cấp độ. Tách tập dùng chỉnh trọng số và tập giữ lại. | So nDCG@10 và tỷ lệ truy vấn có kết quả trên tập giữ lại với baseline theo ngày. Chỉ đổi thuật toán khi độ liên quan cải thiện và p95 đáp ứng ngân sách. |
| Tối ưu chi phí PostgreSQL | Đo p50/p95 sau warm-up, tách cold start Render. Kiểm tra kế hoạch truy vấn cho từ phổ biến, từ hiếm, có và thiếu bộ lọc. | Nếu p95 vượt 500 ms phía API ở tải pilot, ưu tiên chỉ mục hoặc bảng thuật ngữ tổng hợp theo đợt crawl, sau đó đo lại trên cùng workload. |
| Học từ phản hồi | Thử với nhóm pilot, thu tỷ lệ chọn gợi ý, mở tin và kết quả được đánh giá hữu ích. So theo loại truy vấn và nhóm mới/quay lại. | Dùng nhu cầu quan sát được để quyết định bổ sung tín hiệu từ tin đã lưu, tùy chọn hồ sơ hoặc đối chứng ngữ nghĩa với pgvector. |

## Vận hành

Bản này không cần migration hoặc dịch vụ trả phí mới. Dùng các hành trình `web/e2e/recommendations.spec.ts` và kiểm tra API sau mỗi đợt phát hành. Nếu cần hoàn tác, đưa frontend về bản Vercel trước rồi triển khai lại commit API trước trên Render. Các endpoint mới có thể tiếp tục phục vụ độc lập trong quá trình hoàn tác frontend.
