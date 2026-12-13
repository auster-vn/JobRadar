import Link from "next/link";
import {getReport,reportBands,reportsConfigured} from "@/lib/reports";
import type {Metadata} from "next";
import {SalaryBands} from "@/components/SalaryBands";
import {SkillChart} from "@/components/SkillChart";
import {getSalaryBands, getSkillDemand} from "@/lib/api";

export const metadata: Metadata = {title: "Thị trường"};

export default async function MarketPage() {
  const report = reportsConfigured ? await getReport().catch(()=>null) : null;
  const [skills, bands] = reportsConfigured ? [report?.skills.slice(0,12) ?? null, reportBands(report)] as const : await Promise.all([getSkillDemand(12), getSalaryBands()]);
  return <div className="page-stack">
    <header className="page-heading"><div><h1>Nhịp đập thị trường</h1>
      <p>Nhu cầu kỹ năng trong 90 ngày và mức lương ghi nhận theo vị trí.</p></div><Link className="secondary-button" href="/reports">Báo cáo và CSV</Link></header>
    <div className="dashboard-grid">
      <section className="panel"><div className="panel-heading"><div><h2>Nhu cầu kỹ năng</h2><p>Số tin đang mở yêu cầu từng kỹ năng</p></div></div>
        <SkillChart data={skills} /></section><SalaryBands data={bands} />
    </div>
    <section className="panel market-table"><div className="panel-heading"><h2>Xếp hạng kỹ năng</h2></div>
      {skills?.length ? <table className="demand-table"><thead><tr><th>Hạng</th><th>Kỹ năng</th><th>Số tin</th><th>So với tháng trước</th></tr></thead>
        <tbody>{skills.map(row => <tr key={row.skill}><td>{row.demand_rank}</td><th scope="row">{row.skill}</th>
          <td>{row.job_count}</td><td>{row.mom_growth_pct == null ? "—" : row.mom_growth_pct.toLocaleString("vi-VN", {signDisplay: "exceptZero"}) + "%"}</td></tr>)}</tbody>
      </table> : <p className="workspace-state">{skills ? "Chưa có kỹ năng trong kỳ này." : "Chưa tải được bảng xếp hạng."}</p>}
    </section>
  </div>;
}
