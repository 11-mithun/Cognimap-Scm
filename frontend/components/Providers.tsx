"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {ApiError} from "@/lib/api";
import { useState, ReactNode } from "react";
export default function Providers({ children }: { children: ReactNode }) {
  const [qc] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: (count,error) => count < 1 && (!(error instanceof ApiError)||error.status===0||error.status>=500), refetchOnWindowFocus: false, gcTime: 120_000 } } }));
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}
