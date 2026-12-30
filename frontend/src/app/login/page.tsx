"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { SiteHeader } from "@/components/site-header";
import { SiteFooter } from "@/components/site-footer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { loginAccount } from "@/lib/api";

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { setAuthenticatedUser, clearSessionExpired } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const reason = searchParams.get("reason");
  const resetSuccess = searchParams.get("reset") === "success";
  const registeredSuccess = searchParams.get("registered") === "success";
  const nextPath = searchParams.get("next");

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    if (!email.trim() || !password) {
      setError("Enter both your email address and password.");
      return;
    }
    setSubmitting(true);
    try {
      const session = await loginAccount({
        email: email.trim().toLowerCase(),
        password,
      });
      setAuthenticatedUser(session.user);
      clearSessionExpired();
      const destination =
        nextPath && nextPath.startsWith("/") && !nextPath.startsWith("//")
          ? nextPath
          : "/dashboard";
      router.push(destination);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Sign-in failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card className="mx-auto max-w-md space-y-5 p-6 sm:p-8">
      <div>
        <Badge tone="teal">Authenticated access</Badge>
        <h1 className="mt-3 text-2xl font-semibold text-[#12372a]">
          Sign in to TerraTrace AI
        </h1>
        <p className="mt-1 text-sm text-[#517166]">
          Sessions use HTTP-only SameSite cookies and CSRF protection.
        </p>
      </div>

      {reason === "session_expired" && (
        <div className="rounded-lg border border-[#e7c5b8] bg-[#fff8f0] p-3 text-xs text-[#7a3926]">
          Your previous session expired or was revoked. Please sign in again.
        </div>
      )}
      {registeredSuccess && (
        <div className="rounded-lg border border-[#b8e0d2] bg-[#edf8f4] p-3 text-xs text-[#12372a]">
          Account created with Stakeholder access. Sign in with your credentials.
        </div>
      )}
      {resetSuccess && (
        <div className="rounded-lg border border-[#b8e0d2] bg-[#edf8f4] p-3 text-xs text-[#12372a]">
          Your password has been reset. Sign in with your new password.
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label
            htmlFor="login-email"
            className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
          >
            Email address
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="analyst@terratrace.org"
            className="mt-1.5 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          />
        </div>
        <div>
          <div className="flex items-center justify-between">
            <label
              htmlFor="login-password"
              className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
            >
              Password
            </label>
            <Link
              href="/forgot-password"
              className="text-xs font-medium text-[#0f766e] hover:underline"
            >
              Forgot password?
            </Link>
          </div>
          <input
            id="login-password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••••••"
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
          {submitting ? "Signing in…" : "Sign in"}
        </Button>
      </form>

      <div className="border-t border-[#e4ece9] pt-4 text-center text-xs text-[#517166]">
        Need an account?{" "}
        <Link
          href="/register"
          className="font-semibold text-[#12372a] hover:underline"
        >
          Register as stakeholder
        </Link>
      </div>
    </Card>
  );
}

export default function LoginPage() {
  return (
    <div className="min-h-screen bg-[#f7faf8] text-[#17342b]">
      <SiteHeader />
      <main className="mx-auto max-w-7xl px-5 py-14 sm:px-8">
        <Suspense
          fallback={
            <Card className="mx-auto max-w-md p-6 text-center text-sm text-[#517166]">
              Loading sign-in form…
            </Card>
          }
        >
          <LoginFormContent />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
}
