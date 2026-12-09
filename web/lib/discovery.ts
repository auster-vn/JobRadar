import {jobQuery, type JobFilters} from "./job-search";
import type {Job} from "./types";

export type Suggestion = {term: string; kind: "role" | "skill" | "company"; jobs: number};
export type Recommendation = {job: Job; reason: "skill" | "role" | "company" | "terms" | "filters" | "recent"};

const storageKey = "jobradar.last-job-search";
const changed = "jobradar:search-changed";

export function recentSearch(): string {
  try { return sessionStorage.getItem(storageKey) ?? ""; } catch { return ""; }
}

export function rememberSearch(filters?: JobFilters) {
  const value = filters && jobQuery(filters).toString();
  try {
    if (value) sessionStorage.setItem(storageKey, value);
    else sessionStorage.removeItem(storageKey);
    window.dispatchEvent(new Event(changed));
  } catch { /* Search remains available when browser storage is disabled. */ }
}

export function subscribeSearch(listener: () => void) {
  window.addEventListener(changed, listener);
  return () => window.removeEventListener(changed, listener);
}
