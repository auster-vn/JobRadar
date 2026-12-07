import Link from "next/link";
import {notFound} from "next/navigation";
import {getReport, getSegment, reportQuery, type Filters} from "@/lib/reports";

export const metadata = {title: "Báo cáo tuyển dụng"};
export const dynamic = "force-dynamic";
const money = (value: number | null) => value == null ? "—" : new Intl.NumberFormat("vi-VN").format(value);
const vnTime = (value: string | null) => value ? new Date(value).toLocaleString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh"}) : "Chưa ghi nhận";
const city = (value: string) => value === "Ha Noi" ? "Hà Nội" : "TP.HCM";

export default async function ReportsPage({searchParams}: {searchParams: Promise<Filters>}) {
  const filters = await searchParams;
  let report;
  try { report = await getReport(filters.version); }
  catch { return <section className="panel" role="alert"><h1>Chưa tải được báo cáo</h1><p>Vui lòng thử lại sau.</p></section>; }
  if (!report && filters.version) notFound();
  if (!report) return <section className="panel"><h1>Báo cáo tuyển dụng</h1><p>Chưa có phiên bản dữ liệu được công bố.</p></section>;
  const segment = getSegment(report, filters);
  if (!segment) notFound();
  const query = reportQuery(report, segment);
  return <div className="page-stack">
    <header className="page-heading"><div><h1>Báo cáo tuyển dụng</h1><p>Dữ liệu công bố lúc {vnTime(report.published_at)} (giờ Việt Nam) · Phiên bản {report.dataset_version.slice(0,12)}</p></div></header>
    <form className="filter-bar" action="/reports">
      <input type="hidden" name="version" value={report.dataset_version}/>
      <label>Vai trò<select name="title" defaultValue={segment.title}>{[...new Set(report.segments.map(s=>s.title))].map(t=><option key={t}>{t}</option>)}</select></label>
      <label>Địa điểm<select name="location" defaultValue={segment.location}>{["Ho Chi Minh","Ha Noi"].map(t=><option value={t} key={t}>{city(t)}</option>)}</select></label>
      <label>Cấp độ<select name="level" defaultValue="mid"><option value="mid">Middle</option></select></label>
      <button className="primary-button" type="submit">Xem báo cáo</button>
    </form>
    <section className="panel page-stack"><div className="panel-heading"><div><h2>{segment.title} · Middle · {city(segment.location)}</h2>
      <p>{segment.sample_size} quan sát lương{segment.sample_size>=3 && segment.sample_size<20 ? " · Mẫu nhỏ" : ""} · {segment.period_start ?? "—"} đến {segment.period_end ?? "—"}</p></div></div>
      {segment.sample_size>=3 ? <><table className="demand-table"><caption>Lương đăng tuyển (VND/tháng)</caption><thead><tr><th>P25</th><th>Trung vị (P50)</th><th>P75</th></tr></thead>
        <tbody><tr><td>{money(segment.p25)}</td><td>{money(segment.median)}</td><td>{money(segment.p75)}</td></tr></tbody></table>
        <p>Nguồn lương: {segment.sources.join(", ")}. Mỗi quan sát dùng trung điểm khoảng lương, hoặc đầu khoảng được công khai. Kỳ lấy mẫu tối đa 6 tháng cho tin mới và 24 tháng cho dữ liệu lịch sử.</p></>
        : <p>Chưa đủ 3 quan sát để công bố phân vị cho phân khúc này.</p>}
      <div className="hero-actions">{segment.sample_size>=3 && <a className="primary-button" href={"/reports/export?"+query}>Xuất CSV</a>}
        <Link className="secondary-button" href={"/reports?"+query}>Liên kết cố định</Link>
        {filters.version && <Link className="secondary-button" href={"/reports?"+new URLSearchParams({title:segment.title,level:segment.level,location:segment.location})}>Xem kỳ mới nhất</Link>}</div>
    </section>
    <section className="panel"><div className="panel-heading"><div><h2>Kỹ năng trong phân khúc</h2><p>{segment.open_jobs_90d} tin còn mở được đăng trong 90 ngày trước kỳ báo cáo.</p></div></div>
      {segment.skills.length ? <ul className="band-list">{segment.skills.map(s=><li key={s.skill}><strong>{s.skill}</strong><span>{s.job_count} tin</span></li>)}</ul> : <p>Chưa ghi nhận kỹ năng trong kỳ này.</p>}
    </section>
    <section className="panel"><div className="panel-heading"><div><h2>Độ phủ từng nguồn</h2><p>Tỷ lệ thiếu tính trên toàn bộ tin còn mở của từng nguồn. Các nguồn có phạm vi thu thập khác nhau.</p></div></div>
      <ul className="band-list">{report.coverage.map(s=><li key={s.source}><div><strong>{s.source} · {s.open_jobs} tin</strong>
        <small>Lần thành công gần nhất: {vnTime(s.last_success)} · {s.last_success && Date.parse(filters.version ? report.published_at : new Date().toISOString()) - Date.parse(s.last_success) > 30*3600000 ? "Nguồn trễ hơn 30 giờ" : s.status==="completed" ? "Hoàn tất" : "Nguồn chưa hoàn tất"}</small>
        <small>{[["lương",s.missing_salary],["địa điểm",s.missing_location],["cấp độ",s.missing_level]].map(([label,n])=>`Thiếu ${label}: ${s.open_jobs ? Math.round(Number(n)*100/s.open_jobs)+"%" : "—"}`).join(" · ")}</small></div></li>)}</ul>
    </section>
  </div>;
}
