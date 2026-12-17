import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileText,
  MapPin,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Star,
  ThumbsUp,
} from "lucide-react";
import { complaintsAPI, v1PublicAPI } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { HashPill, PriorityBadge, SLABadge, StatusBadge } from "../components/Badges";
import { ComplaintsGeoMap } from "../components/ComplaintMap";
import ConfirmDialog from "../components/ConfirmDialog";
import { CardsSkeleton } from "../components/Skeletons";

const statusUpdateSchema = z.object({
  status: z.enum([
    "under_review",
    "verified",
    "assigned",
    "in_progress",
    "resolved",
    "citizen_confirmation",
    "closed",
    "rejected",
    "reopened",
    "escalated",
  ]),
  remarks: z.string().min(5, "Official remarks must be at least 5 characters.").max(2000),
});

export default function ComplaintDetail() {
  const { trackingCode } = useParams();
  const { user } = useAuth();
  const [complaint, setComplaint] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [actionMsg, setActionMsg] = useState("");
  const [verification, setVerification] = useState(null);
  const [verifying, setVerifying] = useState(false);

  const [beforeFile, setBeforeFile] = useState(null);
  const [afterFile, setAfterFile] = useState(null);
  const [confirmState, setConfirmState] = useState({ open: false });
  const [busyConfirm, setBusyConfirm] = useState(false);

  // Citizen feedback & reopen states
  const [rating, setRating] = useState(5);
  const [feedbackComment, setFeedbackComment] = useState("");
  const [confirmClose, setConfirmClose] = useState(true);
  const [reopenReason, setReopenReason] = useState("");

  // Officer assignment / escalation states
  const [rejectReason, setRejectReason] = useState("");
  const [escMode, setEscMode] = useState("reassignment");
  const [escReason, setEscReason] = useState("");

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(statusUpdateSchema),
    defaultValues: { status: "verified", remarks: "" },
  });

  const loadComplaint = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await complaintsAPI.get(trackingCode);
      setComplaint(res.data.complaint);
    } catch (err) {
      setError(err.response?.data?.error || "Failed to load complaint details.");
    } finally {
      setLoading(false);
    }
  }, [trackingCode]);

  useEffect(() => {
    loadComplaint();
  }, [loadComplaint]);

  const handleVerifyOnChain = async () => {
    if (!complaint) return;
    setVerifying(true);
    setError("");
    try {
      const res = await complaintsAPI.verify(complaint.id);
      setVerification(res.data);
    } catch (err) {
      setError(err.response?.data?.error || "On-chain verification failed.");
    } finally {
      setVerifying(false);
    }
  };

  const handleUpvote = async () => {
    if (!complaint) return;
    setError("");
    try {
      await complaintsAPI.upvote(complaint.id);
      setActionMsg("Upvote recorded on-chain!");
      await loadComplaint();
      if (verification) {
        const res = await complaintsAPI.verify(complaint.id);
        setVerification(res.data);
      }
    } catch (err) {
      setError(err.response?.data?.error || "Upvote failed.");
    }
  };

  const executeEscalate = async () => {
    if (!complaint) return;
    setBusyConfirm(true);
    setError("");
    try {
      await complaintsAPI.escalate(complaint.id, "Escalated due to SLA breach / supervisor review requested.");
      setActionMsg("Complaint escalated and anchored on-chain.");
      await loadComplaint();
    } catch (err) {
      setError(err.response?.data?.error || "Escalation failed.");
    } finally {
      setBusyConfirm(false);
      setConfirmState({ open: false });
    }
  };

  const executeStatusSubmit = async (values) => {
    if (!complaint) return;
    setBusyConfirm(true);
    setError("");
    setActionMsg("");
    try {
      const fd = new FormData();
      fd.append("status", values.status);
      fd.append("remarks", values.remarks);
      if (beforeFile) fd.append("before_evidence", beforeFile);
      if (afterFile) fd.append("after_evidence", afterFile);
      await complaintsAPI.updateStatus(complaint.id, fd);
      reset({ status: values.status, remarks: "" });
      setBeforeFile(null);
      setAfterFile(null);
      setActionMsg(`Status transitioned to '${values.status.replace(/_/g, " ")}' and anchored on-chain.`);
      await loadComplaint();
    } catch (err) {
      setError(err.response?.data?.error || "Status update failed.");
    } finally {
      setBusyConfirm(false);
      setConfirmState({ open: false });
    }
  };

  const onStatusSubmit = async (values) => {
    if (["resolved", "closed", "rejected", "escalated"].includes(values.status)) {
      setConfirmState({
        open: true,
        title: `Confirm '${values.status.replace(/_/g, " ").toUpperCase()}' Transition`,
        message: `This will permanently anchor '${values.status}' for ${complaint.tracking_code} onto CivicLedger.sol. Proceed?`,
        confirmLabel: `Commit ${values.status}`,
        variant: values.status === "rejected" || values.status === "escalated" ? "danger" : "primary",
        onConfirm: () => executeStatusSubmit(values),
      });
      return;
    }
    await executeStatusSubmit(values);
  };

  const handleFeedbackSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setActionMsg("");
    try {
      await complaintsAPI.feedback(complaint.id, {
        rating: Number(rating),
        comment: feedbackComment,
        confirm_close: confirmClose,
      });
      setActionMsg(confirmClose ? "Feedback saved and complaint closed on-chain." : "Feedback saved.");
      await loadComplaint();
    } catch (err) {
      setError(err.response?.data?.error || "Failed to submit feedback.");
    }
  };

  const handleReopenSubmit = async (e) => {
    e.preventDefault();
    setConfirmState({
      open: true,
      title: "Confirm Reopen Request",
      message: `Reopen complaint ${complaint.tracking_code} on-chain for fresh departmental review?`,
      confirmLabel: "Reopen Complaint",
      variant: "danger",
      onConfirm: async () => {
        setBusyConfirm(true);
        setError("");
        try {
          await complaintsAPI.reopen(complaint.id, reopenReason);
          setReopenReason("");
          setActionMsg("Complaint reopened and anchored on-chain.");
          await loadComplaint();
        } catch (err) {
          setError(err.response?.data?.error || "Reopen failed.");
        } finally {
          setBusyConfirm(false);
          setConfirmState({ open: false });
        }
      },
    });
  };

  const handleAssignmentAction = async (action) => {
    setError("");
    setActionMsg("");
    try {
      await complaintsAPI.respondAssignment(complaint.id, {
        action,
        reason: action === "reject" ? rejectReason : "Accepted for field work.",
      });
      setRejectReason("");
      setActionMsg(action === "accept" ? "Assignment accepted." : "Assignment rejected and returned to Admin.");
      await loadComplaint();
    } catch (err) {
      setError(err.response?.data?.error || `Failed to ${action} assignment.`);
    }
  };

  const handleOfficerEscRequest = async (e) => {
    e.preventDefault();
    setError("");
    setActionMsg("");
    try {
      await complaintsAPI.requestEscalation(complaint.id, { mode: escMode, reason: escReason });
      setEscReason("");
      setActionMsg(`Officer ${escMode} request recorded.`);
      await loadComplaint();
    } catch (err) {
      setError(err.response?.data?.error || "Request failed.");
    }
  };

  if (loading) return <CardsSkeleton count={2} />;
  if (!complaint) {
    return (
      <div className="card p-10 text-center text-sm text-rose-700">
        {error || "Complaint not found."}
      </div>
    );
  }

  const isOwnerCitizen = user && user.role === "citizen" && user.id === complaint.citizen_id;
  const canManage = user && ["officer", "admin"].includes(user.role);
  const canEscalate =
    user &&
    !complaint.escalated &&
    (["admin", "auditor"].includes(user.role) || (isOwnerCitizen && complaint.sla_breached));
  const canGiveFeedback =
    isOwnerCitizen &&
    ["resolved", "citizen_confirmation", "closed"].includes(complaint.status) &&
    !complaint.feedback_rating;
  const canReopen =
    isOwnerCitizen && ["resolved", "citizen_confirmation", "closed", "rejected"].includes(complaint.status);

  return (
    <div className="space-y-6">
      <ConfirmDialog
        open={confirmState.open}
        title={confirmState.title}
        message={confirmState.message}
        confirmLabel={confirmState.confirmLabel}
        variant={confirmState.variant || "primary"}
        busy={busyConfirm}
        onConfirm={confirmState.onConfirm}
        onCancel={() => setConfirmState({ open: false })}
      />

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
          {error}
        </div>
      )}
      {actionMsg && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
          {actionMsg}
        </div>
      )}

      {/* Header Card */}
      <div className="card p-6">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-start">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm font-bold text-[#173B60] dark:text-[#E98B32]">
                {complaint.tracking_code}
              </span>
              <StatusBadge status={complaint.status} />
              <PriorityBadge priority={complaint.priority} />
              <SLABadge deadline={complaint.sla_deadline} status={complaint.status} breached={complaint.sla_breached} />
            </div>
            <h1 className="text-2xl font-extrabold text-[#263445] dark:text-white">{complaint.title}</h1>
            <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">{complaint.description}</p>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1 pt-1 text-xs text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5" /> {complaint.location_address}, {complaint.city}, {complaint.state}
                {complaint.ward_number ? ` (${complaint.ward_number})` : ""}
              </span>
              <span>Category: <strong className="text-[#263445] dark:text-slate-200">{complaint.category}</strong></span>
              <span>Department: <strong className="text-[#263445] dark:text-slate-200">{complaint.department_name}</strong></span>
              <span>
                Officer: <strong className="text-[#263445] dark:text-slate-200">{complaint.assigned_officer_name || "Unassigned"}</strong>
                {complaint.assignment_status ? ` (${complaint.assignment_status})` : ""}
              </span>
            </div>
          </div>

          <div className="flex shrink-0 flex-wrap gap-2">
            <a
              href={complaintsAPI.receiptUrl(complaint.id)}
              target="_blank"
              rel="noreferrer"
              className="btn-secondary text-xs"
            >
              <Download className="h-4 w-4 text-[#13834B]" /> PDF Receipt
            </a>
            {user && (
              <button
                type="button"
                onClick={handleUpvote}
                disabled={complaint.viewer_has_upvoted}
                className="btn-secondary text-xs"
              >
                <ThumbsUp className="h-4 w-4 text-[#173B60] dark:text-[#E98B32]" />
                {complaint.viewer_has_upvoted ? `Supported (${complaint.upvote_count})` : `Support (${complaint.upvote_count})`}
              </button>
            )}
            {canEscalate && (
              <button
                type="button"
                onClick={() =>
                  setConfirmState({
                    open: true,
                    title: "Confirm On-Chain Escalation",
                    message: `Escalate complaint ${complaint.tracking_code} on-chain for supervisor review?`,
                    confirmLabel: "Escalate On-Chain",
                    variant: "danger",
                    onConfirm: executeEscalate,
                  })
                }
                className="btn-secondary border-rose-300 text-xs text-rose-700 hover:bg-rose-50"
              >
                <AlertTriangle className="h-4 w-4" /> Escalate SLA
              </button>
            )}
            <button
              type="button"
              onClick={handleVerifyOnChain}
              disabled={verifying}
              className="btn-primary text-xs"
            >
              <ShieldCheck className="h-4 w-4 text-emerald-300 dark:text-slate-950" />
              {verifying ? "Querying Contract..." : "Verify On-Chain"}
            </button>
          </div>
        </div>

        <div className="mt-4 space-y-2 border-t border-slate-100 pt-4 dark:border-slate-800">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center rounded-md px-2.5 py-1 text-xs font-bold ${
                complaint.blockchain_status === "CONFIRMED"
                  ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300"
                  : complaint.blockchain_status === "FAILED"
                  ? "bg-rose-100 text-rose-800 dark:bg-rose-950/50 dark:text-rose-300"
                  : "bg-amber-100 text-amber-800 dark:bg-amber-950/50 dark:text-amber-300"
              }`}
            >
              Chain: {complaint.blockchain_status || (complaint.on_chain_id ? "CONFIRMED" : "PENDING")}
            </span>
            <HashPill
              label={`SHA-256 (${complaint.hash_schema_version || "clg-hash-v1"})`}
              value={complaint.complaint_hash}
            />
            <HashPill label="Registration Tx" value={complaint.on_chain_tx_hash} />
            {complaint.on_chain_id && (
              <span className="inline-flex items-center rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 font-mono text-xs font-semibold text-[#13834B] dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
                On-Chain Registry ID #{complaint.on_chain_id}
              </span>
            )}
          </div>
          {complaint.blockchain_error && complaint.blockchain_status !== "CONFIRMED" && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
              <strong>Outbox Alert:</strong> {complaint.blockchain_error}
            </div>
          )}
        </div>
      </div>

      {/* On-Chain Verification Result */}
      {verification && (
        <div
          className={`card p-5 ${
            verification.proof.verified && !verification.db_tampered
              ? "border-emerald-300 bg-emerald-50/50 dark:bg-emerald-950/30"
              : "border-rose-300 bg-rose-50/60 dark:bg-rose-950/30"
          }`}
        >
          <div className="flex items-start gap-3">
            {verification.proof.verified && !verification.db_tampered ? (
              <CheckCircle2 className="mt-0.5 h-6 w-6 text-[#13834B]" />
            ) : (
              <ShieldAlert className="mt-0.5 h-6 w-6 text-rose-600" />
            )}
            <div className="flex-1 space-y-2 text-xs">
              <div className="text-sm font-bold">
                {verification.proof.verified && !verification.db_tampered
                  ? "Cryptographic Integrity Verified Against CivicLedger.sol"
                  : "Tampering or Hash Mismatch Detected!"}
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div className="min-w-0">
                  Recomputed DB Hash:{" "}
                  <span className="break-all font-mono">{verification.recomputed_hash}</span>
                </div>
                <div className="min-w-0">
                  Immutable On-Chain Hash:{" "}
                  <span className="break-all font-mono">{verification.proof.on_chain_hash}</span>
                </div>
                <div>On-Chain Status: <strong className="uppercase">{verification.proof.on_chain_status}</strong></div>
                <div>On-Chain Upvotes: <strong>{verification.proof.on_chain_upvotes}</strong> • Chain ID: <strong>{verification.proof.chain_id}</strong></div>
              </div>
              <div className="pt-1">
                <div className="mb-1 font-semibold">
                  Smart Contract Audit Trail ({verification.proof.audit_trail.length} entries):
                </div>
                <div className="space-y-1">
                  {verification.proof.audit_trail.map((entry, idx) => (
                    <div key={idx} className="rounded border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-[11px] dark:border-slate-700 dark:bg-slate-900">
                      [{entry.status.toUpperCase()}] digest={entry.remark_digest} actor={entry.actor.slice(0, 12)}...
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Citizen Feedback & Reopen Controls */}
      {(canGiveFeedback || canReopen || complaint.feedback_rating) && (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          {complaint.feedback_rating ? (
            <div className="card p-5">
              <h3 className="flex items-center gap-2 text-sm font-bold text-[#13834B] dark:text-emerald-400">
                <Star className="h-4 w-4 fill-current" /> Citizen Feedback Recorded ({complaint.feedback_rating}/5)
              </h3>
              <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">
                {complaint.feedback_comment || "No written comment provided."}
              </p>
            </div>
          ) : (
            canGiveFeedback && (
              <div className="card border-emerald-200 p-5">
                <h3 className="text-sm font-bold text-[#173B60] dark:text-white">
                  Citizen Confirmation &amp; Feedback
                </h3>
                <form onSubmit={handleFeedbackSubmit} className="mt-3 space-y-3 text-xs">
                  <div className="flex items-center gap-3">
                    <label className="font-semibold">Rating (1–5):</label>
                    <select
                      value={rating}
                      onChange={(e) => setRating(e.target.value)}
                      className="input-field !w-24 !py-1.5"
                    >
                      {[5, 4, 3, 2, 1].map((n) => (
                        <option key={n} value={n}>{n} ★</option>
                      ))}
                    </select>
                  </div>
                  <textarea
                    rows={2}
                    value={feedbackComment}
                    onChange={(e) => setFeedbackComment(e.target.value)}
                    placeholder="Share your feedback on resolution quality..."
                    className="input-field"
                  />
                  <label className="flex items-center gap-2 font-medium">
                    <input
                      type="checkbox"
                      checked={confirmClose}
                      onChange={(e) => setConfirmClose(e.target.checked)}
                    />
                    Confirm satisfactory resolution &amp; close complaint on-chain
                  </label>
                  <button type="submit" className="btn-green text-xs">
                    Submit Feedback
                  </button>
                </form>
              </div>
            )
          )}

          {canReopen && (
            <div className="card border-amber-200 p-5">
              <h3 className="flex items-center gap-2 text-sm font-bold text-[#173B60] dark:text-white">
                <RotateCcw className="h-4 w-4 text-[#E98B32]" /> Issue Unresolved? Request Reopening
              </h3>
              <form onSubmit={handleReopenSubmit} className="mt-3 space-y-3 text-xs">
                <textarea
                  required
                  minLength={8}
                  rows={2}
                  value={reopenReason}
                  onChange={(e) => setReopenReason(e.target.value)}
                  placeholder="Explain why the issue requires reopening (min 8 chars)..."
                  className="input-field"
                />
                <button type="submit" className="btn-secondary border-amber-400 text-xs text-amber-800 dark:text-amber-300">
                  Request Reopening On-Chain
                </button>
              </form>
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left 2 Columns */}
        <div className="space-y-6 lg:col-span-2">
          <div className="card p-5">
            <h2 className="mb-4 text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
              Chronological Audit Timeline (Immutable History)
            </h2>
            <div className="space-y-4">
              {(complaint.history || []).map((h) => (
                <div key={h.id} className="relative border-l-2 border-slate-200 pl-4 dark:border-slate-700">
                  <div className="absolute -left-[7px] top-1 h-3 w-3 rounded-full bg-[#173B60] dark:bg-[#E98B32]" />
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={h.new_status} />
                    <span className="text-xs font-semibold">{h.actor_name}</span>
                    <span className="text-xs text-slate-400">
                      {new Date(h.created_at + "Z").toLocaleString()}
                    </span>
                  </div>
                  <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{h.remarks}</p>
                  <div className="mt-1.5 flex flex-wrap gap-2">
                    {h.on_chain_tx_hash && <HashPill label={`Block #${h.block_number}`} value={h.on_chain_tx_hash} />}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {(complaint.escalation_history || []).length > 0 && (
            <div className="card border-rose-200 p-5">
              <h2 className="mb-3 flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-rose-700 dark:text-rose-300">
                <AlertTriangle className="h-4 w-4" /> Escalation History ({complaint.escalation_history.length})
              </h2>
              <div className="space-y-2">
                {complaint.escalation_history.map((eh) => (
                  <div
                    key={eh.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-100 bg-rose-50/50 px-3 py-2 text-xs dark:border-rose-900 dark:bg-rose-950/30"
                  >
                    <div>
                      <span className="font-bold text-rose-800 dark:text-rose-200">
                        Level {eh.level}
                      </span>{" "}
                      — {eh.reason}
                      <span className="ml-2 rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                        by {eh.triggered_by}
                      </span>
                    </div>
                    <span className="text-[11px] text-slate-500">
                      {new Date(eh.created_at + "Z").toLocaleString()}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="card p-5">
            <h2 className="mb-3 text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
              Anchored Evidence ({(complaint.evidences || []).length})
            </h2>
            {(complaint.evidences || []).length === 0 ? (
              <p className="text-xs text-slate-500">No files attached to this grievance.</p>
            ) : (
              <div className="space-y-2.5">
                {complaint.evidences.map((ev) => (
                  <div key={ev.id} className="flex flex-col justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:flex-row sm:items-center dark:border-slate-700 dark:bg-slate-800">
                    <div className="space-y-1 text-xs">
                      <div className="flex items-center gap-2 font-semibold">
                        <FileText className="h-4 w-4 text-[#173B60] dark:text-[#E98B32]" />
                        <span>{ev.original_filename}</span>
                        <span className="rounded bg-[#173B60]/10 px-2 py-0.5 text-[10px] font-bold uppercase text-[#173B60] dark:bg-[#E98B32]/20 dark:text-[#E98B32]">
                          {ev.evidence_type}
                        </span>
                      </div>
                      <div className="font-mono text-[11px] text-slate-600 dark:text-slate-300">
                        SHA-256: {ev.sha256_hash}
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400">
                        Storage: {ev.ipfs_cid ? `Pinata IPFS (${ev.ipfs_cid})` : "Local Content-Addressed SHA-256"} • {(ev.file_size_bytes / 1024).toFixed(1)} KB
                      </div>
                    </div>
                    <a
                      href={complaintsAPI.resolveUrl(ev.download_url)}
                      target="_blank"
                      rel="noreferrer"
                      className="btn-secondary !px-3 !py-1.5 text-xs shrink-0"
                    >
                      <Download className="h-3.5 w-3.5" /> View File
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card p-5">
            <h2 className="mb-3 text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
              EVM Blockchain Transactions ({(complaint.blockchain_transactions || []).length})
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700 dark:text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Event Type</th>
                    <th className="py-2 pr-3">Block</th>
                    <th className="py-2 pr-3">Gas Used</th>
                    <th className="py-2">Transaction Hash</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(complaint.blockchain_transactions || []).map((tx) => (
                    <tr key={tx.id}>
                      <td className="py-2 pr-3 font-semibold">{tx.tx_type}</td>
                      <td className="py-2 pr-3 font-mono">#{tx.block_number}</td>
                      <td className="py-2 pr-3 font-mono">{tx.gas_used.toLocaleString()}</td>
                      <td className="py-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <HashPill value={tx.tx_hash} />
                          {tx.explorer_url && (
                            <a
                              href={tx.explorer_url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-[11px] font-semibold text-blue-700 underline dark:text-sky-300"
                            >
                              Sepolia Etherscan
                            </a>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        {/* Right Column */}
        <div className="space-y-6">
          {complaint.is_public && (
            <div className="card p-4 text-xs">
              <h2 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                Public QR Verification
              </h2>
              <div className="flex items-center gap-3">
                <img
                  src={v1PublicAPI.qrUrl(complaint.tracking_code)}
                  alt={`QR code for ${complaint.tracking_code}`}
                  className="h-20 w-20 shrink-0 rounded border border-slate-200 bg-white p-1"
                />
                <div className="space-y-1">
                  <p className="text-slate-600 dark:text-slate-300">
                    Scan to verify status &amp; cryptographic hash publicly without citizen PII.
                  </p>
                  <Link
                    to={`/public/verify/${complaint.tracking_code}`}
                    className="inline-block font-semibold text-blue-700 underline dark:text-sky-300"
                  >
                    Open Public QR Verify →
                  </Link>
                </div>
              </div>
            </div>
          )}

          {typeof complaint.latitude === "number" && typeof complaint.longitude === "number" && (
            <div className="card p-4">
              <h2 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                Geo-Tagged Site Location
              </h2>
              <ComplaintsGeoMap complaints={[complaint]} height="200px" />
            </div>
          )}

          {complaint.ai_prediction && (
            <div className="card p-5 text-xs">
              <h2 className="mb-3 text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                AI Classification &amp; Summary
              </h2>
              <div className="space-y-2.5">
                {complaint.ai_prediction.summary && (
                  <div className="rounded-lg border border-blue-100 bg-blue-50/60 p-2.5 text-slate-700 dark:border-blue-900 dark:bg-blue-950/30 dark:text-slate-200">
                    {complaint.ai_prediction.summary}
                  </div>
                )}
                <div className="flex justify-between">
                  <span className="text-slate-500">Predicted Category</span>
                  <span className="font-semibold">{complaint.ai_prediction.predicted_category}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Model Confidence</span>
                  <span className="font-semibold text-[#173B60] dark:text-[#E98B32]">{Math.round(complaint.ai_prediction.confidence * 100)}%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Prediction Method</span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] dark:bg-slate-800">
                    {complaint.ai_prediction.prediction_method || complaint.ai_prediction.inference_mode}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Urgency Score</span>
                  <span className="font-mono font-semibold">{Math.round(complaint.ai_prediction.urgency_score * 100)} / 100</span>
                </div>
                {(complaint.ai_prediction.priority_explanation || []).length > 0 && (
                  <div className="pt-1">
                    <div className="mb-1 text-slate-500">Priority Rationale</div>
                    <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-slate-600 dark:text-slate-300">
                      {complaint.ai_prediction.priority_explanation.map((reason, idx) => (
                        <li key={idx}>{reason}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="pt-1">
                  <div className="mb-1 text-slate-500">Top Keywords</div>
                  <div className="flex flex-wrap gap-1">
                    {(complaint.ai_prediction.top_keywords || []).map((kw) => (
                      <span key={kw} className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] dark:bg-slate-800">
                        {kw}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {canManage && (
            <div className="space-y-4">
              {/* Officer Assignment Accept/Reject */}
              {complaint.assignment_status !== "accepted" && (
                <div className="card border-amber-200 p-4 text-xs">
                  <h3 className="font-bold text-[#173B60] dark:text-white">
                    Assignment Response ({complaint.assignment_status})
                  </h3>
                  <div className="mt-2.5 space-y-2">
                    <button
                      type="button"
                      onClick={() => handleAssignmentAction("accept")}
                      className="btn-green w-full !py-2 text-xs"
                    >
                      Accept Assignment &amp; Start Work
                    </button>
                    <input
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                      placeholder="Rejection reason (if wrong dept/ward)..."
                      className="input-field !py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => handleAssignmentAction("reject")}
                      className="btn-secondary w-full border-rose-300 !py-1.5 text-xs text-rose-700"
                    >
                      Reject Assignment
                    </button>
                  </div>
                </div>
              )}

              {/* Officer Status Transition & Before/After Photos */}
              <div className="card border-blue-200 p-5">
                <h2 className="mb-1 text-sm font-bold text-[#173B60] dark:text-white">
                  Officer / Admin Action Desk
                </h2>
                <p className="mb-4 text-xs text-slate-500 dark:text-slate-400">
                  Update workflow status, add notes, and upload before/after field photographs.
                </p>

                <form onSubmit={handleSubmit(onStatusSubmit)} className="space-y-3">
                  <div>
                    <label className="mb-1 block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300">
                      New Status
                    </label>
                    <select {...register("status")} className="input-field">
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
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300">
                      Work Progress / Remarks *
                    </label>
                    <textarea
                      rows={3}
                      {...register("remarks")}
                      placeholder="Document inspection findings or resolution work completed..."
                      className="input-field"
                    />
                    {errors.remarks && <p className="mt-1 text-xs text-rose-600">{errors.remarks.message}</p>}
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300">
                      Before Work Photo (Optional)
                    </label>
                    <input
                      type="file"
                      accept=".png,.jpg,.jpeg,.webp,.pdf"
                      onChange={(e) => setBeforeFile(e.target.files?.[0] || null)}
                      className="w-full text-xs text-slate-600 dark:text-slate-300"
                    />
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300">
                      After / Resolution Photo (Optional)
                    </label>
                    <input
                      type="file"
                      accept=".png,.jpg,.jpeg,.webp,.pdf"
                      onChange={(e) => setAfterFile(e.target.files?.[0] || null)}
                      className="w-full text-xs text-slate-600 dark:text-slate-300"
                    />
                  </div>

                  <button type="submit" disabled={isSubmitting} className="btn-primary w-full text-xs">
                    {isSubmitting ? "Anchoring Update On-Chain..." : "Commit Status Update On-Chain"}
                  </button>
                </form>
              </div>

              {/* Officer Request Escalation / Reassignment */}
              <div className="card p-4 text-xs">
                <h3 className="font-bold text-[#173B60] dark:text-white">
                  Request Escalation or Reassignment
                </h3>
                <form onSubmit={handleOfficerEscRequest} className="mt-2.5 space-y-2">
                  <select
                    value={escMode}
                    onChange={(e) => setEscMode(e.target.value)}
                    className="input-field !py-1.5 text-xs"
                  >
                    <option value="reassignment">Request Reassignment to Another Officer/Dept</option>
                    <option value="escalate">Escalate Critical Issue On-Chain</option>
                  </select>
                  <input
                    required
                    minLength={8}
                    value={escReason}
                    onChange={(e) => setEscReason(e.target.value)}
                    placeholder="Reason for escalation/reassignment..."
                    className="input-field !py-1.5 text-xs"
                  />
                  <button type="submit" className="btn-secondary w-full !py-1.5 text-xs">
                    Submit Officer Request
                  </button>
                </form>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
