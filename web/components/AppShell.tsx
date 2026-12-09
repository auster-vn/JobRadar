"use client";

import {
  Bell, BriefcaseBusiness, ChartNoAxesCombined, ChevronRight, CircleUserRound,
  Globe2, LayoutDashboard, Menu, Moon, Radar, Search, Sun, WalletCards, X,
} from "lucide-react";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {useRef, type ReactNode} from "react";

const explore = [
  {href: "/", label: "Tổng quan", icon: LayoutDashboard},
  {href: "/jobs", label: "Việc làm", icon: BriefcaseBusiness},
  {href: "/market", label: "Thị trường", icon: ChartNoAxesCombined},
  {href: "/salary", label: "Mức lương", icon: WalletCards},
];
const reportsLink = {href: "/reports", label: "Báo cáo tuyển dụng", icon: ChartNoAxesCombined};
const personal = [
  {href: "/alerts", label: "Thông báo", icon: Bell},
  {href: "/profile", label: "Hồ sơ", icon: CircleUserRound},
];
const groups = [
  {label: "Khám phá", items: [...explore, reportsLink]},
  {label: "Cá nhân", items: personal},
];
const moreItems = [reportsLink, ...personal];
const navigation = [...explore, ...moreItems];

function Brand() {
  return (
    <Link href="/" className="brand" aria-label="JobRadar VN – Tổng quan">
      <span className="brand-mark"><Radar size={23} strokeWidth={2} /></span>
      <span>JobRadar</span><b>VN</b>
    </Link>
  );
}

function toggleTheme() {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  try { localStorage.setItem("jobradar.theme", root.dataset.theme); } catch {}
}

export function AppShell({children}: {children: ReactNode}) {
  const pathname = usePathname();
  const menu = useRef<HTMLDialogElement>(null);
  const current = navigation.find(item => item.href === pathname);
  const navLink = ({href, label, icon: Icon}: typeof navigation[number]) => (
    <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}
      className="nav-item" onClick={() => menu.current?.close()}>
      <Icon size={18} aria-hidden /><span>{label}</span>
    </Link>
  );

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">Đến nội dung chính</a>
      <aside className="sidebar">
        <Brand />
        <nav className="primary-nav" aria-label="Điều hướng chính">
          {groups.map(group => <div className="nav-group" key={group.label}>
            <p>{group.label}</p>{group.items.map(navLink)}
          </div>)}
        </nav>
        <div className="rail-region"><Globe2 size={17} aria-hidden />Thị trường Việt Nam</div>
      </aside>
      <div className="app-column">
        <header className="topbar">
          <div className="mobile-brand"><Brand /></div>
          <div className="topbar-title"><span>JobRadar</span><ChevronRight size={14} />{current?.label}</div>
          <Link href="/jobs" className="global-search" aria-label="Tìm kiếm việc làm"><Search size={16} /><span>Tìm vai trò, kỹ năng, công ty</span></Link>
          <button className="icon-button theme-button" type="button" onClick={toggleTheme}>
            <span className="when-light"><Moon size={18} /><span className="sr-only">Chuyển sang giao diện tối</span></span>
            <span className="when-dark"><Sun size={18} /><span className="sr-only">Chuyển sang giao diện sáng</span></span>
          </button>
          <Link href="/alerts" className="icon-button header-alert" aria-label="Thông báo"><Bell size={18} /></Link>
          <Link href="/profile" className="avatar" aria-label="Hồ sơ"><CircleUserRound size={20} /></Link>
        </header>
        <main id="main-content" tabIndex={-1} className="main-content">{children}</main>
        <nav className="mobile-nav" aria-label="Điều hướng di động">
          {explore.map(navLink)}
          <button type="button" className={moreItems.some(item => item.href === pathname) ? "more-active" : ""}
            onClick={() => menu.current?.showModal()} aria-haspopup="dialog" aria-controls="more-menu">
            <Menu size={18} /><span>Thêm</span>
          </button>
        </nav>
      </div>
      <dialog id="more-menu" className="mobile-sheet" ref={menu} aria-labelledby="more-heading"
        onClick={event => { if (event.target === event.currentTarget) menu.current?.close(); }}>
        <div className="sheet-content">
          <div className="panel-heading"><h2 id="more-heading">Thêm</h2>
            <button className="icon-button" aria-label="Đóng menu" onClick={() => menu.current?.close()}><X size={20} /></button>
          </div>
          <nav aria-label="Điều hướng bổ sung">{moreItems.map(navLink)}</nav>
        </div>
      </dialog>
    </div>
  );
}
