import {boardName} from "@/lib/display";
import type {Report} from "@/lib/reports";

const statuses = new Map([
  ["queued", "Đang xếp hàng"], ["running", "Đang thu thập"], ["retry", "Chờ thử lại"],
  ["completed", "Hoàn tất"], ["partial", "Hoàn tất một phần"],
  ["blocked", "Nguồn chặn truy cập"], ["failed", "Đã dừng do lỗi"],
]);
const number = new Intl.NumberFormat("vi-VN");
const date = new Intl.DateTimeFormat("vi-VN", {day: "2-digit", month: "2-digit", year: "numeric", timeZone: "UTC"});
const time = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  timeZone: "Asia/Ho_Chi_Minh",
});

export function SourceCoverage({report}: {report: Report}) {
  return <section className="panel" aria-labelledby="coverage-title">
    <div className="panel-heading"><div><h2 id="coverage-title">Độ phủ từng nguồn</h2>
      <p>Trạng thái tại thời điểm công bố báo cáo. Tỷ lệ thiếu tính trên các tin còn mở của từng nguồn.</p>
    </div></div>
    {report.coverage.length ? <ul className="source-coverage">{report.coverage.map(source => {
      const {status, scan_day, pages_read, last_success, open_jobs} = source;
      const stale = last_success && Date.parse(report.published_at) - Date.parse(last_success) > 30 * 3_600_000;
      return <li key={source.source}>
        <h3>{boardName(source.source)}</h3>
        <p className="source-state" data-status={status}>{statuses.get(status ?? "") ?? "Chưa rõ trạng thái"}</p>
        {source.stalled && <p role="status">Chưa có tiến độ sau thời gian chờ.</p>}
        <dl>
          <div><dt>Ngày quét</dt><dd>{scan_day ? <time dateTime={scan_day}>{date.format(new Date(scan_day))}</time> : "Chưa ghi nhận"}</dd></div>
          <div><dt>Số trang đã đọc</dt><dd>{pages_read == null ? "Chưa ghi nhận" : number.format(pages_read)}</dd></div>
          <div><dt>Tin đang mở</dt><dd>{number.format(open_jobs)}</dd></div>
          {source.full_salary != null && <div><dt>Lương đủ hai cận</dt><dd>{number.format(source.full_salary)}</dd></div>}
          {source.labeled_salary != null && <div><dt>Đủ lương và cấp độ</dt><dd>{number.format(source.labeled_salary)}</dd></div>}
          {source.missing_skills != null && <div><dt>Thiếu kỹ năng</dt><dd>{number.format(source.missing_skills)}</dd></div>}
        </dl>
        <p className="source-last">Lần ghi nhận có dữ liệu gần nhất<br/>{last_success
          ? <time dateTime={last_success}>{time.format(new Date(last_success))} (giờ VN)</time> : "Chưa ghi nhận"}
          {stale && <strong>Quá 30 giờ khi công bố</strong>}
        </p>
        <dl className="source-missing">{[
          ["Thiếu lương", source.missing_salary], ["Thiếu địa điểm", source.missing_location],
          ["Thiếu cấp độ", source.missing_level],
        ].map(([label, n]) => <div key={label}><dt>{label}</dt><dd>{open_jobs ? Math.round(Number(n) * 100 / open_jobs) + "%" : "—"}</dd></div>)}</dl>
      </li>;
    })}</ul> : <p className="workspace-state">Phiên bản này chưa ghi nhận độ phủ theo nguồn.</p>}
  </section>;
}
