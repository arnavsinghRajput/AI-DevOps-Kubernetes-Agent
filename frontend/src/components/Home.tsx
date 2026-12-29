"use client";
import { useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { db } from "@/services/supabase";
import Dashboard from "./Dashboard";

export default function Home() {
  const [session, setSession] = useState<Session | null | undefined>();
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!db) return;
    const { data } = db.auth.onAuthStateChange((_, next) => {
      setSession(next);
      setNotice("");
    });
    return () => data.subscription.unsubscribe();
  }, []);
  return (
    <>
      <header>
        <nav>
          <strong>
            <span className="mark">⬡</span> AI Kubernetes Agent
          </strong>
          {session && (
            <button
              className="secondary"
              onClick={async () => {
                const { error } = await db!.auth.signOut({ scope: "local" });
                if (error) setNotice("Could not sign out. Please retry.");
              }}
            >
              Sign out
            </button>
          )}
        </nav>
      </header>
      {session ? (
        <>
          <div role="alert">{notice}</div>
          <Dashboard key={session.user.id} session={session} />
        </>
      ) : (
        <main className="login">
          <section>
            <small>WORKSPACE ACCESS</small>
            <h1>Sign in</h1>
            <p>Troubleshoot Kubernetes with AI</p>
            {!db ? (
              <p>Supabase configuration is missing.</p>
            ) : session === undefined ? (
              <p>Checking session…</p>
            ) : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  const fields = new FormData(e.currentTarget);
                  setBusy(true);
                  setNotice("");
                  try {
                    const { error } = await db!.auth.signInWithPassword({
                      email: String(fields.get("email")),
                      password: String(fields.get("password")),
                    });
                    if (error)
                      setNotice(
                        "Sign-in failed. Check your credentials and connection.",
                      );
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <label>
                  Email address
                  <input
                    type="email"
                    name="email"
                    autoComplete="email"
                    required
                  />
                </label>
                <label>
                  Password
                  <input
                    type="password"
                    name="password"
                    autoComplete="current-password"
                    required
                  />
                </label>
                <button disabled={busy}>
                  {busy ? "Signing in…" : "Sign in →"}
                </button>
                <p role="alert">{notice}</p>
                <p>Use the email and password for your agent account.</p>
              </form>
            )}
          </section>
        </main>
      )}
    </>
  );
}
