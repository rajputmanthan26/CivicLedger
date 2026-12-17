import React from "react";
import { ShieldCheck } from "lucide-react";

export default function PrivacyPolicy() {
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="card space-y-4 p-6 sm:p-8">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#173B60] text-white">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-2xl font-extrabold text-[#173B60] dark:text-white">
              Privacy Policy &amp; Data Retention Notice
            </h1>
            <p className="text-xs text-slate-500">
              CivicLedger — Independent Non-Government Civic Grievance Platform
            </p>
          </div>
        </div>

        <section className="space-y-2 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          <h2 className="font-bold text-[#173B60] dark:text-white">1. Independent Platform Notice</h2>
          <p>
            CivicLedger is an independent civic grievance portal delivering tamper-evident public
            grievance workflows. It is not affiliated with, endorsed by, or integrated with the Government of India
            or any statutory municipal authority.
          </p>

          <h2 className="pt-2 font-bold text-[#173B60] dark:text-white">2. Data Collection &amp; Minimization</h2>
          <ul className="list-disc space-y-1 pl-5 text-xs">
            <li>Account records store name, email, optional phone, ward/city, and bcrypt-hashed passwords.</li>
            <li>Citizens may mask exact street addresses and GPS coordinates via <code>share_exact_location</code>.</li>
            <li>Uploaded photographic/PDF evidence for private grievances is protected behind authenticated owner/staff RBAC authorization checks.</li>
          </ul>

          <h2 className="pt-2 font-bold text-[#173B60] dark:text-white">3. Public Blockchain &amp; QR Privacy Controls</h2>
          <p className="text-xs">
            Public blockchain transactions (<code>CivicLedger.sol</code>) and read-only QR verification pages
            (<code>/public/verify/:code</code>) never store or expose citizen names, phone numbers, emails, raw images,
            or home street addresses. Only an opaque salted SHA-256 citizen reference, canonical record hash
            (<code>clg-hash-v1</code>), status enums, and timestamps are anchored.
          </p>

          <h2 className="pt-2 font-bold text-[#173B60] dark:text-white">4. AI Privacy Controls</h2>
          <p className="text-xs">
            When configured with an external LLM provider, phone numbers, email addresses, and 12-digit ID numbers
            are scrubbed prior to inference, and uploaded images are never transmitted externally. By default,
            CivicLedger executes offline via deterministic local TF-IDF + rules.
          </p>

          <h2 className="pt-2 font-bold text-[#173B60] dark:text-white">5. Retention &amp; Security</h2>
          <p className="text-xs">
            Immutable status histories and audit logs are retained to preserve smart contract verification integrity and accountability.
            Sessions use short-lived JWT access tokens with refresh tokens and database-backed revocation on logout.
          </p>
        </section>
      </div>
    </div>
  );
}
