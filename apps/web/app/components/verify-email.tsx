"use client";

import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";
import { api } from "./api";
import { Brand } from "./brand";

export function VerifyEmail() {
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    function readLink() {
      const value = new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
      if (!/^[a-zA-Z0-9_-]{43}$/.test(value)) return;
      window.history.replaceState(window.history.state, "", window.location.pathname);
      queueMicrotask(() => { setToken(value); setMessage(""); setError(""); });
    }
    readLink();
    window.addEventListener("hashchange", readLink);
    return () => window.removeEventListener("hashchange", readLink);
  }, []);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      if (token) {
        await api("/auth/verification/confirm", "POST", { token });
        setMessage("Email verified. Sign in to choose your workspace.");
        setToken("");
      } else {
        const result = await api<{ message: string }>("/auth/verification/resend", "POST", { email });
        setMessage(result.message);
      }
    } catch (failure) { setError((failure as Error).message); }
    finally { setBusy(false); }
  }
  return <main className="auth-wrap"><Brand /><section className="panel auth-card">
    <h1>Verify your email</h1><p className="muted">Open the confirmation link from your email to activate your account, or request a new link below.</p>
    <form className="stack" onSubmit={submit}>
      {!token && <label>Email<input type="email" inputMode="email" autoCapitalize="none" autoCorrect="off" spellCheck={false} autoComplete="email" required value={email} onChange={event => setEmail(event.target.value)} /></label>}
      <button className="button primary" disabled={busy}>{busy ? "Working…" : token ? "Verify email" : "Resend verification link"}</button>
      {error && <p role="alert" className="error">{error}</p>}
      {message && <p role="status" className="positive">{message}</p>}
    </form><Link className="text-link" href="/login">Return to sign in</Link>
  </section></main>;
}
