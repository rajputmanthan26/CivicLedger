import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Blocks,
  CheckCircle2,
  Cpu,
  ExternalLink,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { blockchainAPI } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { readContractDirectly } from "../services/web3Client";
import { HashPill } from "../components/Badges";

export default function BlockchainVerifier() {
  const { user } = useAuth();
  const [trackingCode, setTrackingCode] = useState("CLG-2026-100101");
  const [result, setResult] = useState(null);
  const [directProof, setDirectProof] = useState(null);
  const [status, setStatus] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [outbox, setOutbox] = useState([]);
  const [retryingId, setRetryingId] = useState(null);
  const [outboxMsg, setOutboxMsg] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const canManageOutbox = user && ["admin", "officer", "auditor"].includes(user.role);

  const loadFeed = useCallback(async () => {
    try {
      const calls = [blockchainAPI.status(), blockchainAPI.transactions(20)];
      if (canManageOutbox) {
        calls.push(blockchainAPI.outbox());
      }
      const [sRes, tRes, oRes] = await Promise.all(calls);
      setStatus(sRes.data);
      setTransactions(tRes.data.transactions || []);
      if (oRes) {
        setOutbox(oRes.data.outbox || []);
      }
    } catch {
      // keep existing UI state if node is offline
    }
  }, [canManageOutbox]);

  useEffect(() => {
    loadFeed();
  }, [loadFeed]);

  const handleRetryOne = async (outboxId) => {
    setRetryingId(outboxId);
    setOutboxMsg("");
    setError("");
    try {
      const res = await blockchainAPI.retryOutbox(outboxId);
      setOutboxMsg(`Outbox #${outboxId}: ${res.data.status}${res.data.tx_hash ? ` (tx ${res.data.tx_hash.slice(0, 12)}...)` : ""}`);
      await loadFeed();
    } catch (err) {
      setError(err.response?.data?.error || err.response?.data?.last_error || "Outbox retry failed.");
      await loadFeed();
    } finally {
      setRetryingId(null);
    }
  };

  const handleRetryAll = async () => {
    setRetryingId("all");
    setOutboxMsg("");
    setError("");
    try {
      const res = await blockchainAPI.retryAllOutbox();
      setOutboxMsg(`Retried ${res.data.attempted ?? res.data.results?.length ?? 0} queued item(s).`);
      await loadFeed();
    } catch (err) {
      setError(err.response?.data?.error || "Bulk outbox retry failed.");
    } finally {
      setRetryingId(null);
    }
  };

  const handleVerify = async (e) => {
    e.preventDefault();
    if (!trackingCode.trim()) return;
    setLoading(true);
    setError("");
    setResult(null);
    setDirectProof(null);
    try {
      const res = await blockchainAPI.verifyByCode(trackingCode.trim());
      setResult(res.data);
    } catch (err) {
      setError(err.response?.data?.error || "Verification query failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleDirectEthersVerify = async () => {
    if (!result || !status?.contract_address) return;
    setError("");
    try {
      const dp = await readContractDirectly({
        rpcUrl: status.rpc_url,
        contractAddress: status.contract_address,
        onChainId: result.proof.on_chain_id,
        expectedHash: result.db_complaint_hash,
      });
      setDirectProof(dp);
    } catch (err) {
      setError(`Ethers.js direct RPC read note: ${err.message}`);
    }
  };

  return (
    <div className="space-y-6">
      <div className="card p-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
          <div>
            <h1 className="flex items-center gap-2 text-2xl font-bold text-slate-900">
              <ShieldCheck className="h-6 w-6 text-emerald-600" />
              Independent Blockchain Verification
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              Query the deployed <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs">CivicLedger.sol</code> smart contract directly via Web3.py or Ethers.js to audit complaint hashes and immutable state transitions.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-800">
            <div className="font-semibold text-slate-800 dark:text-slate-100">
              {status?.connected
                ? `${status.network_name || `EVM #${status.chain_id}`} • Block #${status.block_number}`
                : "EVM Node Offline"}
            </div>
            <div className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
              {status?.contract_address || "Contract not deployed"}
            </div>
          </div>
        </div>

        <form onSubmit={handleVerify} className="mt-5 flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={trackingCode}
              onChange={(e) => setTrackingCode(e.target.value)}
              placeholder="Enter Tracking Code (e.g. CLG-2026-100101)"
              className="input-field pl-10 font-mono"
            />
          </div>
          <button type="submit" disabled={loading} className="btn-primary">
            <Blocks className="h-4 w-4" />
            {loading ? "Verifying On-Chain..." : "Verify Against Smart Contract"}
          </button>
        </form>

        {error && (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
            {error}
          </div>
        )}

        {result && (
          <div
            className={`mt-5 rounded-xl border p-5 ${
              result.proof.verified ? "border-emerald-300 bg-emerald-50/50" : "border-rose-300 bg-rose-50/60"
            }`}
          >
            <div className="flex items-start gap-3">
              {result.proof.verified ? (
                <CheckCircle2 className="mt-0.5 h-6 w-6 text-emerald-600" />
              ) : (
                <ShieldAlert className="mt-0.5 h-6 w-6 text-rose-600" />
              )}
              <div className="flex-1 space-y-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-base font-bold text-slate-900">
                    {result.proof.verified
                      ? `Record ${result.tracking_code} Verified Authentic`
                      : `Hash Mismatch for ${result.tracking_code}`}
                  </div>
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      onClick={handleDirectEthersVerify}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      <Cpu className="h-3.5 w-3.5 text-blue-600" /> Cross-Check via Ethers.js
                    </button>
                    <Link
                      to={`/complaints/${result.tracking_code}`}
                      className="font-semibold text-blue-700 hover:underline"
                    >
                      Open Full Dossier →
                    </Link>
                  </div>
                </div>

                {directProof && (
                  <div className="rounded-lg border border-blue-200 bg-blue-50 p-2.5 font-mono text-[11px] text-blue-900">
                    Ethers.js Direct Contract Call: integrityValid={String(directProof.integrityValid)} •
                    totalOnChainComplaints={directProof.totalComplaints} • recordedBy={directProof.recordedBy}
                  </div>
                )}

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  <div>On-Chain ID: <strong>#{result.proof.on_chain_id}</strong></div>
                  <div>Network: <strong>{result.network_name || `EVM #${result.proof.chain_id}`}</strong></div>
                  <div>Chain Status: <strong className="uppercase">{result.blockchain_status}</strong></div>
                  <div>On-Chain Status: <strong className="uppercase">{result.proof.on_chain_status}</strong></div>
                  <div>DB Status: <strong className="uppercase">{result.db_status}</strong></div>
                  <div>
                    Hash Schema: <strong className="font-mono">{result.hash_schema_version || "clg-hash-v1"}</strong> •
                    Upvotes: <strong>{result.proof.on_chain_upvotes}</strong>
                  </div>
                </div>

                {result.explorer_url && (
                  <div>
                    <a
                      href={result.explorer_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-semibold text-blue-700 underline"
                    >
                      <ExternalLink className="h-3.5 w-3.5" /> Inspect Transaction on Sepolia Etherscan
                    </a>
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  <HashPill label="DB Hash" value={result.db_complaint_hash} />
                  <HashPill label="On-Chain Hash" value={result.proof.on_chain_hash} />
                </div>

                <div>
                  <div className="mb-1.5 font-semibold text-slate-700">
                    Immutable On-Chain Audit Trail ({result.proof.audit_trail.length} transitions)
                  </div>
                  <div className="space-y-1">
                    {result.proof.audit_trail.map((item, idx) => (
                      <div key={idx} className="rounded border border-slate-200 bg-white px-3 py-1.5 font-mono text-[11px]">
                        #{idx + 1} [{item.status.toUpperCase()}] • {item.remark_digest} • actor {item.actor}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Authorized Outbox Queue & Retry */}
      {canManageOutbox && (
        <div className="card p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                Blockchain Transaction Outbox ({outbox.length})
              </h2>
              <p className="text-xs text-slate-500">
                Failed or pending on-chain submissions remain safely queued in MySQL/SQLite for authorized retry.
              </p>
            </div>
            {user?.role === "admin" && outbox.some((o) => o.status !== "CONFIRMED") && (
              <button
                type="button"
                onClick={handleRetryAll}
                disabled={retryingId === "all"}
                className="btn-primary !py-1.5 text-xs"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                {retryingId === "all" ? "Retrying Queue..." : "Retry All Pending/Failed"}
              </button>
            )}
          </div>
          {outboxMsg && (
            <div className="mb-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
              {outboxMsg}
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-3">Outbox #</th>
                  <th className="py-2 pr-3">Tracking Code</th>
                  <th className="py-2 pr-3">Operation</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Retries</th>
                  <th className="py-2 pr-3">Last Error</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {outbox.map((ob) => (
                  <tr key={ob.id}>
                    <td className="py-2 pr-3 font-mono">#{ob.id}</td>
                    <td className="py-2 pr-3 font-mono font-bold text-blue-700">{ob.tracking_code}</td>
                    <td className="py-2 pr-3">{ob.operation_type || ob.operation}</td>
                    <td className="py-2 pr-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          ob.status === "CONFIRMED"
                            ? "bg-emerald-100 text-emerald-800"
                            : ob.status === "FAILED"
                            ? "bg-rose-100 text-rose-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {ob.status}
                      </span>
                    </td>
                    <td className="py-2 pr-3 font-mono">{ob.attempts ?? ob.retry_count ?? 0}</td>
                    <td className="max-w-xs truncate py-2 pr-3 text-slate-500">{ob.last_error || "—"}</td>
                    <td className="py-2">
                      {ob.status !== "CONFIRMED" && ["admin", "officer"].includes(user?.role) ? (
                        <button
                          type="button"
                          onClick={() => handleRetryOne(ob.id)}
                          disabled={retryingId === ob.id}
                          className="btn-secondary !px-2.5 !py-1 text-[11px]"
                        >
                          <RefreshCw className="h-3 w-3" />
                          {retryingId === ob.id ? "Retrying..." : "Retry"}
                        </button>
                      ) : (
                        <span className="text-slate-400">Anchored</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Recent Blockchain Transactions */}
      <div className="card p-6">
        <h2 className="mb-4 text-sm font-bold uppercase tracking-wider text-slate-600 dark:text-slate-300">
          Recent Anchored EVM Transactions
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2 pr-3">Tracking Code</th>
                <th className="py-2 pr-3">Operation</th>
                <th className="py-2 pr-3">Network</th>
                <th className="py-2 pr-3">Block</th>
                <th className="py-2 pr-3">Timestamp</th>
                <th className="py-2 pr-3">Gas</th>
                <th className="py-2">Transaction Hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {transactions.map((tx) => (
                <tr key={tx.id}>
                  <td className="py-2.5 pr-3 font-mono font-bold text-blue-700">
                    <Link to={`/complaints/${tx.tracking_code}`} className="hover:underline">
                      {tx.tracking_code}
                    </Link>
                  </td>
                  <td className="py-2.5 pr-3 font-semibold text-slate-800 dark:text-slate-200">{tx.tx_type}</td>
                  <td className="py-2.5 pr-3 text-slate-600 dark:text-slate-300">
                    {tx.network_name || `Chain #${tx.chain_id}`}
                  </td>
                  <td className="py-2.5 pr-3 font-mono">#{tx.block_number}</td>
                  <td className="py-2.5 pr-3 text-slate-500">
                    {tx.created_at ? new Date(tx.created_at + "Z").toLocaleString() : "—"}
                  </td>
                  <td className="py-2.5 pr-3 font-mono">{tx.gas_used.toLocaleString()}</td>
                  <td className="py-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <HashPill value={tx.tx_hash} />
                      {tx.explorer_url && (
                        <a
                          href={tx.explorer_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 font-semibold text-blue-700 underline"
                        >
                          <ExternalLink className="h-3 w-3" /> Etherscan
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
  );
}
