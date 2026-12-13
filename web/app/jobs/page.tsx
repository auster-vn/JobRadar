import type {Metadata} from "next";
import {JobsExplorer} from "@/components/JobsExplorer";
import {getJobs} from "@/lib/api";

import {jobFilters, jobQuery, type JobSearchParams} from "@/lib/job-search";

export const metadata: Metadata = {title: "Việc làm"};
export default async function JobsPage({searchParams}: {searchParams: Promise<JobSearchParams>}) {
  const filters = jobFilters(await searchParams);
  const jobs = await getJobs(20, filters);
  return <div className="page-stack"><section className="page-heading compact"><div><h1>Việc làm công nghệ</h1><p>Tin tuyển dụng đã chuẩn hóa theo kỹ năng, mức lương và cấp độ.</p></div></section><JobsExplorer key={jobQuery(filters).toString()} initial={jobs} filters={filters} /></div>;
}
