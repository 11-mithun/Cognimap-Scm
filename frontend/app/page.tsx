import Link from "next/link";
import Image from "next/image";
import type { CSSProperties } from "react";
import Notice from "@/components/Notice";
import Journey from "@/components/landing/Journey";

// Server component: the whole page is static HTML. Interactivity is limited to two small client islands (SceneModel: lazy WebGL viewers,
// LandingMotion: optional smooth scroll and reveals), so the first paint and LCP do not wait for hydration.
const rise = (delay: number) => ({ "--d": `${delay}s` }) as CSSProperties;

const METRICS = ["Multi-tier visibility", "4 transport modes", "12 registered model types", "Constraint-checked allocation", "Evidence-first screening", "Policy-driven thresholds", "Remaining useful life"];
const SCENES: { id: string; kicker: string; title: string; body: string; model?: string; bullets?: string[] }[] = [
  { id: "problem", kicker: "The blind spot", title: "Most disruptions start below tier 1.", body: "A port strike, a flooded corridor, a sub-supplier failure: by the time it shows up in an order status, the plant is already exposed. CogniMap models the whole multi-tier network and scores it continuously.", model: "container" },
  { id: "twin", kicker: "Digital twin", title: "One live map of plants, suppliers, lanes and vehicles.", body: "Command map with offline and optional GPU rendering, clustered nodes, moving vehicles, network route comparisons and disruption propagation. Edit locations in classic map mode.", model: "truck", bullets: ["Road, rail, sea and air lanes", "Phone-as-vehicle tracking page", "Network route alternatives and optional OSRM road routing"] },
  { id: "predict", kicker: "Predict", title: "Risk, delay, price and failure come from trained models.", body: "LightGBM models with leakage-safe features, calibrated probabilities, SHAP explanations and an expected-loss figure in rupees. No hand-tuned risk weights, and every model reports its metrics against a baseline.", model: "ship", bullets: ["Delay, supplier failure, price quantile bands, demand", "Counterfeit and phantom-inventory/demand detectors", "Drift monitor and model registry"] },
  { id: "decide", kicker: "Decide", title: "Optimise the split, not just the supplier.", body: "A MILP optimiser balances landed cost, predicted delay, failure risk and carbon under capacity, MOQ, single-source caps and policy thresholds read from data tables, then independently re-verifies every solution.", model: "warehouse" },
  { id: "integrity", kicker: "Integrity", title: "Find phantom stock, ghost demand and risky brokers.", body: "Unsupervised detectors and a supervised counterfeit-risk model surface evidence-backed cases with a workflow: investigate, resolve, dismiss.", model: "chip" },
  { id: "compliance", kicker: "Comply", title: "PLI and indigenous-content tracking with the cheapest fix.", body: "Threshold tables are data, marked ‘verify source’ until reviewed. The optimiser prices the cost of closing a gap part by part.", model: "transformer" },
  { id: "mro", kicker: "Maintain", title: "Remaining-life predictions and a spares balancer.", body: "Per-asset RUL with failure probability, newsvendor spares targets and transfer-versus-buy decisions with carbon.", model: "engine" },
  { id: "carbon", kicker: "Carbon", title: "Every lane and lot carries its emissions.", body: "Versioned GLEC / India GHG factor tables, lot calculators and carbon cost in sourcing comparisons." },
  { id: "copilot", kicker: "Ask", title: "A copilot that cites its tools.", body: "Local LLM via Ollama with a read-only tool allow-list, input redaction and injection defences; falls back to structured answers when the model is offline." },
  { id: "swap", kicker: "Company-agnostic", title: "Swap the company pack; everything adapts.", body: "Daimler commercial vehicles, Hitachi Energy, Bosch and a Zoho IT-hardware pack share one engine. Swapping regenerates, validates, loads transactionally, retrains and re-places every node on the map.", bullets: ["daimler", "hitachi", "bosch", "zoho"] },
  { id: "trust", kicker: "Honest by design", title: "Synthetic data, labelled everywhere.", body: "No real company data is used or claimed. Roles are enforced server-side on every route and stream, with CSRF protection, rate limits, an audit trail and a local practice mode for workflow records." },
];

