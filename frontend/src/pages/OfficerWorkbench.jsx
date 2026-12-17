import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Clock, Download, RefreshCw, Search, Wrench } from "lucide-react";
import { complaintsAPI } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { PriorityBadge, SLABadge, StatusBadge } from "../components/Badges";
import { TableSkeleton } from "../components/Skeletons";
import { exportComplaintsToCsv } from "../utils/exportCsv";

const PRIORITY_WEIGHT = { critical: 4, high: 3, medium: 2, low: 1 };

export default function OfficerWorkbench() {
  const { user } = useAuth();
  const [complaints, setComplaints] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("priority");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const perPage = 10;

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = { per_page: 50 };
      if (statusFilter) params.status = statusFilter;
      if (user?.role === "officer" && user?.department_id) {
        params.department_id = user.department_id;
      }
      const res = await complaintsAPI.list(params);
      setComplaints(res.data.complaints || []);
    } catch (err) {
      setError(err.response?.data?.error || "Failed to load officer grievance queue.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, user]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  const handleQuickAccept = async (c) => {
    setBusyId(c.id);
    setError("");
    setNotice("");
    try {
      await complaintsAPI.respondAssignment(c.id, { action: "accept", reason: "Accepted from Officer Workbench." });
      setNotice(`Accepted assignment for ${c.tracking_code}.`);
      await loadQueue();
    } catch (err) {
      setError(err.response?.data?.error || "Failed to accept assignment.");
    } finally {
      setBusyId(null);
    }
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = complaints.filter((c) => {
      if (overdueOnly && !c.sla_breached) return false;
      if (!q) return true;
      return (
        c.tracking_code.toLowerCase().includes(q) ||
        c.title.toLowerCase().includes(q) ||
        c.location_address.toLowerCase().includes(q)
      );
    });
    return [...list].sort((a, b) => {
      if (sortBy === "priority") {
        return (PRIORITY_WEIGHT[b.priority] || 0) - (PRIORITY_WEIGHT[a.priority] || 0);
      }
      if (sortBy === "oldest") return new Date(a.created_at) - new Date(b.created_at);
      return new Date(b.created_at) - new Date(a.created_at);
    });
  }, [complaints, search, sortBy, overdueOnly]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / perPage));
  const paged = filtered.slice((page - 1) * perPage, page * perPage);

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-extrabold text-[#173B60] dark:text-white">
            Department Officer Workbench
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            {user?.department_name
              ? `Scoped to ${user.department_name}`
              : "All municipal departments (Admin view)"}
          </p>
        </div>

        <button
          type="button"
          disabled={filtered.length === 0}
          onClick={() => exportComplaintsToCsv(filtered, "officer-queue")}
          className="btn-secondary text-xs"
        >
          <Download className="h-4 w-4 text-[#13834B]" /> Export Queue CSV
        </button>
      </div>

      {error && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
          <span>{error}</span>
          <button type="button" onClick={loadQueue} className="btn-secondary !py-1 text-xs">
            <RefreshCw className="h-3.5 w-3.5" /> Retry
          </button>
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {notice}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="card p-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            <Clock className="h-4 w-4 text-[#E98B32]" /> Pending Action
          </div>
          <div className="mt-1 text-2xl font-extrabold">
            {complaints.filter((c) => !["resolved", "citizen_confirmation", "closed", "rejected"].includes(c.status)).length}
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOverdueOnly((o) => !o)}
          className={`card p-4 text-left transition ${overdueOnly ? "ring-2 ring-rose-500" : ""}`}
        >
          <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            <Wrench className="h-4 w-4 text-rose-600" /> Overdue / SLA Breached (Click to filter)
          </div>
          <div className="mt-1 text-2xl font-extrabold text-rose-600">
            {complaints.filter((c) => c.sla_breached).length}
          </div>
        </button>
        <div className="card p-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            <CheckCircle2 className="h-4 w-4 text-[#13834B]" /> Resolved / Closed
          </div>
          <div className="mt-1 text-2xl font-extrabold text-[#13834B] dark:text-emerald-400">
            {complaints.filter((c) => ["resolved", "citizen_confirmation", "closed"].includes(c.status)).length}
          </div>
        </div>
      </div>

      {/* Search, Filter & Sort Toolbar */}
      <div className="card grid grid-cols-1 gap-3 p-4 sm:grid-cols-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search tracking ID, title, location..."
            className="input-field pl-10"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="input-field"
        >
          <option value="">All Queue Statuses</option>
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
        </select>
        <select
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value)}
          className="input-field"
        >
          <option value="priority">Sort: Highest Priority</option>
          <option value="newest">Sort: Newest</option>
          <option value="oldest">Sort: Oldest</option>
        </select>
      </div>

      <div className="card overflow-hidden">
        {loading ? (
          <TableSkeleton rows={5} />
        ) : paged.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">No complaints in queue.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-[#173B60] text-xs uppercase text-white dark:border-slate-700">
                <tr>
                  <th className="px-4 py-3">Tracking ID</th>
                  <th className="px-4 py-3">Grievance</th>
                  <th className="px-4 py-3">Priority</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">SLA</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {paged.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/60">
                    <td className="px-4 py-3 font-mono text-xs font-bold text-[#173B60] dark:text-[#E98B32]">
                      {c.tracking_code}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-[#263445] dark:text-white">{c.title}</div>
                      <div className="text-xs text-slate-500 dark:text-slate-400">
                        {c.location_address}, {c.city} • Assignment: {c.assignment_status}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <PriorityBadge priority={c.priority} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={c.status} />
                    </td>
                    <td className="px-4 py-3">
                      <SLABadge deadline={c.sla_deadline} status={c.status} breached={c.sla_breached} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex justify-end gap-1.5">
                        {c.assignment_status === "pending" && (
                          <button
                            type="button"
                            disabled={busyId === c.id}
                            onClick={() => handleQuickAccept(c)}
                            className="btn-green !px-2.5 !py-1.5 text-xs"
                          >
                            {busyId === c.id ? "Accepting..." : "Accept"}
                          </button>
                        )}
                        <Link to={`/complaints/${c.tracking_code}`} className="btn-primary !px-3 !py-1.5 text-xs">
                          Manage <ArrowRight className="h-3.5 w-3.5" />
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="btn-secondary !px-3 !py-1.5 text-xs"
          >
            Previous
          </button>
          <span className="text-xs text-slate-600 dark:text-slate-400">
            Page {page} of {totalPages}
          </span>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
            className="btn-secondary !px-3 !py-1.5 text-xs"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
