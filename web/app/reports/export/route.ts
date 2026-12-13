import {getReport, getSegment, validVersion} from "@/lib/reports";

function escape(value: unknown) {
  const raw = String(value ?? "");
  const safe = /^[\s]*[=+@\-]/.test(raw) ? "'"+raw : raw;
  return '"'+safe.replace(/"/g,'""')+'"';
}
export async function GET(request: Request) {
  const filters = Object.fromEntries(new URL(request.url).searchParams);
  if (!validVersion(filters.version ?? "")) return new Response("Thiếu phiên bản dữ liệu hợp lệ.",{status:400});
  let report;
  try { report = await getReport(filters.version); }
  catch { return new Response("Chưa tải được báo cáo.",{status:503}); }
  const s = report && getSegment(report,filters);
  if (!report || !s) return new Response("Không tìm thấy báo cáo.",{status:404});
  if (s.sample_size<3) return new Response("Chưa đủ mẫu.",{status:422});
  const columns = ["dataset_version","published_at","title","level","location","period_start","period_end","sources","sample_size","p25","p50","p75","currency","unit","method","open_jobs_90d","skills_by_job_count"];
  const row = [report.dataset_version,report.published_at,s.title,s.level,s.location,s.period_start,s.period_end,s.sources.join("|"),s.sample_size,s.p25,s.median,s.p75,"VND","month","market_quantiles",s.open_jobs_90d,JSON.stringify(s.skills)];
  if (report.schema_version >= 2) {
    columns.push("horizon","salary_basis","known_companies");
    row.push(s.horizon ?? "history", report.method ?? "two_sided_midpoint", s.known_companies ?? 0);
  }
  return new Response("\uFEFF"+[columns,row].map(r=>r.map(escape).join(",")).join("\r\n")+"\r\n",{
    headers:{"Content-Type":"text/csv; charset=utf-8","Content-Disposition":`attachment; filename="jobradar-${report.dataset_version.slice(0,12)}.csv"`,
      "Cache-Control":"public, max-age=86400, immutable"},
  });
}
