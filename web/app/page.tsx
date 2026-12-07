import {ArrowRight, BriefcaseBusiness, Building2, CalendarPlus, WalletCards} from "lucide-react";
import Link from "next/link";

import {JobRow} from "@/components/JobRow";
import {SalaryBands} from "@/components/SalaryBands";
import {SkillChart} from "@/components/SkillChart";
import {getJobs, getMarketOverview, getSalaryBands, getSkillDemand} from "@/lib/api";

const number = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 1});
const vietnamTime = new Intl.DateTimeFormat("vi-VN", {
  dateStyle: "short", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh",
});
export default async function DashboardPage() {
  const [jobs, overview, skills, bands] = await Promise.all([
    getJobs(6), getMarketOverview(), getSkillDemand(6), getSalaryBands(),
  ]);
  const metrics = [
    {label: "Tin đang mở", value: overview?.active_jobs, icon: BriefcaseBusiness},
    {label: "Doanh nghiệp", value: overview?.companies, icon: Building2},
    {label: "Tin mới trong 7 ngày", value: overview?.new_this_week, icon: CalendarPlus},
    {label: "Lương trung bình", value: overview?.average_salary == null ? null : overview.average_salary / 1_000_000,
      unit: "tr VND/tháng", icon: WalletCards, sampleSize: overview?.average_salary_sample_size},
  ];
  return <div className="page-stack">
    <header className="page-heading"><div><h1>Toàn cảnh thị trường</h1>
      <p>Việc làm, kỹ năng và mức lương công nghệ tại Việt Nam.</p></div>
      <Link href="/jobs" className="primary-button">Khám phá việc làm <ArrowRight size={16} /></Link></header>
    <section aria-label="Chỉ số thị trường">
      <div className="metric-grid">{metrics.map(({label, value, icon: Icon, unit, sampleSize}) =>
        <article className="metric" key={label}><div className="metric-label"><Icon size={16} /><p>{label}</p></div>
          <strong>{value == null ? "—" : number.format(value)} {value != null && unit && <small>{unit}</small>}</strong>
          {sampleSize != null && <small>{number.format(sampleSize)} tin có cả lương tối thiểu và tối đa bằng VND</small>}
        </article>)}</div>
      {!overview && <p className="inline-error">Chưa tải được chỉ số thị trường.</p>}
      {overview && <p className="data-note">{overview.average_salary_sample_size == null
        ? "Các chỉ số thị trường từ phiên bản API này có thể bao gồm tin Demo."
        : <>Các chỉ số chỉ tính tin tuyển dụng thực đang mở. {overview.last_successful_scrape_at
          ? <>Lượt thu thập thành công gần nhất kết thúc lúc <time dateTime={overview.last_successful_scrape_at}>
            {vietnamTime.format(new Date(overview.last_successful_scrape_at))}</time> (giờ Việt Nam).</>
          : "Chưa ghi nhận lượt thu thập thành công."}</>}</p>}
    </section>
    <div className="dashboard-grid"><article className="panel">
      <div className="panel-heading"><div><h2>Kỹ năng được tìm kiếm</h2><p>Số tin đang mở yêu cầu kỹ năng trong 90 ngày qua</p></div>
        <Link href="/market">Chi tiết <ArrowRight size={15} /></Link></div><SkillChart data={skills} />
    </article><SalaryBands data={bands} /></div>
    <section className="panel jobs-panel"><div className="panel-heading"><div><h2>Việc làm mới nhất</h2></div>
      <Link href="/jobs">Xem tất cả <ArrowRight size={15} /></Link></div>
      <div className="job-list">{jobs?.data.length ? jobs.data.map(job => <JobRow job={job} key={job.id} />)
        : <p className="workspace-state">{jobs ? "Chưa có tin đang mở." : "Chưa tải được danh sách việc làm."}</p>}</div>
    </section>
  </div>;
}
