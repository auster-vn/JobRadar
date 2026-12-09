import type {SkillDemand} from "@/lib/types";

export function SkillChart({data}: {data: SkillDemand[] | null}) {
  if (!data?.length) {
    return <p className="workspace-state">{data ? "Chưa có kỹ năng trong kỳ này." : "Chưa tải được nhu cầu kỹ năng."}</p>;
  }
  const rows = data.slice(0, 6);
  const max = Math.max(1, ...rows.map(row => row.job_count));
  return (
    <ol className="skill-bars" aria-label="Số tin yêu cầu từng kỹ năng">
      {rows.map(row => <li key={row.skill}>
        <span>{row.skill}</span>
        <div className="bar-track" aria-hidden="true"><i style={{width: `${100 * row.job_count / max}%`}} /></div>
        <strong>{row.job_count.toLocaleString("vi-VN")}</strong>
      </li>)}
    </ol>
  );
}
