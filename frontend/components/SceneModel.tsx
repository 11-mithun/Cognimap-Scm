"use client";
import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

const ModelViewer = dynamic(() => import("@/components/ModelViewer"), { ssr: false, loading: () => <div className="h-80 animate-pulse rounded-xl bg-ink-800" /> });

// Mount the heavy WebGL viewer (three.js chunks + a WebGL context) only when it is about to scroll into view; once shown it stays mounted.
// The margin is small on purpose: with 300px the first viewer sat inside it on a 940px-tall viewport and loaded during the initial page load.
export default function SceneModel({ id }: { id: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") { setSeen(true); return; }
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { setSeen(true); io.disconnect(); } }, { rootMargin: "0px 0px 80px 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return <div ref={ref}>{seen ? <ModelViewer id={id} /> : <div className="h-80 rounded-xl bg-ink-800" />}</div>;
}
