import React, { useState } from "react";
import { Check, Copy, Clock, AlertTriangle } from "lucide-react";

const STATUS_STYLES = {
  submitted: "bg-sky-50 text-[#173B60] border-sky-200 dark:bg-sky-900/30 dark:text-sky-200 dark:border-sky-800",
  under_review: "bg-slate-100 text-slate-800 border-slate-300 dark:bg-slate-800 dark:text-slate-200 dark:border-slate-700",
  verified: "bg-indigo-50 text-indigo-800 border-indigo-200 dark:bg-indigo-900/30 dark:text-indigo-200 dark:border-indigo-800",
  assigned: "bg-violet-50 text-violet-800 border-violet-200 dark:bg-violet-900/30 dark:text-violet-200 dark:border-violet-800",
  in_progress: "bg-amber-50 text-amber-900 border-amber-300 dark:bg-amber-900/30 dark:text-amber-200 dark:border-amber-800",
  resolved: "bg-emerald-50 text-[#13834B] border-emerald-200 dark:bg-emerald-900/30 dark:text-emerald-300 dark:border-emerald-800",
  citizen_confirmation: "bg-teal-50 text-teal-800 border-teal-200 dark:bg-teal-900/30 dark:text-teal-200 dark:border-teal-800",
  closed: "bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800",
  rejected: "bg-slate-100 text-slate-700 border-slate-300 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  reopened: "bg-orange-50 text-orange-800 border-orange-300 dark:bg-orange-900/30 dark:text-orange-200 dark:border-orange-800",
  escalated: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-900/30 dark:text-rose-200 dark:border-rose-800",
};

const PRIORITY_STYLES = {
  low: "bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700",
  medium: "bg-blue-50 text-[#173B60] border-blue-200 dark:bg-blue-900/30 dark:text-blue-200 dark:border-blue-800",
  high: "bg-orange-50 text-orange-800 border-orange-200 dark:bg-orange-900/30 dark:text-orange-200 dark:border-orange-800",
  critical: "bg-red-50 text-red-700 border-red-200 dark:bg-red-900/30 dark:text-red-200 dark:border-red-800",
};

export function StatusBadge({ status }) {
  const cls = STATUS_STYLES[status] || "bg-slate-100 text-slate-700 border-slate-200";
  const label = (status || "unknown").replace(/_/g, " ");
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${cls}`}>
      {label}
    </span>
  );
}

export function PriorityBadge({ priority }) {
  const cls = PRIORITY_STYLES[priority] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide ${cls}`}>
      {priority || "medium"}
    </span>
  );
}

export function HashPill({ label, value }) {
  const [copied, setCopied] = useState(false);
  if (!value) return null;

  const short = value.length > 22 ? `${value.slice(0, 10)}...${value.slice(-8)}` : value;
  const copy = () => {
    navigator.clipboard?.writeText(value);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <button
      type="button"
      onClick={copy}
      title={`Copy ${label || "hash"}: ${value}`}
      className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 font-mono text-xs text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
    >
      {label && <span className="font-sans text-[11px] font-medium text-slate-500 dark:text-slate-400">{label}:</span>}
      <span>{short}</span>
      {copied ? <Check className="h-3 w-3 text-[#13834B]" /> : <Copy className="h-3 w-3 text-slate-400" />}
    </button>
  );
}

export function SLABadge({ deadline, status, breached }) {
  if (!deadline) return null;
  if (["resolved", "citizen_confirmation", "closed", "rejected"].includes(status)) {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-[#13834B] dark:text-emerald-400">
        <Clock className="h-3.5 w-3.5" /> Closed
      </span>
    );
  }
  const dt = new Date(deadline + "Z");
  const diffMs = dt.getTime() - Date.now();
  const hours = Math.round(Math.abs(diffMs) / 3600000);

  if (breached || diffMs < 0) {
    return (
      <span className="inline-flex items-center gap-1 rounded-md bg-rose-50 px-2 py-0.5 text-xs font-semibold text-rose-700 dark:bg-rose-900/30 dark:text-rose-300">
        <AlertTriangle className="h-3.5 w-3.5" /> SLA breached ({hours}h overdue)
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
      <Clock className="h-3.5 w-3.5" /> {hours}h remaining
    </span>
  );
}
