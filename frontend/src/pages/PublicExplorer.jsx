import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  Blocks,
  BrainCircuit,
  Building2,
  CheckCircle2,
  ChevronDown,
  Download,
  Droplets,
  FilePlus2,
  HeartPulse,
  HelpCircle,
  Lightbulb,
  Mail,
  Map as MapIcon,
  MapPin,
  Phone,
  Route as RouteIcon,
  Search,
  ShieldCheck,
  ThumbsUp,
  TrafficCone,
  Trash2,
  Trees,
  Waves,
} from "lucide-react";
import { analyticsAPI, blockchainAPI, complaintsAPI, systemAPI } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { HashPill, PriorityBadge, SLABadge, StatusBadge } from "../components/Badges";
import { ComplaintsGeoMap } from "../components/ComplaintMap";
import { CardsSkeleton } from "../components/Skeletons";
import { exportComplaintsToCsv } from "../utils/exportCsv";

const CATEGORY_ICONS = {
  "Roads and Potholes": RouteIcon,
  "Water Supply": Droplets,
  "Sanitation and Garbage": Trash2,
  "Street Lighting": Lightbulb,
  "Drainage and Sewage": Waves,
  "Public Infrastructure": Building2,
  "Electricity": Lightbulb,
  "Public Safety Infrastructure": ShieldCheck,
  "Other Civic Issues": HelpCircle,
};

const PRIORITY_WEIGHT = { critical: 4, high: 3, medium: 2, low: 1 };

const FAQ_ITEMS = [
  {
    q: "Is CivicLedger an official Government of India website?",
    a: "No. CivicLedger is an independent civic grievance platform built to deliver AI-assisted grievance routing, SLA accountability, and blockchain-based record integrity. It does not claim official government ownership or integration.",
  },
  {
    q: "How does blockchain guarantee my complaint cannot be silently altered?",
    a: "When you submit a complaint, CivicLedger computes a canonical Keccak-256 cryptographic hash of your complaint details and stores it on the CivicLedger.sol smart contract. Anyone can run an independent on-chain verification check to detect any unauthorized database modification.",
  },
  {
    q: "What happens if a municipal department misses its SLA deadline?",
    a: "Every grievance receives an automated SLA deadline based on department norms and AI urgency scoring. Overdue unresolved complaints are flagged as SLA-breached and can be escalated on-chain by citizens, auditors, or the automated admin SLA sweep.",
  },
  {
    q: "How are duplicate neighborhood complaints handled?",
    a: "CivicLedger combines TF-IDF cosine text similarity with Haversine geographic proximity to detect nearby similar complaints before submission, letting citizens support existing grievances on-chain rather than fragmenting priority.",
  },
];

