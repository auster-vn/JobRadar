import type {Metadata} from "next";
import {SalaryCalculator} from "@/components/SalaryCalculator";
export const metadata: Metadata = {title: "Mức lương"};
export default function SalaryPage() { return <div className="page-stack"><section className="page-heading compact"><div><h1>Định vị mức lương của bạn</h1><p>Khoảng lương quan sát theo chức danh, cấp độ và địa điểm.</p></div></section><SalaryCalculator /></div>; }