export default function Landing() {
  return (
    <main id="main" className="journey-page">
      <Journey />
      <a href="#problem" className="skip-link">Skip to the tour</a>
      <header className="journey-topbar"><Link href="/" className="journey-brand"><span aria-hidden="true">◇</span> CogniMap<span className="text-slate-400">/SCM</span></Link><nav aria-label="Landing navigation"><a href="#problem">Explore</a><Link href="/credits">Credits</Link><Link href="/login" className="journey-top-action">Launch workspace ↗</Link></nav></header>
      <div data-hero className="relative flex min-h-screen items-center overflow-hidden">
        <Image data-hero-img src="/img/india-relief-interim.webp" alt="" aria-hidden="true" fill priority unoptimized sizes="100vw" className="object-cover opacity-[0.55]" />
        <div className="absolute inset-0 bg-linear-to-b/srgb from-ink-950/40 via-ink-950/70 to-ink-950" aria-hidden="true" />
        <div className="journey-hero-poster" aria-hidden="true"><Image src="/img/posters/container.webp" alt="" fill unoptimized sizes="50vw" /></div><div className="journey-hero-copy relative mx-auto max-w-5xl px-6">
          <p className="journey-eyebrow hero-fade mb-3 text-sm uppercase tracking-[0.3em] text-accent">CogniMap-SCM</p>
          <h1 className="hero-rise text-4xl font-bold leading-tight md:text-6xl md:leading-none" style={rise(0.08)}>See the supply chain<br />your suppliers can’t show you.</h1>
          <p className="hero-fade mt-5 max-w-2xl text-lg text-slate-300" style={rise(0.2)}>A multi-tier resilience platform for Indian manufacturers: digital-twin map, ML risk scoring, split-sourcing optimiser, compliance and carbon, with a company-agnostic engine.</p>
          <div className="hero-fade mt-8 flex flex-wrap gap-3" style={rise(0.3)}><Link href="/login" className="btn btn-primary px-5 py-2.5 text-base">Enter the platform</Link><a href="#problem" className="btn px-5 py-2.5 text-base">Take the tour</a></div><p className="mt-3 text-xs text-slate-400">Free offline practice mode available on the sign-in screen.</p>
          <div className="journey-hero-stats hero-fade"><span><b>12</b> model types</span><span><b>7</b> company packs</span><span><b>0</b> paid APIs</span></div><div className="hero-fade mt-6 max-w-xl" style={rise(0.4)}><Notice /></div>
        </div>
      </div>
      {SCENES.map((s, i) => (
        <section key={s.id} id={s.id} className={s.model ? "journey-chapter" : "journey-epilogue mx-auto max-w-6xl px-6 py-24"}>
          <div className="journey-copy"><div className="journey-chapter-rule" aria-hidden="true"/>
            <div className="mb-2 text-xs uppercase tracking-[0.25em] text-accent">{String(i + 1).padStart(2, "0")} · {s.kicker}</div>
            <h2 className="text-3xl font-semibold leading-snug">{s.title}</h2>{s.model&&<div className="journey-metric">{METRICS[i]}</div>}<p className="journey-description mt-4 text-slate-300">{s.body}</p>
            {s.bullets && <ul className="mt-4 flex flex-wrap gap-2">{s.bullets.map((b) => <li key={b} className="rounded-full border border-ink-600 px-3 py-1 text-sm text-slate-300">{b}</li>)}</ul>}
          </div>
          {s.model && <div className="journey-static" aria-hidden="true"><Image src={`/img/posters/${s.model}.webp`} alt="" width={640} height={400} unoptimized/></div>}
        </section>
      ))}
      <section className="journey-epilogue mx-auto max-w-6xl px-6 py-20"><p className="journey-eyebrow text-xs text-accent uppercase tracking-widest">From insight to action</p><h2 className="text-3xl font-semibold mt-3">A connected planning workspace.</h2><div className="journey-feature-grid grid gap-4 mt-6 md:grid-cols-3">{[["01 / Locate","Command map","Explore real geographic backgrounds and synthetic network layers."],["02 / Stress","Simulation Studio","Trace tier-by-tier disruption and compare open-order exposure."],["03 / Decide","Route intelligence","Compare network cost, time, emissions and risk; save decisions for review."]].map(([k,t,b])=><article className="journey-feature" key={k}><p className="text-xs text-accent">{k}</p><h3 className="text-xl font-semibold mt-3">{t}</h3><p className="text-sm text-slate-300 mt-2">{b}</p></article>)}</div></section><footer className="mx-auto max-w-5xl px-6 py-16 text-center"><Link href="/login" className="btn btn-primary px-6 py-3 text-base">Open the platform</Link><div className="mt-6"><Notice /></div></footer>
    </main>
  );
}
