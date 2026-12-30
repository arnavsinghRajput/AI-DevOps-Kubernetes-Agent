import { useEffect, useState } from "react";
import { forge } from "@/services/insforge";
type Session = { user: { id: string }; access_token?: string };
import { useQuery } from "@tanstack/react-query";
import { db } from "@/services/supabase";
import { investigate, clusters, requestError } from "@/services/api";
import { useHealth } from "@/hooks/useHealth";
import type { Run, Diagnosis } from "@/types/run";

const steps = [
  "Checking pods & probes",
  "Reading logs",
  "Analyzing events",
  "Inspecting deployments",
  "Checking networking",
  "AI reasoning",
];
const statuses: Record<string, string> = {
  complete: "Completed",
  failed: "Failed",
  running: "In progress",
  partial: "Partial",
  no_ai: "No diagnosis",
};

function Finding({ value: d }: { value: Diagnosis }) {
  return (
    <>
      <div className="row">
        <small>ROOT CAUSE</small>
        <b>{d.confidence}% confidence</b>
      </div>
      <h2>{d.root_cause}</h2>
      <h3>Explanation</h3>
      <p>{d.explanation}</p>
      <h3>Suggested fix</h3>
      <p>{d.fix}</p>
      {d.kubectl_command && <><h3>kubectl command</h3><pre>{d.kubectl_command}</pre></>}
      <h3>Prevention</h3>
      <p>{d.prevention}</p>
      <p>{d.confidence_reason}</p>
    </>
  );
}

