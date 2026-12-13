import Link from "next/link";
import {getSegment, reportQuery, type Report} from "@/lib/reports";
import {cityName} from "@/lib/display";

const millions = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 2});
function monthYear(date: string | null) {
  return date ? `${date.slice(5, 7)}/${date.slice(0, 4)}` : null;
}

export function SalarySpotlight({report}: {report: Report}) {
  const segment = getSegment(report, {});
  if (!segment) return null;
  const {p25, median, p75, sample_size, period_start, period_end} = segment;
  const measured = sample_size >= 3 && p25 != null && median != null && p75 != null;
  const start = monthYear(period_start);
  const end = monthYear(period_end);
  const period = start && end && start !== end ? ` từ ${start} đến ${end}` : end ? ` trong tháng ${end}` : start ? ` từ ${start}` : "";

  return <section className="salary-spotlight" aria-labelledby="spotlight-title">
    <h2 id="spotlight-title">Lương {segment.title}</h2>
    <p className="spotlight-scope">Lịch sử · Middle tại {cityName(segment.location)}</p>
    {measured ? <>
      <dl className="spotlight-median"><dt>Trung vị</dt>
        <dd><strong>{millions.format(median / 1_000_000)}</strong> triệu đồng/tháng</dd></dl>
      <p className="range-caption">Khoảng lương của 50% mẫu ở giữa</p>
      <div className="percentile-track" aria-hidden="true">
        <i style={{left: `${p75 > p25 ? 100 * (median - p25) / (p75 - p25) : 50}%`}} />
      </div>
      <div className="percentile-ends">
        <span>P25 <b>{millions.format(p25 / 1_000_000)} triệu</b></span>
        <span>P75 <b>{millions.format(p75 / 1_000_000)} triệu</b></span>
      </div>
    </> : <p className="spotlight-insufficient">Chưa đủ 3 quan sát để công bố mức lương.</p>}
    <p className="spotlight-sample">{sample_size} quan sát{measured && sample_size < 20 ? " (mẫu nhỏ)" : ""}{period}</p>
    <Link href={"/reports?" + reportQuery(report, segment)}>Xem báo cáo lương</Link>
  </section>;
}
