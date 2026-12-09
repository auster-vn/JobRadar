export type JobFilters = {query: string; level: string; location: string};
export type JobSearchParams = Partial<Record<keyof JobFilters, string | string[]>>;

export function jobFilters(params: JobSearchParams): JobFilters {
  const first = (value: string | string[] | undefined) =>
    (Array.isArray(value) ? value[0] : value)?.trim() ?? "";
  return {
    query: Array.from(first(params.query)).slice(0, 200).join(""),
    level: first(params.level),
    location: first(params.location),
  };
}

export function jobQuery(filters: JobFilters) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value);
  }
  return params;
}
