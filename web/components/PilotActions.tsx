"use client";

import {useEffect, useRef, useState, type FormEvent, type MouseEvent} from "react";

type EventName = "view" | "export" | "save" | "used_for_hiring";
const storageKey = "jobradar.pilot.team";

async function record(code: string, event: EventName, query: string, eventId = crypto.randomUUID()) {
  const fields = Object.fromEntries(new URLSearchParams(query));
  const response = await fetch("/api/pilot/event", {
    method: "POST",
    credentials: "omit",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({...fields, code, event, event_id: eventId}),
  });
  if (!response.ok) throw new Error(response.status === 403
    ? "Mã đội không hợp lệ." : "Chưa ghi nhận được hoạt động của đội. Vui lòng thử lại.");
}

export function PilotActions({query, enough}: {query: string; enough: boolean}) {
  const [code, setCode] = useState("");
  const [message, setMessage] = useState("");
  const visit = useRef<ReturnType<typeof crypto.randomUUID> | null>(null);
  const permalink = "/reports?" + query;
  const csvUrl = "/reports/export?" + query;

  useEffect(() => {
    let active = true;
    let saved: string | null;
    try { saved = sessionStorage.getItem(storageKey); } catch { return; }
    if (!saved) return;
    const token = saved;
    visit.current ??= crypto.randomUUID();
    void record(token, "view", query, visit.current)
      .then(() => { if (active) setCode(token); })
      .catch((error: Error) => { if (active) setMessage(error.message); });
    return () => { active = false; };
  }, [query]);

  async function join(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = String(new FormData(event.currentTarget).get("code") ?? "").trim();
    try {
      await record(token, "view", query);
      setCode(token);
      setMessage("Đã tham gia thử nghiệm cho phiên này.");
      try { sessionStorage.setItem(storageKey, token); } catch { /* use this page session */ }
    } catch (error) { setMessage((error as Error).message); }
  }

  async function download(event: MouseEvent<HTMLAnchorElement>) {
    if (!code || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    try {
      const response = await fetch(csvUrl);
      if (!response.ok) throw new Error("Chưa xuất được CSV. Vui lòng thử lại.");
      const objectUrl = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = "jobradar-" + new URLSearchParams(query).get("version")?.slice(0, 12) + ".csv";
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
      await record(code, "export", query);
    } catch (error) { setMessage((error as Error).message); }
  }

  async function save() {
    const url = new URL(permalink, location.origin).href;
    try { await navigator.clipboard.writeText(url); }
    catch { setMessage(url); return; }
    try {
      if (code) await record(code, "save", query);
      setMessage("Đã sao chép liên kết đến đúng kỳ báo cáo.");
    } catch (error) { setMessage((error as Error).message); }
  }

  async function confirmUse() {
    try {
      await record(code, "used_for_hiring", query);
      setMessage("Đã ghi nhận đội dùng báo cáo cho yêu cầu tuyển dụng.");
    } catch (error) { setMessage((error as Error).message); }
  }

  function leave() {
    try { sessionStorage.removeItem(storageKey); } catch { /* storage can be disabled */ }
    setCode("");
    setMessage("Đã rời phiên thử nghiệm.");
  }

  return <div className="page-stack">
    <div className="hero-actions">
      {enough && <a className="primary-button" href={csvUrl} onClick={download}>Xuất CSV</a>}
      <a className="secondary-button" href={permalink}>Liên kết cố định</a>
      <button type="button" className="secondary-button" onClick={save}>Sao chép liên kết</button>
    </div>
    <details>
      <summary>Thử nghiệm theo đội</summary>
      {code ? <div className="hero-actions">
        <button type="button" className="secondary-button" onClick={confirmUse}>Đã dùng cho yêu cầu tuyển dụng</button>
        <button type="button" className="secondary-button" onClick={leave}>Rời phiên</button>
      </div> : <form className="filter-bar" onSubmit={join}>
        <label>Mã đội thử nghiệm<input type="password" name="code" required pattern="[a-f0-9]{32}" autoComplete="off"/></label>
        <button className="secondary-button" type="submit">Tham gia</button>
        <small>Ghi nhận lượt xem, lưu, xuất và xác nhận sử dụng theo đội trong phiên này.</small>
      </form>}
    </details>
    <span aria-live="polite" className="data-note">{message}</span>
  </div>;
}
