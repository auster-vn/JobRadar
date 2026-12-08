import { strict as assert } from "node:assert";
import {
  instant,
  listingCards,
  salaryBounds,
  verified,
  vietnamWorks,
} from "./boards.ts";

Deno.test("detail links and metadata must identify the same employer and posting", () => {
  const html =
    '<div class="job-item-search-result" data-job-id="123"><h3 class="title"><a href="/viec-lam/java/123.html?utm=campaign"><span>Java Developer</span></a></h3><div class="company-name">Acme</div><span class="city-text">Hà Nội</span></div>';
  const [card] = listingCards("topcv", html);
  assert.equal(card.url, "https://www.topcv.vn/viec-lam/java/123.html");
  assert.equal(
    listingCards("topcv", html.replace("123.html", "456.html")).length,
    0,
  );
  assert.equal(
    listingCards("topcv", html.replace('href="/', 'href="https://example.com/'))
      .length,
    0,
  );
  const job = {
    "@type": ["JobPosting"],
    title: "Java Developer",
    hiringOrganization: { name: "Acme" },
    skills: ["Java", "SQL"],
    datePosted: "2026-01-01",
    validThrough: "2026-01-02",
  };
  const detail = '<script type="application/ld+json">' +
    JSON.stringify({ "@graph": [job] }) + "</script>";
  assert.equal(verified(card, detail)?.expires, "2026-01-02T16:59:59.999Z");
  assert.equal(verified(card, detail.replace("Acme", "Other")), undefined);
  assert.equal(instant("not-a-date"), undefined);
});

Deno.test("only plausibly monthly disclosed salary passes through", () => {
  assert.deepEqual(salaryBounds("20 - 35 triệu"), [20000000, 35000000]);
  assert.deepEqual(salaryBounds("USD 1,000 - 2,000"), [25000000, 50000000]);
  assert.deepEqual(salaryBounds("20 - 35 triệu/năm"), [undefined, undefined]);
  assert.deepEqual(salaryBounds("Thoả thuận"), [undefined, undefined]);
});

Deno.test("VietnamWorks reads verified first-party IT listings", () => {
  const base = {
    jobId: 123,
    jobTitle: "Backend Developer",
    companyName: "Acme",
    workingLocations: [{ cityName: "Hà Nội" }],
    canonical: "backend-developer-123-jv",
    jobFunctionsV3: { jobFunctionV3Name: "Software Developer" },
    isActive: true,
    isSalaryVisible: false,
    salaryMin: 10000000,
    salaryCurrency: "VND",
    approvedOn: "2026-12-01T08:00:00+07:00",
    expiredOn: "2026-12-31T12:00:00+07:00",
  };
  const rows = vietnamWorks({
    meta: { code: 200 },
    data: [base, { ...base, isOnline: false }, { ...base, companyName: "" }],
  });
  assert.equal(rows.length, 1);
  assert.equal(rows[0].id, "123");
  assert.equal(rows[0].low, undefined);
  assert.equal(
    rows[0].url,
    "https://www.vietnamworks.com/backend-developer-123-jv",
  );
  assert.throws(() => vietnamWorks({ meta: { code: 500 }, data: [] }));
});
