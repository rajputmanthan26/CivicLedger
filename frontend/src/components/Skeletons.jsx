import React from "react";

export function CardsSkeleton({ count = 4 }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading content">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="card animate-pulse p-5">
          <div className="flex items-center justify-between gap-4">
            <div className="flex-1 space-y-2.5">
              <div className="flex gap-2">
                <div className="h-4 w-28 rounded bg-slate-200 dark:bg-slate-700" />
                <div className="h-4 w-20 rounded-full bg-slate-200 dark:bg-slate-700" />
                <div className="h-4 w-16 rounded-full bg-slate-200 dark:bg-slate-700" />
              </div>
              <div className="h-5 w-3/4 rounded bg-slate-200 dark:bg-slate-700" />
              <div className="h-4 w-full rounded bg-slate-100 dark:bg-slate-800" />
            </div>
            <div className="h-9 w-28 rounded-lg bg-slate-200 dark:bg-slate-700" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 5 }) {
  return (
    <div className="card animate-pulse overflow-hidden p-4" aria-busy="true">
      <div className="mb-3 h-6 w-48 rounded bg-slate-200 dark:bg-slate-700" />
      <div className="space-y-2.5">
        {Array.from({ length: rows }).map((_, idx) => (
          <div key={idx} className="h-10 w-full rounded bg-slate-100 dark:bg-slate-800" />
        ))}
      </div>
    </div>
  );
}
