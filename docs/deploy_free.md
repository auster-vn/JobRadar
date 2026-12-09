# Deploy miễn phí: Vercel + Supabase + Upstash + Render

Phạm vi đã chọn: web + API demo. Dùng `render.free.yaml`, **không dùng
`render.yaml`** vì file đó tạo năm service trả phí. Chưa chạy Celery worker,
Beat, embedding, ML API hoặc gửi alert tự động trên cloud.

## Bản demo đã cấu hình

- Web: https://jobradar-demo.vercel.app
- API: https://jobradar-api-free.onrender.com
- Supabase: project `jobradar`, Singapore; kết nối Session pooler qua TLS.
- Upstash: database `jobradar-demo`, Free, không tự nâng cấp.
- Dữ liệu khởi tạo: 64 tin có nhãn Demo và 3.208 bản ghi lương từ sáu snapshot.

API dùng `scripts/start_hosted_api.sh` để chạy migration trước khi khởi động.
Các bảng ứng dụng không cấp quyền cho role Data API `anon`/`authenticated`;
quyền mặc định cho bảng, sequence và function mới đã được thu hồi trước migration.
Frontend hiện được phát hành bằng Vercel CLI; push Git chưa tự phát hành frontend.
Để cập nhật, chạy CI trên nhánh `deploy/hosted-platforms`, chọn Manual Deploy
trong Render, rồi chạy `vercel deploy --prod` từ thư mục repository đã liên kết.
Giữ biến môi trường hiện có ở cả hai nền tảng khi phát hành lại.

## Tài khoản và cấu hình

1. Đăng nhập Vercel bằng tài khoản cá nhân, dùng gói Hobby cho demo cá nhân.
2. Tạo tài khoản Render và workspace miễn phí; kết nối repository
   `auster-vn/JobRadar` khi được yêu cầu.
3. Tạo organization **Free** và project `jobradar-demo` trên Supabase,
   ưu tiên Singapore. Lưu database password. Trong Connect lấy Session pooler
   port 5432. Tắt Data API nếu chỉ dùng FastAPI để truy cập database.
4. Tạo Redis database `jobradar-demo` trên Upstash, chọn **Free**, không bật
   nâng cấp tự động/pay-as-you-go. Lấy connection string TCP/TLS.

File `.deploy/hosted.env` trên máy đã chứa bốn secret độc lập và được Git bỏ qua.
Điền DATABASE_URL, REDIS_URL và CORS_ORIGINS vào file này bằng editor; không gửi
password/token vào chat. Cú pháp:

```text
DATABASE_URL=postgresql+asyncpg://postgres.PROJECT_REF:URL_ENCODED_PASSWORD@POOLER_HOST:5432/postgres?ssl=require
REDIS_URL=rediss://default:URL_ENCODED_PASSWORD@REDIS_HOST:PORT/0?ssl_cert_reqs=required
CORS_ORIGINS=https://YOUR_PROJECT.vercel.app
```

Các biến DBT_* chưa dùng ở bản demo này. Giữ nguyên PROXY_SHARED_SECRET,
JWT_SECRET_KEY, ADMIN_API_KEY, CV_ENCRYPTION_KEY; không commit file đã điền.

## Render API

Tạo Environment Group `jobradar-hosted`, nhập các biến từ file trên. Import
Blueprint bằng đường dẫn **render.free.yaml**, nhánh `deploy/hosted-platforms`.
Xác nhận service có plan **Free**, không có disk hoặc worker trả phí.
Auto-deploy đang tắt; phát hành thủ công sau khi CI của revision đó pass.

Free service không có pre-deploy hook, nên API chạy `alembic upgrade head` trong
startup rồi mới phục vụ request. Chỉ dùng một instance cho demo. Lần deploy đầu
kiểm tra log migration và endpoint `https://YOUR_API.onrender.com/health/ready`.

Chưa import snapshot trong cold start để tránh kéo dài mỗi lần khởi động.
Để có dữ liệu demo, có thể chạy từ máy local đã có Python dependencies, dùng
đúng DATABASE_URL/REDIS_URL của demo:

```bash
# Load .deploy/hosted.env through a dotenv-aware runner or set the variables
# in your local environment. Do not paste credentials into shell history.
python scripts/seed_demo.py
```

Script seed chỉ dành cho demo. Snapshot lương không phải job đang tuyển. Lần
đầu website chưa có dữ liệu sẽ hiển thị trạng thái rỗng; đó không phải lỗi deploy.
Analytics dbt chưa được tạo nên không coi dashboard analytics là đã hoạt động
đầy đủ. CV embedding/matching nền và delivery alert cần worker ở giai đoạn sau.

