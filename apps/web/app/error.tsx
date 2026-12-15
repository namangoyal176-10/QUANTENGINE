"use client";

import { Brand } from "./components/brand";

export default function ErrorPage() {
  return <main className="auth-wrap auth-entry"><Brand /><section className="panel auth-card stack">
    <h1>QuantEngine is temporarily unavailable</h1>
    <p role="alert" className="muted">The workspace could not be verified. Wait a moment and try again.</p>
    <button className="button primary" type="button" onClick={() => window.location.reload()}>Retry</button>
  </section></main>;
}
