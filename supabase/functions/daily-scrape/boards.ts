import { load } from "npm:cheerio@1.1.2/slim";
import robotsParser from "npm:robots-parser@3.0.1";
import rules from "./assets.json" with { type: "json" };

export const sources = ["itviec", "topcv", "vietnamworks"] as const;
export type Source = typeof sources[number];
const agent = "JobRadarVN-Research-Bot/1.0 (+https://jobradar-demo.vercel.app)";
const pages = {
  itviec: "https://itviec.com/it-jobs",
  topcv: "https://www.topcv.vn/tim-viec-lam-cong-nghe-thong-tin",
  vietnamworks: "https://www.vietnamworks.com/it-phan-mem-kv",
};
const search = "https://ms.vietnamworks.com/job-search/v1.0/search";
const tech = new RegExp(rules.tech, "i");
const exclude = new RegExp(rules.exclude, "i");
const roles = rules.roles.map(([p, v]) => [new RegExp(p, "i"), v] as const);
const levels = rules.levels.map(([p, v]) => [new RegExp(p, "i"), v] as const);
const text = (v: unknown) =>
  typeof v === "string" ? v.replace(/\s+/g, " ").trim() : "";
const fold = (s: string) =>
  s.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
const unique = (a: string[]) => [...new Set(a.map(text).filter(Boolean))];
const identity = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
const eligible = (title: string) => tech.test(title) && !exclude.test(title);

interface Listing {
  id: string;
  url: string;
  title: string;
  employer: string;
  cities: string[];
  skills: string[];
  salary: string;
  level?: string;
  jobType?: string;
  posted?: string;
  expires?: string;
  low?: number;
  high?: number;
}

export function instant(value: unknown, end = false): string | undefined {
  let s = text(value);
  if (!s) return;
  if (/^\d{4}-\d\d-\d\d$/.test(s)) s += end ? "T23:59:59.999" : "T00:00:00";
  if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d/.test(s)) return;
  if (!/(Z|[+-]\d\d:\d\d)$/i.test(s)) s += "+07:00";
  const t = Date.parse(s);
  return Number.isFinite(t) ? new Date(t).toISOString() : undefined;
}

function city(s: string) {
  const cleaned = s.replace(/\s*\(mới\)\s*/gi, " ").trim();
  if (/^(\d+\s+)?nơi khác$/i.test(cleaned)) return "";
  const key = fold(cleaned).replace(/đ/g, "d").replace(/[^a-z0-9]+/g, " ")
    .trim();
  return (rules.cities as Record<string, string>)[key] ?? cleaned;
}

// Accept explicit monthly ranges on listing cards. VietnamWorks supplies numeric fields.
export function salaryBounds(
  label: string,
): [number | undefined, number | undefined] {
  const s = fold(label).replace(/đ/g, "d");
  if (
    /nam|year|gio|hour|ngay|day|thuong luong|thoa thuan|negotiab|sign in/.test(
      s,
    )
  ) return [undefined, undefined];
  const usd = /usd|\$/.test(s);
  const million = /trieu|million|\btr\b/.test(s);
  if (!usd && !million && !/vnd/.test(s)) return [undefined, undefined];
  const vals = [...s.matchAll(/\d+(?:[.,]\d+)*/g)].map(([n]) =>
    Number(
      /^\d{1,3}(?:[.,]\d{3})+$/.test(n)
        ? n.replace(/[.,]/g, "")
        : n.replace(",", "."),
    ) *
    (usd ? 25000 : million ? 1000000 : 1)
  );
  if (
    !vals.length || vals.length > 2 ||
    vals.some((v) => !Number.isFinite(v) || v < 1000000 || v > 200000000)
  ) return [undefined, undefined];
  if (vals.length === 2 && /[-–—]|den/.test(s) && vals[0] <= vals[1]) {
    return [vals[0], vals[1]];
  }
  if (vals.length === 1 && /len den|toi da|toi\b|up to|max/.test(s)) {
    return [undefined, vals[0]];
  }
  if (vals.length === 1 && /\btu\b|from|minimum/.test(s)) {
    return [vals[0], undefined];
  }
  return [undefined, undefined];
}

