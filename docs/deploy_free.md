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

Đăng ký một job trong cron-job.org, chọn **POST** đến URL của Edge Function. Thêm header
`X-JobRadar-Cron-Key` bằng giá trị của secret `jobradar_daily_cron_key` trong Supabase Vault.
Để trống body. Lịch đề xuất là **07:05 hằng ngày, Asia/Ho_Chi_Minh**. URL dùng cho project khác có dạng:

~~~text
https://<project-ref>.supabase.co/functions/v1/daily-scrape
~~~

POST trả 202 cùng mã batch theo nguồn, rồi scraper ghi vào PostgreSQL trong nền.
GET cùng URL và header trả trạng thái trong ngày Việt Nam, số tin tìm thấy, thêm mới, cập nhật
và lỗi. Khi tất cả nguồn đã hoàn tất hoặc đang chạy, POST trả `already_triggered`.
Một nguồn trả 403 hoặc không có tin xác minh được sẽ mang trạng thái lỗi.

Worker Python lúc **07:15** đọc `scripts/hosted/claim_cron_sources.sql`, lưu các hàng trả về
thành mảng JSON và chạy `python -m scripts.daily_it_ingestion --claims claims.json --out <thư-mục-mới>`.
Chỉ áp dụng các file của những nguồn đã nhận. Mỗi giao dịch khóa đúng lượt trước khi ghi kết quả,
nên một lượt đến muộn không thể ghi đè lượt mới. Worker có thể nhận các nguồn của ngày nếu cron
chưa được cài. Nếu không có hàng trả về, lượt hằng ngày đã được xử lý.

Edge Function kiểm tối đa 8 trang chi tiết từ trang danh sách đầu của mỗi nguồn ITviec/TopCV
và 3 trang API VietnamWorks. Worker Python mặc định đọc 3 trang và kiểm tối đa 40 trang chi tiết
cho mỗi nguồn ITviec/TopCV, dùng robots.txt, giới hạn tốc độ và kiểm tra ngày hết hạn.

Để triển khai trên project mới, chạy `scripts/hosted/cron_setup.sql` bằng tài khoản quản trị,
rồi chạy hai lệnh dưới đây ở thư mục gốc. Tên nguồn và URL nguồn được cố định trong mã.
Khóa cron chỉ dùng để gọi endpoint này và có thể thay trong Vault.

~~~bash
uv run --locked python -m scripts.build_cron_assets
supabase functions deploy daily-scrape --project-ref "$PROJECT_REF" --no-verify-jwt
~~~

Để chạy thủ công từ thư mục gốc, dùng thư mục đầu ra mới cho mỗi lượt.

~~~bash
uv run --locked --with socksio==1.0.0 python -m scripts.daily_it_ingestion --out /tmp/jr-run-001
~~~

Collector xuất một giao dịch SQL cho mỗi nguồn. Khi chạy chế độ `--claims`, chỉ nguồn được nhận mới có file SQL. Khi vận hành bằng PostgreSQL CLI, dùng kết nối đã cấu hình bằng biến môi trường PG* hoặc PGSERVICE và chạy từng file với psql.

~~~bash
for board in itviec topcv vietnamworks; do
  psql -X -v ON_ERROR_STOP=1 -f "/tmp/jr-run-001/$board.sql" || exit 1
done
~~~

Mỗi giao dịch cập nhật công ty, bản ghi nguồn và tin tuyển dụng theo cặp khóa nền tảng–mã tin. File đã áp dụng có thể chạy lại với cùng batch ID. Chỉ đóng tin đã đến hạn của nguồn tương ứng. Nếu nguồn lỗi hoặc trả về toàn kết quả không xác minh được, collector trả mã 1. Vẫn áp dụng các file đã xuất để ghi nhận cả phần thành công lẫn phần lỗi. Kiểm tra kết quả từng nguồn bằng truy vấn sau.

~~~sql
SELECT platform, started_at, completed_at, status, jobs_found, jobs_new, jobs_updated, errors
FROM public.scrape_batches
ORDER BY started_at DESC
LIMIT 12;
~~~
