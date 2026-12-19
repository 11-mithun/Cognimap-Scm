"use client";
import { useEffect } from "react";

// Progressive enhancement for the landing page: Lenis smooth scrolling plus GSAP ScrollTrigger (hero parallax, scene reveals).
// The page is complete without it. It is skipped for prefers-reduced-motion and Save-Data, and its chunks are fetched only after the
// page has loaded and gone idle, so they never compete with the first paint. Reveals animate opacity/transform only (no layout shift,
// content stays in the accessibility tree and in find-in-page).
export default function LandingMotion() {
  useEffect(() => {
    const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || conn?.saveData) return;
    let cancelled = false; let cleanup = () => {};
    const start = async () => {
      const [{ default: gsap }, { ScrollTrigger }, { default: Lenis }] = await Promise.all([import("gsap"), import("gsap/ScrollTrigger"), import("lenis")]);
      if (cancelled) return;
      gsap.registerPlugin(ScrollTrigger);
      const lenis = new Lenis({ lerp: 0.12 });
      const tick = (t: number) => lenis.raf(t * 1000);
      lenis.on("scroll", ScrollTrigger.update); gsap.ticker.add(tick); gsap.ticker.lagSmoothing(0);
      // In-page tour link: scroll smoothly. The skip link keeps native behaviour so focus moves with it.
      const onClick = (e: MouseEvent) => {
        const a = (e.target as Element | null)?.closest<HTMLAnchorElement>("a[data-smooth]"); const href = a?.getAttribute("href");
        const target = href ? document.querySelector<HTMLElement>(href) : null; if (!target) return;
        e.preventDefault(); lenis.scrollTo(target, { offset: -8 }); history.replaceState(null, "", href);
      };
      document.addEventListener("click", onClick);
      const img = document.querySelector<HTMLElement>("[data-hero-img]");
      if (img) gsap.to(img, { yPercent: 14, opacity: 0.12, ease: "none", scrollTrigger: { trigger: "[data-hero]", start: "top top", end: "bottom top", scrub: true } });
      const els = gsap.utils.toArray<HTMLElement>("[data-reveal]").filter((el) => el.getBoundingClientRect().top >= window.innerHeight * 0.9);
      for (const el of els) {
        const k = el.dataset.reveal; const from = k === "left" ? { x: -40 } : k === "right" ? { x: 40 } : { y: 24, scale: 0.97 };
        gsap.fromTo(el, { opacity: 0, ...from }, { opacity: 1, x: 0, y: 0, scale: 1, duration: 0.7, ease: "power2.out", scrollTrigger: { trigger: el, start: "top 88%", once: true } });
      }
      cleanup = () => {
        document.removeEventListener("click", onClick); gsap.ticker.remove(tick);
        ScrollTrigger.getAll().forEach((t) => t.kill()); gsap.set([img, ...els].filter(Boolean), { clearProps: "all" }); lenis.destroy();
      };
    };
    const go = () => { if ("requestIdleCallback" in window) window.requestIdleCallback(() => void start(), { timeout: 3000 }); else setTimeout(() => void start(), 800); };
    if (document.readyState === "complete") go(); else window.addEventListener("load", go, { once: true });
    return () => { cancelled = true; window.removeEventListener("load", go); cleanup(); };
  }, []);
  return null;
}