function row(job: Listing, now: number) {
  if (
    !job.id || !job.employer || !eligible(job.title) || !job.posted ||
    !job.expires ||
    !(Date.parse(job.posted) <= now && now < Date.parse(job.expires))
  ) return;
  // Match workers.scrape_tasks._normalize_company, including its ASCII transliteration.
  const companyKey = fold(job.employer).replace(/[^\x00-\x7F]/g, "").replace(
    /[^a-z0-9]+/g,
    "-",
  ).replace(/^-|-$/g, "");
  const locations = unique(
    job.cities.flatMap((s) => s.split(/\s+&\s+/)).map(city),
  );
  if (!companyKey || !locations.length) return;
  const cleaned = job.title.replace(/[\[\](){}]/g, " ").replace(/\s+/g, " ")
    .trim();
  let role = roles.find(([p]) => p.test(cleaned))?.[1] ?? cleaned;
  const matched = unique(
    levels.filter(([p]) => p.test(cleaned)).map(([, v]) => v),
  );
  const level = job.level ??
    (matched.length === 1
      ? matched[0]
      : !matched.length && /\bmiddle|\bmid\b/i.test(cleaned)
      ? "mid"
      : undefined);
  if (
    ["senior", "junior"].includes(matched[0]) &&
    !role.toLowerCase().startsWith(matched[0])
  ) {
    role = matched[0][0].toUpperCase() + matched[0].slice(1) + " " + role;
  }
  const [low, high] = salaryBounds(job.salary);
  return {
    platform_job_id: job.id,
    source_url: job.url,
    title: job.title,
    title_normalized: role,
    job_level: level,
    company_name: job.employer,
    company_key: companyKey,
    location: locations,
    skills: unique(job.skills),
    job_type: job.jobType,
    posted_at: job.posted,
    expires_at: job.expires,
    salary_text: job.salary || undefined,
    salary_min: job.low ?? low,
    salary_max: job.high ?? high,
    salary_negotiable: /th[oỏ]ả? thuận|thỏa thuận|negotiab/i.test(job.salary),
  };
}

function safeDetail(source: "itviec" | "topcv", path: string, id: string) {
  if (!path) return;
  const url = new URL(path, pages[source]);
  if (
    url.origin !== new URL(pages[source]).origin || url.username || url.password
  ) return;
  const pathname = url.pathname.replace(/\/content$/, "");
  if (
    source === "itviec"
      ? !/^\/it-jobs\/[^/]+$/.test(pathname)
      : !/^\d+$/.test(id) || !pathname.startsWith("/viec-lam/") ||
        !pathname.endsWith("/" + id + ".html")
  ) return;
  return url.origin + pathname;
}

export function listingCards(
  source: "itviec" | "topcv",
  html: string,
): Listing[] {
  const $ = load(html);
  const it = source === "itviec";
  const cards: Listing[] = [];
  for (
    const node of $(
      it
        ? "div.job-card[data-job-key]"
        : ".job-item-search-result[data-job-id]",
    ).toArray()
  ) {
    const c = $(node);
    const id = text(c.attr(it ? "data-job-key" : "data-job-id"));
    const link = c.find(
      it
        ? "[data-search--job-selection-target='jobTitle']"
        : "h3.title a[href*='/viec-lam/']",
    ).first();
    const title = text(
      it ? link.text() : link.find("span").first().text() || link.text(),
    );
    const path = it
      ? link.attr("data-url") ??
        c.attr("data-search--job-selection-job-url-value")
      : link.attr("href");
    const url = safeDetail(source, path ?? "", id);
    if (!url || !eligible(title)) continue;
    const cities = it
      ? (c.find("div[title]").toArray().map((n) => $(n).attr("title") ?? "")
        .find((s) => /Minh|N[oộ]i|Da Nang|Đà Nẵng/i.test(s)) ?? "").split(" - ")
      : c.find(".city-text").toArray().map((n) => $(n).text());
    const employer = text(
      c.find(
        it
          ? "a[href^='/companies/']:not(.logo-employer-card)"
          : ".company-name",
      ).first().text(),
    );
    if (!id || !employer) continue;
    cards.push({
      id,
      url,
      title,
      employer,
      cities,
      skills: c.find("[data-responsive-tag-list-target='tag']").toArray().map(
        (n) => $(n).text(),
      ),
      salary: text(c.find(it ? ".salary" : "label.salary span").first().text()),
    });
  }
  return cards;
}

