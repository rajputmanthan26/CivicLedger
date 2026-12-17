import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AlertCircle, KeyRound, Lock, Mail } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { systemAPI } from "../services/api";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address."),
  password: z.string().min(1, "Password is required."),
});

const DEMO_ACCOUNTS = [
  { label: "Citizen (Aarav)", email: "aarav.sharma@civicledger.edu", password: "Citizen@1234", role: "citizen" },
  { label: "Water Officer", email: "officer.water@civicledger.edu", password: "Officer@1234", role: "officer" },
  { label: "Roads Officer", email: "officer.roads@civicledger.edu", password: "Officer@1234", role: "officer" },
  { label: "Auditor", email: "auditor@civicledger.edu", password: "Auditor@1234", role: "auditor" },
  { label: "System Admin", email: "admin@civicledger.edu", password: "Admin@1234", role: "admin" },
];

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [serverError, setServerError] = useState("");
  const [devSeedActive, setDevSeedActive] = useState(false);

  useEffect(() => {
    if (!import.meta.env.DEV) return;
    systemAPI
      .integrations()
      .then((res) => {
        if (res.data?.environment !== "production" && res.data?.demo_seed_active) {
          setDevSeedActive(true);
        }
      })
      .catch(() => {});
  }, []);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (values) => {
    setServerError("");
    try {
      const u = await login(values.email, values.password);
      if (u.role === "admin" || u.role === "auditor") navigate("/admin");
      else if (u.role === "officer") navigate("/officer");
      else navigate("/dashboard");
    } catch (err) {
      setServerError(err.response?.data?.error || "Login failed. Check credentials.");
    }
  };

  const fillDemo = (acct) => {
    setValue("email", acct.email, { shouldValidate: true });
    setValue("password", acct.password, { shouldValidate: true });
    setServerError("");
  };

  return (
    <div className="mx-auto max-w-md py-6">
      <div className="card p-6 sm:p-8">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-slate-900 text-white">
            <KeyRound className="h-6 w-6 text-emerald-400" />
          </div>
          <h1 className="text-xl font-bold text-slate-900">Sign In to CivicLedger</h1>
          <p className="mt-1 text-sm text-slate-500">
            Access citizen filing, officer resolution desk, or admin audit console.
          </p>
        </div>

        {serverError && (
          <div className="mb-4 flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{serverError}</span>
          </div>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600">
              Email Address
            </label>
            <div className="relative">
              <Mail className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <input
                type="email"
                {...register("email")}
                placeholder="you@example.com"
                className="input-field pl-10"
              />
            </div>
            {errors.email && <p className="mt-1 text-xs text-rose-600">{errors.email.message}</p>}
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-600">
              Password
            </label>
            <div className="relative">
              <Lock className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
              <input
                type="password"
                {...register("password")}
                placeholder="••••••••"
                className="input-field pl-10"
              />
            </div>
            {errors.password && <p className="mt-1 text-xs text-rose-600">{errors.password.message}</p>}
          </div>

          <button type="submit" disabled={isSubmitting} className="btn-primary w-full">
            {isSubmitting ? "Authenticating..." : "Sign In"}
          </button>
        </form>

        {import.meta.env.DEV && devSeedActive && (
          <div className="mt-6 border-t border-slate-200 pt-5">
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
              Development Quick-Fill Accounts
            </div>
            <div className="flex flex-wrap gap-1.5">
              {DEMO_ACCOUNTS.map((acct) => (
                <button
                  key={acct.email}
                  type="button"
                  onClick={() => fillDemo(acct)}
                  className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                >
                  {acct.label}
                </button>
              ))}
            </div>
          </div>
        )}

        <p className="mt-5 text-center text-xs text-slate-500">
          New citizen?{" "}
          <Link to="/register" className="font-semibold text-blue-700 hover:underline">
            Create a verified citizen account
          </Link>
        </p>
      </div>
    </div>
  );
}
