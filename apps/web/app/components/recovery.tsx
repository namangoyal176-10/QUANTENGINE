"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { api } from "./api";
import { Brand } from "./brand";
import { Load } from "./market";

export function Recovery({ reset }: { reset: boolean }) {
  const config = useQuery({ queryKey: ["auth-integrations"], queryFn: () => api<{ password_reset: boolean }>("/auth/integrations") });
  const [token, setToken] = useState("");
  const [value, setValue] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!reset) return;
    const code = new URLSearchParams(window.location.hash.slice(1)).get("token");
    if (code) {
      queueMicrotask(() => setToken(code));
      window.history.replaceState(null, "", window.location.pathname);
    }
  }, [reset]);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(null);
    try {
      if (reset) {
        await api("/auth/password/reset", "POST", { token, password: value });
        setMessage("Password updated. Sign in with your new password.");
      } else {
        const result = await api<{ message: string }>("/auth/password/request", "POST", { email: value });
        setMessage(result.message);
      }
      setValue("");
    } catch (error) { setError(error as Error); } finally { setBusy(false); }
  }
  return <main className="auth-wrap"><Brand /><section className="panel auth-card"><h1>{reset ? "Reset password" : "Password recovery"}</h1>
    <Load pending={config.isPending} error={config.error} />
    {message ? <p role="status">{message}</p> : (reset ? token : config.data?.password_reset) ?
      <form className="stack" onSubmit={submit}>
        <label>{reset ? "New password" : "Email"}<input type={reset ? "password" : "email"} minLength={reset ? 12 : undefined}
          autoComplete={reset ? "new-password" : "email"} required value={value} onChange={event => setValue(event.target.value)} /></label>
        <button disabled={busy} className="button primary">{reset ? "Update password" : "Send reset link"}</button>
      </form> : config.data && <p className="muted">{reset ? "Open the reset link from your email to continue." : "Email delivery is unavailable on this server."}</p>}
    <Load error={error} /><Link className="text-link" href="/login">Return to sign in</Link>
  </section></main>;
}