export default function Dashboard({ session }: { session: Session }) {
  const user = session.user.id;
  const health = useHealth();
  const tokenForRequest = async () => forge ? forge.getHttpClient().getValidAccessToken() : session.access_token;
  const clusterList = useQuery({
    queryKey: ["clusters", user], retry: false, gcTime: 0,
    queryFn: async () => clusters((await tokenForRequest()) ?? ""),
  });
  const [target, setTarget] = useState("");
  const [healthy, setHealthy] = useState(false);
  const names = clusterList.data ?? [];
  const chosen = names.includes(target) ? target : names.length === 1 ? names[0] : "";
  const [runs, setRuns] = useState<Run[]>([]);
  const [active, setActive] = useState("");
  const [selected, setSelected] = useState("");
  const [diagnosis, setDiagnosis] = useState<Diagnosis | null>(null);
  const [notice, setNotice] = useState("");
  const [live, setLive] = useState(false);
  const [historyError, setHistoryError] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    if (forge) {
      const socket = forge.realtime;
      const channel = "investigations:" + user;
      let stopped = false;
      const refresh = () => setReload((v) => v + 1);
      const offline = () => setLive(false);
      socket.on("investigation_changed", refresh);
      socket.on("disconnect", offline);
      const subscribe = () => void socket.subscribe(channel).then(({ ok }) => {
        if (!stopped) { setLive(ok); refresh(); }
      });
      socket.on("connect", subscribe);
      if (socket.isConnected) subscribe();
      else void socket.connect().catch(offline);
      return () => {
        stopped = true;
        socket.off("investigation_changed", refresh);
        socket.off("disconnect", offline);
        socket.off("connect", subscribe);
        socket.unsubscribe(channel);
      };
    }
    const client = db!;
    let disposed = false;
    const channel = client
      .channel("runs-" + user)
      .on(
        "postgres_changes",
        {
          event: "*",
          schema: "public",
          table: "agent_investigations",
          filter: "user_id=eq." + user,
        },
        (payload) => {
          const row = payload.new as Run;
          if (disposed || row.user_id !== user) return;
          setRuns((old) =>
            [row, ...old.filter((x) => x.id !== row.id)]
              .sort((a, b) => b.created_at.localeCompare(a.created_at))
              .slice(0, 10),
          );
        },
      )
      .subscribe((status) => {
        if (disposed) return;
        setLive(status === "SUBSCRIBED");
        if (status === "SUBSCRIBED") setReload((v) => v + 1);
      });

    return () => {
      disposed = true;
      void client.removeChannel(channel);
    };
  }, [user]);
  useEffect(() => {
    let stopped = false;
    async function refresh() {
      const { data, error } = forge
        ? await forge.database.from("agent_investigations").select("*")
            .eq("user_id", user).order("created_at", { ascending: false }).limit(10)
        : await db!
        .from("agent_investigations")
        .select("*")
        .eq("user_id", user)
        .order("created_at", { ascending: false })
        .limit(10);
      if (stopped) return;
      if (data) setRuns(data);
      setHistoryError(Boolean(error));
    }
    void refresh();
    const timer = active && !live ? setInterval(refresh, 4000) : undefined;
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [active, reload, user, live]);
  async function start(context: string) {
    if (!context || active) return;
    setTarget(context);
    setHealthy(false);
    const id = crypto.randomUUID();
    setActive(id);
    setSelected(id);
    setDiagnosis(null);
    setNotice("");
    try {
      const token = await tokenForRequest();
      if (!token) { setNotice("Session expired. Sign in again."); return; }
      const data = await investigate(id, token, context);
      setHealthy(data.healthy && (!data.diagnosis || /^no failure observed[.!]?$/i.test(data.diagnosis.root_cause)));
      setDiagnosis(data.diagnosis ?? null);
      setNotice(
        [
          data.status === "partial" ? "Some checks failed. Verify cluster access and kubectl permissions." : "",
          !data.diagnosis
            ? data.ai_status === "not_configured"
              ? "AI is not configured. Check the OpenRouter key and model."
              : data.ai_status === "invalid_response"
                ? "The AI returned an unreadable diagnosis. Please retry."
                : "OpenRouter is unavailable. Check the model, API key and credits, then retry."
            : "",
          !data.history_saved ? "History could not be saved." : "",
        ]
          .filter(Boolean)
          .join(" "),
      );
    } catch (e) {
      setNotice(requestError(e));
    } finally {
      setActive("");
      setReload((v) => v + 1);
    }
  }
  const current = runs.find((r) => r.id === selected);
  const stage = diagnosis ? 6 : (current?.stage ?? 0);
  const finding = diagnosis ?? current?.diagnosis;
  return (
    <main>
      <div className="row hero">
        <div>
          <small>CLUSTER OVERVIEW</small>
          <h1>Investigations</h1>
          <p>
            All namespaces · System Status:{" "}
            {health.isPending
              ? "Checking…"
              : health.isSuccess
                ? "Ready"
                : "Unavailable"}
          </p>
        </div>
        <button onClick={() => start(chosen)} disabled={!!active || !chosen}>
          {active ? "Investigating Kubernetes Cluster…" : "Investigate Cluster →"}
        </button>
      </div>
      <section className="clusters">
        <div className="row">
          <h2>Kubernetes clusters</h2>
          <button className="link" disabled={!!active || clusterList.isFetching} onClick={() => clusterList.refetch()}>Refresh</button>
        </div>
        {clusterList.isPending ? <p>Loading clusters…</p> : clusterList.error ? (
          <p role="alert">{requestError(clusterList.error)}</p>
        ) : <p>Click a context to investigate all namespaces.</p>}
        {names.map(name => <button key={name} className="context" aria-pressed={chosen === name}
          disabled={!!active} onClick={() => start(name)}>{name}</button>)}
      </section>
      {notice && <p role="alert">{notice}</p>}
      <div className="gridbox">
        <section aria-live="polite">
          <div className="row">
            <h2>Progress</h2>
            <small>{live && !historyError ? "● LIVE" : "OFFLINE"}</small>
          </div>
          {steps.map((label, i) => (
            <div
              key={label}
              className={
                "step " +
                (i < stage ? "done" : active && i === stage ? "now" : "")
              }
            >
              <span>
                {i < stage ? "✓" : active && i === stage ? "●" : i + 1}
              </span>
              {label}
            </div>
          ))}
          <p>
            {active
              ? "Investigation in progress"
              : finding
                ? "Diagnosis available"
                : current
                  ? statuses[current.status]
                  : "Awaiting investigation"}
          </p>
        </section>
        <section aria-live="polite">
          {healthy ? (
            <><h2>No critical Kubernetes issues detected.</h2><p>Cluster appears healthy.</p></>
          ) : finding ? (
            <Finding value={finding} />
          ) : (
            <>
              <h2>Diagnosis</h2>
              <div className="empty">
                <strong>
                  {active
                    ? "Gathering evidence…"
                    : selected
                      ? "No diagnosis available"
                      : "No investigation selected"}
                </strong>
                <p>
                  {active
                    ? "Results will appear here."
                    : "Start an investigation or select a previous result below."}
                </p>
              </div>
            </>
          )}
        </section>
      </div>
      <section>
        <h2>Recent investigations</h2>
        {historyError ? (
          <p role="alert">
            History unavailable. Check your database setup.{" "}
            <button
              className="secondary"
              onClick={() => setReload((v) => v + 1)}
            >
              Retry
            </button>
          </p>
        ) : !runs.length ? (
          <p>No investigations yet.</p>
        ) : (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Time",
                    "Root cause",
                    "Namespace",
                    "Confidence",
                    "Status",
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr
                    key={r.id}
                    className={selected === r.id ? "selected" : ""}
                  >
                    <td>{new Date(r.created_at).toLocaleString()}</td>
                    <td>
                      <button
                        className="link"
                        disabled={!!active}
                        onClick={() => {
                          setSelected(r.id);
                          setHealthy(false);
                          setDiagnosis(null);
                          setNotice("");
                        }}
                      >
                        {r.root_cause || "View run"}
                      </button>
                    </td>
                    <td>{r.namespace}</td>
                    <td>{r.confidence == null ? "—" : r.confidence + "%"}</td>
                    <td>{statuses[r.status]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
