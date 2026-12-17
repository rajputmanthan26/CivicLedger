import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Bell, Download, FilePlus2, MapPin, RefreshCw, Search } from "lucide-react";
import { complaintsAPI } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { PriorityBadge, SLABadge, StatusBadge } from "../components/Badges";
import { CardsSkeleton } from "../components/Skeletons";
import { exportComplaintsToCsv } from "../utils/exportCsv";

export default function CitizenDashboard() {
  const { user, notifications, markNotificationRead } = useAuth();
  const [complaints, setComplaints] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sortBy, setSortBy] = useState("newest");

  const loadMine = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await complaintsAPI.list({ mine: true, per_page: 50 });
      setComplaints(res.data.complaints || []);
    } catch (err) {
      setError(err.response?.data?.error || "Failed to load your grievances.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMine();
  }, [loadMine]);

  const filtered = useMemo(() => {
    let list = complaints.filter((c) => {
      if (statusFilter && c.status !== statusFilter) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        return (
          c.tracking_code.toLowerCase().includes(q) ||
          c.title.toLowerCase().includes(q) ||
          c.location_address.toLowerCase().includes(q)
        );
      }
      return true;
    });
    list = [...list].sort((a, b) =>
      sortBy === "oldest"
        ? new Date(a.created_at) - new Date(b.created_at)
        : sortBy === "upvotes"
        ? (b.upvote_count || 0) - (a.upvote_count || 0)
        : new Date(b.created_at) - new Date(a.created_at)
    );
    return list;
  }, [complaints, search, statusFilter, sortBy]);

  const counts = {
    total: complaints.length,
    open: complaints.filter((c) => !["resolved", "citizen_confirmation", "closed", "rejected"].includes(c.status)).length,
    resolved: complaints.filter((c) => ["resolved", "citizen_confirmation", "closed"].includes(c.status)).length,
    escalated: complaints.filter((c) => c.escalated).length,
  };

  return (
    <div className="space-y-6">
      {error && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
          <span>{error}</span>
          <button type="button" onClick={loadMine} className="btn-secondary !py-1 text-xs">
            <RefreshCw className="h-3.5 w-3.5" /> Retry
          </button>
        </div>
      )}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-extrabold text-[#173B60] dark:text-white">
            Welcome, {user?.full_name}
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Track your filed grievances, SLA timelines, and on-chain status updates.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={filtered.length === 0}
            onClick={() => exportComplaintsToCsv(filtered, "my-grievances")}
            className="btn-secondary text-xs"
          >
            <Download className="h-4 w-4 text-[#13834B]" /> Export CSV
          </button>
          <Link to="/submit" className="btn-primary text-xs">
            <FilePlus2 className="h-4 w-4" /> File New Grievance
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="card p-4">
          <div className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">My Submissions</div>
          <div className="mt-1 text-2xl font-extrabold text-[#173B60] dark:text-white">{counts.total}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">Active / Open</div>
          <div className="mt-1 text-2xl font-extrabold text-[#E98B32]">{counts.open}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">Resolved</div>
          <div className="mt-1 text-2xl font-extrabold text-[#13834B] dark:text-emerald-400">{counts.resolved}</div>
        </div>
        <div className="card p-4">
          <div className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">Escalated</div>
          <div className="mt-1 text-2xl font-extrabold text-rose-600">{counts.escalated}</div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
              My Grievance History
            </h2>
            <div className="flex flex-wrap gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search ID or title..."
                  className="input-field !py-1.5 pl-8 text-xs"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="input-field !w-auto !py-1.5 text-xs"
              >
                <option value="">All Status</option>
                <option value="submitted">Submitted</option>
                <option value="verified">Verified</option>
                <option value="in_progress">In Progress</option>
                <option value="resolved">Resolved</option>
                <option value="escalated">Escalated</option>
              </select>
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="input-field !w-auto !py-1.5 text-xs"
              >
                <option value="newest">Newest</option>
                <option value="upvotes">Most Supported</option>
                <option value="oldest">Oldest</option>
              </select>
            </div>
          </div>

          {loading ? (
            <CardsSkeleton count={3} />
          ) : filtered.length === 0 ? (
            <div className="card p-8 text-center text-sm text-slate-500">
              No grievances match your filter.
            </div>
          ) : (
            filtered.map((c) => (
              <div key={c.id} className="card p-4">
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-[#173B60] dark:text-[#E98B32]">{c.tracking_code}</span>
                      <StatusBadge status={c.status} />
                      <PriorityBadge priority={c.priority} />
                      <SLABadge deadline={c.sla_deadline} status={c.status} breached={c.sla_breached} />
                    </div>
                    <div className="font-bold text-[#263445] dark:text-white">{c.title}</div>
                    <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                      <MapPin className="h-3.5 w-3.5" /> {c.location_address}, {c.city}
                    </div>
                  </div>
                  <Link to={`/complaints/${c.tracking_code}`} className="btn-secondary !px-3 !py-1.5 text-xs shrink-0">
                    Open Dossier <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="space-y-3">
          <h2 className="flex items-center gap-1.5 text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
            <Bell className="h-4 w-4 text-[#E98B32]" /> Recent Alerts
          </h2>
          <div className="card divide-y divide-slate-100 dark:divide-slate-800">
            {notifications.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500">No alerts yet.</div>
            ) : (
              notifications.slice(0, 8).map((n) => (
                <div key={n.id} className={`p-3.5 text-xs ${n.is_read ? "" : "bg-blue-50/50 dark:bg-blue-950/30"}`}>
                  <div className="font-semibold text-[#263445] dark:text-white">{n.subject}</div>
                  <div className="mt-1 text-slate-600 dark:text-slate-300">{n.message}</div>
                  {!n.is_read && (
                    <button
                      type="button"
                      onClick={() => markNotificationRead(n.id)}
                      className="mt-1.5 font-semibold text-[#173B60] hover:underline dark:text-[#E98B32]"
                    >
                      Mark read
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
