"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";

export const useGet = <T = any>(key: string[], path: string, opts: { enabled?: boolean; refetchInterval?: number } = {}) =>
  useQuery<T>({ queryKey: key, queryFn: ({signal}) => api<T>(path,{signal}), staleTime: 15_000, ...opts });

export function useSend<T = any, B = unknown>(method: "POST" | "PATCH" | "PUT" | "DELETE", path: string | ((b: B) => string), invalidate: string[] = []) {
  const qc = useQueryClient();
  return useMutation<T, Error, B>({
    mutationFn: (b) => api<T>(typeof path === "function" ? path(b) : path, { method, json: b }),
    onSuccess: () => invalidate.forEach((k) => qc.invalidateQueries({ queryKey: [k] })),
  });
}
