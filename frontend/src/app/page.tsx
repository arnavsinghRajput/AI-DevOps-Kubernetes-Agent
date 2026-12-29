"use client";

import { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import Home from "@/components/Home";

export default function Page() {
  const [client] = useState(() => new QueryClient());
  return <QueryClientProvider client={client}><Home /></QueryClientProvider>;
}
