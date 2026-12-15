"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Eye, EyeOff, LockKeyhole } from "lucide-react";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { api, type Session } from "./api";
import { Brand } from "./brand";
import { passwordStrength } from "./password-strength";
import { authPath, dashboardPath, workspaceMode, type WorkspaceMode } from "./navigation";

const fields = z.object({
  email: z.string().trim().pipe(z.email("Enter a valid email address")), password: z.string().min(1, "Enter your password").max(128),
  remember: z.boolean(), name: z.string().max(60), confirm: z.string().max(128), accepted: z.boolean(),
});
const oauthMessages: Record<string, string> = {
  invalid: "Social sign-in could not be verified. Try again.",
  existing: "This email belongs to an existing workspace. Sign in using its original method.",
  register: "Create an account and accept the terms before using this provider for the first time.",
  cancelled: "Social sign-in was cancelled.",
} as const;

export function AuthForm({ signup, mode, destination, oauthError }: {
  signup: boolean; mode?: WorkspaceMode; destination?: string;
  oauthError?: string;
}) {
  const integrations = useQuery({
    queryKey: ["auth-integrations"],
    queryFn: () => api<{ google: boolean; github: boolean; email_verification: boolean; password_reset: boolean; restricted_demo: boolean; oauth_only_signup?: boolean }>("/auth/integrations"),
  });
  const options = integrations.data;
  const [visible, setVisible] = useState(false);
  const [message, setMessage] = useState("");
  const schema = signup ? fields.superRefine((value, ctx) => {
    if (!value.name.trim()) ctx.addIssue({ code: "custom", path: ["name"], message: "Enter your full name" });
    if (value.password.length < 12) ctx.addIssue({ code: "custom", path: ["password"], message: "Use at least 12 characters" });
    if (value.password !== value.confirm) ctx.addIssue({ code: "custom", path: ["confirm"], message: "Passwords must match" });
    if (!value.accepted) ctx.addIssue({ code: "custom", path: ["accepted"], message: "Accept the terms and privacy policy" });
  }) : fields;
  const { register, control, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof fields>>({
    resolver: zodResolver(schema), defaultValues: { email: "", password: "", remember: false, name: "", confirm: "", accepted: false },
  });
  const alternate = authPath(signup ? "login" : "register", destination, mode);
  const social = (["google", "github"] as const).filter(provider => options?.[provider]);
  const accepted = useWatch({ control, name: "accepted" });
  const password = useWatch({ control, name: "password" });
  const terms = <div className="choice-row"><label className="checkbox"><input type="checkbox" {...register("accepted")} />I accept the terms and privacy policy</label>
    <Link className="text-link small" href="/terms" target="_blank">Terms</Link><Link className="text-link small" href="/privacy" target="_blank">Privacy</Link></div>;
  const socialButtons = social.map(provider => {
    const label = `Continue with ${provider === "google" ? "Google" : "GitHub"}`;
    return signup && !accepted ? <button key={provider} className="button secondary" disabled>{label}</button> :
      <a key={provider} className="button secondary" href={`/api/auth/oauth/${provider}/start${signup ? "?accepted_terms=true" : ""}`}>{label}</a>;
  });
  const oauthMessage = oauthError && Object.hasOwn(oauthMessages, oauthError) ? oauthMessages[oauthError] : "";
  if (signup && options?.restricted_demo) return <main className="auth-wrap auth-entry"><Brand /><section className="panel auth-card stack">
    <h1>Registration is paused</h1>
    <p className="muted">Public registration requires email verification. Existing provisioned accounts can still sign in.</p>
    <Link className="text-link" href={alternate}>Sign in with an existing account</Link>
  </section></main>;
  if (signup && !options) return <main className="auth-wrap auth-entry"><Brand /><section className="panel auth-card stack">
    <h1>Create your workspace</h1>
    {integrations.isError
      ? <><p role="alert" className="error">Registration options could not be checked.</p>
        <button type="button" className="button secondary" onClick={() => void integrations.refetch()}>Retry registration options</button></>
      : <p role="status" className="muted">Checking registration options…</p>}
    <Link className="text-link" href={alternate}>Sign in with an existing account</Link>
  </section></main>;
  if (signup && options?.oauth_only_signup) return <main className="auth-wrap auth-entry"><Brand /><section className="panel auth-card stack">
    <h1>Create your workspace</h1>
    {social.length ? <>
      <p className="muted">Create a workspace with a verified provider account. Use that same provider to sign in and recover access.</p>
      {terms}
      <div className="auth-social">{socialButtons}</div>
    </> : <p role="alert" className="error">Registration is currently unavailable.</p>}
    <Link className="text-link" href={alternate}>Sign in with an existing account</Link>
  </section></main>;
  return <main className="auth-wrap auth-entry"><Brand /><section className="panel auth-card">
    <div className="auth-lock" aria-hidden="true"><LockKeyhole size={19} /></div>
    <h1>{signup ? "Create your workspace" : "Sign in"}</h1>
    <p className="muted">{options?.restricted_demo ? "Sign in with your provisioned account. Public registration and email recovery are paused." : signup ? "Start with ₹1,00,000 in virtual capital and choose how you want to research." : "Welcome back. Sign in to your QuantEngine workspace."}</p>
    <form className="stack" noValidate onSubmit={handleSubmit(async values => {
      setMessage("");
      try {
        const payload = signup
          ? { email: values.email, password: values.password, name: values.name.trim(), accepted_terms: values.accepted, mode }
          : { email: values.email, password: values.password, remember: values.remember, mode };
        const result = await api<Session | { verification_required: true }>(`/auth/${signup ? "register" : "login"}`, "POST", payload);
        if ("verification_required" in result) { window.location.replace("/verify-email"); return; }
        window.location.replace(destination ?? dashboardPath(workspaceMode(result.profile.mode) ?? "beginner"));
      } catch (failure) { setMessage((failure as Error).message); }
    })}>
      {signup && <><label>Full name<input autoComplete="name" required maxLength={60} {...register("name")} /></label>
        {errors.name && <p role="alert" className="error">{errors.name.message}</p>}</>}
      <label>Email address<input autoComplete="email" type="email" inputMode="email" autoCapitalize="none" autoCorrect="off" spellCheck={false} required {...register("email")} /></label>
      {errors.email && <p role="alert" className="error">{errors.email.message}</p>}
      <label>Password<span className="password"><input aria-label="Password" required autoComplete={signup ? "new-password" : "current-password"}
        autoCapitalize="none" autoCorrect="off" spellCheck={false} type={visible ? "text" : "password"} {...register("password")} />
        <button type="button" className="icon-button" onClick={() => setVisible(value => !value)} aria-pressed={visible} aria-label={visible ? "Hide password" : "Show password"}>
          {visible ? <EyeOff size={17} /> : <Eye size={17} />}</button></span></label>
      {errors.password && <p role="alert" className="error">{errors.password.message}</p>}
      {signup ? <>
        <p className="small muted" aria-live="polite">{passwordStrength(password)}</p>
        <label>Confirm password<input required autoComplete="new-password" autoCapitalize="none" autoCorrect="off" spellCheck={false} type={visible ? "text" : "password"} {...register("confirm")} /></label>
        {errors.confirm && <p role="alert" className="error">{errors.confirm.message}</p>}
        {terms}
        {errors.accepted && <p role="alert" className="error">{errors.accepted.message}</p>}
        {options?.email_verification && <p className="small muted">You’ll receive an email to verify your address.</p>}
      </> : <div className="row"><label className="checkbox"><input type="checkbox" {...register("remember")} /> Remember me</label>
        {!options?.restricted_demo && <Link className="text-link" href="/forgot-password">Forgot password</Link>}</div>}
      <button className="button primary" aria-busy={isSubmitting} disabled={isSubmitting}>
        {isSubmitting ? signup ? "Creating account…" : "Signing in…" : signup ? "Create account" : "Sign in"}
      </button>
      {(message || oauthMessage) && <p role="alert" className="error">{message || oauthMessage}</p>}
      {!signup && options?.email_verification && <Link className="text-link small" href="/verify-email">Resend verification email</Link>}
    </form>
    {!!social.length && <div className="auth-social">{socialButtons}</div>}
    {!signup && options?.oauth_only_signup && !options.password_reset && <p className="muted small">If you signed up with a provider, recover your account through that provider.</p>}
    {!options?.restricted_demo && <Link className="text-link auth-alternate" href={alternate}>{signup ? "Already registered? Sign in" : "Create an account"}</Link>}
    {integrations.isError && <div className="stack"><p role="status" className="muted">Email and sign-in options could not be checked.</p>
      <button type="button" className="button secondary" disabled={integrations.isFetching} onClick={() => void integrations.refetch()}>Retry sign-in options</button></div>}
  </section></main>;
}
