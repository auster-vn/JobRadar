import {cityName} from "@/lib/display";
import Link from "next/link";
import {ArrowUpRight, WalletCards} from "lucide-react";
import type {SalaryBand} from "@/lib/types";

const number = new Intl.NumberFormat("vi-VN", {maximumFractionDigits: 1});

export function SalaryBands({data}: {data: SalaryBand[] | null}) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <div><h2><WalletCards aria-hidden size={20} />Lương theo vị trí</h2><p>Trung vị của các nhóm có nhiều quan sát nhất</p></div>
        <Link className="panel-action" href="/salary" aria-label="Tra cứu mức lương"><ArrowUpRight size={17} /></Link>
      </div>
      {data?.length ? <ul className="band-list">{data.slice(0, 4).map(row =>
        <li key={JSON.stringify([row.title, row.level, row.location])}>
          <div><strong>{row.title}</strong><small>{[row.location && cityName(row.location), row.level === "mid" ? "Middle" : row.level, `${row.sample_size} quan sát`].filter(Boolean).join(" · ")}</small></div>
          <span>{number.format(row.median / 1_000_000)} tr <small>{row.currency}/tháng</small></span>
        </li>)}</ul> : <p className="workspace-state">{data ? "Chưa đủ quan sát để so sánh." : "Chưa tải được dữ liệu lương."}</p>}
    </section>
  );
}
