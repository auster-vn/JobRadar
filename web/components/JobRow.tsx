import {ArrowUpRight, Clock3, MapPin} from "lucide-react";
import {boardName, cityName} from "@/lib/display";
import type {Job} from "@/lib/types";

function salary(job: Job) {
  const format = (value: string) => job.salary_currency === "VND"
    ? (Number(value) / 1_000_000).toLocaleString("vi-VN", {maximumFractionDigits: 1}) + " tr"
    : Number(value).toLocaleString("vi-VN");
  if (job.salary_min && job.salary_max) return `${format(job.salary_min)} – ${format(job.salary_max)}`;
  if (job.salary_min) return `Từ ${format(job.salary_min)}`;
  if (job.salary_max) return `Đến ${format(job.salary_max)}`;
  return job.salary_negotiable ? "Thỏa thuận" : "Chưa công bố";
}

function age(value: string | null) {
  if (!value) return "Chưa rõ ngày đăng";
  const days = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 86_400_000));
  return days === 0 ? "Hôm nay" : `${days} ngày trước`;
}

export function JobRow({job}: {job: Job}) {
  const content = (
    <>
      <div className="job-main">
        <div className="job-title-line"><strong>{job.title}</strong>{job.platform === "demo" && <span className="demo-label">Demo</span>}</div>
        <div className="job-byline"><span>{job.company.name}</span>{job.platform !== "demo" && <span className="job-source">Nguồn {boardName(job.platform)}</span>}</div>
        <div className="job-meta"><span><MapPin size={14} />{job.location.map(cityName).join(", ") || "Việt Nam"}</span><span><Clock3 size={14} />{age(job.posted_at)}</span></div>
      </div>
      <div className="job-skills">{job.skills_required.slice(0, 3).map((skill) => <span key={skill}>{skill}</span>)}</div>
      <div className={job.salary_min || job.salary_max ? "job-salary" : "job-salary undisclosed"}><strong>{salary(job)}</strong>{(job.salary_min || job.salary_max) && <span>{job.salary_currency}/tháng</span>}</div>
      {job.source_url && <ArrowUpRight className="row-arrow" size={18} />}
    </>
  );
  return job.source_url ? <a href={job.source_url} target="_blank" rel="noreferrer" className="job-row">{content}</a> : <div className="job-row">{content}</div>;
}
