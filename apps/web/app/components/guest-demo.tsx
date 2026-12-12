"use client";

import { ArrowRight } from "lucide-react";
import { useState } from "react";
import { api } from "./api";

export function GuestDemo() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function start() {
    setBusy(true);
    setError("");
    try {
      await api("/auth/demo", "POST");
      window.location.replace("/terminal");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The demo is unavailable. Try again.");
      setBusy(false);
    }
  }

  return <div className="guest-action">
    <button type="button" className="button primary guest-cta" onClick={() => void start()} disabled={busy} aria-busy={busy}>
      {busy ? "Opening demo…" : "Explore Live Demo"}<ArrowRight aria-hidden="true" size={17} />
    </button>
    {error && <p className="error small" role="alert">{error}</p>}
  </div>;
}
