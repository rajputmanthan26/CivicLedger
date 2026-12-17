import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  BrainCircuit,
  CheckCircle2,
  Clock,
  Download,
  LocateFixed,
  MapPin,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import { aiAPI, complaintsAPI, geoAPI, v1PublicAPI } from "../services/api";
import { HashPill, PriorityBadge } from "../components/Badges";
import { LocationPickerMap } from "../components/ComplaintMap";

const complaintSchema = z.object({
  title: z.string().min(5, "Title must be at least 5 characters.").max(200),
  description: z.string().min(15, "Description must be at least 15 characters.").max(4000),
  category: z.string().optional(),
  department_id: z.string().optional(),
  priority: z.string().optional(),
  location_address: z.string().min(5, "Location address must be at least 5 characters.").max(255),
  ward_number: z.string().max(32).optional(),
  city: z.string().min(2, "City is required.").max(80),
  state: z.string().min(2, "State is required.").max(80),
  pincode: z.string().max(10).optional(),
  latitude: z.union([z.string(), z.number()]).optional(),
  longitude: z.union([z.string(), z.number()]).optional(),
  is_public: z.string().default("true"),
  share_exact_location: z.string().default("true"),
});

export default function SubmitComplaint() {
  const [departments, setDepartments] = useState([]);
  const [categories, setCategories] = useState([]);
  const [files, setFiles] = useState([]);
  const [aiResult, setAiResult] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [geoQuery, setGeoQuery] = useState("");
  const [geoResults, setGeoResults] = useState([]);
  const [geoSearching, setGeoSearching] = useState(false);
  const [geoNote, setGeoNote] = useState("");
  const [serverError, setServerError] = useState("");
  const [receipt, setReceipt] = useState(null);

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(complaintSchema),
    defaultValues: {
      title: "",
      description: "",
      category: "",
      department_id: "",
      priority: "",
      location_address: "",
      ward_number: "",
      city: "Vasai-Virar",
      state: "Maharashtra",
      pincode: "",
      latitude: "",
      longitude: "",
      is_public: "true",
      share_exact_location: "true",
    },
  });

  const watched = watch();

  useEffect(() => {
    complaintsAPI.departments().then((r) => setDepartments(r.data.departments || [])).catch(() => {});
    complaintsAPI.categories().then((r) => setCategories(r.data.categories || [])).catch(() => {});
  }, []);

  const runAIAnalysis = async () => {
    if (`${watched.title || ""} ${watched.description || ""}`.trim().length < 10) {
      setServerError("Enter a title and brief description first for AI analysis.");
      return;
    }
    setServerError("");
    setAnalyzing(true);
    try {
      const res = await aiAPI.analyze({
        title: watched.title,
        description: watched.description,
        location_address: watched.location_address,
        latitude: watched.latitude !== "" ? Number(watched.latitude) : null,
        longitude: watched.longitude !== "" ? Number(watched.longitude) : null,
      });
      setAiResult(res.data);
      if (!watched.category) setValue("category", res.data.predicted_category);
      if (!watched.priority) setValue("priority", res.data.predicted_priority);
    } catch (err) {
      setServerError(err.response?.data?.error || "AI analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  const searchGeoLocation = async () => {
    if (!geoQuery.trim() || geoQuery.trim().length < 3) {
      setGeoNote("Enter at least 3 characters to search OpenStreetMap.");
      return;
    }
    setGeoSearching(true);
    setGeoNote("");
    try {
      const res = await geoAPI.search(geoQuery.trim());
      const rows = res.data.results || [];
      setGeoResults(rows);
      if (res.data.warning) {
        setGeoNote(res.data.warning);
      } else if (rows.length === 0) {
        setGeoNote("No matching locations found; click directly on the map or use GPS.");
      }
    } catch (err) {
      setGeoNote(err.response?.data?.error || "Location lookup temporarily unavailable.");
    } finally {
      setGeoSearching(false);
    }
  };

  const detectLocation = () => {
    if (!navigator.geolocation) {
      setServerError("Browser geolocation is not available.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setValue("latitude", pos.coords.latitude.toFixed(6));
        setValue("longitude", pos.coords.longitude.toFixed(6));
      },
      () => setServerError("Unable to retrieve GPS coordinates; click the map or enter address manually.")
    );
  };

  const onSubmit = async (values) => {
    setServerError("");
    try {
      const fd = new FormData();
      Object.entries(values).forEach(([k, v]) => {
        if (v !== "" && v !== null && v !== undefined) {
          fd.append(k, String(v));
        }
      });
      Array.from(files).slice(0, 3).forEach((file) => {
        fd.append("evidence", file);
      });
      const res = await complaintsAPI.create(fd);
      setReceipt(res.data);
    } catch (err) {
      setServerError(err.response?.data?.error || "Failed to submit grievance.");
    }
  };

  if (receipt) {
    const c = receipt.complaint;
    const confirmed = c.blockchain_status === "CONFIRMED";
    return (
      <motion.div
        initial={{ opacity: 0, scale: 0.98 }}
        animate={{ opacity: 1, scale: 1 }}
        className="mx-auto max-w-2xl py-6"
      >
        <div className={`card p-6 sm:p-8 ${confirmed ? "border-emerald-200" : "border-amber-300"}`}>
          <div className="mb-4 flex items-center gap-3">
            <div
              className={`flex h-12 w-12 items-center justify-center rounded-xl ${
                confirmed ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-700"
              }`}
            >
              {confirmed ? <CheckCircle2 className="h-7 w-7" /> : <Clock className="h-7 w-7" />}
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900 dark:text-white">
                {confirmed ? "Grievance Anchored On-Chain" : "Grievance Saved — Blockchain Anchor Queued"}
              </h1>
              <p className="text-sm text-slate-600 dark:text-slate-300">
                {confirmed
                  ? "Your complaint is stored in the database and confirmed on the CivicLedger smart contract."
                  : "Your complaint is safely stored in the database. Blockchain registration is currently pending or needs Outbox retry."}
              </p>
            </div>
          </div>

          <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm dark:border-slate-700 dark:bg-slate-800/60">
            <div className="flex justify-between">
              <span className="text-slate-500">Tracking Code</span>
              <span className="font-mono font-bold text-blue-700 dark:text-sky-300">{c.tracking_code}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Assigned Department</span>
              <span className="font-semibold text-slate-900 dark:text-white">{c.department_name}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Blockchain Status</span>
              <span
                className={`rounded-full px-2 py-0.5 text-xs font-bold ${
                  confirmed
                    ? "bg-emerald-100 text-emerald-800"
                    : "bg-amber-100 text-amber-800"
                }`}
              >
                {c.blockchain_status || (confirmed ? "CONFIRMED" : "PENDING")}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Smart Contract ID</span>
              <span className="font-mono font-semibold text-emerald-700 dark:text-emerald-300">
                {c.on_chain_id ? `#${c.on_chain_id}` : "Awaiting confirmation"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">SLA Deadline</span>
              <span className="font-medium text-slate-800 dark:text-slate-200">{c.sla_hours} hours</span>
            </div>
            {c.blockchain_error && !confirmed && (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                <strong>Outbox Notice:</strong> {c.blockchain_error} (An administrator/officer can retry from the Blockchain Verifier.)
              </div>
            )}
            {c.ai_prediction?.summary && (
              <div className="rounded-lg border border-blue-100 bg-blue-50/70 p-2.5 text-xs text-slate-700">
                <strong>AI Summary:</strong> {c.ai_prediction.summary}
              </div>
            )}
            <div className="flex flex-wrap gap-2 pt-2">
              <HashPill label="Tx Hash" value={c.on_chain_tx_hash} />
              <HashPill label={`Data Hash (${c.hash_schema_version || "clg-hash-v1"})`} value={c.complaint_hash} />
            </div>

            {c.is_public && (
              <div className="flex items-center justify-between gap-4 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-700 dark:bg-slate-900">
                <div className="text-xs">
                  <div className="font-bold text-[#173B60] dark:text-white">
                    Public QR Code Verification
                  </div>
                  <p className="mt-0.5 text-slate-500">
                    Scan or share to audit status &amp; hash integrity publicly without exposing personal info.
                  </p>
                  <Link
                    to={`/public/verify/${c.tracking_code}`}
                    className="mt-1 inline-block font-semibold text-blue-700 underline dark:text-sky-300"
                  >
                    Open Read-Only QR Verification Page →
                  </Link>
                </div>
                <img
                  src={v1PublicAPI.qrUrl(c.tracking_code)}
                  alt={`QR Verification ${c.tracking_code}`}
                  className="h-20 w-20 shrink-0 rounded border border-slate-200 bg-white p-1"
                />
              </div>
            )}
          </div>

          <div className="mt-6 flex flex-wrap gap-3">
            <Link to={`/complaints/${c.tracking_code}`} className="btn-primary">
              View Dossier &amp; Verify On-Chain
            </Link>
            <a
              href={complaintsAPI.receiptUrl(c.id)}
              target="_blank"
              rel="noreferrer"
              className="btn-green"
            >
              <Download className="h-4 w-4" /> Download PDF Receipt
            </a>
            <button
              type="button"
              onClick={() => {
                setReceipt(null);
                setAiResult(null);
                setFiles([]);
                reset();
              }}
              className="btn-secondary"
            >
              Submit Another Grievance
            </button>
          </div>
        </div>
      </motion.div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <div className="lg:col-span-2">
        <div className="card p-6">
          <h1 className="text-xl font-bold text-slate-900">File a Public Grievance</h1>
          <p className="mt-1 text-sm text-slate-500">
            Provide details, drop a Leaflet map pin, and attach photo/PDF evidence. Our AI engine classifies, summarizes, and anchors its cryptographic hash onto the blockchain.
          </p>

          {serverError && (
            <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
              {serverError}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="mt-5 space-y-4">
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Complaint Title *
              </label>
              <input
                {...register("title")}
                placeholder="e.g. Burst water supply pipeline flooding Station Road"
                className="input-field"
              />
              {errors.title && <p className="mt-1 text-xs text-rose-600">{errors.title.message}</p>}
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between">
                <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Detailed Description *
                </label>
                <button
                  type="button"
                  onClick={runAIAnalysis}
                  disabled={analyzing}
                  className="inline-flex items-center gap-1 rounded-md bg-blue-50 px-2.5 py-1 text-xs font-semibold text-blue-700 hover:bg-blue-100"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {analyzing ? "Analyzing..." : "Run AI Triage & Duplicate Check"}
                </button>
              </div>
              <textarea
                rows={4}
                {...register("description")}
                placeholder="Describe the civic issue, severity, duration, and impact on nearby residents..."
                className="input-field"
              />
              {errors.description && <p className="mt-1 text-xs text-rose-600">{errors.description.message}</p>}
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Complaint Category
                </label>
                <select {...register("category")} className="input-field">
                  <option value="">Let AI Auto-Classify</option>
                  {categories.map((cat) => (
                    <option key={cat.id} value={cat.name}>
                      {cat.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Department (Optional)
                </label>
                <select {...register("department_id")} className="input-field">
                  <option value="">Auto-Route by Category</option>
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Priority Level
                </label>
                <select {...register("priority")} className="input-field">
                  <option value="">Let AI Score Priority</option>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical</option>
                </select>
              </div>
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between">
                <label className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Street / Landmark Location *
                </label>
                <button
                  type="button"
                  onClick={detectLocation}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900"
                >
                  <LocateFixed className="h-3.5 w-3.5" /> Use GPS Coordinates
                </button>
              </div>
              <input
                {...register("location_address")}
                placeholder="e.g. Near Municipal School Gate, 100 Feet Road"
                className="input-field"
              />
              {errors.location_address && (
                <p className="mt-1 text-xs text-rose-600">{errors.location_address.message}</p>
              )}
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="inline-flex items-center gap-1 font-semibold uppercase tracking-wide text-slate-600">
                  <MapPin className="h-3.5 w-3.5 text-blue-600" /> Search or Click Map to Pin Location
                </span>
                {watched.latitude && watched.longitude && (
                  <span className="font-mono text-slate-600">
                    {watched.latitude}, {watched.longitude}
                  </span>
                )}
              </div>

              <div className="mb-2 flex gap-2">
                <input
                  type="text"
                  value={geoQuery}
                  onChange={(e) => setGeoQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      searchGeoLocation();
                    }
                  }}
                  placeholder="Search locality, landmark, or pincode (e.g. Virar West)..."
                  className="input-field !py-1.5 text-xs"
                />
                <button
                  type="button"
                  onClick={searchGeoLocation}
                  disabled={geoSearching}
                  className="btn-secondary whitespace-nowrap !py-1.5 text-xs"
                >
                  <Search className="h-3.5 w-3.5" />
                  {geoSearching ? "Searching..." : "Find"}
                </button>
              </div>
              {geoNote && <p className="mb-2 text-[11px] text-amber-700">{geoNote}</p>}
              {geoResults.length > 0 && (
                <div className="mb-2 max-h-36 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200 bg-white text-xs dark:divide-slate-700 dark:border-slate-700 dark:bg-slate-800">
                  {geoResults.map((item, idx) => (
                    <button
                      key={`${item.latitude}-${item.longitude}-${idx}`}
                      type="button"
                      onClick={() => {
                        setValue("latitude", String(Number(item.latitude).toFixed(6)));
                        setValue("longitude", String(Number(item.longitude).toFixed(6)));
                        if (!watched.location_address) {
                          setValue("location_address", item.display_name.slice(0, 240));
                        }
                        setGeoResults([]);
                        setGeoNote("");
                      }}
                      className="block w-full px-3 py-2 text-left hover:bg-slate-50 dark:hover:bg-slate-700"
                    >
                      <div className="line-clamp-1 font-medium text-slate-800 dark:text-slate-100">
                        {item.display_name}
                      </div>
                      <div className="font-mono text-[10px] text-slate-500">
                        {Number(item.latitude).toFixed(5)}, {Number(item.longitude).toFixed(5)}
                      </div>
                    </button>
                  ))}
                </div>
              )}

              <LocationPickerMap
                latitude={watched.latitude}
                longitude={watched.longitude}
                onSelect={(lat, lng) => {
                  setValue("latitude", String(lat));
                  setValue("longitude", String(lng));
                }}
              />
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  City *
                </label>
                <input {...register("city")} className="input-field" />
                {errors.city && <p className="mt-1 text-xs text-rose-600">{errors.city.message}</p>}
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  Ward
                </label>
                <input {...register("ward_number")} placeholder="Ward-12" className="input-field" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  State
                </label>
                <input {...register("state")} className="input-field" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                  PIN Code
                </label>
                <input {...register("pincode")} placeholder="401202" className="input-field" />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Upload Evidence (Images / PDF — Max 3 files, 10 MB each)
              </label>
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50 p-5 text-center transition hover:border-blue-500">
                <Upload className="mb-2 h-6 w-6 text-slate-400" />
                <span className="text-xs font-medium text-slate-700">
                  {files.length > 0
                    ? `${files.length} file(s) selected: ${Array.from(files).map((f) => f.name).join(", ")}`
                    : "Click to select PNG, JPG, WEBP, or PDF evidence"}
                </span>
                <input
                  type="file"
                  multiple
                  accept=".png,.jpg,.jpeg,.webp,.pdf"
                  onChange={(e) => setFiles(e.target.files)}
                  className="hidden"
                />
              </label>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs dark:border-slate-700 dark:bg-slate-800/50">
                <span className="font-medium text-slate-700 dark:text-slate-200">
                  Publish on Public Transparency Ledger?
                </span>
                <select
                  {...register("is_public")}
                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold dark:border-slate-600 dark:bg-slate-900"
                >
                  <option value="true">Public (Recommended)</option>
                  <option value="false">Private (Citizen &amp; Officers Only)</option>
                </select>
              </div>

              <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs dark:border-slate-700 dark:bg-slate-800/50">
                <div>
                  <div className="inline-flex items-center gap-1 font-medium text-slate-700 dark:text-slate-200">
                    <ShieldCheck className="h-3.5 w-3.5 text-[#13834B]" /> Share Exact Location Publicly?
                  </div>
                  <div className="text-[11px] text-slate-500">
                    If masked, only ward/city and ~1 km grid pin appear publicly; officers see exact coordinates.
                  </div>
                </div>
                <select
                  {...register("share_exact_location")}
                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-semibold dark:border-slate-600 dark:bg-slate-900"
                >
                  <option value="true">Share Exact Pin</option>
                  <option value="false">Mask Exact Address</option>
                </select>
              </div>
            </div>

            <button type="submit" disabled={isSubmitting} className="btn-primary w-full">
              <Send className="h-4 w-4" />
              {isSubmitting ? "Hashing, Saving & Anchoring on Blockchain..." : "Submit Grievance & Anchor On-Chain"}
            </button>
          </form>
        </div>
      </div>

      {/* Live AI Preview Sidebar */}
      <aside className="space-y-4">
        <div className="card p-5">
          <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <BrainCircuit className="h-5 w-5 text-blue-600" />
            AI/ML Grievance Intelligence
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Uses configured LLM API (OpenAI/Gemini) or offline TF-IDF + rule fallback for classification, summary generation, and geo+text duplicate detection.
          </p>

          {!aiResult ? (
            <div className="mt-4 rounded-lg border border-dashed border-slate-200 bg-slate-50 p-4 text-center text-xs text-slate-500">
              Click <strong>Run AI Triage &amp; Duplicate Check</strong> while drafting your complaint to preview live predictions.
            </div>
          ) : (
            <div className="mt-4 space-y-3 text-xs">
              <div className="rounded-lg border border-blue-200 bg-blue-50/70 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase text-blue-700">Predicted Category</span>
                  <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                    {aiResult.prediction_method || aiResult.inference_mode}
                  </span>
                </div>
                <div className="mt-0.5 text-sm font-bold text-slate-900">{aiResult.predicted_category}</div>
                <div className="mt-1 text-slate-600">
                  Confidence: <strong>{Math.round(aiResult.confidence * 100)}%</strong> • SLA:{" "}
                  <strong>{aiResult.recommended_sla_hours}h</strong>
                </div>
              </div>

              {aiResult.summary && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="mb-1 text-[11px] font-semibold uppercase text-slate-500">Generated Summary</div>
                  <p className="leading-relaxed text-slate-700">{aiResult.summary}</p>
                </div>
              )}

              <div className="space-y-1.5 rounded-lg border border-slate-200 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-600">Estimated Priority</span>
                  <div className="flex items-center gap-2">
                    <PriorityBadge priority={aiResult.predicted_priority} />
                    <span className="font-mono text-slate-700">{Math.round(aiResult.urgency_score * 100)}/100</span>
                  </div>
                </div>
                {aiResult.priority_explanation?.length > 0 && (
                  <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-slate-500">
                    {aiResult.priority_explanation.map((reason, idx) => (
                      <li key={idx}>{reason}</li>
                    ))}
                  </ul>
                )}
              </div>

              {aiResult.top_keywords?.length > 0 && (
                <div>
                  <div className="mb-1.5 font-semibold text-slate-600">Detected Key Terms</div>
                  <div className="flex flex-wrap gap-1.5">
                    {aiResult.top_keywords.map((kw) => (
                      <span key={kw} className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-700">
                        {kw}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {aiResult.duplicate_candidates?.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
                  <div className="mb-1.5 flex items-center gap-1.5 font-bold text-amber-900">
                    <AlertTriangle className="h-4 w-4" /> Possible Similar Grievances
                  </div>
                  <div className="space-y-1.5">
                    {aiResult.duplicate_candidates.map((dup) => (
                      <Link
                        key={dup.id}
                        to={`/complaints/${dup.tracking_code}`}
                        className="block rounded border border-amber-200 bg-white p-2 hover:bg-amber-50"
                      >
                        <div className="font-mono text-[11px] font-bold text-blue-700">
                          {dup.tracking_code} ({Math.round(dup.similarity * 100)}% match
                          {dup.distance_km != null ? ` • ${dup.distance_km} km` : ""})
                        </div>
                        <div className="line-clamp-1 font-medium text-slate-800">{dup.title}</div>
                      </Link>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}
