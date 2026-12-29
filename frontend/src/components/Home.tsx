"use client";

import { useState } from "react";
import { useHealth } from "@/hooks/useHealth";

export default function Home() {
  const health = useHealth();
  const [showHint, setShowHint] = useState(false);
  const status = health.isPending ? "Checking…" : health.isError ? "Unavailable" : "Ready";

  return (
    <main className="grid min-h-screen place-items-center bg-slate-50 px-5 text-center text-slate-950">
      <section className="w-full max-w-xl rounded-3xl border border-slate-200 bg-white px-6 py-14 shadow-sm">
        <svg aria-hidden="true" viewBox="0 0 64 64" className="mx-auto mb-7 size-16 rounded-2xl bg-blue-600" fill="none" stroke="white" strokeWidth="3">
          <path d="M32 18 16 45h32zM32 18v16m0 0-16 11m16-11 16 11"/>
          {[ [32,18], [16,45], [48,45], [32,34] ].map(([x,y]) =>
            <circle key={y*64+x} cx={x} cy={y} r="5" fill="#2563eb" />
          )}
        </svg>
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">AI Kubernetes Agent</h1>
        <p className="mt-3 text-slate-600">Troubleshoot Kubernetes with AI</p>
        <button className="mt-8 cursor-pointer rounded-xl bg-blue-600 px-7 py-3 font-medium text-white hover:bg-blue-700" onClick={() => setShowHint(true)}>
          Investigate Cluster
        </button>
        {showHint && <p role="status" className="mt-4 text-sm text-slate-600">Cluster investigation is coming soon. No cluster was accessed.</p>}
        <p role="status" className="mt-7 text-sm text-slate-600">
          <span className={health.isSuccess ? "text-emerald-600" : "text-amber-600"}>● </span>
          System Status: {status}
          {health.isError && <button className="ml-3 underline" onClick={() => health.refetch()}>Retry</button>}
        </p>
      </section>
    </main>
  );
}