## Vercel frontend

Import repository, Root Directory `web`, Next.js, Node 24.x. Dùng Production
Branch `deploy/hosted-platforms` cho project demo. Build `npm run build`,
install `npm ci`, output mặc định. Đặt biến server-side:

```text
API_INTERNAL_URL=https://YOUR_API.onrender.com
PROXY_SHARED_SECRET=<cùng secret trong Render>
```

Bật system environment variables để runtime có VERCEL=1. Không dùng tiền tố
NEXT_PUBLIC_ cho secret. Cập nhật CORS_ORIGINS bên Render bằng URL Vercel thật.
API request đi qua cùng origin của frontend để cookie đăng nhập hoạt động.

## Giới hạn và kiểm tra

Render Free ngủ sau 15 phút không có request; request đầu có thể chậm hoặc phải
thử lại sau khi API thức dậy. Supabase Free có thể pause khi ít hoạt động.
Upstash Free có quota command; không bật Celery chạy liên tục nếu chưa đo quota.
Không cấu hình keep-alive giả để tránh cơ chế ngủ của gói free.

Kiểm tra health qua domain Vercel, đăng ký/đăng nhập/logout, refresh cookie và
job search sau khi seed. Kiểm tra hạn mức trên cả bốn dashboard. Gói free là giới
hạn sử dụng; khi chạm quota chấp nhận gián đoạn thay vì tự nâng cấp có phí.

