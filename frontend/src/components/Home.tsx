"use client";
import { useEffect, useState } from "react";
import { forge } from "@/services/insforge";
import { db } from "@/services/supabase";
import Dashboard from "./Dashboard";

export default function Home() {
  const [session, setSession] = useState<{ user: { id: string }; access_token?: string } | null | undefined>();
  const [notice, setNotice] = useState("");
  const [signup, setSignup] = useState(false);
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (forge) {
      const client = forge;
      let disposed = false;
      async function restore() {
        const { data } = await client.auth.getCurrentUser();
        if (!disposed) setSession(data?.user ? { user: data.user } : null);
      }
      void restore();
      const unsubscribe = client.auth.onAuthStateChange((event) => {
        if (event === "signedOut") setSession(null);
      });
      return () => { disposed = true; unsubscribe(); };
    }
    if (!db) return;
    const { data } = db.auth.onAuthStateChange((_, next) => {
      setSession(next);
      if (next) {
        setSignup(false);
        setConfirmation("");
      }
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
                const { error } = forge ? await forge.auth.signOut() : await db!.auth.signOut({ scope: "local" });
                if (!error) setSession(null);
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
            <h1>{signup ? "Create account" : "Sign in"}</h1>
            <p>Troubleshoot Kubernetes with AI</p>
            {!db && !forge ? (
              <p>InsForge configuration is missing.</p>
            ) : session === undefined ? (
              <p>Checking session…</p>
            ) : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  const form = e.currentTarget;
                  const fields = new FormData(form);
                  const credentials = {
                    email: String(fields.get("email")).trim(),
                    password: String(fields.get("password")),
                  };
                  setBusy(true);
                  setNotice("");
                  setConfirmation("");
                  try {
                    if (forge) {
                      const { data, error } = await forge.auth.signInWithPassword(credentials);
                      if (error || !data?.user) setNotice("Sign-in failed. Check your credentials and connection.");
                      else setSession({ user: data.user });
                    } else if (signup) {
                      const { data, error } = await db!.auth.signUp({
                        ...credentials,
                        options: { emailRedirectTo: window.location.origin },
                      });
                      if (error) {
                        setNotice(
                          error.code === "signup_disabled"
                            ? "Registration is disabled for this workspace. Contact the administrator."
                            : error.message,
                        );
                      } else if (!data.session) {
                        form.reset();
                        setSignup(false);
                        setConfirmation(
                          "Check your inbox for a confirmation link. After confirming your email, sign in here.",
                        );
                      }
                    } else {
                      const { error } =
                        await db!.auth.signInWithPassword(credentials);
                      if (error)
                        setNotice(
                          error.code === "email_not_confirmed"
                            ? "Confirm your email before signing in."
                            : "Sign-in failed. Check your credentials and connection.",
                        );
                    }
                  } catch {
                    setNotice("Could not reach the sign-in service. Please try again.");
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
                    key={signup ? "new" : "existing"}
                    autoComplete={signup ? "new-password" : "current-password"}
                    minLength={signup ? 8 : undefined}
                    required
                  />
                </label>
                {signup && <p>Use at least 8 characters.</p>}
                <button disabled={busy}>
                  {signup
                    ? busy
                      ? "Creating account…"
                      : "Create account →"
                    : busy
                      ? "Signing in…"
                      : "Sign in →"}
                </button>
                <p role="alert">{notice}</p>
                {confirmation && <p role="status">{confirmation}</p>}
                {!forge && <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={() => {
                    setSignup(!signup);
                    setNotice("");
                    setConfirmation("");
                  }}
                >
                  {signup
                    ? "Already have an account? Sign in"
                    : "New here? Sign up"}
                </button>}
              </form>
            )}
          </section>
        </main>
      )}
    </>
  );
}
