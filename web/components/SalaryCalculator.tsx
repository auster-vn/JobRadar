"use client";

import { Calculator, MapPin, Sparkles } from "lucide-react";
import { FormEvent, useState } from "react";

import { apiFetch } from "@/lib/client-api";

type Result = {
  horizon?: "recent" | "history";
  salary_estimate: number | null;
  salary_p25: number | null;
  salary_p75: number | null;
  sample_size: number;
  currency: string;
  source: string;
  sources: string[];
  period_start: string | null;
  period_end: string | null;
  dataset_version?: string | null;
};
const millions = (value: number | null) => value == null ? "—" : `${Math.round(value / 100_000) / 10}M`;
const monthYear = (date: string) => {
  const [year, month] = date.split("-");
  return `${month}/${year}`;
};

export function SalaryCalculator() {
  const [experience, setExperience] = useState(4);
  const [result, setResult] = useState<Result | null>(null);
  const [reportLink, setReportLink] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    setResult(null);
    setReportLink(null);
    const data = new FormData(event.currentTarget);
    try {
      const response = await apiFetch<Result>("/api/salary/predict", {
          method: "POST",
          body: JSON.stringify({
            title: data.get("title"),
            level: data.get("level"),
            horizon: data.get("horizon"),
            location: data.get("location"),
            experience_years: experience,
            skills: String(data.get("skills") || "")
              .split(",")
              .map((item) => item.trim())
              .filter(Boolean),
          }),
        });
      setResult(response);
      if (response.dataset_version) {
        const params = new URLSearchParams({version: response.dataset_version, horizon: response.horizon ?? "history", title: String(data.get("title")), level: String(data.get("level")), location: String(data.get("location"))});
        setReportLink("/reports?" + params);
      }
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="salary-layout">
      <form className="panel calculator-panel" onSubmit={calculate}>
        <div className="panel-heading">
          <div>
            <h2>Thông tin vị trí</h2>
            <p>So sánh theo nguồn và kỳ quan sát đã kiểm chứng</p>
          </div>
          <Calculator size={20} />
        </div>
        <label className="field">
          <span>Chức danh</span>
          <select name="title" defaultValue="Backend Developer">
            <option>Backend Developer</option>
            <option>Business Analyst</option>
            <option>QA Engineer</option>
            <option>Frontend Developer</option>
            <option>Data Engineer</option>
            <option>DevOps Engineer</option>
            <option>ML Engineer</option>
          </select>
        </label>
        <div className="field-row">
          <label className="field">
            <span>Cấp độ</span>
            <select name="level" defaultValue="mid">
              <option value="junior">Junior</option>
              <option value="mid">Middle</option>
              <option value="senior">Senior</option>
              <option value="lead">Lead</option>
            </select>
          </label>
          <label className="field">
            <span>Khu vực</span>
            <span className="input-with-icon">
              <MapPin size={16} />
              <select name="location" defaultValue="Ho Chi Minh">
                <option>Ho Chi Minh</option>
                <option>Ha Noi</option>
                <option>Da Nang</option>
                <option>Remote</option>
              </select>
            </span>
          </label>
        </div>
        <label className="field"><span>Kỳ quan sát lương</span>
          <select name="horizon" defaultValue="history">
            <option value="history">Lịch sử</option><option value="recent">90 ngày gần nhất</option>
          </select>
        </label>
        <label className="field range-field">
          <span>
            Kinh nghiệm <b>{experience} năm</b>
          </span>
          <input
            type="range"
            min="0"
            max="12"
            value={experience}
            onChange={(event) => setExperience(Number(event.target.value))}
          />
        </label>
        <label className="field">
          <span>Kỹ năng chính</span>
          <input name="skills" defaultValue="Python, FastAPI, PostgreSQL" />
        </label>
        {error && <p className="form-message error">{error}</p>}
        <button
          className="primary-button wide"
          type="submit"
          disabled={loading}
        >
          <Sparkles className={loading ? "spin" : ""} size={17} />
          {loading ? "Đang tính..." : "Tính mức lương thị trường"}
        </button>
      </form>
      <section className="panel salary-result" aria-live="polite">
        {result && (result.salary_estimate == null || result.salary_p25 == null || result.salary_p75 == null) ? (
          <div className="result-placeholder">
            <Calculator size={34} />
            <strong>Chưa đủ dữ liệu lương</strong>
            <span>Có {result.sample_size} quan sát phù hợp trong kỳ đã chọn. Cần ít nhất 3 để công bố phân vị.</span>
            {result.horizon === "recent" && <small>Chọn Lịch sử để tra cứu kỳ dài hơn.</small>}
            {reportLink && <a href={reportLink}>Xem độ phủ theo nguồn</a>}
          </div>
        ) : result ? (
          <>
            <p>{result.source === "market_quantiles" ? (result.horizon === "recent" ? "Trung vị trong 90 ngày" : "Trung vị lương lịch sử") : result.source === "published_salary_model" ? "Ước tính từ mô hình" : "Ước tính theo quy tắc"}</p>
            <div className="salary-number">
              <strong>{millions(result.salary_estimate)}</strong>
              <span>{result.currency} / tháng</span>
            </div>
            <div className="salary-range">
              <div>
                <span>{result.source === "market_quantiles" ? "P25" : "Cận dưới ước tính"}</span>
                <strong>{millions(result.salary_p25)}</strong>
              </div>
              <div>
                <span>{result.source === "market_quantiles" ? "Trung vị" : "Ước tính"}</span>
                <strong>{millions(result.salary_estimate)}</strong>
              </div>
              <div>
                <span>{result.source === "market_quantiles" ? "P75" : "Cận trên ước tính"}</span>
                <strong>{millions(result.salary_p75)}</strong>
              </div>
            </div>
            <small>
              {result.source === "market_quantiles"
                ? `Dựa trên ${result.sample_size} quan sát công khai${result.sample_size < 20 ? " (mẫu nhỏ)" : ""}${result.period_start ? ", từ "+monthYear(result.period_start) : ""}${result.period_end ? `, cập nhật đến ${monthYear(result.period_end)}` : ""}.`
                : result.source === "published_salary_model"
                  ? "Ước tính từ mô hình lương đã công bố."
                  : `Ước tính tham khảo theo cấp độ và kinh nghiệm. Có ${result.sample_size} quan sát phù hợp.`}
            </small>
            {reportLink && <a href={reportLink}>Xem báo cáo cùng kỳ và tải CSV</a>}
            {result.source === "market_quantiles" && <small>Nguồn: {result.sources.join(", ")}. Phân vị dựa trên chức danh, cấp độ, địa điểm và kỳ. Chỉ dùng lương cố định hoặc đủ hai cận.</small>}
          </>
        ) : (
          <div className="result-placeholder">
            <Calculator size={34} />
            <strong>Kết quả benchmark</strong>
            <span>Điền thông tin để xem khoảng lương phù hợp.</span>
          </div>
        )}
      </section>
    </div>
  );
}