Nguồn: [Render Free](https://render.com/docs/free),
[Vercel Hobby](https://vercel.com/docs/plans/hobby),
[Supabase pricing](https://supabase.com/pricing),
[Upstash Redis pricing](https://upstash.com/pricing/redis).

## Thu thập tin IT hằng ngày

Trong cron-job.org, tạo một HTTP job với các giá trị sau.

| Trường | Giá trị |
|---|---|
| URL | `https://kjlktzdbyobfwgvggwmx.supabase.co/functions/v1/daily-scrape` |
| Method | `POST` |
| Headers | `X-JobRadar-Cron-Key` với giá trị secret `jobradar_daily_cron_key` trong Supabase Vault |
| Body | Để trống |
| Schedule | 07:05 mỗi ngày, múi giờ `Asia/Ho_Chi_Minh` |

Lần POST đầu trong ngày trả HTTP 202. Gọi lại cùng ngày trả HTTP 200 và giữ nguyên tiến độ.
GET cùng URL và header trả `sources` với số trang đã đọc hết, trang hiện tại, số tin đã xét, số lượt ghi,
tin thêm mới, cập nhật, chi tiết chưa xác minh được và lý do lỗi. `batches` giữ số liệu của bộ thu thập cũ.
Trường `total_pages` là số trang nguồn công bố ở lần đọc danh sách gần nhất, hoặc số trang đã xác nhận khi đến cuối danh sách. Giá trị có thể đổi khi nguồn cập nhật. `null` nghĩa là chưa biết tổng số trang. Khi nguồn giới hạn tốc độ, `retry_at` cho biết thời điểm được thử lại.
Thêm `?day=YYYY-MM-DD` vào URL của lệnh GET để xem một ngày cụ thể.
Mã 401 báo khóa sai hoặc thiếu. Mã 503 báo API chưa thể thao tác với cơ sở dữ liệu.

ITviec đọc danh mục IT. TopCV đọc danh mục Công nghệ Thông tin r257, gồm cả kiểm thử, quản lý sản phẩm, hạ tầng và Sales IT phần mềm.
VietnamWorks duyệt các trang tìm kiếm toàn ngành rồi chọn theo nhóm nghề IT hoặc tiêu đề kỹ thuật.
Tin từ ITviec và TopCV phải khớp tin chi tiết, nhà tuyển dụng và thời hạn. Tin cũ đã tới hạn sẽ đóng.
Mỗi nguồn có tiến độ, khóa ngắn hạn và số liệu riêng. `completed` là đã đến cuối danh sách nguồn.
`partial` cho biết còn chi tiết chưa xác minh được hoặc đã quá 30 giờ kể từ 07:05 của ngày lên lịch.
`blocked`, `retry` và `failed` đi kèm nguyên nhân. Số lượt ghi có thể gồm cùng một tin xuất hiện trên nhiều trang. Với ITviec và TopCV, `duplicates_skipped` đếm thẻ tin có nội dung trùng với lần xác minh gần nhất trong cùng lượt quét. Khi thẻ thay đổi hoặc bắt đầu lượt ngày mới, bộ thu kiểm tra lại chi tiết. Chỉ những tin còn hiệu lực và đã ghi thành công mới được dùng để đối chiếu.
LinkedIn được loại khỏi lịch thu thập.
Cơ sở dữ liệu dùng khóa nền tảng và mã tin để cập nhật đúng tin hiện có.

### Vận hành

Áp dụng `scripts/hosted/cron_setup.sql`, `batch_manifest.sql`, `crawl_queue.sql` và
`collector_routes.sql` lên PostgreSQL của dự án. Triển khai API Python và Edge Function
`daily-scrape` (`--no-verify-jwt`, dùng khóa riêng trong Vault). Áp dụng `schedule_crawl.sql`
sau khi xác nhận URL Render thuộc dự án. pg_cron gửi tín hiệu cho worker VietnamWorks trên Render
mỗi hai phút khi còn việc đến hạn. Mỗi đợt ghi dữ liệu và vị trí đọc tiếp trong một giao dịch.

ITviec và TopCV dùng bộ thu Python hiện có. Tác vụ lúc 07:15 giờ Việt Nam nhận việc của hai nguồn
qua HTTPS, tiếp tục đến hết danh sách và ngừng khi nguồn từ chối truy cập.
Tác vụ cũng kiểm tra lúc 01:15, 13:15 và 19:15 để khôi phục riêng nguồn đã ngừng xử lý.
Các lần kiểm tra này chỉ nhận lượt đã tồn tại và đã quá cả thời gian chờ của nguồn lẫn thời gian giữ khóa ít nhất năm phút. Một worker đang lưu tiến độ tiếp tục giữ nguồn của mình.
Lượt chính vẫn bắt đầu mỗi ngày lúc 07:05 qua cron-job.org. Tác vụ 07:15 có thể khởi tạo cùng lượt nếu cần. Khóa ngày và nguồn ngăn tạo lượt trùng.
Bộ thu nghỉ tối thiểu 10 giây giữa các yêu cầu TopCV và 5 giây với ITviec. Khi nguồn trả HTTP 429,
worker lưu cả mốc thử lại và khoảng nghỉ mới vào lượt quét. Khởi động lại worker vẫn giữ khoảng nghỉ đã học và giảm số chi tiết mỗi đợt để kịp lưu tiến độ.
Nếu nguồn ngắt giữa trang, worker lưu các tin đã xác minh và vị trí tin đang đọc trong cùng giao dịch với trạng thái lỗi. Trang chỉ được tính xong sau khi xử lý hết phần còn lại. Với HTTP 429, lần thử kế tiếp chờ đến `retry_at`. Với HTTP 403, nguồn chuyển sang `blocked`.
Trường `runner` trong API cho biết bộ thu phụ trách. `last_render_error` lưu kết quả thử từ Render
trước khi triển khai phân công này. Lỗi của lượt hiện tại nằm ở `last_error`. Qua nửa đêm, bộ thu tiếp tục lượt cũ trước khi nhận lượt mới của cùng nguồn và giữ thời gian chờ do nguồn yêu cầu.
Nếu một tiến trình bị ngắt, bộ thu cùng nguồn có thể nhận phần việc còn lại sau khi lease hết bốn phút.

### Chạy bộ thu Python

Worker dùng vé theo ngày Việt Nam. Vé có thể hoàn tất lượt của ngày cấp đến 13:05 hôm sau, và chỉ nhận lượt của ngày cấp hoặc sớm hơn. Đọc vé từ PostgreSQL của dự án bằng tài khoản
vận hành, lưu trong file riêng tư và truyền đường dẫn vào collector. Lệnh sau sử dụng cấu hình kết nối
PostgreSQL của bạn trong `PGSERVICE` hoặc các biến `PG*`. Chạy từ thư mục gốc của repo.

~~~bash
set -eu
umask 077
ticket=$(mktemp)
trap 'rm -f "$ticket"' EXIT
psql -XAtq -v ON_ERROR_STOP=1 -c 'SELECT jobradar_private.collector_ticket()' > "$ticket"
uv run --locked python -m scripts.run_python_collector --token-file "$ticket"
~~~

Dùng `--source topcv` hoặc `--source itviec` để tiếp tục riêng một nguồn bị gián đoạn.
Để kiểm tra nhanh, thêm `--slices 1` để xử lý một đợt của mỗi nguồn. API quản trị giữ quyền ghi vào PostgreSQL,
xác thực nguồn và lượt đang sở hữu checkpoint. Khóa cron công khai cho người vận hành lịch chỉ cho phép
kích hoạt và xem trạng thái. Vé worker dùng riêng cho hai API nhận việc và trả kết quả.
