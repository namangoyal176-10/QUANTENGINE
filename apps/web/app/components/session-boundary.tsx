"use client";

import { useEffect, type ReactNode } from "react";
import { api, ApiError } from "./api";

export function SessionBoundary({ children }: { children: ReactNode }) {
  useEffect(() => {
    const root = document.documentElement;
    const hide = () => root.classList.add("session-checking");
    const show = () => root.classList.remove("session-checking");
    function restore(event: PageTransitionEvent) {
      if (!event.persisted) return;
      hide();
      void api("/auth/me").then(show).catch(() => window.location.replace("/login"));
    }
    function checkVisible() {
      if (document.visibilityState !== "visible") return;
      void api("/auth/me").catch(error => {
        if (error instanceof ApiError && error.status === 401) {
          hide();
          window.location.replace("/login");
        }
      });
    }
    function logout(event: StorageEvent) {
      if (event.key === "qe_session_ended") {
        hide();
        window.location.replace("/login");
      }
    }
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", restore);
    window.addEventListener("storage", logout);
    document.addEventListener("visibilitychange", checkVisible);
    return () => {
      show();
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", restore);
      window.removeEventListener("storage", logout);
      document.removeEventListener("visibilitychange", checkVisible);
    };
  }, []);
  return children;
}

export function notifySessionEnded() {
  for (const key of ["qe_research_mode", "qe_selected_symbol", "qe_strategy_plan"]) sessionStorage.removeItem(key);
  for (const key of Object.keys(sessionStorage)) if (key.startsWith("qe_source:")) sessionStorage.removeItem(key);
  try { localStorage.setItem("qe_session_ended", String(Date.now())); } catch { /* Storage may be disabled. */ }
}

export function endBrowserSession() {
  notifySessionEnded();
  document.documentElement.classList.add("session-checking");
  window.location.replace("/login");
}
