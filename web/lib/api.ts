import type {Recommendation} from "./discovery";
import {jobQuery, type JobFilters} from "./job-search";
import {headers} from "next/headers";
import type {JobPage, MarketOverview, SalaryBand, SkillDemand} from "./types";

const serverBase = process.env.API_INTERNAL_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function request<T>(path: string): Promise<T | null> {
  try {
    const upstreamHeaders = new Headers();
    const secret = process.env.PROXY_SHARED_SECRET;
    if (secret) {
      if (process.env.VERCEL !== "1" || secret.length < 32 || !serverBase.startsWith("https://")) {
        return null;
      }
      const clientIp = (await headers()).get("x-vercel-forwarded-for");
      if (!clientIp) return null;
      upstreamHeaders.set("x-jobradar-proxy-secret", secret);
      upstreamHeaders.set("x-jobradar-client-ip", clientIp);
    }
    const response = await fetch(`${serverBase}${path}`, {
      cache: "no-store", headers: upstreamHeaders,
    });
    if (!response.ok) return null;
    return (await response.json()) as T;
  } catch {
    return null;
  }
}

export function getJobs(limit = 8, filters?: JobFilters) {
  const params = filters ? jobQuery(filters) : new URLSearchParams();
  params.set("limit", String(limit));
  return request<JobPage>(`/api/jobs?${params}`);
}

export function getMarketOverview() {
  return request<MarketOverview>("/api/analytics/market/overview");
}

export function getSkillDemand(limit = 10) {
  return request<SkillDemand[]>(`/api/analytics/skills/demand?limit=${limit}`);
}

export function getSalaryBands() {
  return request<SalaryBand[]>("/api/salary/bands");
}

export function getRecommendations() {
  return request<Recommendation[]>("/api/discovery/jobs");
}
