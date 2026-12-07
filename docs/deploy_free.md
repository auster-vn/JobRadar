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

Tác vụ ChatGPT chạy lúc 07:15 theo giờ Việt Nam. Mỗi lượt đọc tối đa ba trang mỗi nguồn và kiểm tra tối đa 40 trang chi tiết cho từng nguồn ITviec và TopCV. VietnamWorks cung cấp dữ liệu có cấu trúc qua API tìm kiếm của họ. Collector áp dụng giới hạn tốc độ, robots.txt và kiểm tra thời hạn tuyển dụng. Giới hạn này ưu tiên tin ở các trang đầu.

Để chạy thủ công từ thư mục gốc, dùng thư mục đầu ra mới cho mỗi lượt.

~~~bash
uv run --locked --with socksio==1.0.0 python -m scripts.daily_it_ingestion --out /tmp/jr-run-001
~~~

Collector xuất một giao dịch SQL cho mỗi nguồn. Tác vụ theo lịch áp dụng ba giao dịch qua kết nối Supabase của JobRadar. Khi vận hành bằng PostgreSQL CLI, dùng kết nối đã cấu hình bằng biến môi trường PG* hoặc PGSERVICE và chạy từng file với psql.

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
