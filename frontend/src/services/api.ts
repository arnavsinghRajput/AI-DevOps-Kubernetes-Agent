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
