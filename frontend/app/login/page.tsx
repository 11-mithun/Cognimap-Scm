"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api, setDemo } from "@/lib/api";
import Notice from "@/components/Notice";

export default function Login() {
  const r = useRouter();
  const [email, setEmail] = useState(""); const [password, setPassword] = useState(""); const [code, setCode] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const go = async (fn: () => Promise<unknown>) => { setBusy(true); setErr(""); setDemo(false); try { await fn(); r.push("/control"); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); } };
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center gap-4 p-6">
      <h1 className="text-2xl font-semibold">Sign in to <span className="text-accent">CogniMap-SCM</span></h1>
      <form className="card flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); go(() => api("/auth/login", { method: "POST", json: { email, password } })); }}>
        <label className="text-sm">Email<input className="input mt-1 w-full" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" required /></label>
        <label className="text-sm">Password<input type="password" className="input mt-1 w-full" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required /></label>
        <button className="btn btn-primary justify-center" disabled={busy}>Sign in</button>
      </form>
      <form className="card flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); go(() => api("/auth/demo", { method: "POST", json: { code } })); }}>
        <div className="text-sm font-medium">Read-only demo access</div>
        <input className="input" placeholder="Access code (shared privately)" value={code} onChange={(e) => setCode(e.target.value)} aria-label="demo access code" />
        <button className="btn justify-center" disabled={busy || !code}>Enter demo</button>
      </form>
      <button className="btn justify-center" onClick={() => { setDemo(true); r.push("/control"); }}>Open offline snapshot (no backend needed)</button>
      {err && <div role="alert" className="rounded-sm border border-danger/40 bg-danger/10 p-2 text-sm text-danger">{err}</div>}
      <Notice />
    </main>
  );
}
