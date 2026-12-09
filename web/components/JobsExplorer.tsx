"use client";

import {Filter, Search} from "lucide-react";
import {useState} from "react";

import {SearchSuggestions} from "./SearchSuggestions";
import {JobSearchForm} from "./JobSearchForm";
import {jobQuery, type JobFilters} from "@/lib/job-search";
import {cityName} from "@/lib/display";
import {JobRow} from "./JobRow";
import {publicApiBase} from "@/lib/client-api";
import type {JobPage} from "@/lib/types";

const levels: Record<string, string> = {junior: "Junior", mid: "Middle", senior: "Senior", lead: "Lead"};
const locations = ["Ho Chi Minh", "Ha Noi", "Da Nang", "Remote"];

export function JobsExplorer({initial, filters}: {initial: JobPage | null; filters: JobFilters}) {
  const [level, setLevel] = useState(filters.level);
  const [location, setLocation] = useState(filters.location);
  const [page, setPage] = useState(initial);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  async function load(cursor?: string | null) {
    if (loading) return;
    const params = jobQuery(filters);
    params.set("limit", "20");
    if (cursor) {
      params.set("cursor", cursor);
      params.set("include_total", "false");
    }
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${publicApiBase}/api/jobs?${params}`);
      if (!response.ok) throw new Error(`Search failed with status ${response.status}`);
      const next: JobPage = await response.json();
      setPage(previous => cursor && previous ? {
        ...next,
        pagination: {...next.pagination, total_count: next.pagination.total_count ?? previous.pagination.total_count},
        data: [...previous.data, ...next.data],
      } : next);
    } catch {
      setError("Không thể tải việc làm. Vui lòng thử lại.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <JobSearchForm className="filter-bar jobs-filters" label="Bộ lọc việc làm">
        <div className="search-input"><Search size={18} aria-hidden />
          <SearchSuggestions filters={{...filters, level, location}} label="Từ khóa" placeholder="Vai trò, công ty hoặc kỹ năng" />
        </div>
        <label><span>Cấp độ</span><select name="level" value={level} onChange={e => setLevel(e.target.value)}>
          <option value="">Tất cả</option>
          {filters.level && !Object.hasOwn(levels, filters.level) && <option>{filters.level}</option>}
          {Object.entries(levels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        <label><span>Khu vực</span><select name="location" value={location} onChange={e => setLocation(e.target.value)}>
          <option value="">Toàn quốc</option>
          {filters.location && !locations.includes(filters.location) && <option>{filters.location}</option>}
          {locations.map(value => <option key={value} value={value}>{cityName(value)}</option>)}
        </select></label>
        <button className="primary-button" type="submit"><Filter size={17} aria-hidden />Lọc kết quả</button>
      </JobSearchForm>
      {error ? <div className="inline-error" role="alert">{error}</div> : null}
      {page ? <>
        <div className="results-heading"><strong>{page.pagination.total_count != null ? `${page.pagination.total_count.toLocaleString("vi-VN")} việc làm phù hợp` : "Việc làm phù hợp"}</strong><span>Mới nhất trước</span></div>
        <section className="panel jobs-panel"><div className="job-list">{page.data.length ? page.data.map(job => <JobRow job={job} key={job.id} />)
          : <div className="empty-state"><Search size={28} /><strong>Không tìm thấy kết quả</strong><span>Thử thay đổi từ khóa hoặc bộ lọc.</span></div>}</div></section>
        {page.pagination.next_cursor && <button type="button" className="secondary-button load-more" disabled={loading} onClick={() => load(page.pagination.next_cursor)}>Xem thêm việc làm</button>}
      </> : <div className="panel workspace-state">Chưa tải được danh sách việc làm.<button type="button" className="secondary-button" disabled={loading} onClick={() => load()}>Thử lại</button></div>}
    </>
  );
}
