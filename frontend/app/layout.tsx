import "@fontsource-variable/inter"; // self-hosted Inter (OFL); replaces the render-blocking Google Fonts @import
import "./globals.css";
import "leaflet/dist/leaflet.css";
import "leaflet.markercluster/dist/MarkerCluster.css";
import "@geoman-io/leaflet-geoman-free/dist/leaflet-geoman.css";
import type { Metadata } from "next";
import Providers from "@/components/Providers";

export const metadata: Metadata = {
  title: "CogniMap-SCM — supply-chain digital twin (portfolio demo)",
  description: "Independent portfolio project with synthetic data modelled on public information. Not affiliated with any company named.",
  robots: { index: false, follow: false },
};
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (<html lang="en"><body><Providers>{children}</Providers></body></html>);
}