type Obj = Record<string, unknown>;
function object(v: unknown): Obj {
  return v && typeof v === "object" && !Array.isArray(v) ? v as Obj : {};
}
function list(v: unknown): unknown[] {
  return Array.isArray(v) ? v : v == null ? [] : [v];
}

export function verified(job: Listing, html: string): Listing | undefined {
  const h1 = html.match(/<h1\b[^>]*>([\s\S]*?)<\/h1>/i)?.[1];
  const heading = h1 ? identity(load(h1).root().text()) : "";
  for (
    const m of html.matchAll(
      /<script\b[^>]*\btype\s*=\s*["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script\s*>/gi,
    )
  ) {
    let data: unknown;
    try {
      data = JSON.parse(m[1]);
    } catch {
      continue;
    }
    const nodes = list(data).flatMap((v) => [v, ...list(object(v)["@graph"])]);
    for (const value of nodes) {
      const n = object(value);
      if (
        !list(n["@type"]).includes("JobPosting") ||
        identity(text(object(n.hiringOrganization).name)) !==
          identity(job.employer)
      ) continue;
      if (![identity(text(n.title)), heading].includes(identity(job.title))) {
        continue;
      }
      const posted = instant(n.datePosted),
        expires = instant(n.validThrough, true);
      if (!posted || !expires) continue;
      const cityNames = list(n.jobLocation).map((l) =>
        text(object(object(l).address).addressRegion) ||
        text(object(object(l).address).addressLocality)
      );
      const skills = list(n.skills).flatMap((s) => text(s).split(",")).filter(
        (s) => s.trim().length <= 90,
      );
      const jobType = ({
        FULL_TIME: "full_time",
        PART_TIME: "part_time",
        INTERN: "internship",
      } as Record<string, string>)[text(list(n.employmentType)[0])];
      return {
        ...job,
        posted,
        expires,
        skills: unique([...job.skills, ...skills]),
        cities: job.cities.some((s) => text(s)) ? job.cities : cityNames,
        jobType,
      };
    }
  }
}

export function vietnamWorks(data: unknown): Listing[] {
  const payload = object(data);
  if (object(payload.meta).code !== 200 || !Array.isArray(payload.data)) {
    throw Error("invalid_search_response");
  }
  const jobs: Listing[] = [];
  for (const v of payload.data) {
    const n = object(v);
    const title = text(n.jobTitle),
      id = String(n.jobId ?? ""),
      employer = text(n.companyName);
    if (
      !/^\d+$/.test(id) || !eligible(title) || !employer ||
      [n.isActive, n.isOnline, n.isApproved].includes(false)
    ) continue;
    if (
      n.jobFunctionsV3 &&
      !rules.functions.includes(
        text(object(n.jobFunctionsV3).jobFunctionV3Name),
      )
    ) continue;
    const canonical = text(n.canonical);
    const slug =
      /^[\w-]+$/.test(canonical) && canonical.endsWith("-" + id + "-jv")
        ? canonical
        : fold(title).replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") + "-" +
          id + "-jv";
    const money = (v: unknown) => {
      if (
        n.isSalaryVisible !== true || (n.salaryPeriodId ?? 1) !== 1 ||
        typeof v !== "number"
      ) return;
      const amount = v *
        (n.salaryCurrency === "USD"
          ? 25000
          : n.salaryCurrency === "VND"
          ? 1
          : 0);
      return amount >= 1000000 && amount <= 200000000 ? amount : undefined;
    };
    const low = money(n.salaryMin), high = money(n.salaryMax);
    jobs.push({
      id,
      url: "https://www.vietnamworks.com/" + slug,
      title,
      employer,
      cities: list(n.workingLocations).map((l) => text(object(l).cityName)),
      skills: list(n.skills).map((s) => text(object(s).skillName)),
      salary: "",
      low,
      high,
      posted: instant(n.approvedOn),
      expires: instant(n.expiredOn),
      level: ({
        "Fresher/Entry level": "fresher",
        Manager: "manager",
        "Director and above": "director",
      } as Record<string, string>)[text(n.jobLevel)],
    });
  }
  return jobs;
}

interface RobotsPolicy {
  isAllowed(url: string, agent: string): boolean | undefined;
  getCrawlDelay(agent: string): number | undefined;
}
// The package exports a callable CommonJS module with a nested default in its .d.ts.
const parseRobots = robotsParser as unknown as (
  url: string,
  body: string,
) => RobotsPolicy;

class BoardClient {
  private last = new Map<string, number>();
  private policy = new Map<string, RobotsPolicy>();
  constructor(private deadline: AbortSignal) {}
  private async fetchText(url: string, interval: number, body?: object) {
    const host = new URL(url).origin;
    const wait = (this.last.get(host) ?? 0) + interval - Date.now();
    if (wait > 0) await new Promise((r) => setTimeout(r, wait));
    this.deadline.throwIfAborted();
    this.last.set(host, Date.now());
    const response = await fetch(url, {
      method: body ? "POST" : "GET",
      redirect: "error",
      signal: AbortSignal.any([this.deadline, AbortSignal.timeout(12000)]),
      headers: {
        "user-agent": agent,
        "accept-language": "en,vi;q=0.9",
        ...(body ? { "content-type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) {
      await response.body?.cancel();
      throw Error("http_" + response.status);
    }
    return response.text();
  }
  async get(url: string, body?: object, policyUrl = url) {
    const base = new URL(policyUrl).origin;
    let policy = this.policy.get(base);
    if (!policy) {
      const robots = base + "/robots.txt";
      policy = parseRobots(robots, await this.fetchText(robots, 5000));
      this.policy.set(base, policy);
    }
    if (policy.isAllowed(policyUrl, agent) === false) {
      throw Error("robots_denied");
    }
    const interval = Math.max(5000, (policy.getCrawlDelay(agent) ?? 0) * 1000);
    return this.fetchText(url, interval, body);
  }
}

export async function collect(source: Source) {
  const client = new BoardClient(AbortSignal.timeout(90000));
  const rows = new Map<string, NonNullable<ReturnType<typeof row>>>();
  let errors = 0, reason = "";
  const counts = { candidates: 0, unverified: 0, ineligible: 0, duplicate: 0, unavailable: 0 };
  const add = (job: Listing) => {
    const r = row(job, Date.now());
    if (!r) { counts.ineligible++; return; }
    if (rows.has(job.id)) counts.duplicate++;
    rows.set(job.id, r);
  };
  try {
    const html = await client.get(pages[source]);
    if (source === "vietnamworks") {
      for (let page = 0; page < 3; page++) {
        const payload = JSON.parse(
          await client.get(search, {
            userId: 0,
            query: "it phan mem",
            filter: [],
            ranges: [],
            order: [],
            hitsPerPage: 50,
            page,
            retrieveFields: rules.fields,
            summaryVersion: "",
          }, pages[source]),
        );
        const candidates = vietnamWorks(payload);
        counts.candidates += candidates.length;
        candidates.forEach(add);
        if (page + 1 >= Number(payload.meta.nbPages) || !payload.data.length) {
          break;
        }
      }
    } else {
      // Bound each worker below the free runtime limit; filter before consuming detail slots.
      for (
        const job of [
          ...new Map(listingCards(source, html).map((j) => [j.id, j])).values(),
        ].slice(0, 8)
      ) {
        try {
          counts.candidates++;
          const detail = verified(job, await client.get(job.url));
          if (detail) add(detail);
          else counts.unverified++;
        } catch (e) {
          if (
            e instanceof Error && ["http_404", "http_410"].includes(e.message)
          ) { counts.unavailable++; continue; }
          throw e;
        }
      }
    }
  } catch (e) {
    errors++;
    reason = e instanceof Error &&
        /^(http_\d{3}|robots_denied|invalid_search_response)$/.test(e.message)
      ? e.message
      : "source_fetch_failed";
  }
  if (!rows.size && !errors) {
    errors = 1;
    reason = "no_verified_openings";
  }
  return { rows: [...rows.values()], errors, reason, counts };
}
