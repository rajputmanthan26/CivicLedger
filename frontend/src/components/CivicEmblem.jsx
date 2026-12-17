import React from "react";

/**
 * Original CivicLedger Emblem — geometric civic pillar + verification shield + ledger nodes
 * inspired by Indian civic aesthetics without using any official government/Ashoka emblems.
 */
export default function CivicEmblem({ className = "h-10 w-10" }) {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-label="CivicLedger Emblem"
    >
      {/* Outer Navy Shield */}
      <path
        d="M32 4L56 12V30C56 44.5 45.8 55.6 32 60C18.2 55.6 8 44.5 8 30V12L32 4Z"
        fill="#173B60"
        stroke="#E98B32"
        strokeWidth="2.5"
      />
      {/* Inner Civic Pillar & Ledger Lines */}
      <rect x="20" y="18" width="24" height="3.5" rx="1.5" fill="#E98B32" />
      <rect x="23" y="24" width="4" height="16" rx="1.5" fill="#FFFFFF" />
      <rect x="30" y="24" width="4" height="16" rx="1.5" fill="#FFFFFF" />
      <rect x="37" y="24" width="4" height="16" rx="1.5" fill="#FFFFFF" />
      <rect x="19" y="42" width="26" height="4" rx="1.5" fill="#13834B" />
      {/* Blockchain Verification Nodes */}
      <circle cx="32" cy="12" r="2.8" fill="#FFFFFF" />
      <circle cx="21" cy="50" r="2.2" fill="#E98B32" />
      <circle cx="32" cy="52" r="2.2" fill="#FFFFFF" />
      <circle cx="43" cy="50" r="2.2" fill="#13834B" />
    </svg>
  );
}
