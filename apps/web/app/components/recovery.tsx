"use client";

import { useQuery } from "@tanstack/react-query";
import { Eye, EyeOff, LockKeyhole } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, type FormEvent } from "react";

import { api } from "./api";
import { Brand } from "./brand";
import { passwordStrength } from "./password-strength";
import { notifySessionEnded } from "./session-boundary";

export function Recovery({ reset }: { reset: boolean }) {
  const configuration = useQuery({
    queryKey: ["auth-integrations"], queryFn: () => api<{ password_reset: boolean }>("/auth/integrations"),
    enabled: !reset,
  });
  const [token, setToken] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [visible, setVisible] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!reset) return;
    function readLink() {
      const code = new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
      if (window.location.hash) window.history.replaceState(window.history.state, "", window.location.pathname);
      queueMicrotask(() => {
        if (/^[a-zA-Z0-9_-]{43}$/.test(code)) {
          setToken(code);
          setMessage("");
          setError("");
        } else setToken(previous => previous ?? "");
      });
    }
    readLink();
    window.addEventListener("hashchange", readLink);
    return () => window.removeEventListener("hashchange", readLink);
  }, [reset]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    if (reset && password !== confirm) {
      setError("Passwords must match.");
      return;
    }
    setBusy(true);
    try {
      if (reset) {
        await api("/auth/password/reset", "POST", { token, password });
        notifySessionEnded();
        setMessage("Password updated. Sign in with your new password.");
        setPassword("");
        setConfirm("");
        setToken("");
      } else {
        const email = String(new FormData(event.currentTarget).get("email") ?? "").trim();
        const result = await api<{ message: string }>("/auth/password/request", "POST", { email });
        setMessage(result.message);
      }
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const waiting = reset ? token === null : configuration.isPending;
  const unavailable = !reset && configuration.data?.password_reset === false;
  const canReset = reset && Boolean(token) && !message;
  return <main className="auth-wrap auth-entry"><Brand /><section className="panel auth-card">
    <div className="auth-lock" aria-hidden="true"><LockKeyhole size={19} /></div>
    <h1>{reset ? "Reset password" : "Forgot password"}</h1>
    <p className="muted">{reset ? "Choose a new password for your QuantEngine workspace."
      : "Enter the email address associated with your workspace."}</p>
    {waiting && <p className="muted" role="status">{reset ? "Checking the link…" : "Checking email availability…"}</p>}
    {unavailable && <p className="error" role="alert">Password recovery email is not configured on this server.</p>}
    {configuration.isError && <p className="error" role="alert">Could not check email availability. Reload to try again.</p>}
    {reset && token === "" && !message && <div>
      <p className="muted">Open a valid reset link from the recovery email.</p>
      <Link className="text-link" href="/forgot-password">Request a new reset link</Link>
    </div>}
    {((!reset && !message) || canReset) && <form className="stack" onSubmit={submit}>
      {reset ? <>
        <label>New password<span className="password"><input required aria-label="New password" autoCapitalize="none" autoCorrect="off" spellCheck={false} type={visible ? "text" : "password"}
          autoComplete="new-password" minLength={12} maxLength={128} value={password} onChange={event => setPassword(event.target.value)} />
          <button type="button" className="icon-button" onClick={() => setVisible(value => !value)} aria-pressed={visible} aria-label={visible ? "Hide password" : "Show password"}>
            {visible ? <EyeOff size={17} /> : <Eye size={17} />}
          </button></span></label>
        <p className="small muted" aria-live="polite">{passwordStrength(password)}</p>
        <label>Confirm new password<input required autoCapitalize="none" autoCorrect="off" spellCheck={false} type={visible ? "text" : "password"} autoComplete="new-password" minLength={12}
          maxLength={128} value={confirm} onChange={event => setConfirm(event.target.value)} /></label>
      </> : <label>Email address<input name="email" type="email" inputMode="email" autoCapitalize="none" autoCorrect="off" spellCheck={false} autoComplete="email" required disabled={busy || !configuration.data?.password_reset} /></label>}
      <button disabled={busy || (!reset && !configuration.data?.password_reset)} aria-busy={busy} className="button primary">
        {busy ? reset ? "Updating password…" : "Requesting link…" : reset ? "Update password" : "Send reset link"}
      </button>
    </form>}
    {error && <p className="error" role="alert">{error}</p>}
    {reset && error && <Link className="text-link" href="/forgot-password">Request a new reset link</Link>}
    {message && <p className="positive" role="status">{message}</p>}
    <Link className="text-link" href="/login">Return to sign in</Link>
  </section></main>;
}
