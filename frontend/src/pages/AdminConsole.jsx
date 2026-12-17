import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  BrainCircuit,
  Building2,
  CheckCircle2,
  ClipboardList,
  Database,
  Download,
  RefreshCw,
  Search,
  Settings,
  Shield,
  Tag,
  Users,
} from "lucide-react";
import { adminAPI, aiAPI, analyticsAPI, blockchainAPI, complaintsAPI, systemAPI } from "../services/api";
import { useAuth } from "../context/AuthContext";
import ConfirmDialog from "../components/ConfirmDialog";
import { TableSkeleton } from "../components/Skeletons";
import { PriorityBadge, StatusBadge } from "../components/Badges";
import { ComplaintsGeoMap } from "../components/ComplaintMap";
import { exportComplaintsToCsv } from "../utils/exportCsv";

const PIE_COLORS = ["#173B60", "#E98B32", "#13834B", "#0284c7", "#e11d48", "#6366f1"];

export default function AdminConsole() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [tab, setTab] = useState("analytics");
  const [analytics, setAnalytics] = useState(null);
  const [aiMetrics, setAiMetrics] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [categories, setCategories] = useState([]);
  const [users, setUsers] = useState([]);
  const [allComplaints, setAllComplaints] = useState([]);
  const [txHistory, setTxHistory] = useState([]);
  const [outboxList, setOutboxList] = useState([]);
  const [escalations, setEscalations] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [integrations, setIntegrations] = useState([]);
  const [settingsList, setSettingsList] = useState([]);
  const [settingsDraft, setSettingsDraft] = useState({});
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [userSearch, setUserSearch] = useState("");
  const [userRoleFilter, setUserRoleFilter] = useState("");
  const [auditSearch, setAuditSearch] = useState("");
  const [compSearch, setCompSearch] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [analyticsDeptId, setAnalyticsDeptId] = useState("");
  const [assignDraft, setAssignDraft] = useState({});
  const [confirmState, setConfirmState] = useState({ open: false });

  const [newDept, setNewDept] = useState({ code: "", name: "", default_sla_hours: 48, description: "" });
  const [newCat, setNewCat] = useState({ name: "", default_department_id: "", default_sla_hours: 48, description: "" });
  const [newUser, setNewUser] = useState({
    full_name: "",
    email: "",
    password: "",
    role: "officer",
    department_id: "",
    city: "Mumbai",
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [anRes, aiRes, deptRes, catRes, usrRes, compRes, txRes, logRes, intRes, setRes, obRes, escRes] =
        await Promise.all([
          analyticsAPI.v1AdminAnalytics({
            start_date: startDate || undefined,
            end_date: endDate || undefined,
            department_id: analyticsDeptId || undefined,
          }),
          aiAPI.metrics(),
          adminAPI.departments(),
          adminAPI.categories(),
          adminAPI.users(),
          complaintsAPI.list({ per_page: 50 }),
          blockchainAPI.transactions(30),
          adminAPI.auditLogs(80),
          systemAPI.integrations(),
          adminAPI.settings(),
          blockchainAPI.outbox(),
          adminAPI.escalations(),
        ]);
      setAnalytics(anRes.data);
      setAiMetrics(aiRes.data);
      setDepartments(deptRes.data.departments || []);
      setCategories(catRes.data.categories || []);
      setUsers(usrRes.data.users || []);
      setAllComplaints(compRes.data.complaints || []);
      setTxHistory(txRes.data.transactions || []);
      setOutboxList(obRes.data.outbox || []);
      setEscalations(escRes.data.escalations || []);
      setAuditLogs(logRes.data.audit_logs || []);
      setIntegrations(intRes.data.integrations || []);
      const sRows = setRes.data.settings || [];
      setSettingsList(sRows);
      const draft = {};
      sRows.forEach((r) => {
        draft[r.key] = r.value;
      });
      setSettingsDraft(draft);
    } catch (err) {
      setError(err.response?.data?.error || "Failed to load admin console data.");
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate, analyticsDeptId]);

  const handleDownloadAnalyticsPdf = async () => {
    try {
      const res = await analyticsAPI.downloadReportPdf({
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        department_id: analyticsDeptId || undefined,
      });
      const blob = new Blob([res.data], { type: "application/pdf" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "civicledger-analytics-report.pdf";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.response?.data?.error || "Failed to export PDF analytics report.");
    }
  };

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const executeSlaSweep = async () => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await adminAPI.runSlaSweep();
      setNotice(`SLA Sweep complete: ${res.data.escalated_count} overdue complaint(s) escalated on-chain.`);
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.error || "SLA sweep failed.");
    } finally {
      setBusy(false);
      setConfirmState({ open: false });
    }
  };

  const executeRetrainAI = async () => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await aiAPI.retrain();
      setAiMetrics(res.data.metrics);
      setNotice("AI/ML grievance classifier retrained with verified complaint records.");
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.error || "AI retraining failed.");
    } finally {
      setBusy(false);
      setConfirmState({ open: false });
    }
  };

  const handleCreateDept = async (e) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await adminAPI.createDepartment(newDept);
      setNewDept({ code: "", name: "", default_sla_hours: 48, description: "" });
      setNotice("Department created.");
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.error || "Failed to create department.");
    }
  };

  const handleCreateCategory = async (e) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await adminAPI.createCategory({
        ...newCat,
        default_department_id: newCat.default_department_id ? Number(newCat.default_department_id) : null,
      });
      setNewCat({ name: "", default_department_id: "", default_sla_hours: 48, description: "" });
      setNotice("Complaint category created.");
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.error || "Failed to create category.");
    }
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await adminAPI.createUser({
        ...newUser,
        department_id: newUser.department_id ? Number(newUser.department_id) : null,
      });
      setNewUser({ full_name: "", email: "", password: "", role: "officer", department_id: "", city: "Mumbai" });
      setNotice("User account created.");
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.error || "Failed to create user.");
    }
  };

  const handleAssignComplaint = async (c) => {
    const draft = assignDraft[c.id] || {};
    const deptId = Number(draft.department_id || c.department_id);
    const officerId = draft.officer_id ? Number(draft.officer_id) : null;
    setError("");
    setNotice("");
    try {
      await adminAPI.assignComplaint(c.id, {
        department_id: deptId,
        officer_id: officerId,
        remarks: "Assigned by Super Admin console.",
      });
      setNotice(`Complaint ${c.tracking_code} assigned on-chain.`);
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.error || "Failed to assign complaint.");
    }
  };

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await adminAPI.updateSettings(settingsDraft);
      setNotice("Platform & escalation settings saved.");
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.error || "Failed to save settings.");
    }
  };

  const executeUserChange = async (targetUser, patch) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await adminAPI.updateUser(targetUser.id, patch);
      setNotice(`Updated user ${targetUser.email}.`);
      await loadAll();
    } catch (err) {
      setError(err.response?.data?.error || "Failed to update user.");
    } finally {
      setBusy(false);
      setConfirmState({ open: false });
    }
  };

  const officersList = useMemo(() => users.filter((u) => u.role === "officer" && u.is_active), [users]);

  const filteredUsers = useMemo(() => {
    const q = userSearch.trim().toLowerCase();
    return users.filter((u) => {
      if (userRoleFilter && u.role !== userRoleFilter) return false;
      if (!q) return true;
      return (
        u.full_name.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q) ||
        u.role.toLowerCase().includes(q)
      );
    });
  }, [users, userSearch, userRoleFilter]);

  const filteredComplaints = useMemo(() => {
    const q = compSearch.trim().toLowerCase();
    if (!q) return allComplaints;
    return allComplaints.filter(
      (c) =>
        c.tracking_code.toLowerCase().includes(q) ||
        c.title.toLowerCase().includes(q) ||
        (c.department_name || "").toLowerCase().includes(q)
    );
  }, [allComplaints, compSearch]);

  const filteredLogs = useMemo(() => {
    const q = auditSearch.trim().toLowerCase();
    if (!q) return auditLogs;
    return auditLogs.filter(
      (l) =>
        l.action.toLowerCase().includes(q) ||
        (l.actor_name || "").toLowerCase().includes(q) ||
        (l.resource_id || "").toLowerCase().includes(q)
    );
  }, [auditLogs, auditSearch]);

  const kpis = analytics?.kpis;

  return (
    <div className="space-y-6">
      <ConfirmDialog
        open={confirmState.open}
        title={confirmState.title}
        message={confirmState.message}
        confirmLabel={confirmState.confirmLabel}
        variant={confirmState.variant || "primary"}
        busy={busy}
        onConfirm={confirmState.onConfirm}
        onCancel={() => setConfirmState({ open: false })}
      />

      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-extrabold text-[#173B60] dark:text-white">
            Super Admin, Analytics &amp; Audit Console
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Monitor complaints, assign officers, manage departments/categories/users, configure SLA settings, and audit blockchain logs.
          </p>
        </div>

        <button
          type="button"
          onClick={() =>
            setConfirmState({
              open: true,
              title: "Confirm On-Chain SLA Escalation Sweep",
              message:
                "This will scan all open grievances past their SLA deadline and submit real escalation transactions to CivicLedger.sol. Continue?",
              confirmLabel: "Execute SLA Sweep",
              onConfirm: executeSlaSweep,
            })
          }
          disabled={busy}
          className="btn-primary text-xs"
        >
          <AlertTriangle className="h-4 w-4 text-[#E98B32] dark:text-slate-950" />
          Run On-Chain SLA Escalation Sweep
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
          {notice}
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
        {[
          ["analytics", "Live Analytics"],
          ["complaints", "Monitor & Assign"],
          ["departments", "Departments"],
          ["categories", "Categories"],
          ["users", "Citizens & Officers"],
          ["ai", "AI/ML Engine"],
          ["blockchain", "Blockchain Txs"],
          ["audit", "Activity Logs"],
          ["settings", "Escalation & Settings"],
          ["integrations", "Credentials Setup"],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`rounded-lg px-3 py-2 text-xs font-semibold transition ${
              tab === key
                ? "bg-[#173B60] text-white dark:bg-[#E98B32] dark:text-slate-950"
                : "border border-slate-200 bg-white text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <TableSkeleton rows={6} />
      ) : (
        <>
          {tab === "analytics" && analytics && (
            <div className="space-y-6">
              {/* Interactive Date-Range, Department Filters & PDF/CSV Exports */}
              <div className="card flex flex-wrap items-end justify-between gap-3 p-4 text-xs">
                <div className="flex flex-wrap items-end gap-3">
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600 dark:text-slate-300">Start Date</label>
                    <input
                      type="date"
                      value={startDate}
                      onChange={(e) => setStartDate(e.target.value)}
                      className="input-field !py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600 dark:text-slate-300">End Date</label>
                    <input
                      type="date"
                      value={endDate}
                      onChange={(e) => setEndDate(e.target.value)}
                      className="input-field !py-1.5 text-xs"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-semibold text-slate-600 dark:text-slate-300">Department Filter</label>
                    <select
                      value={analyticsDeptId}
                      onChange={(e) => setAnalyticsDeptId(e.target.value)}
                      className="input-field !py-1.5 text-xs"
                    >
                      <option value="">All Departments</option>
                      {departments.map((d) => (
                        <option key={d.id} value={d.id}>{d.name}</option>
                      ))}
                    </select>
                  </div>
                  {(startDate || endDate || analyticsDeptId) && (
                    <button
                      type="button"
                      onClick={() => {
                        setStartDate("");
                        setEndDate("");
                        setAnalyticsDeptId("");
                      }}
                      className="btn-secondary !py-1.5 text-xs"
                    >
                      Reset Filters
                    </button>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => exportComplaintsToCsv(filteredComplaints, "civicledger-analytics")}
                    className="btn-secondary !py-1.5 text-xs"
                  >
                    <Download className="h-3.5 w-3.5 text-[#13834B]" /> Export CSV
                  </button>
                  <button
                    type="button"
                    onClick={handleDownloadAnalyticsPdf}
                    className="btn-primary !py-1.5 text-xs"
                  >
                    <Download className="h-3.5 w-3.5" /> Export PDF Report
                  </button>
                </div>
              </div>

              {!analytics.has_data && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-medium text-amber-900">
                  No complaint records match the selected date range and department filters (empty dataset, distinct from 0 metric values).
                </div>
              )}

              <div className="grid grid-cols-2 gap-4 sm:grid-cols-6">
                <div className="card p-4">
                  <div className="text-xs text-slate-500 dark:text-slate-400">Total</div>
                  <div className="mt-1 text-2xl font-extrabold">{kpis.total_complaints}</div>
                </div>
                <div className="card p-4">
                  <div className="text-xs text-slate-500 dark:text-slate-400">Resolved</div>
                  <div className="mt-1 text-2xl font-extrabold text-[#13834B] dark:text-emerald-400">{kpis.resolved_complaints}</div>
                </div>
                <div className="card p-4">
                  <div className="text-xs text-slate-500 dark:text-slate-400">Pending</div>
                  <div className="mt-1 text-2xl font-extrabold text-amber-600">{kpis.pending_complaints}</div>
                </div>
                <div className="card p-4">
                  <div className="text-xs text-slate-500 dark:text-slate-400">In-Progress</div>
                  <div className="mt-1 text-2xl font-extrabold text-sky-700 dark:text-sky-300">{kpis.in_progress_complaints}</div>
                </div>
                <div className="card p-4">
                  <div className="text-xs text-slate-500 dark:text-slate-400">Overdue</div>
                  <div className="mt-1 text-2xl font-extrabold text-rose-600">{kpis.overdue_complaints}</div>
                </div>
                <div className="card p-4">
                  <div className="text-xs text-slate-500 dark:text-slate-400">Avg Resolution</div>
                  <div className="mt-1 text-2xl font-extrabold text-[#173B60] dark:text-[#E98B32]">
                    {analytics.resolution_time_analytics?.avg_hours != null
                      ? `${analytics.resolution_time_analytics.avg_hours}h`
                      : "N/A"}
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <div className="card p-5">
                  <h3 className="mb-4 text-sm font-bold text-[#173B60] dark:text-white">
                    Department Distribution (Total vs Resolved vs Overdue)
                  </h3>
                  <div className="h-72">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={analytics.by_department}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.25} />
                        <XAxis dataKey="code" tick={{ fontSize: 11 }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="total" name="Total" fill="#173B60" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="resolved" name="Resolved" fill="#13834B" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="overdue" name="Overdue" fill="#e11d48" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="card p-5">
                  <h3 className="mb-4 text-sm font-bold text-[#173B60] dark:text-white">
                    Priority &amp; Category Breakdown
                  </h3>
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div className="h-72">
                      <ResponsiveContainer width="100%" height="100%">
                        <PieChart>
                          <Pie
                            data={analytics.by_priority}
                            dataKey="count"
                            nameKey="priority"
                            cx="50%"
                            cy="50%"
                            outerRadius={75}
                            label
                          >
                            {(analytics.by_priority || []).map((_, idx) => (
                              <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                            ))}
                          </Pie>
                          <Tooltip />
                          <Legend />
                        </PieChart>
                      </ResponsiveContainer>
                    </div>
                    <div className="h-72">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={analytics.by_category} layout="vertical">
                          <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.25} />
                          <XAxis type="number" allowDecimals={false} tick={{ fontSize: 10 }} />
                          <YAxis type="category" dataKey="category" width={95} tick={{ fontSize: 10 }} />
                          <Tooltip />
                          <Bar dataKey="count" name="Complaints" fill="#E98B32" radius={[0, 4, 4, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                </div>

                <div className="card p-5">
                  <h3 className="mb-4 text-sm font-bold text-[#173B60] dark:text-white">
                    Weekly &amp; Monthly Grievance Trends
                  </h3>
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={analytics.weekly_trends?.length ? analytics.weekly_trends : analytics.monthly_trends || []}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.25} />
                        <XAxis dataKey={analytics.weekly_trends?.length ? "week" : "month"} tick={{ fontSize: 11 }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                        <Tooltip />
                        <Legend />
                        <Line type="monotone" dataKey="submitted" name="Submitted" stroke="#173B60" strokeWidth={2.5} />
                        <Line type="monotone" dataKey="resolved" name="Resolved" stroke="#13834B" strokeWidth={2.5} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="card p-5">
                  <h3 className="mb-3 text-sm font-bold text-[#173B60] dark:text-white">
                    Blockchain Verification Statistics
                  </h3>
                  <div className="grid grid-cols-3 gap-3 text-center text-xs">
                    <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 dark:border-emerald-900 dark:bg-emerald-950/30">
                      <div className="text-slate-500">Confirmed</div>
                      <div className="mt-1 text-xl font-extrabold text-[#13834B]">
                        {analytics.blockchain_verification_stats?.confirmed ?? 0}
                      </div>
                    </div>
                    <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 dark:border-amber-900 dark:bg-amber-950/30">
                      <div className="text-slate-500">Pending Outbox</div>
                      <div className="mt-1 text-xl font-extrabold text-amber-700">
                        {analytics.blockchain_verification_stats?.pending ?? 0}
                      </div>
                    </div>
                    <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 dark:border-rose-900 dark:bg-rose-950/30">
                      <div className="text-slate-500">Failed Queue</div>
                      <div className="mt-1 text-xl font-extrabold text-rose-700">
                        {analytics.blockchain_verification_stats?.failed ?? 0}
                      </div>
                    </div>
                  </div>
                  <div className="mt-4">
                    <h4 className="mb-2 text-xs font-bold uppercase text-slate-500">Geographic Heatmap</h4>
                    <ComplaintsGeoMap complaints={analytics.geo_heatmap || []} height="185px" mode="heatmap" />
                  </div>
                </div>
              </div>

              {/* Officer Performance Metrics */}
              <div className="card p-5">
                <h3 className="mb-3 text-sm font-bold text-[#173B60] dark:text-white">
                  Officer Performance Metrics
                </h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700">
                      <tr>
                        <th className="py-2 pr-3">Officer</th>
                        <th className="py-2 pr-3">Department</th>
                        <th className="py-2 pr-3">Assigned</th>
                        <th className="py-2 pr-3">Resolved</th>
                        <th className="py-2 pr-3">Overdue</th>
                        <th className="py-2">Avg Resolution</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {(analytics.officer_performance || []).map((off) => (
                        <tr key={off.officer_id}>
                          <td className="py-2 pr-3 font-semibold">{off.officer_name}</td>
                          <td className="py-2 pr-3">{off.department_name}</td>
                          <td className="py-2 pr-3 font-mono">{off.assigned_count}</td>
                          <td className="py-2 pr-3 font-mono text-[#13834B]">{off.resolved_count}</td>
                          <td className="py-2 pr-3 font-mono text-rose-600">{off.overdue_count}</td>
                          <td className="py-2 font-mono">{off.avg_resolution_hours != null ? `${off.avg_resolution_hours}h` : "N/A"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {tab === "complaints" && (
            <div className="card space-y-4 p-5">
              <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                <h2 className="flex items-center gap-2 text-sm font-bold uppercase text-slate-600 dark:text-slate-300">
                  <ClipboardList className="h-4 w-4" /> All Grievances &amp; Officer Assignment ({filteredComplaints.length})
                </h2>
                <div className="flex flex-wrap gap-2">
                  <div className="relative">
                    <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
                    <input
                      value={compSearch}
                      onChange={(e) => setCompSearch(e.target.value)}
                      placeholder="Search code, title, dept..."
                      className="input-field !py-1.5 pl-8 text-xs"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => exportComplaintsToCsv(filteredComplaints, "admin-grievance-report")}
                    className="btn-secondary !py-1.5 text-xs"
                  >
                    <Download className="h-3.5 w-3.5 text-[#13834B]" /> Export Report CSV
                  </button>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700 dark:text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Tracking ID</th>
                      <th className="py-2 pr-3">Grievance</th>
                      <th className="py-2 pr-3">Status / Priority</th>
                      <th className="py-2 pr-3">Assign Department &amp; Officer</th>
                      <th className="py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {filteredComplaints.map((c) => {
                      const draft = assignDraft[c.id] || {
                        department_id: c.department_id || "",
                        officer_id: c.assigned_officer_id || "",
                      };
                      return (
                        <tr key={c.id}>
                          <td className="py-2.5 pr-3 font-mono font-bold text-[#173B60] dark:text-[#E98B32]">
                            <Link to={`/complaints/${c.tracking_code}`} className="hover:underline">
                              {c.tracking_code}
                            </Link>
                          </td>
                          <td className="py-2.5 pr-3">
                            <div className="font-semibold">{c.title}</div>
                            <div className="text-[11px] text-slate-500">{c.category} • {c.city}</div>
                          </td>
                          <td className="py-2.5 pr-3 space-y-1">
                            <div><StatusBadge status={c.status} /></div>
                            <div><PriorityBadge priority={c.priority} /></div>
                          </td>
                          <td className="py-2.5 pr-3">
                            {isAdmin ? (
                              <div className="flex flex-wrap gap-1.5">
                                <select
                                  value={draft.department_id}
                                  onChange={(e) =>
                                    setAssignDraft((p) => ({
                                      ...p,
                                      [c.id]: { ...draft, department_id: e.target.value },
                                    }))
                                  }
                                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
                                >
                                  {departments.map((d) => (
                                    <option key={d.id} value={d.id}>{d.code}</option>
                                  ))}
                                </select>
                                <select
                                  value={draft.officer_id}
                                  onChange={(e) =>
                                    setAssignDraft((p) => ({
                                      ...p,
                                      [c.id]: { ...draft, officer_id: e.target.value },
                                    }))
                                  }
                                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
                                >
                                  <option value="">Unassigned</option>
                                  {officersList.map((o) => (
                                    <option key={o.id} value={o.id}>{o.full_name}</option>
                                  ))}
                                </select>
                              </div>
                            ) : (
                              <span>{c.department_name} / {c.assigned_officer_name || "Unassigned"}</span>
                            )}
                          </td>
                          <td className="py-2.5 text-right">
                            {isAdmin && (
                              <button
                                type="button"
                                onClick={() => handleAssignComplaint(c)}
                                className="btn-primary !px-2.5 !py-1 text-xs"
                              >
                                Assign
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === "departments" && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="card p-5 lg:col-span-2">
                <h2 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase text-slate-600 dark:text-slate-300">
                  <Building2 className="h-4 w-4" /> Municipal Departments
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      <tr>
                        <th className="py-2 pr-3">Code</th>
                        <th className="py-2 pr-3">Department Name</th>
                        <th className="py-2 pr-3">Default SLA</th>
                        <th className="py-2">Contact</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {departments.map((d) => (
                        <tr key={d.id}>
                          <td className="py-2.5 pr-3 font-mono font-bold text-[#173B60] dark:text-[#E98B32]">{d.code}</td>
                          <td className="py-2.5 pr-3 font-semibold">{d.name}</td>
                          <td className="py-2.5 pr-3">{d.default_sla_hours}h</td>
                          <td className="py-2.5 text-slate-500 dark:text-slate-400">{d.contact_email || "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {isAdmin && (
                <div className="card p-5">
                  <h3 className="mb-3 text-sm font-bold text-[#173B60] dark:text-white">Add Department</h3>
                  <form onSubmit={handleCreateDept} className="space-y-3">
                    <input
                      required
                      placeholder="Code (e.g. DEPT-FIRE)"
                      value={newDept.code}
                      onChange={(e) => setNewDept((p) => ({ ...p, code: e.target.value }))}
                      className="input-field"
                    />
                    <input
                      required
                      placeholder="Department Name"
                      value={newDept.name}
                      onChange={(e) => setNewDept((p) => ({ ...p, name: e.target.value }))}
                      className="input-field"
                    />
                    <input
                      type="number"
                      min={6}
                      required
                      value={newDept.default_sla_hours}
                      onChange={(e) => setNewDept((p) => ({ ...p, default_sla_hours: Number(e.target.value) }))}
                      className="input-field"
                    />
                    <textarea
                      rows={2}
                      placeholder="Description"
                      value={newDept.description}
                      onChange={(e) => setNewDept((p) => ({ ...p, description: e.target.value }))}
                      className="input-field"
                    />
                    <button type="submit" className="btn-primary w-full text-xs">
                      Create Department
                    </button>
                  </form>
                </div>
              )}
            </div>
          )}

          {tab === "categories" && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="card p-5 lg:col-span-2">
                <h2 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase text-slate-600 dark:text-slate-300">
                  <Tag className="h-4 w-4" /> Complaint Categories ({categories.length})
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      <tr>
                        <th className="py-2 pr-3">Category</th>
                        <th className="py-2 pr-3">Default Department</th>
                        <th className="py-2 pr-3">SLA</th>
                        <th className="py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {categories.map((cat) => (
                        <tr key={cat.id}>
                          <td className="py-2.5 pr-3 font-semibold">{cat.name}</td>
                          <td className="py-2.5 pr-3">{cat.default_department_name || "—"}</td>
                          <td className="py-2.5 pr-3">{cat.default_sla_hours}h</td>
                          <td className="py-2.5">
                            {isAdmin ? (
                              <button
                                type="button"
                                onClick={async () => {
                                  await adminAPI.toggleCategory(cat.id, { is_active: !cat.is_active });
                                  await loadAll();
                                }}
                                className={`rounded px-2 py-0.5 font-semibold ${
                                  cat.is_active ? "bg-emerald-50 text-[#13834B]" : "bg-rose-50 text-rose-700"
                                }`}
                              >
                                {cat.is_active ? "Active" : "Inactive"}
                              </button>
                            ) : (
                              <span>{cat.is_active ? "Active" : "Inactive"}</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {isAdmin && (
                <div className="card p-5">
                  <h3 className="mb-3 text-sm font-bold text-[#173B60] dark:text-white">Add Category</h3>
                  <form onSubmit={handleCreateCategory} className="space-y-3">
                    <input
                      required
                      placeholder="Category Name"
                      value={newCat.name}
                      onChange={(e) => setNewCat((p) => ({ ...p, name: e.target.value }))}
                      className="input-field"
                    />
                    <select
                      value={newCat.default_department_id}
                      onChange={(e) => setNewCat((p) => ({ ...p, default_department_id: e.target.value }))}
                      className="input-field"
                    >
                      <option value="">Select Default Department</option>
                      {departments.map((d) => (
                        <option key={d.id} value={d.id}>{d.name}</option>
                      ))}
                    </select>
                    <input
                      type="number"
                      min={6}
                      value={newCat.default_sla_hours}
                      onChange={(e) => setNewCat((p) => ({ ...p, default_sla_hours: Number(e.target.value) }))}
                      className="input-field"
                    />
                    <button type="submit" className="btn-primary w-full text-xs">
                      Create Category
                    </button>
                  </form>
                </div>
              )}
            </div>
          )}

          {tab === "users" && (
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
              <div className="card space-y-4 p-5 lg:col-span-2">
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                  <h2 className="flex items-center gap-2 text-sm font-bold uppercase text-slate-600 dark:text-slate-300">
                    <Users className="h-4 w-4" /> Citizens, Officers &amp; Admins ({filteredUsers.length})
                  </h2>
                  <div className="flex flex-wrap gap-2">
                    <select
                      value={userRoleFilter}
                      onChange={(e) => setUserRoleFilter(e.target.value)}
                      className="input-field !w-auto !py-1.5 text-xs"
                    >
                      <option value="">All Roles</option>
                      <option value="citizen">Citizens</option>
                      <option value="officer">Officers</option>
                      <option value="auditor">Auditors</option>
                      <option value="admin">Admins</option>
                    </select>
                    <div className="relative">
                      <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
                      <input
                        value={userSearch}
                        onChange={(e) => setUserSearch(e.target.value)}
                        placeholder="Filter users..."
                        className="input-field !py-1.5 pl-8 text-xs"
                      />
                    </div>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      <tr>
                        <th className="py-2 pr-3">Name</th>
                        <th className="py-2 pr-3">Email</th>
                        <th className="py-2 pr-3">Role</th>
                        <th className="py-2 pr-3">Department</th>
                        <th className="py-2">Active</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {filteredUsers.map((u) => (
                        <tr key={u.id}>
                          <td className="py-2.5 pr-3 font-semibold">{u.full_name}</td>
                          <td className="py-2.5 pr-3 text-slate-500 dark:text-slate-400">{u.email}</td>
                          <td className="py-2.5 pr-3">
                            {isAdmin ? (
                              <select
                                value={u.role}
                                onChange={(e) => {
                                  const nextRole = e.target.value;
                                  setConfirmState({
                                    open: true,
                                    title: "Confirm Role Change",
                                    message: `Change role for ${u.email} from '${u.role}' to '${nextRole}'?`,
                                    confirmLabel: "Update Role",
                                    onConfirm: () => executeUserChange(u, { role: nextRole }),
                                  });
                                }}
                                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
                              >
                                <option value="citizen">citizen</option>
                                <option value="officer">officer</option>
                                <option value="auditor">auditor</option>
                                <option value="admin">admin</option>
                              </select>
                            ) : (
                              <span className="font-semibold uppercase">{u.role}</span>
                            )}
                          </td>
                          <td className="py-2.5 pr-3">
                            {isAdmin ? (
                              <select
                                value={u.department_id || ""}
                                onChange={(e) =>
                                  executeUserChange(u, {
                                    department_id: e.target.value ? Number(e.target.value) : null,
                                  })
                                }
                                className="rounded border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
                              >
                                <option value="">None</option>
                                {departments.map((d) => (
                                  <option key={d.id} value={d.id}>{d.name}</option>
                                ))}
                              </select>
                            ) : (
                              u.department_name || "—"
                            )}
                          </td>
                          <td className="py-2.5">
                            {isAdmin ? (
                              <button
                                type="button"
                                onClick={() =>
                                  setConfirmState({
                                    open: true,
                                    title: u.is_active ? "Deactivate User Account" : "Activate User Account",
                                    message: `${u.is_active ? "Disable" : "Enable"} login access for ${u.email}?`,
                                    confirmLabel: u.is_active ? "Deactivate" : "Activate",
                                    variant: u.is_active ? "danger" : "primary",
                                    onConfirm: () => executeUserChange(u, { is_active: !u.is_active }),
                                  })
                                }
                                className={`rounded px-2 py-1 font-semibold ${
                                  u.is_active
                                    ? "bg-emerald-50 text-[#13834B] dark:bg-emerald-900/30 dark:text-emerald-300"
                                    : "bg-rose-50 text-rose-700 dark:bg-rose-900/30 dark:text-rose-300"
                                }`}
                              >
                                {u.is_active ? "Active" : "Disabled"}
                              </button>
                            ) : u.is_active ? (
                              "Active"
                            ) : (
                              "Disabled"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {isAdmin && (
                <div className="card p-5">
                  <h3 className="mb-3 text-sm font-bold text-[#173B60] dark:text-white">
                    Create Officer / Admin Account
                  </h3>
                  <form onSubmit={handleCreateUser} className="space-y-3 text-xs">
                    <input
                      required
                      placeholder="Full Name"
                      value={newUser.full_name}
                      onChange={(e) => setNewUser((p) => ({ ...p, full_name: e.target.value }))}
                      className="input-field"
                    />
                    <input
                      required
                      type="email"
                      placeholder="Official Email"
                      value={newUser.email}
                      onChange={(e) => setNewUser((p) => ({ ...p, email: e.target.value }))}
                      className="input-field"
                    />
                    <input
                      required
                      minLength={8}
                      type="password"
                      placeholder="Initial Password (min 8 chars)"
                      value={newUser.password}
                      onChange={(e) => setNewUser((p) => ({ ...p, password: e.target.value }))}
                      className="input-field"
                    />
                    <select
                      value={newUser.role}
                      onChange={(e) => setNewUser((p) => ({ ...p, role: e.target.value }))}
                      className="input-field"
                    >
                      <option value="officer">Department Officer</option>
                      <option value="admin">Super Admin</option>
                      <option value="auditor">Auditor</option>
                      <option value="citizen">Citizen</option>
                    </select>
                    <select
                      value={newUser.department_id}
                      onChange={(e) => setNewUser((p) => ({ ...p, department_id: e.target.value }))}
                      className="input-field"
                    >
                      <option value="">Select Department (for Officers)</option>
                      {departments.map((d) => (
                        <option key={d.id} value={d.id}>{d.name}</option>
                      ))}
                    </select>
                    <input
                      placeholder="City"
                      value={newUser.city}
                      onChange={(e) => setNewUser((p) => ({ ...p, city: e.target.value }))}
                      className="input-field"
                    />
                    <button type="submit" className="btn-primary w-full text-xs">
                      Create Account
                    </button>
                  </form>
                </div>
              )}
            </div>
          )}

          {tab === "ai" && aiMetrics && (
            <div className="space-y-6">
              <div className="card space-y-5 p-6">
                <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                  <div className="flex items-center gap-3">
                    <BrainCircuit className="h-7 w-7 text-[#173B60] dark:text-[#E98B32]" />
                    <div>
                      <h2 className="text-lg font-bold text-[#173B60] dark:text-white">
                        NLP Grievance Classifier &amp; AI Civic Intelligence
                      </h2>
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        Model Version: {aiMetrics.model_version} • Active Mode: {aiMetrics.provider_status?.active_mode}
                      </p>
                    </div>
                  </div>
                  {isAdmin && (
                    <button
                      type="button"
                      onClick={() =>
                        setConfirmState({
                          open: true,
                          title: "Retrain AI/ML Classification Model",
                          message:
                            "Retraining incorporates verified database complaints into the TF-IDF + Calibrated LinearSVC bundle and writes updated cross-validation metrics.",
                          confirmLabel: "Retrain Model",
                          onConfirm: executeRetrainAI,
                        })
                      }
                      disabled={busy}
                      className="btn-primary text-xs"
                    >
                      <RefreshCw className="h-4 w-4" /> Retrain Model From Verified Records
                    </button>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
                  <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
                    <div className="text-xs text-slate-500 dark:text-slate-400">5-Fold CV Accuracy</div>
                    <div className="mt-1 text-2xl font-extrabold text-[#13834B] dark:text-emerald-400">
                      {(aiMetrics.category_cv_accuracy * 100).toFixed(1)}%
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
                    <div className="text-xs text-slate-500 dark:text-slate-400">Macro F1 Score</div>
                    <div className="mt-1 text-2xl font-extrabold text-[#173B60] dark:text-[#E98B32]">
                      {(aiMetrics.category_cv_macro_f1 * 100).toFixed(1)}%
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
                    <div className="text-xs text-slate-500 dark:text-slate-400">Training Samples</div>
                    <div className="mt-1 text-2xl font-extrabold">{aiMetrics.training_samples}</div>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
                    <div className="text-xs text-slate-500 dark:text-slate-400">TF-IDF Vocabulary</div>
                    <div className="mt-1 text-2xl font-extrabold">{aiMetrics.vocabulary_size}</div>
                  </div>
                  <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
                    <div className="text-xs text-slate-500 dark:text-slate-400">Avg Resolution Time</div>
                    <div className="mt-1 text-2xl font-extrabold text-sky-700 dark:text-sky-300">
                      {analytics?.kpis?.avg_resolution_hours ?? 0}h
                    </div>
                  </div>
                </div>
              </div>

              {analytics && (
                <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                  <div className="card p-5">
                    <h3 className="mb-3 text-sm font-bold text-[#173B60] dark:text-white">
                      Common Complaint Categories
                    </h3>
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={analytics.by_category || []}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.25} />
                          <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                          <Tooltip />
                          <Bar dataKey="count" name="Grievances" fill="#E98B32" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  <div className="card p-5">
                    <h3 className="mb-3 text-sm font-bold text-[#173B60] dark:text-white">
                      14-Day Complaint Volume Trend
                    </h3>
                    <div className="h-64">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={analytics.daily_trend || []}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.25} />
                          <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                          <Tooltip />
                          <Area type="monotone" dataKey="submitted" name="Submitted" stroke="#173B60" fill="#173B60" fillOpacity={0.2} />
                          <Area type="monotone" dataKey="resolved" name="Resolved" stroke="#13834B" fill="#13834B" fillOpacity={0.2} />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  </div>

                  <div className="card p-5">
                    <h3 className="mb-3 text-sm font-bold text-[#173B60] dark:text-white">
                      Areas With Repeated Issues
                    </h3>
                    <div className="space-y-2 text-xs">
                      {(analytics.repeated_areas || []).map((area, idx) => (
                        <div key={idx} className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 dark:border-slate-800">
                          <span className="font-semibold">{area.area_label || area.city}</span>
                          <span className="rounded-full bg-amber-100 px-2.5 py-0.5 font-bold text-amber-800">
                            {area.count} reports
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="card p-5">
                    <h3 className="mb-3 text-sm font-bold text-[#173B60] dark:text-white">
                      Most Reported Civic Issues (By Citizen Support)
                    </h3>
                    <div className="space-y-2 text-xs">
                      {(analytics.most_reported_issues || []).map((issue) => (
                        <Link
                          key={issue.tracking_code}
                          to={`/complaints/${issue.tracking_code}`}
                          className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800"
                        >
                          <div className="min-w-0 pr-3">
                            <div className="truncate font-semibold text-[#173B60] dark:text-white">{issue.title}</div>
                            <div className="text-[11px] text-slate-500">
                              {issue.tracking_code} • {issue.category}
                            </div>
                          </div>
                          <span className="shrink-0 rounded-full bg-emerald-50 px-2.5 py-0.5 font-bold text-[#13834B]">
                            {issue.upvote_count} upvotes
                          </span>
                        </Link>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {tab === "blockchain" && (
            <div className="space-y-5">
              <div className="card p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-bold uppercase text-slate-600 dark:text-slate-300">
                      Blockchain Transaction Outbox ({outboxList.length})
                    </h2>
                    <p className="text-xs text-slate-500">
                      Pending/Failed Queue Count: <strong>{outboxList.filter((o) => o.status !== "CONFIRMED").length}</strong>
                    </p>
                  </div>
                  {isAdmin && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={async () => {
                        setBusy(true);
                        setError("");
                        setNotice("");
                        try {
                          const res = await blockchainAPI.retryAllOutbox();
                          setNotice(`Outbox retry processed ${res.data.attempted ?? res.data.results?.length ?? 0} item(s).`);
                          await loadAll();
                        } catch (err) {
                          setError(err.response?.data?.error || "Outbox retry failed.");
                        } finally {
                          setBusy(false);
                        }
                      }}
                      className="btn-primary text-xs"
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Retry All Pending / Failed
                    </button>
                  )}
                </div>
                {outboxList.length > 0 && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700">
                        <tr>
                          <th className="py-2 pr-3">Tracking</th>
                          <th className="py-2 pr-3">Operation</th>
                          <th className="py-2 pr-3">Status</th>
                          <th className="py-2 pr-3">Retries</th>
                          <th className="py-2">Last Error</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {outboxList.slice(0, 10).map((ob) => (
                          <tr key={ob.id}>
                            <td className="py-2 pr-3 font-mono font-bold text-[#173B60] dark:text-[#E98B32]">
                              {ob.tracking_code}
                            </td>
                            <td className="py-2 pr-3">{ob.operation_type || ob.operation}</td>
                            <td className="py-2 pr-3 font-bold">{ob.status}</td>
                            <td className="py-2 pr-3 font-mono">{ob.attempts ?? ob.retry_count ?? 0}</td>
                            <td className="max-w-xs truncate py-2 text-slate-500">{ob.last_error || "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="card p-5">
                <h2 className="mb-4 text-sm font-bold uppercase text-slate-600 dark:text-slate-300">
                  Anchored Blockchain Transactions ({txHistory.length})
                </h2>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700">
                      <tr>
                        <th className="py-2 pr-3">Tracking Code</th>
                        <th className="py-2 pr-3">Operation</th>
                        <th className="py-2 pr-3">Network</th>
                        <th className="py-2 pr-3">Block</th>
                        <th className="py-2 pr-3">Gas</th>
                        <th className="py-2">Transaction Hash</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {txHistory.map((tx) => (
                        <tr key={tx.id}>
                          <td className="py-2 pr-3 font-mono font-bold text-[#173B60] dark:text-[#E98B32]">
                            <Link to={`/complaints/${tx.tracking_code}`} className="hover:underline">
                              {tx.tracking_code}
                            </Link>
                          </td>
                          <td className="py-2 pr-3 font-semibold">{tx.tx_type}</td>
                          <td className="py-2 pr-3">{tx.network_name || `Chain #${tx.chain_id}`}</td>
                          <td className="py-2 pr-3 font-mono">#{tx.block_number}</td>
                          <td className="py-2 pr-3 font-mono">{tx.gas_used.toLocaleString()}</td>
                          <td className="py-2 font-mono">
                            {tx.tx_hash}
                            {tx.explorer_url && (
                              <a
                                href={tx.explorer_url}
                                target="_blank"
                                rel="noreferrer"
                                className="ml-2 text-blue-700 underline"
                              >
                                Etherscan
                              </a>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {tab === "audit" && (
            <div className="card space-y-4 p-5">
              <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                <h2 className="flex items-center gap-2 text-sm font-bold uppercase text-slate-600 dark:text-slate-300">
                  <Shield className="h-4 w-4" /> Security &amp; Governance Activity Log ({filteredLogs.length})
                </h2>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
                  <input
                    value={auditSearch}
                    onChange={(e) => setAuditSearch(e.target.value)}
                    placeholder="Filter action or actor..."
                    className="input-field !py-1.5 pl-8 text-xs"
                  />
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700 dark:text-slate-400">
                    <tr>
                      <th className="py-2 pr-3">Timestamp</th>
                      <th className="py-2 pr-3">Actor</th>
                      <th className="py-2 pr-3">Action</th>
                      <th className="py-2 pr-3">Resource</th>
                      <th className="py-2">IP</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {filteredLogs.map((l) => (
                      <tr key={l.id}>
                        <td className="py-2 pr-3 font-mono text-slate-500 dark:text-slate-400">
                          {new Date(l.created_at + "Z").toLocaleString()}
                        </td>
                        <td className="py-2 pr-3 font-semibold">{l.actor_name} ({l.actor_role})</td>
                        <td className="py-2 pr-3 font-mono font-semibold text-[#173B60] dark:text-[#E98B32]">{l.action}</td>
                        <td className="py-2 pr-3 font-mono">{l.resource_type}:{l.resource_id || "—"}</td>
                        <td className="py-2 font-mono text-slate-500 dark:text-slate-400">{l.ip_address || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {tab === "settings" && (
            <div className="space-y-6">
              <div className="card p-6">
                <h2 className="mb-4 flex items-center gap-2 text-base font-bold text-[#173B60] dark:text-white">
                  <Settings className="h-5 w-5" /> Escalation Deadlines &amp; Platform Settings
                </h2>
                <form onSubmit={handleSaveSettings} className="space-y-4">
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    {settingsList.map((s) => (
                      <div key={s.key} className="rounded-lg border border-slate-200 p-3.5 dark:border-slate-700">
                        <label className="block font-mono text-xs font-bold text-[#173B60] dark:text-[#E98B32]">
                          {s.key}
                        </label>
                        <p className="mb-2 text-[11px] text-slate-500">{s.description}</p>
                        <input
                          disabled={!isAdmin}
                          value={settingsDraft[s.key] ?? ""}
                          onChange={(e) =>
                            setSettingsDraft((prev) => ({ ...prev, [s.key]: e.target.value }))
                          }
                          className="input-field !py-1.5 text-xs"
                        />
                      </div>
                    ))}
                  </div>
                  {isAdmin && (
                    <button type="submit" className="btn-primary text-xs">
                      Save Platform Settings
                    </button>
                  )}
                </form>
              </div>

              <div className="card p-6">
                <h2 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase text-slate-600 dark:text-slate-300">
                  <AlertTriangle className="h-4 w-4 text-rose-600" /> SLA Escalation History ({escalations.length})
                </h2>
                {escalations.length === 0 ? (
                  <p className="text-xs text-slate-500">No escalation events recorded yet.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700">
                        <tr>
                          <th className="py-2 pr-3">Tracking</th>
                          <th className="py-2 pr-3">Level</th>
                          <th className="py-2 pr-3">Trigger</th>
                          <th className="py-2 pr-3">Reason</th>
                          <th className="py-2">Timestamp</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {escalations.map((esc) => (
                          <tr key={esc.id}>
                            <td className="py-2 pr-3 font-mono font-bold text-[#173B60] dark:text-[#E98B32]">
                              <Link to={`/complaints/${esc.tracking_code}`} className="hover:underline">
                                {esc.tracking_code}
                              </Link>
                            </td>
                            <td className="py-2 pr-3 font-bold text-rose-600">Level {esc.level}</td>
                            <td className="py-2 pr-3 font-mono">{esc.triggered_by}</td>
                            <td className="py-2 pr-3">{esc.reason}</td>
                            <td className="py-2 text-slate-500">
                              {esc.created_at ? new Date(esc.created_at + "Z").toLocaleString() : "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}

          {tab === "integrations" && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {integrations.map((item) => (
                <div key={item.id} className="card space-y-2.5 p-5">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 font-bold text-[#173B60] dark:text-white">
                      <Database className="h-4 w-4" />
                      <span>{item.name}</span>
                    </div>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        item.configured
                          ? "bg-emerald-50 text-[#13834B] dark:bg-emerald-900/30 dark:text-emerald-300"
                          : "bg-amber-50 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300"
                      }`}
                    >
                      {item.configured ? (
                        <>
                          <CheckCircle2 className="h-3.5 w-3.5" /> Connected
                        </>
                      ) : (
                        "Setup Required"
                      )}
                    </span>
                  </div>
                  <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">{item.message}</p>
                  <div className="text-[11px] text-slate-500 dark:text-slate-400">
                    Active Mode: <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono dark:bg-slate-800">{item.active_mode}</code>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
