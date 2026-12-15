"use client";

import { useState } from "react";
import { api } from "./components/api";
import { Brand } from "./components/brand";

export default function ErrorPage() {
  const [waiting, setWaiting] = useState(false);
  const [message, setMessage] = useState("");

  async function retry() {
    setWaiting(true);
    setMessage("");
    try {
      await api("/health");
      window.location.reload();
    } catch (error) {
      setMessage((error as Error).message);
      setWaiting(false);
    }
  }

  return <main className="auth-wrap auth-entry"><Brand /><section className="panel auth-card stack">
    <h1>QuantEngine is temporarily unavailable</h1>
    <p role="alert" className="muted">The workspace could not be verified. Retry to reconnect to the server.</p>
    {waiting && <p role="status" className="muted">Connecting to QuantEngine. The first connection can take about a minute.</p>}
    {message && <p role="alert" className="error">{message}</p>}
    <button className="button primary" type="button" disabled={waiting} aria-busy={waiting} onClick={() => void retry()}>
      {waiting ? "Connecting…" : "Retry"}
    </button>
  </section></main>;
}
