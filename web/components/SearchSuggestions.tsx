"use client";

import {useEffect, useId, useRef, useState} from "react";
import type {Suggestion} from "@/lib/discovery";
import {jobQuery, type JobFilters} from "@/lib/job-search";

const labels = {skill: "Kỹ năng", role: "Chức danh", company: "Công ty"};

export function SearchSuggestions({filters, label, placeholder}: {
  filters: JobFilters; label: string; placeholder: string;
}) {
  const id = useId();
  const field = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState(filters.query);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [result, setResult] = useState<{key: string; options: Suggestion[]; failed: boolean} | null>(null);
  const query = value.trim();
  const key = jobQuery({...filters, query}).toString();
  const enabled = open && query.length >= 2;
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const response = await fetch("/api/discovery/suggestions?" + key, {signal: controller.signal});
        if (!response.ok) throw new Error();
        const options: Suggestion[] = await response.json();
        if (!controller.signal.aborted) setResult({key, options, failed: false});
      } catch {
        if (!controller.signal.aborted) setResult({key, options: [], failed: true});
      }
    }, 250);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [enabled, key]);

  const ready = enabled && result?.key === key;
  const options = ready ? result.options : [];
  function choose(term: string) {
    if (!field.current) return;
    field.current.value = term;
    setValue(term);
    setOpen(false);
    setActive(-1);
    field.current.form?.requestSubmit();
  }
  return <div className="suggest-field">
    <input ref={field} name="query" type="search" role="combobox" aria-label={label}
      aria-autocomplete="list" aria-controls={id} aria-expanded={enabled}
      aria-activedescendant={enabled && options[active] ? id + "-" + active : undefined}
      defaultValue={filters.query} autoComplete="off" maxLength={200} placeholder={placeholder}
      onFocus={() => setOpen(true)} onBlur={() => {setOpen(false); setActive(-1);}}
      onChange={e => {setValue(e.target.value); setOpen(true); setActive(-1);}}
      onKeyDown={e => {
        if (e.nativeEvent.isComposing) return;
        if (e.key === "Escape" && enabled) { e.preventDefault(); setOpen(false); setActive(-1); }
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          setOpen(true);
          if (options.length) {
            e.preventDefault();
            setActive(i => e.key === "ArrowDown" ? (i + 1) % options.length
              : (i <= 0 ? options.length - 1 : i - 1));
          }
        }
        if (e.key === "Enter") {
          if (options[active]) { e.preventDefault(); choose(options[active].term); }
          else setOpen(false);
        }
      }} />
    <div className="suggest-popover" hidden={!enabled}>
      <ul role="listbox" aria-label="Gợi ý tìm kiếm" id={id}>
        {options.map((item, i) => <li key={item.term} id={id + "-" + i} role="option"
          aria-selected={active === i} onPointerDown={e => e.preventDefault()}
          onClick={() => choose(item.term)}>
          <strong>{item.term}</strong><small>{labels[item.kind]} · {item.jobs.toLocaleString("vi-VN")} tin</small>
        </li>)}
      </ul>
      {!options.length && <p role="status">{!ready ? "Đang tìm gợi ý…" : result.failed
        ? "Gợi ý tạm gián đoạn. Nhấn Enter để tìm." : "Chưa có gợi ý. Nhấn Enter để tìm."}</p>}
    </div>
  </div>;
}
