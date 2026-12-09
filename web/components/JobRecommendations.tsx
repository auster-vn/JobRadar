"use client";

import Link from "next/link";
import {useEffect, useState, useSyncExternalStore} from "react";
import {JobRow} from "./JobRow";
import {cityName} from "@/lib/display";
import {recentSearch, rememberSearch, subscribeSearch, type Recommendation} from "@/lib/discovery";

const explanations = {
  skill: "Khớp kỹ năng", role: "Khớp chức danh", company: "Khớp công ty",
  terms: "Có từ khóa trong tin tuyển dụng", filters: "Đúng bộ lọc đã chọn",
  recent: "Ưu tiên ngày đăng gần nhất",
};

function RecommendationList({items}: {items: Recommendation[]}) {
  return <ul className="recommended-list">{items.map(({job, reason}) =>
    <li key={job.id}><p className="match-reason">{explanations[reason]}</p><JobRow job={job} /></li>
  )}</ul>;
}

function Matches({search, initial}: {search: string; initial: Recommendation[] | null}) {
  const [items, setItems] = useState<Recommendation[] | null>(search ? null : initial);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!search && initial !== null && !attempt) return;
    const controller = new AbortController();
    void (async () => {
      try {
        const response = await fetch("/api/discovery/jobs?" + search, {cache: "no-store", signal: controller.signal});
        if (!response.ok) throw new Error();
        const next: Recommendation[] = await response.json();
        if (!controller.signal.aborted) {setItems(next); setFailed(false);}
      } catch { if (!controller.signal.aborted) setFailed(true); }
    })();
    return () => controller.abort();
  }, [search, initial, attempt]);
  if (failed) return <div className="workspace-state" role="status">Chưa tải được gợi ý.
    <button className="secondary-button" onClick={() => {setFailed(false); setAttempt(n => n + 1);}}>Thử lại</button></div>;
  if (!items) return <p className="workspace-state" role="status">Đang tải việc làm gợi ý…</p>;
  if (!items.length) return <p className="workspace-state">Chưa có tin đang mở phù hợp với lựa chọn này.</p>;
  return <RecommendationList items={items} />;
}

export function JobRecommendations({initial}: {initial: Recommendation[] | null}) {
  const search = useSyncExternalStore(subscribeSearch, recentSearch, () => "");
  const params = new URLSearchParams(search);
  const criteria = [params.get("query"), params.get("level"), cityName(params.get("location") ?? "")].filter(Boolean);
  return <section className="panel recommendation-panel" aria-labelledby="recommend-heading">
    <div className="panel-heading"><div><h2 id="recommend-heading">Việc làm gợi ý</h2>
      <p>{search ? "Theo lần tìm gần nhất trong thẻ này · " + criteria.join(" · ")
        : "Tin đang tuyển, ưu tiên ngày đăng gần nhất và đa dạng nhà tuyển dụng."}</p></div>
      {search && <button type="button" className="text-button" onClick={() => rememberSearch()}>Xóa lựa chọn</button>}
    </div>
    <Matches key={search} search={search} initial={initial} />
    {search && <Link className="all-matches" href={"/jobs?" + search}>Xem kết quả tìm kiếm →</Link>}
  </section>;
}
