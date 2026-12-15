"use client";

import { useEffect, type ReactNode } from "react";
import { api, ApiError, type Session } from "./api";

export function SessionBoundary({ children, workspaceId }: { children: ReactNode; workspaceId: string | null }) {
  useEffect(() => {
    const root = document.documentElement;
    const hide = () => root.classList.add("session-checking");
    const show = () => root.classList.remove("session-checking");
    function requireSameWorkspace(session: Session) {
      if (session.workspace_id !== workspaceId) {
        hide();
        window.location.replace("/login");
        return false;
      }
      return true;
    }
    let pending: Promise<Session> | undefined;
    function verify() {
      pending ??= api<Session>("/auth/me").finally(() => { pending = undefined; });
      return pending;
    }
    function restore(event: PageTransitionEvent) {
      if (!event.persisted) return;
      hide();
      void verify().then(session => { if (requireSameWorkspace(session)) show(); })
        .catch(error => {
          if (error instanceof ApiError && error.status === 401) window.location.replace("/login");
          else window.location.reload();
        });
    }
    function checkVisible() {
      if (document.visibilityState !== "visible") return;
      void verify().then(requireSameWorkspace).catch(error => {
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
  }, [workspaceId]);
  return children;
}

export function notifySessionEnded() {
  try {
    for (const key of ["qe_research_mode", "qe_selected_symbol", "qe_strategy_plan"]) sessionStorage.removeItem(key);
    for (const key of Object.keys(sessionStorage)) if (key.startsWith("qe_source:")) sessionStorage.removeItem(key);
  } catch { /* Storage may be disabled. */ }
  try { localStorage.setItem("qe_session_ended", String(Date.now())); } catch { /* Storage may be disabled. */ }
}

export function endBrowserSession(destination = "/login") {
  notifySessionEnded();
  document.documentElement.classList.add("session-checking");
  window.location.replace(destination);
}
