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

export async function investigate(id: string, token: string) {
  const { data } = await api.post("/investigate", null, {
    params: { run_id: id },
    headers: { Authorization: "Bearer " + token },
    timeout: 210000,
  });
  if (!data?.status || data.run_id !== id || !data.investigation) {
    throw new Error("The server returned an incomplete response.");
  }
  return data;
}
