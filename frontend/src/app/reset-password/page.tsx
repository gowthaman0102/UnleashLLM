"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { resetPasswordWithToken } from "@/lib/api";

function ResetPasswordFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [token, setToken] = useState(searchParams.get("token") ?? "");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    if (token.trim().length < 16) {
      setError("Enter a valid password reset token.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      await resetPasswordWithToken({
        token: token.trim(),
        new_password: newPassword,
      });
      router.push("/login?reset=success");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to complete password reset.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card className="mx-auto max-w-md space-y-5 p-6 sm:p-8">
      <div>
        <Badge tone="teal">Single-use token</Badge>
        <h1 className="mt-3 text-2xl font-semibold text-[#12372a]">
          Set a new password
        </h1>
        <p className="mt-1 text-sm text-[#517166]">
          Completing this reset revokes all existing user sessions across
          devices.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="reset-token"
            className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
          >
            Reset token
          </label>
          <input
            id="reset-token"
            type="text"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Paste single-use reset token"
            className="mt-1.5 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 font-mono text-xs"
          />
        </div>

        <div>
          <label
            htmlFor="reset-new-pw"
            className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
          >
            New password
          </label>
          <input
            id="reset-new-pw"
            type="password"
            required
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            placeholder="10+ chars, upper, lower, number & symbol"
            className="mt-1.5 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          />
        </div>

        <div>
          <label
            htmlFor="reset-confirm-pw"
            className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
          >
            Confirm new password
          </label>
          <input
            id="reset-confirm-pw"
            type="password"
            required
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            className="mt-1.5 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          />
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-xs text-[#7a3926]"
          >
            {error}
          </div>
        )}

        <Button type="submit" disabled={submitting} className="w-full">
          {submitting ? "Updating password…" : "Update password"}
        </Button>
      </form>

      <div className="border-t border-[#e4ece9] pt-4 text-center text-xs text-[#517166]">
        <Link href="/login" className="font-semibold text-[#12372a] hover:underline">
          Return to sign in
        </Link>
      </div>
    </Card>
  );
}

export default function ResetPasswordPage() {
  return (
    <div className="min-h-screen bg-[#f7faf8] text-[#17342b]">
      <SiteHeader />
      <main className="mx-auto max-w-7xl px-5 py-14 sm:px-8">
        <Suspense
          fallback={
            <Card className="mx-auto max-w-md p-6 text-center text-sm text-[#517166]">
              Loading password reset form…
            </Card>
          }
        >
          <ResetPasswordFormContent />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
}
