# AI Kubernetes Agent

The homepage checks FastAPI availability. Use POST /investigate for on-demand
cluster evidence. The investigation needs cluster access. Optional AI diagnosis uses OpenRouter.

## Start

Open Docker Desktop. From the folder containing this README, run

```sh
docker compose up --build
```

The first build downloads dependencies. Once both services start, open
[the homepage](http://localhost:3000). **Ready** means the browser received a
healthy response from the API. It says nothing about cluster health.

- [Health endpoint](http://localhost:8000/health)
- [Interactive API docs](http://localhost:8000/docs)

To check both services from a second terminal in this folder, run
`python3 docs/check.py`. Stop the stack with Ctrl+C or `docker compose down`.
If a port is busy, stop the other app using port 3000 or 8000 and retry.

## Settings

Use Docker Compose 2.24 or newer. Configure one provider before building.

### InsForge dashboard

1. Use a dedicated InsForge project. Enable email and password login, create a confirmed operator account and restrict public registration. Every signed-in operator can inspect the same cluster.
2. In Realtime, create the channel pattern `investigations:%`. Run [dashboard.sql](insforge/dashboard.sql) once in the SQL editor. Check that no other permissive channel policy grants broader access. The trigger sends a run ID only; the dashboard reads the latest ten rows under the user’s own session. Raw cluster evidence is not saved.
3. Set `INSFORGE_URL` in `backend/.env` to the project base URL without `/api`. Set `NEXT_PUBLIC_INSFORGE_URL` to the same URL and `NEXT_PUBLIC_INSFORGE_ANON_KEY` to the public anon key in the root `.env` for Compose or `frontend/.env.local` for npm. Never use an admin key here. Allow the frontend origin in InsForge.
4. Rebuild both services, sign in and choose **Investigate Cluster**. Open a second tab to check live updates, reload to verify session and history, then sign in as another operator to verify isolation. The model and Kubernetes setup below are unchanged.

### Existing Supabase installations

Leave the InsForge variables empty to keep the existing provider. Accounts and history are not copied between projects.

1. Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in backend/.env.
2. Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
   in the repository root .env for Docker builds or frontend/.env.local for npm.
3. Review and apply the migration in supabase/migrations to enable history
   and Realtime. It stores progress and diagnosis under the signed-in user's
   ID with row-level security. Raw evidence is excluded from history.
4. Sign in with a Supabase Auth email/password user from this project.
   Every registered user of this project can investigate the same cluster.
   Restrict registration to trusted operators before allowing access.
   Keep the API on localhost. Select **New here? Sign up** to create an account
   if registration is enabled. Follow the email confirmation link if prompted.

The backend/.env file follows backend/.env.example. Leave the model or key blank for evidence-only mode. Never put secrets in frontend variables.

Next.js reads frontend/.env.local for development outside Docker. Compose
uses the same default API address. To change it for a Docker build, set
NEXT_PUBLIC_API_BASE_URL in the terminal before building. Use an address
reachable from your browser. FastAPI allows http://localhost:3000 by default.
Set FRONTEND_ORIGIN in backend/.env if the browser origin changes.

## Project map

- backend/app/api and core contain HTTP routes and settings.
- backend/app/kubernetes and services collect evidence. ai generates an advisory diagnosis.
- frontend/src contains the Next.js UI, API client, React Query hook and types.
- docs contains the smoke test. prompts is reserved for future instructions.

Investigations run only on request. This version has no cluster
watcher. FastAPI verifies the bearer token through the configured authentication provider before collecting evidence.

## Step 02 — Collect Kubernetes evidence

The backend includes kubectl v1.35.0. The default Compose stack has no cluster
credentials. A request without cluster access returns HTTP 503 with errors.
Use Investigate Cluster on the signed-in dashboard. Unauthenticated requests return 401.

### Choose a cluster

Sign in and select a context under **Kubernetes clusters**. Clicking a name starts
an investigation immediately. **Investigate Cluster** repeats the selected target.
Refresh after changing kubeconfig. The protected `GET /clusters` returns only
context names. FastAPI validates `POST /investigate?context=...` against that list
and pins every read to the selected context without switching your shell's default.
Older clients omitting the context still use the backend default.

The dashboard lists the **backend's** kubeconfig, not arbitrary browser files.
For all local contexts, run the backend on the host with your trusted kubeconfig
(kubectl uses KUBECONFIG or ~/.kube/config when KUBECONFIG_PATH is empty), or mount
a read-only multi-context file as below. The Kind helper intentionally supplies
only the demo reader. Every signed-in operator can inspect every configured
context, so include only clusters those operators are allowed to read.

### Connect a cluster

Use a trusted, self-contained kubeconfig dedicated to read-only access. It must
be readable by container user 10001, contain a current context and use an API
server address reachable from Docker. Inside Docker, localhost points to the
container. External login helpers and host certificate paths are not bundled.
Use credentials with list access across namespaces to pods, events, deployments,
services and EndpointSlices, plus get access to pods and pods/log. Do not grant
write access. Keep the file outside the repository.

From the project directory, replace the example path with your file location.

```sh
export KUBECONFIG_PATH="$HOME/.kube/agent-readonly"
docker compose -f docker-compose.yml -f compose.cluster.yml up --build -d
# Open http://localhost:3000 and click Investigate Cluster.
```

The override mounts just that file read-only. To disconnect, run
`docker compose up -d --force-recreate --no-deps backend` without the override.
For direct Uvicorn development, set KUBECONFIG_PATH in backend/.env instead.

### Reading the response

- success means all requested commands completed. Check the findings for unhealthy resources.
- partial means some commands failed. Check errors and treat missing data as unknown.
- error (503) means the cluster could not be inspected. A concurrent request returns 429.

The endpoint reads all namespaces on demand. It flags ContainerCreating using
a five-minute pod age threshold, not a measured state duration. Logs cover up
to eight affected containers, five matching lines each. DNS evidence comes
from events and logs only. Selector checks compare labels within a namespace.
Service existence describes the discovered inventory. No expected service list
or active DNS probe is assumed.

Keep this API on localhost. Filtering cannot remove all secrets
from logs and events. Review results before sharing them.

### Reconnect the local Kind demo cluster

The local cluster uses context `kind-kubernetes-demo-cluster` and Docker network
`kind`. The reader permissions in `infra/kind/reader.yaml` are already installed.
From this directory, run these commands after the one-hour credential expires
or after restarting with the default Compose file.

```sh
sh infra/kind/connect.sh
# Open http://localhost:3000 and click Investigate Cluster.
```

The script replaces only the dedicated file
`~/.kube/ai-kubernetes-agent-kind.config` and recreates the backend with that
file mounted read-only. It does not switch your current kubectl context.
If the cluster is recreated, first reinstall the reader permissions with
`kubectl --context=kind-kubernetes-demo-cluster create -f infra/kind/reader.yaml`.
The homepage health indicator checks FastAPI even if the credential has expired.

### Test failures on local Kind

With the Kind reader connected, a configured OpenRouter model, and jq installed,
run `sh infra/kind/failures.sh` or append one case: `crash`, `image`, `memory`,
or `selector`. This creates and deletes temporary namespaces on the local demo
cluster. It uses BusyBox, a 20 MiB container limit for the memory case, and no
pod API credentials. Run on a quiet test cluster: the model prioritizes one
problem across **all** namespaces. Each case sends filtered evidence to OpenRouter
and can incur usage charges.

The suite calls FastAPI in a separate test process with real kubectl and model
calls, replacing authentication and history writes only in that process. It checks
the six progress stages, evidence and diagnosis keywords. A crash can appear as
Error with repeated BackOff events. For hosted validation, sign in, select a
cluster, check live steps, reload and reopen the saved result. Check another
account cannot see it. If history reports PGRST205, verify the migration under
supabase/migrations is applied and the table is exposed by the Data API.
The public Supabase key is not an OpenRouter credential.

### Liveness and readiness

Each POST /investigate includes investigation.probes for active pods. Containers
report probe configuration, current readiness and cumulative restart count.
The latest 50 matching Kubernetes event groups show retained probe failures.
A null failure_events value means events were unavailable. An empty list means
no matching events were observed. Past failures can persist after recovery.
Restarts alone cannot establish a liveness failure. The agent does not run
probe commands, call probe URLs or poll the cluster in the background.

### Step 03 — AI diagnosis

Set OPENROUTER_API_KEY and OPENROUTER_MODEL in the private backend/.env file.
Use an OpenRouter-compatible key and a model supporting JSON object responses
(e.g. openai/gpt-4.1-mini). Rebuild the Kind backend with
`sh infra/kind/connect.sh` after changes. Keep the endpoint local.

Each POST /investigate with usable evidence and both settings populated sends
filtered Kubernetes evidence to OpenRouter and its model provider. This may
incur charges. Resource names and log excerpts can still contain sensitive
information. Filtering is best effort. Disable AI by clearing the model and
recreating the backend if the cluster data cannot be shared.

The original status, investigation and errors describe evidence collection.
ai_status describes the model call. On success, diagnosis contains root_cause,
explanation, fix, kubectl_command, prevention, confidence and confidence_reason.
Confidence is a model estimate, capped at 60 for partial evidence, not a
calibrated probability. Review all advice before acting. Commands never run.
A null diagnosis means no_evidence, not_configured, unavailable or invalid_response.
