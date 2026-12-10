"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { api, type Session } from "./api";
import { Brand } from "./brand";

const base = z.object({ email: z.email(), password: z.string().min(1).max(128), remember: z.boolean() });

export function AuthForm({ signup }: { signup: boolean }) {
  const router = useRouter();
  const client = useQueryClient();
  const [visible, setVisible] = useState(false);
  const [message, setMessage] = useState("");
  const schema = signup ? base.extend({ password: z.string().min(12, "Use at least 12 characters").max(128) }) : base;
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof base>>({
    resolver: zodResolver(schema), defaultValues: { email: "", password: "", remember: false },
  });
  return <main className="auth-wrap"><Brand /><section className="panel auth-card">
    <h1>{signup ? "Create your workspace" : "Sign in"}</h1><p className="muted">{signup ? "Save your research, paper trades and learning progress." : "Return to your QuantEngine workspace."}</p>
    <form className="stack" onSubmit={handleSubmit(async values => {
      setMessage("");
      try {
        const session = await api<Session>(`/auth/${signup ? "register" : "login"}`, "POST", values);
        client.clear(); client.setQueryData(["session"], session);
        router.push(signup || !session.profile.objective ? "/terminal/settings" : "/terminal");
      } catch (error) { setMessage((error as Error).message); }
    })}>
      <label>Email<input autoComplete="email" type="email" required {...register("email")} /></label>{errors.email && <p className="error">{errors.email.message}</p>}
      <label>Password<span className="password"><input aria-label="Password" required autoComplete={signup ? "new-password" : "current-password"} type={visible ? "text" : "password"} {...register("password")} />
        <button type="button" className="icon-button" onClick={() => setVisible(value => !value)} aria-label={visible ? "Hide password" : "Show password"}>{visible ? <EyeOff size={17} /> : <Eye size={17} />}</button></span></label>
      {errors.password && <p className="error">{errors.password.message}</p>}
      {signup ? <p className="small muted">Use a unique password with at least 12 characters.</p> : <div className="row"><label className="checkbox"><input type="checkbox" {...register("remember")} /> Remember me</label><Link className="text-link" href="/forgot-password">Forgot password</Link></div>}
      <button className="button primary" disabled={isSubmitting}>{signup ? "Create account" : "Sign in"}</button>
      {message && <p role="alert" className="error">{message}</p>}
    </form><p className="small muted">Google, GitHub and email services are unavailable in this environment.</p>
    <Link className="text-link" href={signup ? "/login" : "/register"}>{signup ? "Already registered? Sign in" : "Create an account"}</Link>
  </section></main>;
}
