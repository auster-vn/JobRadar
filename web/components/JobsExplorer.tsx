"use client";

import {Filter, LoaderCircle, Search} from "lucide-react";
import {FormEvent, useState} from "react";

import {JobRow} from "./JobRow";
import {publicApiBase} from "@/lib/client-api";
import type {JobPage} from "@/lib/types";

export function JobsExplorer({initial}: {initial: JobPage | null}) {
  const [page, setPage] = useState(initial);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [level, setLevel] = useState("");
  const [location, setLocation] = useState("");

  const [applied, setApplied] = useState("");
  async function load(params: URLSearchParams, append = false) {
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${publicApiBase}/api/jobs?${params}`);
      if (!response.ok) throw new Error(`Search failed with status ${response.status}`);
      const next: JobPage = await response.json();
      setPage(previous => append && previous ? {...next, pagination: {...next.pagination,total_count:next.pagination.total_count ?? previous.pagination.total_count}, data: [...previous.data, ...next.data]} : next);
      if (!append) setApplied(params.toString());
    } catch {
      setError("Không thể tải việc làm. Vui lòng thử lại.");
    } finally {
      setLoading(false);
    }
  }

  function search(event: FormEvent) {
    event.preventDefault();
    const params = new URLSearchParams({limit: "20"});
    if (query) params.set("query", query);
    if (level) params.set("level", level);
    if (location) params.set("location", location);
    void load(params);
  }

  function loadMore() {
    const cursor = page?.pagination.next_cursor;
    if (!cursor || loading) return;
    const params = new URLSearchParams(applied || "limit=20");
    params.set("cursor", cursor);
    params.set("include_total","false");
    void load(params, true);
  }

  return (
    <>
      <form className="filter-bar jobs-filters" onSubmit={search}>
        <label className="search-input"><Search size={18} /><input aria-label="Từ khóa" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Vai trò, công ty hoặc kỹ năng" /></label>
        <label><span>Cấp độ</span><select value={level} onChange={(event) => setLevel(event.target.value)}><option value="">Tất cả</option><option value="junior">Junior</option><option value="mid">Middle</option><option value="senior">Senior</option><option value="lead">Lead</option></select></label>
        <label><span>Khu vực</span><select value={location} onChange={(event) => setLocation(event.target.value)}><option value="">Toàn quốc</option><option value="Ho Chi Minh">TP.HCM</option><option value="Ha Noi">Hà Nội</option><option value="Da Nang">Đà Nẵng</option><option value="Remote">Từ xa</option></select></label>
        <button className="primary-button" type="submit" disabled={loading}>{loading ? <LoaderCircle className="spin" size={17} /> : <Filter size={17} />}Lọc kết quả</button>
      </form>
      {error ? <div className="inline-error" role="alert">{error}</div> : null}
      {page ? <>
        <div className="results-heading"><strong>{page.pagination.total_count != null ? `${page.pagination.total_count.toLocaleString("vi-VN")} việc làm phù hợp` : "Việc làm phù hợp"}</strong><span>Mới nhất trước</span></div>
        <section className="panel jobs-panel"><div className="job-list">{page.data.length ? page.data.map(job => <JobRow job={job} key={job.id} />)
          : <div className="empty-state"><Search size={28} /><strong>Không tìm thấy kết quả</strong><span>Thử thay đổi từ khóa hoặc bộ lọc.</span></div>}</div></section>
        {page.pagination.next_cursor && <button type="button" className="secondary-button load-more" disabled={loading} onClick={loadMore}>Xem thêm việc làm</button>}
      </> : <div className="panel workspace-state">Chưa tải được danh sách việc làm.<button type="button" className="secondary-button" disabled={loading} onClick={() => load(new URLSearchParams({limit: "20"}))}>Thử lại</button></div>}
    </>
  );
}
