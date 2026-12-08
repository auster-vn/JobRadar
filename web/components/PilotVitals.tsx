"use client";

import {useReportWebVitals} from "next/web-vitals";
import type {NextWebVitalsMetric} from "next/app";

function record(metric: NextWebVitalsMetric & {navigationURL?: string}) {
  if (navigator.webdriver || navigator.doNotTrack === "1" || Reflect.get(navigator, "globalPrivacyControl")) return;
  const navigation = metric.navigationURL ?? performance.getEntriesByType("navigation")[0]?.name;
  if (!navigation) return;
  const path = new URL(navigation, location.origin).pathname;
  if (!["/", "/jobs", "/salary"].includes(path) || !["LCP", "INP", "CLS"].includes(metric.name)) return;
  const device = matchMedia("(max-width: 767px)").matches ? "mobile" : "desktop";
  void fetch("/api/pilot/vitals", {
    method: "POST",
    credentials: "omit",
    keepalive: true,
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({id: metric.id, name: metric.name, path, device, value: metric.value}),
  }).catch(() => {});
}

export function PilotVitals() {
  useReportWebVitals(record);
  return null;
}
