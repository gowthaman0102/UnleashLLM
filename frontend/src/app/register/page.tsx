"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { registerAccount } from "@/lib/api";

function validatePasswordClient(pw: string): string | null {
  if (pw.length < 10) return "Use at least 10 characters.";
  if (!/[A-Z]/.test(pw)) return "Include at least one uppercase letter.";
  if (!/[a-z]/.test(pw)) return "Include at least one lowercase letter.";
  if (!/[0-9]/.test(pw)) return "Include at least one digit.";
  if (!/[^A-Za-z0-9\s]/.test(pw)) return "Include at least one symbol.";
  return null;
}

export default function RegisterPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const policyHint = useMemo(
    () => (password ? validatePasswordClient(password) : null),
    [password],
  );

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    if (fullName.trim().length < 2) {
      setError("Full name must contain at least 2 characters.");
      return;
    }
    const pwErr = validatePasswordClient(password);
    if (pwErr) {
      setError(pwErr);
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      await registerAccount({
        email: email.trim().toLowerCase(),
        full_name: fullName.trim(),
        password,
      });
      router.push("/login?registered=success");
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to create account.",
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
            <Badge tone="teal">Least-privilege onboarding</Badge>
            <h1 className="mt-3 text-2xl font-semibold text-[#12372a]">
              Create an account
            </h1>
            <p className="mt-1 text-sm text-[#517166]">
              New self-registered accounts begin with Stakeholder access.
              Administrators grant Project Owner, Reviewer, or Administrator
              roles separately.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="reg-name"
                className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
              >
                Full name
              </label>
              <input
                id="reg-name"
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Dr. Meera Sundaram"
                className="mt-1.5 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="reg-email"
                className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
              >
                Email address
              </label>
              <input
                id="reg-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="meera@environment.gov.in"
                className="mt-1.5 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              />
            </div>

            <div>
              <label
                htmlFor="reg-password"
                className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
              >
                Password
              </label>
              <input
                id="reg-password"
                type="password"
                autoComplete="new-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 10 chars, upper, lower, number & symbol"
                className="mt-1.5 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              />
              {policyHint && (
                <p className="mt-1 text-xs text-[#7a3926]">{policyHint}</p>
              )}
            </div>

            <div>
              <label
                htmlFor="reg-confirm"
                className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
              >
                Confirm password
              </label>
              <input
                id="reg-confirm"
                type="password"
                autoComplete="new-password"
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
              {submitting ? "Creating account…" : "Create account"}
            </Button>
          </form>

          <div className="border-t border-[#e4ece9] pt-4 text-center text-xs text-[#517166]">
            Already have an account?{" "}
            <Link
              href="/login"
              className="font-semibold text-[#12372a] hover:underline"
            >
              Sign in
            </Link>
          </div>
        </Card>
      </main>
      <SiteFooter />
    </div>
  );
}