export default function PublicExplorer() {
  const { user } = useAuth();
  const { t } = useLanguage();
  const navigate = useNavigate();

  const [complaints, setComplaints] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [chainStatus, setChainStatus] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [categories, setCategories] = useState([]);
  const [showMap, setShowMap] = useState(true);
  const [mapMode, setMapMode] = useState("clusters");
  const [mapDeptFilter, setMapDeptFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [openFaq, setOpenFaq] = useState(0);
  const [quickTrackCode, setQuickTrackCode] = useState("");
  const [sortBy, setSortBy] = useState("newest");

  const [filters, setFilters] = useState({
    search: "",
    status: "",
    category: "",
    priority: "",
    page: 1,
  });
  const [pagination, setPagination] = useState({ page: 1, total_pages: 1, total: 0 });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [listRes, analyticsRes, bcRes, deptRes, catRes] = await Promise.all([
        complaintsAPI.list(filters),
        analyticsAPI.overview(),
        blockchainAPI.status(),
        complaintsAPI.departments(),
        complaintsAPI.categories(),
      ]);
      setComplaints(listRes.data.complaints || []);
      setPagination(listRes.data.pagination || { page: 1, total_pages: 1, total: 0 });
      setAnalytics(analyticsRes.data);
      setChainStatus(bcRes.data);
      setDepartments(deptRes.data.departments || []);
      setCategories(catRes.data.categories || []);
    } catch (err) {
      setError(err.response?.data?.error || "Failed to load public grievance ledger.");
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const sortedComplaints = useMemo(() => {
    const arr = [...complaints];
    if (sortBy === "oldest") {
      arr.sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
    } else if (sortBy === "upvotes") {
      arr.sort((a, b) => (b.upvote_count || 0) - (a.upvote_count || 0));
    } else if (sortBy === "priority") {
      arr.sort((a, b) => (PRIORITY_WEIGHT[b.priority] || 0) - (PRIORITY_WEIGHT[a.priority] || 0));
    } else {
      arr.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
    }
    return arr;
  }, [complaints, sortBy]);

  const mapComplaints = useMemo(() => {
    if (!mapDeptFilter) return sortedComplaints;
    return sortedComplaints.filter((c) => c.department_name === mapDeptFilter);
  }, [sortedComplaints, mapDeptFilter]);

  const handleUpvote = async (id) => {
    if (!user) {
      setError("Please sign in to upvote grievances on-chain.");
      return;
    }
    try {
      await complaintsAPI.upvote(id);
      await loadData();
    } catch (err) {
      setError(err.response?.data?.error || "Upvote failed.");
    }
  };

  const selectCategory = (catName) => {
    setFilters((f) => ({ ...f, category: f.category === catName ? "" : catName, page: 1 }));
    document.getElementById("track-grievance")?.scrollIntoView({ behavior: "smooth" });
  };

  const handleQuickTrack = (e) => {
    e.preventDefault();
    if (!quickTrackCode.trim()) return;
    navigate(`/complaints/${encodeURIComponent(quickTrackCode.trim().toUpperCase())}`);
  };

  const kpis = analytics?.kpis;
  const deptWorkloadMap = useMemo(() => {
    const map = {};
    (analytics?.by_department || []).forEach((d) => {
      map[d.code] = d;
    });
    return map;
  }, [analytics]);

  return (
    <div className="space-y-12">
      {/* 1. Hero Section */}
      <section className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#173B60] via-[#102D4A] to-[#0B1F35] p-6 text-white shadow-xl sm:p-10">
        <div className="tricolour-bar absolute left-0 top-0 h-1.5 w-full" />
        <div className="grid grid-cols-1 items-center gap-8 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-[#E98B32]/40 bg-[#E98B32]/15 px-3.5 py-1 text-xs font-semibold text-[#F6B46E]">
              <ShieldCheck className="h-3.5 w-3.5" />
              {t("heroBadge")}
            </div>

            <h1 className="text-3xl font-extrabold tracking-tight text-white sm:text-4xl lg:text-5xl">
              {t("heroHeadline")}
            </h1>

            <p className="text-xs font-bold uppercase tracking-wider text-[#F6B46E]">
              Every Complaint Matters. Every Action Is Traceable. Every Record Is Verifiable.
            </p>

            <p className="max-w-2xl text-sm leading-relaxed text-slate-200 sm:text-base">
              {t("heroSubtitle")}
            </p>

            <div className="flex flex-wrap gap-3 pt-1">
              <Link
                to={user ? "/submit" : "/login"}
                className="inline-flex items-center gap-2 rounded-lg bg-[#E98B32] px-5 py-3 text-sm font-bold text-slate-950 shadow-md transition hover:bg-[#d87d25]"
              >
                <FilePlus2 className="h-4 w-4" />
                {t("ctaRegister")}
              </Link>
              <a
                href="#track-grievance"
                className="inline-flex items-center gap-2 rounded-lg border border-white/25 bg-white/10 px-5 py-3 text-sm font-semibold text-white transition hover:bg-white/20"
              >
                <Search className="h-4 w-4" />
                {t("ctaTrack")}
              </a>
              <Link
                to="/verify"
                className="inline-flex items-center gap-2 rounded-lg border border-emerald-400/35 bg-[#13834B]/30 px-4 py-3 text-sm font-semibold text-emerald-100 transition hover:bg-[#13834B]/50"
              >
                <Blocks className="h-4 w-4" />
                {t("navVerify")}
              </Link>
            </div>
          </div>

          {/* Right Live Portal Telemetry & Quick Track */}
          <div className="space-y-4 rounded-2xl border border-white/15 bg-white/10 p-5 backdrop-blur lg:col-span-5">
            <div className="flex items-center justify-between border-b border-white/15 pb-3">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-200">
                {t("statsTitle")}
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#13834B]/30 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-200">
                <span className="h-2 w-2 rounded-full bg-emerald-400" />
                {chainStatus?.connected ? `EVM #${chainStatus.chain_id}` : "EVM Offline"}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-white/10 p-3">
                <div className="text-[11px] text-slate-300">{t("statTotal")}</div>
                <div className="mt-0.5 text-2xl font-extrabold">{kpis ? kpis.total_complaints : "—"}</div>
              </div>
              <div className="rounded-xl bg-white/10 p-3">
                <div className="text-[11px] text-slate-300">{t("statResRate")}</div>
                <div className="mt-0.5 text-2xl font-extrabold text-emerald-300">
                  {kpis ? `${kpis.resolution_rate_pct}%` : "—"}
                </div>
              </div>
              <div className="rounded-xl bg-white/10 p-3">
                <div className="text-[11px] text-slate-300">{t("statOnChain")}</div>
                <div className="mt-0.5 text-2xl font-extrabold text-[#F6B46E]">
                  {kpis ? kpis.blockchain_transactions : "—"}
                </div>
              </div>
              <div className="rounded-xl bg-white/10 p-3">
                <div className="text-[11px] text-slate-300">{t("statAvgTime")}</div>
                <div className="mt-0.5 text-2xl font-extrabold">
                  {kpis ? `${kpis.avg_resolution_hours}h` : "—"}
                </div>
              </div>
            </div>

            <form onSubmit={handleQuickTrack} className="flex gap-2 pt-1">
              <input
                type="text"
                value={quickTrackCode}
                onChange={(e) => setQuickTrackCode(e.target.value)}
                placeholder="Quick Track ID (e.g. CLG-2026-100101)"
                className="w-full rounded-lg border border-white/20 bg-white/95 px-3 py-2 font-mono text-xs text-slate-900 placeholder:text-slate-500 focus:outline-none"
              />
              <button
                type="submit"
                className="shrink-0 rounded-lg bg-[#13834B] px-3.5 py-2 text-xs font-bold text-white hover:bg-[#0f6d3e]"
              >
                Track
              </button>
            </form>
          </div>
        </div>
      </section>

      {/* 2. How CivicLedger Works */}
      <motion.section
        initial={{ opacity: 0, y: 12 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, amount: 0.2 }}
        transition={{ duration: 0.3 }}
        className="space-y-5"
      >
        <div className="text-center">
          <h2 className="text-2xl font-extrabold text-[#173B60] dark:text-white">{t("howTitle")}</h2>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t("howSubtitle")}</p>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            {
              step: "01",
              title: "Register & Geo-Pin",
              desc: "File complaints with photo/PDF evidence, ward details, and Leaflet GPS pin.",
              icon: MapPin,
              accent: "border-t-[#E98B32]",
            },
            {
              step: "02",
              title: "AI Triage & Summary",
              desc: "Automated NLP classification, priority scoring, summary, and geo-duplicate check.",
              icon: BrainCircuit,
              accent: "border-t-[#173B60]",
            },
            {
              step: "03",
              title: "Department SLA Action",
              desc: "Assigned municipal officers track SLA countdowns and upload resolution proof.",
              icon: Building2,
              accent: "border-t-[#13834B]",
            },
            {
              step: "04",
              title: "On-Chain Verification",
              desc: "Keccak-256 record hashes and state transitions anchored on CivicLedger.sol.",
              icon: ShieldCheck,
              accent: "border-t-[#173B60]",
            },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <div key={item.step} className={`card border-t-4 ${item.accent} p-5`}>
                <div className="mb-3 flex items-center justify-between">
                  <span className="font-mono text-xs font-bold text-[#E98B32]">STEP {item.step}</span>
                  <Icon className="h-5 w-5 text-[#173B60] dark:text-sky-300" />
                </div>
                <h3 className="text-sm font-bold text-[#263445] dark:text-white">{item.title}</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                  {item.desc}
                </p>
              </div>
            );
          })}
        </div>
      </motion.section>

      {/* 3. Interactive Complaint Category Cards */}
      <section className="space-y-5">
        <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
          <div>
            <h2 className="text-2xl font-extrabold text-[#173B60] dark:text-white">{t("catsTitle")}</h2>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t("catsSubtitle")}</p>
          </div>
          {filters.category && (
            <button
              type="button"
              onClick={() => setFilters((f) => ({ ...f, category: "", page: 1 }))}
              className="btn-secondary !py-1.5 text-xs"
            >
              Clear Category Filter
            </button>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
          {categories.map((cat) => {
            const Icon = CATEGORY_ICONS[cat.name] || Building2;
            const active = filters.category === cat.name;
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => selectCategory(cat.name)}
                className={`card flex flex-col justify-between p-4 text-left transition hover:-translate-y-0.5 hover:shadow-md ${
                  active
                    ? "border-2 border-[#E98B32] ring-2 ring-[#E98B32]/20"
                    : ""
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#173B60]/10 text-[#173B60] dark:bg-sky-900/40 dark:text-sky-300">
                    <Icon className="h-5 w-5" />
                  </div>
                  <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[10px] font-bold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    SLA {cat.default_sla_hours}h
                  </span>
                </div>
                <div className="mt-3">
                  <div className="text-sm font-bold text-[#263445] dark:text-white">{cat.name}</div>
                  <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {cat.default_department_name || "Municipal Cell"}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* 4. Transparency & Blockchain Section */}
      <section className="card overflow-hidden border-l-4 border-l-[#13834B] p-6 sm:p-8">
        <div className="grid grid-cols-1 items-center gap-6 lg:grid-cols-3">
          <div className="space-y-2.5 lg:col-span-2">
            <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#13834B] dark:text-emerald-400">
              <Blocks className="h-4 w-4" /> OpenZeppelin AccessControl + Solidity EVM
            </div>
            <h2 className="text-2xl font-extrabold text-[#173B60] dark:text-white">{t("chainTitle")}</h2>
            <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
              {t("chainSubtitle")} Every registration, officer status transition, citizen upvote,
              and SLA breach escalation emits verifiable on-chain events and can be audited independently
              by citizens without trusting a central administrator.
            </p>
            <div className="flex flex-wrap gap-3 pt-1 text-xs">
              <span className="rounded-md bg-slate-100 px-3 py-1.5 font-mono dark:bg-slate-800">
                Chain ID: <strong>{chainStatus?.chain_id ?? "Offline"}</strong>
              </span>
              <span className="rounded-md bg-slate-100 px-3 py-1.5 font-mono dark:bg-slate-800">
                Block Height: <strong>#{chainStatus?.block_number ?? "—"}</strong>
              </span>
              <span className="rounded-md bg-slate-100 px-3 py-1.5 font-mono dark:bg-slate-800">
                Contract: <strong>{chainStatus?.contract_address ? `${chainStatus.contract_address.slice(0, 14)}...` : "Not deployed"}</strong>
              </span>
            </div>
          </div>
          <div className="flex flex-col gap-3 lg:items-end">
            <Link to="/verify" className="btn-green w-full sm:w-auto">
              <ShieldCheck className="h-4 w-4" /> Launch Smart Contract Verifier
            </Link>
            <a
              href={systemAPI.docsUrl()}
              target="_blank"
              rel="noreferrer"
              className="btn-secondary w-full text-xs sm:w-auto"
            >
              Inspect OpenAPI / Swagger Docs
            </a>
          </div>
        </div>
      </section>

      {/* 5. Public Grievance Tracking, Map, Sort, Export & Ledger */}
      <section id="track-grievance" className="scroll-mt-24 space-y-4">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
          <div>
            <h2 className="text-2xl font-extrabold text-[#173B60] dark:text-white">{t("trackTitle")}</h2>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t("trackSubtitle")}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setShowMap((m) => !m)}
              className="btn-secondary !px-3 !py-2 text-xs"
            >
              <MapIcon className="h-3.5 w-3.5 text-[#173B60] dark:text-[#E98B32]" />
              {showMap ? "Hide Geo-Map" : "Show Geo-Map"}
            </button>
            <button
              type="button"
              disabled={sortedComplaints.length === 0}
              onClick={() => exportComplaintsToCsv(sortedComplaints)}
              className="btn-secondary !px-3 !py-2 text-xs"
            >
              <Download className="h-3.5 w-3.5 text-[#13834B]" />
              {t("exportCsv")}
            </button>
          </div>
        </div>

        {/* Search, Filter & Sort Controls */}
        <div className="card p-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <div className="relative md:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={filters.search}
                onChange={(e) => setFilters((f) => ({ ...f, search: e.target.value, page: 1 }))}
                placeholder="Search tracking code, street, title..."
                className="input-field pl-10"
              />
            </div>

            <select
              value={filters.category}
              onChange={(e) => setFilters((f) => ({ ...f, category: e.target.value, page: 1 }))}
              className="input-field"
            >
              <option value="">All Categories</option>
              {categories.map((cat) => (
                <option key={cat.id} value={cat.name}>
                  {cat.name}
                </option>
              ))}
            </select>

            <select
              value={filters.status}
              onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value, page: 1 }))}
              className="input-field"
            >
              <option value="">All Statuses</option>
              <option value="submitted">Submitted</option>
              <option value="under_review">Under Review</option>
              <option value="verified">Verified</option>
              <option value="assigned">Assigned</option>
              <option value="in_progress">In Progress</option>
              <option value="resolved">Resolved</option>
              <option value="citizen_confirmation">Citizen Confirmation</option>
              <option value="closed">Closed</option>
              <option value="reopened">Reopened</option>
              <option value="escalated">Escalated</option>
              <option value="rejected">Rejected</option>
            </select>

            <select
              value={filters.priority}
              onChange={(e) => setFilters((f) => ({ ...f, priority: e.target.value, page: 1 }))}
              className="input-field"
            >
              <option value="">All Priorities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>

            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              aria-label="Sort complaints"
              className="input-field"
            >
              <option value="newest">Sort: Newest</option>
              <option value="priority">Sort: Highest Priority</option>
              <option value="upvotes">Sort: Most Supported</option>
              <option value="oldest">Sort: Oldest</option>
            </select>
          </div>
        </div>

        {showMap && (
          <div className="card space-y-3 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs dark:border-slate-700 dark:bg-slate-800">
                <button
                  type="button"
                  onClick={() => setMapMode("clusters")}
                  className={`rounded-md px-3 py-1 font-semibold transition ${
                    mapMode === "clusters"
                      ? "bg-[#173B60] text-white"
                      : "text-slate-600 hover:text-slate-900 dark:text-slate-300"
                  }`}
                >
                  Clustered Pins
                </button>
                <button
                  type="button"
                  onClick={() => setMapMode("heatmap")}
                  className={`rounded-md px-3 py-1 font-semibold transition ${
                    mapMode === "heatmap"
                      ? "bg-[#E98B32] text-slate-950"
                      : "text-slate-600 hover:text-slate-900 dark:text-slate-300"
                  }`}
                >
                  Complaint Heatmap
                </button>
              </div>

              <div className="flex items-center gap-2">
                <select
                  value={mapDeptFilter}
                  onChange={(e) => setMapDeptFilter(e.target.value)}
                  aria-label="Filter map by department"
                  className="input-field !py-1.5 text-xs"
                >
                  <option value="">All Departments on Map</option>
                  {departments.map((d) => (
                    <option key={d.id} value={d.name}>
                      {d.name}
                    </option>
                  ))}
                </select>
                <span className="whitespace-nowrap text-[11px] font-medium text-slate-500 dark:text-slate-400">
                  {mapComplaints.length} plotted
                </span>
              </div>
            </div>

            <ComplaintsGeoMap complaints={mapComplaints} height="280px" mode={mapMode} />

            {(analytics?.repeated_areas || []).length > 0 && (
              <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-2 text-[11px] dark:border-slate-800">
                <span className="font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  Area Hotspots:
                </span>
                {(analytics?.repeated_areas || []).slice(0, 6).map((area, idx) => (
                  <span
                    key={`${area.city}-${area.ward_number}-${idx}`}
                    className="rounded-full bg-amber-50 px-2.5 py-0.5 font-medium text-amber-800 dark:bg-amber-950/50 dark:text-amber-200"
                  >
                    {area.city}
                    {area.ward_number ? ` (${area.ward_number})` : ""}: <strong>{area.count}</strong>
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
            {error}
          </div>
        )}

        <div className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
          <span>Public Grievances ({pagination.total} records)</span>
          <span className="inline-flex items-center gap-1">
            <Activity className="h-3.5 w-3.5 text-[#13834B]" /> Live SQL &amp; EVM Feed
          </span>
        </div>

        {loading ? (
          <CardsSkeleton count={4} />
        ) : sortedComplaints.length === 0 ? (
          <div className="card p-10 text-center text-sm text-slate-500">
            No grievances match your current filters.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4">
            {sortedComplaints.map((c, idx) => (
              <motion.div
                key={c.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.2, delay: Math.min(idx * 0.03, 0.2) }}
                className="card p-5 transition hover:border-[#173B60]/40"
              >
                <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-[#173B60] dark:text-[#E98B32]">
                        {c.tracking_code}
                      </span>
                      <StatusBadge status={c.status} />
                      <PriorityBadge priority={c.priority} />
                      <SLABadge deadline={c.sla_deadline} status={c.status} breached={c.sla_breached} />
                    </div>

                    <Link
                      to={`/complaints/${c.tracking_code}`}
                      className="block text-base font-bold text-[#263445] hover:text-[#173B60] dark:text-white dark:hover:text-[#E98B32]"
                    >
                      {c.title}
                    </Link>

                    <p className="line-clamp-2 text-sm text-slate-600 dark:text-slate-300">{c.description}</p>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="h-3.5 w-3.5 text-slate-400" />
                        {c.location_address}, {c.city}
                        {c.ward_number ? ` (${c.ward_number})` : ""}
                      </span>
                      <span>
                        Dept: <strong className="text-[#263445] dark:text-slate-200">{c.department_name}</strong>
                      </span>
                      {c.on_chain_id && (
                        <span className="inline-flex items-center gap-1 font-medium text-[#13834B] dark:text-emerald-400">
                          <CheckCircle2 className="h-3.5 w-3.5" /> On-Chain ID #{c.on_chain_id}
                        </span>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-2 pt-1">
                      <HashPill label="Tx" value={c.on_chain_tx_hash} />
                      <HashPill label="SHA" value={c.complaint_hash} />
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2 lg:flex-col lg:items-end">
                    <button
                      type="button"
                      onClick={() => handleUpvote(c.id)}
                      className="btn-secondary !px-3 !py-1.5 text-xs"
                    >
                      <ThumbsUp className="h-3.5 w-3.5 text-[#173B60] dark:text-[#E98B32]" />
                      <span>Support ({c.upvote_count})</span>
                    </button>
                    <Link
                      to={`/complaints/${c.tracking_code}`}
                      className="btn-primary !px-3 !py-1.5 text-xs"
                    >
                      <span>Inspect &amp; Verify</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </div>
                </div>
              </motion.div>
            ))}
          </div>
        )}

        {pagination.total_pages > 1 && (
          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              disabled={pagination.page <= 1}
              onClick={() => setFilters((f) => ({ ...f, page: f.page - 1 }))}
              className="btn-secondary !px-3 !py-1.5 text-xs"
            >
              Previous
            </button>
            <span className="text-xs text-slate-600 dark:text-slate-400">
              Page {pagination.page} of {pagination.total_pages}
            </span>
            <button
              type="button"
              disabled={pagination.page >= pagination.total_pages}
              onClick={() => setFilters((f) => ({ ...f, page: f.page + 1 }))}
              className="btn-secondary !px-3 !py-1.5 text-xs"
            >
              Next
            </button>
          </div>
        )}
      </section>

      {/* 6. Municipal Department Directory */}
      <section id="departments" className="scroll-mt-24 space-y-4">
        <div>
          <h2 className="text-2xl font-extrabold text-[#173B60] dark:text-white">{t("deptsTitle")}</h2>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{t("deptsSubtitle")}</p>
        </div>
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs sm:text-sm">
              <thead className="border-b border-slate-200 bg-[#173B60] text-white dark:border-slate-700">
                <tr>
                  <th className="px-4 py-3">Code</th>
                  <th className="px-4 py-3">Department Name</th>
                  <th className="px-4 py-3">Default SLA</th>
                  <th className="px-4 py-3">Total / Resolved</th>
                  <th className="px-4 py-3">Desk Email</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {departments.map((d) => {
                  const wl = deptWorkloadMap[d.code];
                  return (
                    <tr key={d.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/60">
                      <td className="px-4 py-3 font-mono text-xs font-bold text-[#173B60] dark:text-[#E98B32]">
                        {d.code}
                      </td>
                      <td className="px-4 py-3 font-semibold">{d.name}</td>
                      <td className="px-4 py-3">{d.default_sla_hours} hours</td>
                      <td className="px-4 py-3">
                        {wl ? `${wl.total} filed • ${wl.resolved} resolved` : "0 filed"}
                      </td>
                      <td className="px-4 py-3 text-slate-500 dark:text-slate-400">
                        {d.contact_email || "helpdesk@civicledger.edu"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* 7. FAQ & Contact / Support Sections */}
      <section id="faq" className="scroll-mt-24 grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-7">
          <div className="flex items-center gap-2">
            <HelpCircle className="h-5 w-5 text-[#E98B32]" />
            <h2 className="text-2xl font-extrabold text-[#173B60] dark:text-white">{t("faqTitle")}</h2>
          </div>
          <div className="space-y-2.5">
            {FAQ_ITEMS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div key={idx} className="card overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? -1 : idx)}
                    className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left text-sm font-bold text-[#263445] dark:text-white"
                  >
                    <span>{item.q}</span>
                    <ChevronDown
                      className={`h-4 w-4 shrink-0 transition-transform ${isOpen ? "rotate-180" : ""}`}
                    />
                  </button>
                  {isOpen && (
                    <div className="border-t border-slate-100 px-5 py-3.5 text-xs leading-relaxed text-slate-600 dark:border-slate-800 dark:text-slate-300">
                      {item.a}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div id="support" className="card flex flex-col justify-between p-6 lg:col-span-5">
          <div className="space-y-3">
            <h2 className="text-xl font-extrabold text-[#173B60] dark:text-white">{t("contactTitle")}</h2>
            <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
              Need assistance tracking a civic grievance, verifying smart contract proofs, or
              configuring system integrations? Reach the CivicLedger support desk.
            </p>
            <div className="space-y-2.5 pt-2 text-xs">
              <div className="flex items-center gap-2.5 rounded-lg bg-slate-50 p-3 dark:bg-slate-800">
                <Mail className="h-4 w-4 text-[#173B60] dark:text-[#E98B32]" />
                <span>Support Desk: <strong>helpdesk@civicledger.edu</strong></span>
              </div>
              <div className="flex items-center gap-2.5 rounded-lg bg-slate-50 p-3 dark:bg-slate-800">
                <Phone className="h-4 w-4 text-[#13834B]" />
                <span>Citizen Helpline: <strong>1800-000-2484</strong></span>
              </div>
            </div>
          </div>

          <div className="mt-6 flex flex-wrap gap-2.5">
            <Link to={user ? "/submit" : "/login"} className="btn-primary text-xs">
              {t("ctaRegister")}
            </Link>
            <Link to="/verify" className="btn-secondary text-xs">
              {t("navVerify")}
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
