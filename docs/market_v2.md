# JobRadar · Dữ liệu và mô hình tháng 12/2026

## Cập nhật hosted

Sau khi đã cài hàng đợi, collector_routes và batch_manifest theo hướng dẫn pilot, áp dụng scripts/hosted/quality_v2.sql rồi scripts/hosted/pilot_reports.sql trong cùng giao dịch của chủ DB. Gọi jobradar_private.publish_report() và chạy check_report.sql. Cả sáu dòng phải khớp. Kiểm tra số job_revisions bằng active_jobs, rồi mở lại phiên bản đã ghim trước nâng cấp. Thứ tự phát hành là DB, API, web. Khi cần khôi phục, chuyển web và API về bản cũ, cài lại hàm publish_report từ phiên bản cũ rồi trỏ report_pointer về phiên bản trước. Giữ lại các bảng lịch sử.

- Phiên bản 2 chỉ dùng lương cố định hoặc khoảng có đủ hai cận trong 1–200 triệu đồng. Kỳ history giữ cửa sổ tin trực tiếp 6 tháng và snapshot 24 tháng. Một số snapshot cũ quy ước chức danh thiếu cấp là Middle. Kỳ recent chỉ dùng tin thu trực tiếp trong 90 ngày lịch Việt Nam, gồm ngày báo cáo. Dưới ba quan sát thì ẩn thống kê, CSV trả 422. Với API predict, insufficient_data có ba trường lương null.
- job_versions ghi một trạng thái mới khi hash nội dung đổi. Bản đầu tiên phản ánh lúc cài đặt. Mỗi phiên bản báo cáo tham chiếu ID revision riêng. Không xóa phiên bản đã được tham chiếu. Lịch sử kỹ năng chỉ nhận ngày nguồn hoàn tất. Thiếu ngày phải ghi nhận là thiếu thay vì gán 0.
- source_progress cho biết lượt quá thời gian chờ mà chưa có tiến độ. scan_events giữ nguyên nguyên nhân cũ khi đóng lượt vượt 30 giờ. Chạy scripts/hosted/pilot_metrics.sql để đo SLA 14 ngày. Kiểm tra hàng chờ và lỗi trước khi gọi lại worker. Không đổi runner hoặc bỏ qua lệnh chờ từ nguồn.
- feature_store giữ khóa nghi trùng để chia tập. level_review liệt kê tin cần xác minh. pay_quarantine trỏ về đầu vào lương không hợp lệ. Không dùng số năm kinh nghiệm để tự gán nhãn chuẩn. Bộ thu trích kỹ năng và số năm từ mô tả, chỉ lưu tín hiệu và hash trong luồng hosted. Thống kê phân biệt tin theo nguồn.

## Đánh giá ngoại tuyến

Chạy từ gốc dự án với Python 3.12 và môi trường ML của repo.

~~~bash
uv run --locked --extra ml --with catboost==1.2.8 --with lightgbm==4.6.0 python -m scripts.evaluate_market --extra
~~~

Với tùy chọn --labels, truyền các tệp JSON nội bộ chứa mảng bản ghi gồm title, level, firm (mã doanh nghiệp ẩn danh), day (ngày ghi nhận đầu tiên), skills và years. Truyền --cutoff theo YYYY-MM-DD. Chỉ xuất số liệu tổng hợp. Mặc định dùng mốc 12/12/2026. Không đưa tệp đầu vào vào Git. Thí nghiệm đánh giá 833 tin đã có nhãn tại thời điểm kiểm tra. 586 tin train và 132 tin test sau khi tách doanh nghiệp, 115 tin cũ thuộc doanh nghiệp giữ lại đã được loại khỏi train. Nhãn do nguồn và bộ quy tắc tạo, chưa có nhãn độc lập của con người.

Kết quả trong docs/evidence/market_candidates_2026-12-13.json dùng bộ chuẩn hóa địa điểm tháng 12. Số nhóm train phụ thuộc phiên bản bộ chuẩn hóa. Phần historical_convention dùng quy ước lương và cấp bậc lịch sử để so các ứng viên trên cùng holdout. Phần strict loại cận đơn và cấp thiếu bằng chứng, chỉ còn 10 dòng thuộc 2 nhóm, chưa nhóm nào đủ hỗ trợ. Các điểm là đánh giá ngoại tuyến. Không thay đổi model đang phục vụ từ các kết quả này.

Với mỗi kỳ đánh giá tương lai, chốt danh sách nguồn, khóa tin, hash, first_seen_at và cụm đăng lại trước khi chia tập. Đánh giá lại trên nhóm được hỗ trợ, theo dõi sai số và tỷ lệ trả lời. release_eligible yêu cầu hai cửa sổ độc lập có nhãn đã xác minh và vượt baseline. Chỉ cân nhắc bật ứng viên sau các cổng readiness của repo. Không cài thư viện huấn luyện trong container web miễn phí.
