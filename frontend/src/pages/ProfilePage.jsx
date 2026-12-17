import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { CheckCircle2, KeyRound, User } from "lucide-react";
import { authAPI } from "../services/api";
import { useAuth } from "../context/AuthContext";

const profileSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters."),
  phone: z.string().max(20).optional(),
  city: z.string().min(2, "City is required."),
  ward_number: z.string().max(32).optional(),
  current_password: z.string().optional(),
  new_password: z.string().optional(),
});

export default function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      full_name: user?.full_name || "",
      phone: user?.phone || "",
      city: user?.city || "Vasai-Virar",
      ward_number: user?.ward_number || "",
      current_password: "",
      new_password: "",
    },
  });

  const onSubmit = async (values) => {
    setError("");
    setNotice("");
    try {
      const payload = {
        full_name: values.full_name,
        phone: values.phone || null,
        city: values.city,
        ward_number: values.ward_number || null,
      };
      if (values.new_password) {
        if (values.new_password.length < 8) {
          setError("New password must be at least 8 characters.");
          return;
        }
        payload.current_password = values.current_password || "";
        payload.new_password = values.new_password;
      }
      await authAPI.updateProfile(payload);
      await refreshUser();
      setNotice("Profile updated successfully.");
    } catch (err) {
      setError(err.response?.data?.error || "Failed to update profile.");
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-[#173B60] dark:text-white">
          Citizen &amp; Account Profile
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Manage your contact details, municipal ward, and account password.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
          {error}
        </div>
      )}
      {notice && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
          <CheckCircle2 className="h-4 w-4" />
          <span>{notice}</span>
        </div>
      )}

      <div className="card p-6">
        <div className="mb-5 flex items-center gap-3 border-b border-slate-100 pb-4 dark:border-slate-800">
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-[#173B60] text-lg font-bold text-white">
            {user?.full_name?.charAt(0).toUpperCase()}
          </div>
          <div>
            <div className="font-bold text-[#263445] dark:text-white">{user?.email}</div>
            <div className="text-xs font-semibold uppercase tracking-wider text-[#13834B] dark:text-emerald-400">
              Role: {user?.role} {user?.department_name ? `• ${user.department_name}` : ""}
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300">
                Full Name
              </label>
              <div className="relative">
                <User className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
                <input {...register("full_name")} className="input-field pl-10" />
              </div>
              {errors.full_name && <p className="mt-1 text-xs text-rose-600">{errors.full_name.message}</p>}
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300">
                Phone Number
              </label>
              <input {...register("phone")} className="input-field" />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300">
                City / Municipality
              </label>
              <input {...register("city")} className="input-field" />
              {errors.city && <p className="mt-1 text-xs text-rose-600">{errors.city.message}</p>}
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase text-slate-600 dark:text-slate-300">
                Ward Number
              </label>
              <input {...register("ward_number")} className="input-field" />
            </div>
          </div>

          <div className="border-t border-slate-100 pt-4 dark:border-slate-800">
            <div className="mb-3 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-500">
              <KeyRound className="h-3.5 w-3.5" /> Change Password (Optional)
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600 dark:text-slate-300">
                  Current Password
                </label>
                <input type="password" {...register("current_password")} className="input-field" />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-600 dark:text-slate-300">
                  New Password (min 8 chars)
                </label>
                <input type="password" {...register("new_password")} className="input-field" />
              </div>
            </div>
          </div>

          <button type="submit" disabled={isSubmitting} className="btn-primary">
            {isSubmitting ? "Saving..." : "Save Profile Changes"}
          </button>
        </form>
      </div>
    </div>
  );
}
