import React, { useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  Bell,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Contrast,
  FilePlus2,
  Globe,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  ShieldCheck,
  SlidersHorizontal,
  Sun,
  UserCheck,
  Wallet,
  X,
} from "lucide-react";
import { authAPI, systemAPI } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { useLanguage } from "../context/LanguageContext";
import { connectBrowserWallet } from "../services/web3Client";
import CivicEmblem from "./CivicEmblem";

const DASHBOARD_PATHS = ["/dashboard", "/submit", "/officer", "/admin", "/profile"];

export default function Layout({ children }) {
  const { user, logout, notifications, unreadCount, markNotificationRead, loadNotifications } = useAuth();
  const { theme, toggleTheme, fontScale, setFontScale, highContrast, setHighContrast } = useTheme();
  const { lang, setLang, t } = useLanguage();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [wallet, setWallet] = useState(null);
  const [walletErr, setWalletErr] = useState("");

  const navigate = useNavigate();
  const location = useLocation();

  const isDashboardRoute =
    Boolean(user) && DASHBOARD_PATHS.some((p) => location.pathname.startsWith(p));

  const handleLogout = () => {
    setProfileOpen(false);
    logout();
    navigate("/");
  };

  const handleConnectWallet = async () => {
    setWalletErr("");
    try {
      const w = await connectBrowserWallet();
      setWallet(w);
    } catch (err) {
      setWalletErr(err.message);
      setTimeout(() => setWalletErr(""), 4000);
    }
  };

  const navItems = [
    { to: "/", label: t("navPublic"), icon: ClipboardList, end: true, show: true },
    { to: "/verify", label: t("navVerify"), icon: CheckCircle2, show: true },
    { to: "/submit", label: t("navSubmit"), icon: FilePlus2, show: Boolean(user) },
    { to: "/dashboard", label: t("navDashboard"), icon: LayoutDashboard, show: Boolean(user) },
    {
      to: "/officer",
      label: t("navOfficer"),
      icon: UserCheck,
      show: Boolean(user && ["officer", "admin"].includes(user.role)),
    },
    {
      to: "/admin",
      label: t("navAdmin"),
      icon: SlidersHorizontal,
      show: Boolean(user && ["admin", "auditor"].includes(user.role)),
    },
  ].filter((item) => item.show);

  const topNavClass = ({ isActive }) =>
    `inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-xs font-semibold transition ${
      isActive
        ? "bg-[#173B60] text-white shadow-sm dark:bg-[#E98B32] dark:text-slate-950"
        : "text-[#263445] hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800"
    }`;

  const sideNavClass = ({ isActive }) =>
    `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
      isActive
        ? "border-l-4 border-[#E98B32] bg-[#173B60] text-white shadow-sm dark:bg-[#173B60]"
        : "text-[#263445] hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
    }`;

  const markAllRead = async () => {
    await authAPI.markAllRead();
    await loadNotifications();
  };

  return (
    <div className="flex min-h-screen flex-col bg-[#F4F6F8] text-[#263445] dark:bg-[#0B1522] dark:text-slate-100">
      {/* Government-style Top Utility & Accessibility Bar */}
      <div className="bg-[#102D4A] text-xs text-slate-200">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-1.5 sm:px-6 lg:px-8">
          <div className="flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-2 font-semibold text-white">
              <span className="inline-flex h-2.5 w-4 overflow-hidden rounded-sm border border-white/20">
                <span className="w-1/3 bg-[#E98B32]" />
                <span className="w-1/3 bg-white" />
                <span className="w-1/3 bg-[#13834B]" />
              </span>
              {t("portalTag")}
            </span>
            <span className="hidden text-slate-400 sm:inline">|</span>
            <a
              href="#main-content"
              className="hidden underline-offset-2 hover:text-white hover:underline sm:inline"
            >
              {t("skipToContent")}
            </a>
          </div>

          {/* Accessibility, Language & Theme Controls */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex items-center overflow-hidden rounded border border-white/20 bg-white/5">
              {[
                ["small", "A-"],
                ["normal", "A"],
                ["large", "A+"],
              ].map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setFontScale(key)}
                  aria-label={`Font size ${key}`}
                  className={`px-2 py-0.5 text-[11px] font-semibold transition ${
                    fontScale === key
                      ? "bg-[#E98B32] text-slate-950"
                      : "text-slate-200 hover:bg-white/10"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => setHighContrast((c) => !c)}
              title="Toggle High Contrast"
              className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium transition ${
                highContrast
                  ? "border-[#E98B32] bg-[#E98B32] text-slate-950"
                  : "border-white/20 bg-white/5 text-slate-200 hover:bg-white/10"
              }`}
            >
              <Contrast className="h-3 w-3" />
              <span className="hidden sm:inline">Contrast</span>
            </button>

            <div className="inline-flex items-center gap-1 rounded border border-white/20 bg-white/5 px-1.5 py-0.5">
              <Globe className="h-3 w-3 text-[#E98B32]" />
              <button
                type="button"
                onClick={() => setLang("en")}
                className={`rounded px-1.5 text-[11px] font-semibold ${
                  lang === "en" ? "bg-white text-[#102D4A]" : "text-slate-200"
                }`}
              >
                EN
              </button>
              <button
                type="button"
                onClick={() => setLang("hi")}
                className={`rounded px-1.5 text-[11px] font-semibold ${
                  lang === "hi" ? "bg-white text-[#102D4A]" : "text-slate-200"
                }`}
              >
                हिंदी
              </button>
            </div>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle Light/Dark Theme"
              className="inline-flex items-center gap-1 rounded border border-white/20 bg-white/5 px-2 py-0.5 text-[11px] font-semibold text-slate-100 hover:bg-white/10"
            >
              {theme === "dark" ? (
                <>
                  <Sun className="h-3 w-3 text-[#E98B32]" /> Light
                </>
              ) : (
                <>
                  <Moon className="h-3 w-3 text-sky-300" /> Dark
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Indian Tricolour-Inspired Decorative Accent */}
      <div className="tricolour-bar h-1 w-full" />

      {/* Main Header */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 shadow-sm backdrop-blur dark:border-slate-800 dark:bg-slate-900/95">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-3">
            <CivicEmblem className="h-11 w-11 shrink-0" />
            <div>
              <div className="flex items-center gap-2">
                <span className="text-lg font-extrabold tracking-tight text-[#173B60] dark:text-white">
                  {t("brandTitle")}
                </span>
                <span className="hidden rounded bg-[#13834B]/10 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#13834B] dark:bg-emerald-900/40 dark:text-emerald-300 sm:inline">
                  Independent Portal
                </span>
              </div>
              <p className="hidden text-[11px] font-medium text-slate-500 dark:text-slate-400 md:block">
                {t("brandSubtitle")}
              </p>
            </div>
          </Link>

          {/* Desktop Navigation */}
          <nav className="hidden items-center gap-1 xl:flex">
            {navItems.map((item) => {
              const Icon = item.icon;
              const markAllRead = async () => {
    await authAPI.markAllRead();
    await loadNotifications();
  };

  return (
                <NavLink key={item.to} to={item.to} end={item.end} className={topNavClass}>
                  <Icon className="h-3.5 w-3.5" />
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>

          {/* Right Actions */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleConnectWallet}
              title={wallet ? `Connected: ${wallet.address}` : "Connect MetaMask / EVM Wallet via Ethers.js"}
              className="hidden items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 font-mono text-xs font-medium text-[#263445] hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 sm:inline-flex"
            >
              <Wallet className={`h-3.5 w-3.5 ${wallet ? "text-[#13834B]" : "text-slate-500"}`} />
              {wallet ? `${wallet.address.slice(0, 6)}...${wallet.address.slice(-4)}` : "Wallet"}
            </button>

            {user ? (
              <>
                {/* Notification Bell */}
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => {
                      setNotifOpen((p) => !p);
                      setProfileOpen(false);
                    }}
                    aria-label="Notifications"
                    className="relative rounded-lg border border-slate-200 p-2 text-[#263445] hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                  >
                    <Bell className="h-4 w-4" />
                    {unreadCount > 0 && (
                      <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#E98B32] px-1 text-[10px] font-bold text-slate-950">
                        {unreadCount}
                      </span>
                    )}
                  </button>

                  {notifOpen && (
                    <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-200 bg-white p-3 shadow-2xl dark:border-slate-700 dark:bg-slate-900">
                      <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-2 dark:border-slate-800">
                        <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                          Notifications ({unreadCount} unread)
                        </span>
                        <div className="flex items-center gap-2">
                          {unreadCount > 0 && (
                            <button
                              type="button"
                              onClick={markAllRead}
                              className="text-[11px] font-semibold text-[#173B60] hover:underline dark:text-[#E98B32]"
                            >
                              Mark all
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => setNotifOpen(false)}
                            className="text-xs text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
                          >
                            Close
                          </button>
                        </div>
                      </div>
                      <div className="max-h-72 space-y-2 overflow-y-auto">
                        {notifications.length === 0 ? (
                          <p className="py-4 text-center text-xs text-slate-500">No alerts yet.</p>
                        ) : (
                          notifications.slice(0, 10).map((n) => (
                            <div
                              key={n.id}
                              className={`rounded-lg border p-2.5 text-xs ${
                                n.is_read
                                  ? "border-slate-100 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-800/50 dark:text-slate-300"
                                  : "border-blue-200 bg-blue-50/70 text-[#263445] dark:border-blue-800 dark:bg-blue-950/40 dark:text-slate-100"
                              }`}
                            >
                              <div className="font-semibold">{n.subject}</div>
                              <div className="mt-0.5 text-[11px] leading-relaxed">{n.message}</div>
                              {!n.is_read && (
                                <button
                                  type="button"
                                  onClick={() => markNotificationRead(n.id)}
                                  className="mt-1.5 text-[11px] font-semibold text-[#173B60] hover:underline dark:text-[#E98B32]"
                                >
                                  Mark read
                                </button>
                              )}
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  )}
                </div>

                {/* Profile Menu */}
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen((p) => !p);
                      setNotifOpen(false);
                    }}
                    className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-left hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:hover:bg-slate-700"
                  >
                    <div className="flex h-7 w-7 items-center justify-center rounded-full bg-[#173B60] text-xs font-bold text-white">
                      {user.full_name?.charAt(0).toUpperCase() || "U"}
                    </div>
                    <div className="hidden sm:block">
                      <div className="text-xs font-semibold leading-tight text-[#263445] dark:text-slate-100">
                        {user.full_name}
                      </div>
                      <div className="text-[10px] font-bold uppercase tracking-wider text-[#13834B] dark:text-emerald-400">
                        {user.role}
                      </div>
                    </div>
                  </button>

                  {profileOpen && (
                    <div className="absolute right-0 mt-2 w-60 rounded-xl border border-slate-200 bg-white p-2 shadow-xl dark:border-slate-700 dark:bg-slate-900">
                      <div className="border-b border-slate-100 px-3 py-2 text-xs dark:border-slate-800">
                        <div className="font-bold text-[#263445] dark:text-white">{user.full_name}</div>
                        <div className="text-slate-500">{user.email}</div>
                        {user.department_name && (
                          <div className="mt-0.5 font-medium text-[#173B60] dark:text-[#E98B32]">
                            {user.department_name}
                          </div>
                        )}
                      </div>
                      <div className="py-1">
                        <Link
                          to="/profile"
                          onClick={() => setProfileOpen(false)}
                          className="block rounded-lg px-3 py-2 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          My Profile &amp; Settings
                        </Link>
                        <Link
                          to="/dashboard"
                          onClick={() => setProfileOpen(false)}
                          className="block rounded-lg px-3 py-2 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          {t("navDashboard")}
                        </Link>
                        <Link
                          to="/submit"
                          onClick={() => setProfileOpen(false)}
                          className="block rounded-lg px-3 py-2 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          {t("navSubmit")}
                        </Link>
                        <button
                          type="button"
                          onClick={handleLogout}
                          className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-semibold text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30"
                        >
                          <LogOut className="h-3.5 w-3.5" /> {t("logout")}
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </>
            ) : (
              <div className="flex items-center gap-2">
                <Link to="/login" className="btn-secondary !px-3.5 !py-2 text-xs">
                  {t("signIn")}
                </Link>
                <Link to="/register" className="btn-primary !px-3.5 !py-2 text-xs">
                  {t("register")}
                </Link>
              </div>
            )}

            <button
              type="button"
              onClick={() => setMobileOpen((prev) => !prev)}
              className="rounded-lg border border-slate-200 p-2 text-slate-600 xl:hidden dark:border-slate-700 dark:text-slate-200"
              aria-label="Toggle Menu"
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>

        {walletErr && (
          <div className="border-t border-amber-200 bg-amber-50 px-4 py-1.5 text-center text-xs text-amber-800">
            {walletErr}
          </div>
        )}

        {/* Mobile Drawer Navigation */}
        <AnimatePresence>
          {mobileOpen && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              className="overflow-hidden border-t border-slate-200 bg-white px-4 py-3 xl:hidden dark:border-slate-800 dark:bg-slate-900"
            >
              <nav className="flex flex-col gap-1" onClick={() => setMobileOpen(false)}>
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const markAllRead = async () => {
    await authAPI.markAllRead();
    await loadNotifications();
  };

  return (
                    <NavLink key={item.to} to={item.to} end={item.end} className={sideNavClass}>
                      <Icon className="h-4 w-4" />
                      <span>{item.label}</span>
                    </NavLink>
                  );
                })}
              </nav>
            </motion.div>
          )}
        </AnimatePresence>
      </header>

      {/* Body Shell: Collapsible Sidebar on Dashboard Routes OR Full Portal Container */}
      <div className="mx-auto flex w-full max-w-7xl flex-1 gap-6 px-4 py-6 sm:px-6 lg:px-8">
        {isDashboardRoute && (
          <aside
            className={`hidden shrink-0 flex-col justify-between rounded-xl border border-slate-200 bg-white p-3 shadow-sm transition-all lg:flex dark:border-slate-800 dark:bg-slate-900 ${
              sidebarCollapsed ? "w-20" : "w-64"
            }`}
          >
            <div className="space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 pb-2.5 dark:border-slate-800">
                {!sidebarCollapsed && (
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    Governance Workspace
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => setSidebarCollapsed((c) => !c)}
                  aria-label="Collapse Sidebar"
                  className="rounded-lg border border-slate-200 p-1.5 text-slate-500 hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  {sidebarCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
                </button>
              </div>

              <nav className="space-y-1">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const markAllRead = async () => {
    await authAPI.markAllRead();
    await loadNotifications();
  };

  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.end}
                      title={item.label}
                      className={sideNavClass}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!sidebarCollapsed && <span>{item.label}</span>}
                    </NavLink>
                  );
                })}
              </nav>
            </div>

            {!sidebarCollapsed && (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-800/60">
                <div className="font-bold text-[#173B60] dark:text-white">{user.full_name}</div>
                <div className="mt-0.5 text-[11px] uppercase tracking-wider text-[#13834B] dark:text-emerald-400">
                  {user.role}
                </div>
                {user.city && <div className="mt-1 text-slate-500">{user.city}</div>}
              </div>
            )}
          </aside>
        )}

        <motion.main
          id="main-content"
          key={location.pathname}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.22 }}
          className="min-w-0 flex-1"
        >
          {children}
        </motion.main>
      </div>

      {/* Professional Indian E-Governance Portal Footer */}
      <footer className="mt-8 border-t-4 border-[#E98B32] bg-[#102D4A] text-slate-300">
        <div className="mx-auto grid max-w-7xl grid-cols-1 gap-8 px-4 py-10 sm:grid-cols-2 sm:px-6 lg:grid-cols-4 lg:px-8">
          <div className="space-y-3">
            <div className="flex items-center gap-2.5">
              <CivicEmblem className="h-9 w-9" />
              <div>
                <div className="text-base font-extrabold text-white">CIVICLEDGER</div>
                <div className="text-[10px] uppercase tracking-wider text-[#E98B32]">
                  Civic Grievance &amp; Audit Platform
                </div>
              </div>
            </div>
            <p className="text-xs leading-relaxed text-slate-300">
              Independent non-government civic grievance platform built for transparent public
              infrastructure redressal, AI routing, and SLA accountability. Not affiliated with any official
              government body.
            </p>
          </div>

          <div>
            <h4 className="mb-3 text-xs font-bold uppercase tracking-wider text-white">
              Citizen Services
            </h4>
            <ul className="space-y-2 text-xs">
              <li><Link to="/" className="hover:text-[#E98B32]">Public Grievance Portal</Link></li>
              <li><Link to="/submit" className="hover:text-[#E98B32]">Register New Complaint</Link></li>
              <li><Link to="/verify" className="hover:text-[#E98B32]">Verify Record On-Chain</Link></li>
              <li><Link to="/dashboard" className="hover:text-[#E98B32]">Citizen Tracking Dashboard</Link></li>
            </ul>
          </div>

          <div>
            <h4 className="mb-3 text-xs font-bold uppercase tracking-wider text-white">
              Governance Portals
            </h4>
            <ul className="space-y-2 text-xs">
              <li><Link to="/officer" className="hover:text-[#E98B32]">Department Officer Desk</Link></li>
              <li><Link to="/admin" className="hover:text-[#E98B32]">Admin &amp; Audit Console</Link></li>
              <li><a href="/#departments" className="hover:text-[#E98B32]">Department Directory</a></li>
              <li><a href="/#faq" className="hover:text-[#E98B32]">Citizen FAQs</a></li>
            </ul>
          </div>

          <div>
            <h4 className="mb-3 text-xs font-bold uppercase tracking-wider text-white">
              Developer &amp; Audit
            </h4>
            <ul className="space-y-2 text-xs">
              <li>
                <a
                  href={systemAPI.docsUrl()}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 text-emerald-300 hover:underline"
                >
                  <BookOpen className="h-3.5 w-3.5" /> Swagger / OpenAPI Docs
                </a>
              </li>
              <li><span className="inline-flex items-center gap-1.5"><ShieldCheck className="h-3.5 w-3.5 text-[#E98B32]" /> Solidity + OpenZeppelin</span></li>
              <li><span>Flask + MySQL 8.0 + Scikit-Learn</span></li>
              <li><Link to="/privacy" className="hover:text-[#E98B32]">Privacy &amp; Data Retention Policy</Link></li>
              <li><span>React + Leaflet + Ethers.js</span></li>
            </ul>
          </div>
        </div>
        <div className="border-t border-white/10 bg-[#0B1F35] px-4 py-3 text-center text-[11px] text-slate-400">
          CivicLedger Independent Civic Platform • Every Complaint Matters. Every Action Is Traceable. Every Record Is Verifiable.
        </div>
      </footer>
    </div>
  );
}
