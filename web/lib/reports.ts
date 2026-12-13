import type {MarketOverview, SalaryBand, SkillDemand} from "./types";

export type Segment = {
  horizon?: "history" | "recent"; known_companies?: number;
  title: string; level: string; location: string; sample_size: number;
  p25: number | null; median: number | null; p75: number | null;
  period_start: string | null; period_end: string | null; sources: string[];
  open_jobs_90d: number; skills: {skill: string; job_count: number}[];
};
export type Report = {
  dataset_version: string; published_at: string; day: string; schema_version: number;
  recent_segments?: Segment[]; method?: string;
  overview: MarketOverview; segments: Segment[]; skills: SkillDemand[];
  coverage: {source: string; status: string | null; batch_id: string | null;
    missing_skills?: number; full_salary?: number; labeled_salary?: number; stalled?: boolean;
    scan_day?: string | null; pages_read?: number | null;
    completed_at: string | null; last_success: string | null; open_jobs: number;
    missing_salary: number; missing_level: number; missing_location: number}[];
};

export const reportsConfigured = Boolean(process.env.REPORTS_SUPABASE_URL && process.env.REPORTS_PUBLISHABLE_KEY);
export const validVersion = (value: string) => /^[a-f0-9]{64}$/.test(value);
export async function getReport(version?: string): Promise<Report | null> {
  if (version && !validVersion(version)) return null;
  const base = process.env.REPORTS_SUPABASE_URL;
  const key = process.env.REPORTS_PUBLISHABLE_KEY;
  if (!base || !key) return null;
  const url = new URL("/rest/v1/rpc/jobradar_report",base);
  if (version) url.searchParams.set("requested_version",version);
  const response = await fetch(url, {
    headers: {apikey: key},
    signal: AbortSignal.timeout(10000), next: {revalidate: version ? 86400 : 60},
  });
  if (!response.ok) throw new Error("Report service unavailable");
  return await response.json() as Report | null;
}
export type Filters = {horizon?: string; version?: string; title?: string; location?: string; level?: string};
export function getSegment(report: Report, filters: Filters) {
  if (filters.horizon && !["recent","history"].includes(filters.horizon)) return undefined;
  return (filters.horizon === "recent" ? report.recent_segments ?? [] : report.segments).find(s => s.title === (filters.title ?? "Backend Developer")
    && s.level === (filters.level ?? "mid") && s.location === (filters.location ?? "Ho Chi Minh"));
}
export function reportQuery(report: Report, segment: Segment) {
  return new URLSearchParams({version: report.dataset_version, title: segment.title,
    level: segment.level, location: segment.location, horizon: segment.horizon ?? "history"}).toString();
}

export function reportBands(report: Report | null): SalaryBand[] | null {
  if (!report) return null;
  return report.segments.flatMap(s => s.p25 != null && s.median != null && s.p75 != null
    ? [{...s, p25:s.p25, median:s.median, p75:s.p75, currency:"VND"}] : [])
    .sort((a,b)=>b.sample_size-a.sample_size);
}
