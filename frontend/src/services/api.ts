import axios from "axios";
import type { Health } from "@/types/health";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000",
  timeout: 5000,
});

export async function getHealth() {
  const { data } = await api.get<Health>("/health");
  if (data.status !== "healthy" || data.service !== "ai-kubernetes-agent") {
    throw new Error("Unexpected health response");
  }
  return data;
}

export async function investigate(id: string, token: string, context: string) {
  const { data } = await api.post("/investigate", null, {
    params: { run_id: id, context },
    headers: { Authorization: "Bearer " + token },
    timeout: 210000,
  });
  if (!data?.status || data.context !== context || data.run_id !== id || !data.investigation) {
    throw new Error("The server returned an incomplete response.");
  }
  return data;
}

export async function clusters(token: string): Promise<string[]> {
  const { data } = await api.get("/clusters", {
    headers: { Authorization: "Bearer " + token },
    timeout: 18000,
  });
  if (!Array.isArray(data?.contexts) || !data.contexts.length)
    throw new Error("No clusters returned");
  return data.contexts;
}

export function requestError(error: unknown) {
  if (!axios.isAxiosError(error)) return "Incomplete response. Refresh and try again.";
  if (error.code === "ECONNABORTED") return "Request timed out. Check history before retrying.";
  const status = error.response?.status;
  const detail = error.response?.data?.detail;
  if (status === 401 || status === 403) return "Access denied. Sign in again or check your permissions.";
  if (status === 429) return "Another investigation is running. Please try again shortly.";
  if (status === 400) return "Cluster not found. Refresh the cluster list.";
  if (status === 503) {
    if (typeof detail === "string" && /sign-in|Authentication/.test(detail))
      return "Cannot verify your session. Check authentication settings and retry.";
    return "Unable to connect to Kubernetes. Check the kubeconfig path, cluster access and kubectl permissions.";
  }
  return "Cannot reach the investigation service. Check the API connection and retry.";
}
