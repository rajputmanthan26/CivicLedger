export function exportComplaintsToCsv(complaints, filenamePrefix = "civicledger-grievances") {
  if (!complaints || complaints.length === 0) return;

  const headers = [
    "Tracking Code",
    "Title",
    "Category",
    "Department",
    "Priority",
    "Status",
    "City",
    "Ward",
    "Location",
    "Upvotes",
    "SLA Hours",
    "On-Chain ID",
    "Transaction Hash",
    "Created At",
  ];

  const escapeCell = (val) => {
    const str = val === null || val === undefined ? "" : String(val);
    return `"${str.replace(/"/g, '""')}"`;
  };

  const rows = complaints.map((c) => [
    c.tracking_code,
    c.title,
    c.category,
    c.department_name || "",
    c.priority,
    c.status,
    c.city,
    c.ward_number || "",
    c.location_address,
    c.upvote_count,
    c.sla_hours,
    c.on_chain_id || "",
    c.on_chain_tx_hash || "",
    c.created_at || "",
  ]);

  const csvContent =
    [headers, ...rows].map((row) => row.map(escapeCell).join(",")).join("\n");

  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `${filenamePrefix}-${new Date().toISOString().slice(0, 10)}.csv`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
