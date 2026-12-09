"use client";

import {usePathname, useRouter, useSearchParams} from "next/navigation";
import {Search} from "lucide-react";
import {useTransition, type ReactNode} from "react";
import {jobFilters, jobQuery} from "@/lib/job-search";

import {rememberSearch} from "@/lib/discovery";
import {SearchSuggestions} from "./SearchSuggestions";

export function JobSearchForm({className, label, children}: {
  className: string; label: string; children: ReactNode;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  return <form role="search" aria-label={label} aria-busy={pending} className={className}
    action="/jobs" method="get" onSubmit={event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      const filters = jobFilters({
        query: String(form.get("query") ?? ""), level: String(form.get("level") ?? ""),
        location: String(form.get("location") ?? ""),
      });
      rememberSearch(filters);
      const query = jobQuery(filters).toString();
      startTransition(() => router.push(query ? `/jobs?${query}` : "/jobs"));
    }}>{children}</form>;
}

export function HeaderSearch({query = "", level = "", location = ""}: {
  query?: string; level?: string; location?: string;
}) {
  return <JobSearchForm className="global-search" label="Tìm việc toàn trang">
    <SearchSuggestions filters={{query, level, location}} label="Từ khóa tìm việc toàn trang"
      placeholder="Vai trò, kỹ năng, công ty" />
    {level && <input type="hidden" name="level" value={level} />}
    {location && <input type="hidden" name="location" value={location} />}
    <button type="submit" aria-label="Tìm việc làm"><Search size={17} aria-hidden /></button>
  </JobSearchForm>;
}

export function CurrentHeaderSearch() {
  const search = useSearchParams();
  const pathname = usePathname();
  const filters = jobFilters(pathname === "/jobs" ? {
    query: search.get("query") ?? "", level: search.get("level") ?? "", location: search.get("location") ?? "",
  } : {});
  return <HeaderSearch key={pathname + "?" + jobQuery(filters)} {...filters} />;
}
