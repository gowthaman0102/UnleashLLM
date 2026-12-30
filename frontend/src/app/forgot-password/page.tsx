"use client";

import Link from "next/link";
import { useState } from "react";

import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { requestPasswordReset } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resultMessage, setResultMessage] = useState<string | null>(null);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setResultMessage(null);
    setSubmitting(true);
    try {
      const res = await requestPasswordReset({
        email: email.trim().toLowerCase(),
      });
      setResultMessage(
        `${res.message} Single-use reset tokens expire after ${res.expires_in_minutes} minutes.`,
      );
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to process password reset request.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#f7faf8] text-[#17342b]">
      <SiteHeader />
      <main className="mx-auto max-w-7xl px-5 py-14 sm:px-8">
        <Card className="mx-auto max-w-md space-y-5 p-6 sm:p-8">
          <div>
            <Badge tone="teal">Account recovery</Badge>
            <h1 className="mt-3 text-2xl font-semibold text-[#12372a]">
              Reset your password
            </h1>
            <p className="mt-1 text-sm text-[#517166]">
              Enter your registered email address to issue a single-use
              password reset token. For privacy, responses do not disclose
              account registration status.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="forgot-email"
                className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
              >
                Email address
              </label>
              <input
                id="forgot-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="user@terratrace.org"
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
            {resultMessage && (
              <div className="space-y-2 rounded-lg border border-[#b8e0d2] bg-[#edf8f4] p-3 text-xs text-[#12372a]">
                <p>{resultMessage}</p>
                <p>
                  Have a reset token from your administrator?{" "}
                  <Link href="/reset-password" className="font-semibold underline">
                    Complete password reset
                  </Link>
                  .
                </p>
              </div>
            )}

            <Button type="submit" disabled={submitting} className="w-full">
              {submitting ? "Submitting…" : "Request reset instructions"}
            </Button>
          </form>

          <div className="flex justify-between border-t border-[#e4ece9] pt-4 text-xs text-[#517166]">
            <Link href="/reset-password" className="hover:underline">
              Enter reset token
            </Link>
            <Link
              href="/login"
              className="font-semibold text-[#12372a] hover:underline"
            >
              Back to sign in
            </Link>
          </div>
        </Card>
      </main>
      <SiteFooter />
    </div>
  );
}
