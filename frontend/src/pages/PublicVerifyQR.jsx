import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Blocks,
  CheckCircle2,
  Clock,
  ExternalLink,
  Lock,
  QrCode,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { v1PublicAPI } from "../services/api";
import { HashPill, PriorityBadge, StatusBadge } from "../components/Badges";

export default function PublicVerifyQR() {
  const { trackingCode } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    setError("");
    v1PublicAPI
      .verify(trackingCode)
      .then((res) => setData(res.data))
      .catch((err) => {
        setError(err.response?.data?.error || "Unable to verify grievance record.");
      })
      .finally(() => setLoading(false));
  }, [trackingCode]);

  if (loading) {
    return (
      <div className="mx-auto max-w-3xl py-10">
        <div className="card p-8 text-center text-sm text-slate-500">
          Verifying QR complaint reference against CivicLedger.sol...
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="mx-auto max-w-2xl py-8">
        <div className="card border-rose-200 p-8 text-center">
          <ShieldAlert className="mx-auto mb-3 h-10 w-10 text-rose-600" />
          <h1 className="text-lg font-bold text-slate-900 dark:text-white">
            Public Verification Unavailable
          </h1>
          <p className="mt-2 text-sm text-rose-700 dark:text-rose-300">{error}</p>
          <Link to="/" className="btn-primary mt-5 inline-flex text-xs">
            Return to Public Portal
          </Link>
        </div>
      </div>
    );
  }

  const pub = data.public_status || {};
  const bc = data.blockchain || {};
  const isAuth = data.integrity_status === "VERIFIED_AUTHENTIC";
  const isPending = data.integrity_status === "PENDING_BLOCKCHAIN";

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 font-semibold">
            <Lock className="h-3.5 w-3.5 text-[#173B60] dark:text-[#E98B32]" />
            Read-Only Public QR Verification • Zero Citizen PII Exposed
          </span>
          <span className="font-mono text-[11px] text-slate-500">
            Endpoint: GET /api/v1/public/verify/{data.complaint_reference}
          </span>
        </div>
      </div>

      {/* Integrity Verdict Banner */}
      <div
        className={`card border-l-4 p-6 ${
          isAuth
            ? "border-l-[#13834B] bg-emerald-50/40 dark:bg-emerald-950/20"
            : isPending
            ? "border-l-[#E98B32] bg-amber-50/40 dark:bg-amber-950/20"
            : "border-l-rose-600 bg-rose-50/50 dark:bg-rose-950/20"
        }`}
      >
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3">
            {isAuth ? (
              <CheckCircle2 className="mt-0.5 h-8 w-8 shrink-0 text-[#13834B]" />
            ) : isPending ? (
              <Clock className="mt-0.5 h-8 w-8 shrink-0 text-[#E98B32]" />
            ) : (
              <ShieldAlert className="mt-0.5 h-8 w-8 shrink-0 text-rose-600" />
            )}
            <div>
              <div className="font-mono text-xs font-bold uppercase tracking-wider text-slate-500">
                Complaint Reference: {data.complaint_reference}
              </div>
              <h1 className="text-xl font-extrabold text-[#173B60] dark:text-white">
                {isAuth
                  ? "Cryptographic Integrity Verified"
                  : isPending
                  ? "Blockchain Registration Pending"
                  : `Integrity Alert: ${data.integrity_status}`}
              </h1>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                {isAuth
                  ? "Stored canonical SHA-256 record matches the immutable CivicLedger.sol smart contract record."
                  : isPending
                  ? "Grievance is saved in database and queued for on-chain confirmation via Outbox."
                  : "Stored record hash does not match smart contract or EVM node was unreachable."}
              </p>
            </div>
          </div>

          <div className="shrink-0 rounded-xl border border-slate-200 bg-white p-2 text-center dark:border-slate-700 dark:bg-slate-900">
            <img
              src={v1PublicAPI.qrUrl(data.complaint_reference)}
              alt={`QR code for ${data.complaint_reference}`}
              className="h-24 w-24"
            />
            <div className="mt-1 text-[10px] font-semibold text-slate-500">
              Scan to Verify
            </div>
          </div>
        </div>
      </div>

      {/* Permitted Public Details + Blockchain Proof */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-bold text-[#173B60] dark:text-white">
            <QrCode className="h-4 w-4 text-[#E98B32]" /> Permitted Public Status
          </h2>
          <div className="flex flex-wrap gap-2">
            {pub.status && <StatusBadge status={pub.status} />}
            {pub.priority && <PriorityBadge priority={pub.priority} />}
          </div>
          <div className="text-sm font-bold text-slate-900 dark:text-white">{pub.title}</div>
          <dl className="grid grid-cols-2 gap-2 pt-1 text-slate-600 dark:text-slate-300">
            <div>
              <dt className="text-[11px] text-slate-400">Category</dt>
              <dd className="font-semibold">{pub.category}</dd>
            </div>
            <div>
              <dt className="text-[11px] text-slate-400">Department</dt>
              <dd className="font-semibold">{pub.department_name}</dd>
            </div>
            <div>
              <dt className="text-[11px] text-slate-400">City / Ward</dt>
              <dd className="font-semibold">
                {pub.city}
                {pub.ward_number ? ` (${pub.ward_number})` : ""}
              </dd>
            </div>
            <div>
              <dt className="text-[11px] text-slate-400">SLA Target</dt>
              <dd className="font-semibold">{pub.sla_hours} hours</dd>
            </div>
          </dl>
        </div>

        <div className="card space-y-3 p-5 text-xs">
          <h2 className="flex items-center gap-2 text-sm font-bold text-[#173B60] dark:text-white">
            <Blocks className="h-4 w-4 text-[#13834B]" /> Blockchain Transaction Details
          </h2>
          <dl className="grid grid-cols-2 gap-2 text-slate-600 dark:text-slate-300">
            <div>
              <dt className="text-[11px] text-slate-400">Network</dt>
              <dd className="font-semibold">{bc.network_name || "Pending"}</dd>
            </div>
            <div>
              <dt className="text-[11px] text-slate-400">On-Chain ID</dt>
              <dd className="font-mono font-semibold">{bc.on_chain_id ? `#${bc.on_chain_id}` : "—"}</dd>
            </div>
            <div>
              <dt className="text-[11px] text-slate-400">Block Number</dt>
              <dd className="font-mono font-semibold">{bc.block_number ? `#${bc.block_number}` : "—"}</dd>
            </div>
            <div>
              <dt className="text-[11px] text-slate-400">Hash Schema</dt>
              <dd className="font-mono font-semibold">{data.hash_schema_version}</dd>
            </div>
          </dl>

          <div className="space-y-1.5 pt-1">
            <HashPill label="Tx Hash" value={bc.tx_hash} />
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2 dark:border-slate-700 dark:bg-slate-800">
              <div className="text-[10px] font-semibold uppercase text-slate-400">Stored DB Hash</div>
              <div className="break-all font-mono text-[11px]">{data.stored_hash}</div>
            </div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2 dark:border-slate-700 dark:bg-slate-800">
              <div className="text-[10px] font-semibold uppercase text-slate-400">Recomputed Verification Hash</div>
              <div className="break-all font-mono text-[11px]">{data.recomputed_hash}</div>
            </div>
            {bc.explorer_url && (
              <a
                href={bc.explorer_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 pt-1 font-semibold text-blue-700 underline"
              >
                <ExternalLink className="h-3.5 w-3.5" /> View on Sepolia Etherscan
              </a>
            )}
          </div>
        </div>
      </div>

      {/* Permitted Public Timeline */}
      <div className="card p-5">
        <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-[#173B60] dark:text-white">
          <ShieldCheck className="h-4 w-4 text-[#13834B]" /> Permitted Status Timeline (Read-Only)
        </h2>
        <div className="space-y-3 text-xs">
          {(pub.status_timeline || []).map((step, idx) => (
            <div key={idx} className="border-l-2 border-slate-200 pl-3 dark:border-slate-700">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={step.status} />
                <span className="text-[11px] text-slate-400">
                  {step.timestamp ? new Date(step.timestamp + "Z").toLocaleString() : ""}
                </span>
              </div>
              <p className="mt-1 text-slate-600 dark:text-slate-300">{step.remarks}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
