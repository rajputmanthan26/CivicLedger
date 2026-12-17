import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AlertCircle, UserPlus } from "lucide-react";
import { useAuth } from "../context/AuthContext";

const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters."),
  email: z.string().email("Enter a valid email address."),
  phone: z.string().max(20).optional(),
  city: z.string().min(2, "City is required."),
  ward_number: z.string().max(32).optional(),
  password: z.string().min(8, "Password must be at least 8 characters."),
});

export default function RegisterPage() {
  const { register: registerUser } = useAuth();
  const navigate = useNavigate();
  const [serverError, setServerError] = useState("");

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      full_name: "",
      email: "",
      phone: "",
      city: "Vasai-Virar",
      ward_number: "",
      password: "",
    },
  });

  const onSubmit = async (values) => {
    setServerError("");
    try {
      await registerUser(values);
      navigate("/dashboard");
    } catch (err) {
      setServerError(err.response?.data?.error || "Registration failed.");
    }
  };

  return (
    <div className="mx-auto max-w-lg py-6">
      <div className="card p-6 sm:p-8">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-slate-900 text-white">
            <UserPlus className="h-6 w-6 text-emerald-400" />
          </div>
          <h1 className="text-xl font-bold text-slate-900">Citizen Registration</h1>
          <p className="mt-1 text-sm text-slate-500">
            Register to file public grievances, upvote neighborhood issues, and track SLA progress.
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
            <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
              Full Name
            </label>
            <input {...register("full_name")} placeholder="e.g. Ananya Deshpande" className="input-field" />
            {errors.full_name && <p className="mt-1 text-xs text-rose-600">{errors.full_name.message}</p>}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Email
              </label>
              <input type="email" {...register("email")} placeholder="ananya@example.com" className="input-field" />
              {errors.email && <p className="mt-1 text-xs text-rose-600">{errors.email.message}</p>}
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Phone
              </label>
              <input {...register("phone")} placeholder="+91-98XXXXXXXX" className="input-field" />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                City / Municipality
              </label>
              <input {...register("city")} className="input-field" />
              {errors.city && <p className="mt-1 text-xs text-rose-600">{errors.city.message}</p>}
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Ward Number
              </label>
              <input {...register("ward_number")} placeholder="e.g. Ward-12" className="input-field" />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-600">
              Password (minimum 8 characters)
            </label>
            <input type="password" {...register("password")} placeholder="Create a strong password" className="input-field" />
            {errors.password && <p className="mt-1 text-xs text-rose-600">{errors.password.message}</p>}
          </div>

          <button type="submit" disabled={isSubmitting} className="btn-primary w-full">
            {isSubmitting ? "Creating Account..." : "Create Citizen Account"}
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-slate-500">
          Already registered?{" "}
          <Link to="/login" className="font-semibold text-blue-700 hover:underline">
            Sign in here
          </Link>
        </p>
      </div>
    </div>
  );
}
