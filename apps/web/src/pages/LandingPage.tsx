import { ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useAuth } from "../auth/AuthContext";
import { PublicNavbar } from "../components/PublicNavbar";
import { ScrollHeroVideo } from "../components/ScrollHeroVideo";
import { GlassPanel } from "../components/ui";

export function LandingPage() {
  const { isAuthenticated } = useAuth();
  const heroBoundaryRef = useRef<HTMLDivElement | null>(null);
  const [isOverHeroVideo, setIsOverHeroVideo] = useState(true);

  useEffect(() => {
    const el = heroBoundaryRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (entry) {
          setIsOverHeroVideo(entry.isIntersecting);
        }
      },
      { rootMargin: "-64px 0px 0px 0px", threshold: 0 },
    );

    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <div className="min-h-screen bg-[#0a0a0a] text-[#f5f5f5] relative flex flex-col">
      <PublicNavbar isClear={isOverHeroVideo} />

      <main className="relative z-10 flex-1">
        {/* Scroll-Controlled Cinematic Hero */}
        <div ref={heroBoundaryRef}>
          <ScrollHeroVideo isAuthenticated={isAuthenticated} />
        </div>

        {/* Platform Overview */}
        <section
          id="platform-overview"
          className="relative bg-[#0a0a0a] border-t border-white/10 py-20"
        >
          <div className="pointer-events-none absolute inset-0 kn-dot-grid opacity-35" aria-hidden="true" />
          <div className="relative mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-12">
            <div className="max-w-2xl space-y-3">
              <p className="text-[11px] uppercase tracking-[0.2em] text-[#a78b71]">
                Intelligence Architecture
              </p>
              <h2 className="font-editorial text-editorial-title text-[#f5f5f5]">
                Precision crop health,{" "}
                <em className="italic font-normal text-[#e8d5b7]">grounded in clarity.</em>
              </h2>
              <p className="text-sm sm:text-base text-[#a1a1aa] leading-relaxed">
                Every workflow separates observed weather, farmer field submissions, persisted AI
                screenings, and regional surveillance with zero fabricated data.
              </p>
            </div>

            <div className="grid gap-6 md:grid-cols-3">
              <GlassPanel gold className="space-y-2">
                <h3 className="font-editorial text-xl text-[#f5f5f5]">Private Field Observations</h3>
                <p className="text-sm text-[#a1a1aa] leading-relaxed">
                  Validated crop and variety reporting with private photograph storage under your
                  authenticated account.
                </p>
              </GlassPanel>
              <GlassPanel className="space-y-2">
                <h3 className="font-editorial text-xl text-[#f5f5f5]">Weather Suitability Rules</h3>
                <p className="text-sm text-[#a1a1aa] leading-relaxed">
                  Metric Open-Meteo temperature, humidity, and rainfall clearly separated from
                  disease diagnosis.
                </p>
              </GlassPanel>
              <GlassPanel className="space-y-2">
                <h3 className="font-editorial text-xl text-[#f5f5f5]">Regional Grid Intelligence</h3>
                <p className="text-sm text-[#a1a1aa] leading-relaxed">
                  PostGIS spatial clustering with strict minimum-farmer privacy thresholds.
                </p>
              </GlassPanel>
            </div>
          </div>
        </section>

        {/* How it works */}
        <section className="border-t border-white/10 bg-[#111111]/60 py-16">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 space-y-10">
            <div className="max-w-2xl space-y-2">
              <p className="text-[11px] uppercase tracking-[0.2em] text-[#a78b71]">Workflow</p>
              <h2 className="font-editorial text-editorial-title text-[#f5f5f5]">
                From field observation to{" "}
                <em className="italic font-normal text-[#e8d5b7]">informed action.</em>
              </h2>
            </div>

            <div className="grid gap-6 md:grid-cols-3">
              {[
                {
                  num: "01",
                  title: "Configure farm context",
                  body: "Register securely with your phone number and establish your district, taluk, and farm profile.",
                },
                {
                  num: "02",
                  title: "Document crop symptoms",
                  body: "Select your crop and variety, describe field observations, and attach a leaf photograph.",
                },
                {
                  num: "03",
                  title: "Inspect weather & trends",
                  body: "Review metric forecasts, documented weather suitability, and aggregated regional activity.",
                },
              ].map((step) => (
                <div key={step.num} className="border-t border-[#a78b71]/35 pt-5 space-y-2">
                  <span className="text-xs font-medium tracking-[0.2em] text-[#a78b71]">
                    {step.num}
                  </span>
                  <h3 className="font-editorial text-xl text-[#f5f5f5]">{step.title}</h3>
                  <p className="text-sm text-[#a1a1aa] leading-relaxed">{step.body}</p>
                </div>
              ))}
            </div>

            <div className="kn-glass rounded-2xl p-6 flex items-start gap-3.5">
              <ShieldCheck className="h-5 w-5 text-[#c9b8a0] shrink-0 mt-0.5" />
              <p className="text-sm text-[#a1a1aa]">
                <span className="font-semibold text-[#f5f5f5]">Preliminary decision support: </span>
                Digital screening and weather suitability rules support—and never replace—inspection
                by a qualified agronomist or Krishi Vigyan Kendra (KVK).
              </p>
            </div>
          </div>
        </section>
      </main>

      <footer className="relative z-10 border-t border-white/10 py-6 bg-[#0a0a0a]">
        <div className="mx-auto flex max-w-7xl flex-col sm:flex-row items-center justify-between gap-3 px-4 sm:px-6 lg:px-8 text-xs text-[#a1a1aa]">
          <span>KrishiNetra (SIH26131) — Agricultural Disease Intelligence</span>
          <span>Monochromatic Dark · Privacy-First Architecture</span>
        </div>
      </footer>
    </div>
  );
}
