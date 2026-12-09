import {ArrowRight, BriefcaseBusiness, ChartNoAxesColumnIncreasing} from "lucide-react";
import Link from "next/link";
import {getReport, reportBands, reportsConfigured} from "@/lib/reports";
import {JobRecommendations} from "@/components/JobRecommendations";
import {JobRow} from "@/components/JobRow";
import {SalaryBands} from "@/components/SalaryBands";
import {SalarySpotlight} from "@/components/SalarySpotlight";
import {SkillChart} from "@/components/SkillChart";
import {getJobs, getRecommendations, getMarketOverview, getSalaryBands, getSkillDemand} from "@/lib/api";

const number = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 1});
const vietnamTime = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Ho_Chi_Minh",
});
export default async function DashboardPage() {
  const [jobs, recommendations, report, fallbackOverview, fallbackSkills, fallbackBands] = await Promise.all([
    getJobs(6), getRecommendations(), reportsConfigured ? getReport().catch(() => null) : null,
    reportsConfigured ? null : getMarketOverview(), reportsConfigured ? null : getSkillDemand(6),
    reportsConfigured ? null : getSalaryBands(),
  ]);
  const overview = reportsConfigured ? report?.overview : fallbackOverview;
  const skills = report?.skills.slice(0, 6) ?? fallbackSkills;
  const bands = reportsConfigured ? reportBands(report) : fallbackBands;
  const metrics = [
    {label: "Tin đang mở", value: overview?.active_jobs},
    {label: "Doanh nghiệp", value: overview?.companies},
    {label: "Tin mới trong 7 ngày", value: overview?.new_this_week},
    {label: "Lương trung bình", value: overview?.average_salary == null ? null : overview.average_salary / 1_000_000,
      unit: "triệu đồng/tháng", sampleSize: overview?.average_salary_sample_size},
  ];

  return (
    <div className="page-stack">
      <header className="overview-hero">
        <div className="hero-copy">
          <h1>Thị trường việc làm IT</h1>
          <p>Việc đang tuyển, kỹ năng và mức lương công khai tại Việt Nam.</p>
          <div className="hero-actions">
            <Link href="/jobs" className="primary-button">Tìm việc làm</Link>
            <Link href="/salary" className="secondary-button">Tra cứu mức lương</Link>
          </div>
          {report && <p className="report-dateline">Công bố lúc <time dateTime={report.published_at}>
            {vietnamTime.format(new Date(report.published_at))}</time> (giờ Việt Nam)</p>}
        </div>
        {report && <SalarySpotlight report={report} />}
      </header>
      <section aria-label="Chỉ số thị trường" className="overview-metrics">
        <dl className="market-totals">{metrics.map(({label, value, unit, sampleSize}) =>
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value == null ? "—" : number.format(value)}{value != null && unit && <small>{unit}</small>}
              {sampleSize != null && <small className="sample">{number.format(sampleSize)} tin có cả mức lương thấp nhất và cao nhất</small>}
            </dd>
          </div>)}</dl>
        {!overview && <p className="inline-error">Chưa tải được chỉ số thị trường.</p>}
        {overview && <p className="data-note">{overview.average_salary_sample_size == null
          ? "Các chỉ số thị trường từ phiên bản API này có thể bao gồm tin Demo."
          : <>Các chỉ số chỉ tính tin tuyển dụng thực đang mở. {overview.last_successful_scrape_at
            ? <>Lượt thu thập thành công gần nhất kết thúc lúc <time dateTime={overview.last_successful_scrape_at}>
              {vietnamTime.format(new Date(overview.last_successful_scrape_at))}</time> (giờ Việt Nam).</>
            : "Chưa ghi nhận lượt thu thập thành công."}</>}</p>}
      </section>
      <JobRecommendations initial={recommendations} />
      <div className="dashboard-grid">
        <article className="panel">
          <div className="panel-heading">
            <div><h2><ChartNoAxesColumnIncreasing aria-hidden size={20} />Kỹ năng nhà tuyển dụng yêu cầu</h2><p>Số tin đang mở yêu cầu kỹ năng trong 90 ngày qua</p></div>
            <Link href="/market">Chi tiết <ArrowRight size={15} /></Link>
          </div>
          <SkillChart data={skills} />
        </article>
        <SalaryBands data={bands} />
      </div>
      <section className="panel jobs-panel">
        <div className="panel-heading"><h2><BriefcaseBusiness aria-hidden size={20} />Việc làm mới nhất</h2>
          <Link href="/jobs">Xem tất cả <ArrowRight size={15} /></Link></div>
        <div className="job-list">{jobs?.data.length ? jobs.data.map(job => <JobRow job={job} key={job.id} />)
          : <p className="workspace-state">{jobs ? "Chưa có tin đang mở." : "Chưa tải được danh sách việc làm."}</p>}</div>
      </section>
    </div>
  );
}
