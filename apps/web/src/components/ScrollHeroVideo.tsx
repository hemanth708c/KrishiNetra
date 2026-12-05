import { ArrowDown, ArrowRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { Button } from "./ui";

const VIDEO_SRC = "/videos/crop-field-scroll.mp4";

export function ScrollHeroVideo({ isAuthenticated }: { isAuthenticated: boolean }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const titleRef = useRef<HTMLHeadingElement | null>(null);
  const eyebrowRef = useRef<HTMLParagraphElement | null>(null);
  const fadeOverlayRef = useRef<HTMLDivElement | null>(null);
  const progressBarRef = useRef<HTMLDivElement | null>(null);

  const targetProgressRef = useRef<number>(0);
  const smoothProgressRef = useRef<number>(0);
  const lastSeekRef = useRef<number>(-1);
  const rafRef = useRef<number | null>(null);

  const [videoFailed, setVideoFailed] = useState(false);
  const [reducedMotion, setReducedMotion] = useState<boolean>(() => {
    if (typeof window === "undefined" || !window.matchMedia) return false;
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  });

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const onChange = (event: MediaQueryListEvent) => setReducedMotion(event.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  useEffect(() => {
    const video = videoRef.current;
    const container = containerRef.current;
    if (!container || reducedMotion) return;

    const applyProgressVisuals = (p: number) => {
      // Title: starts visible (0.85 -> 1.0), scales 1.0 -> 2.05, rises +2vh -> -24vh, fades out 0.78 -> 1.0.
      if (titleRef.current) {
        const scale = 1 + p * 1.05;
        const translateY = 2 - p * 26;
        const enterOpacity = Math.min(1, 0.85 + p * 1.5);
        const exitOpacity = p > 0.78 ? Math.max(0, 1 - (p - 0.78) / 0.22) : 1;
        titleRef.current.style.opacity = (enterOpacity * exitOpacity).toFixed(3);
        titleRef.current.style.transform = `translate3d(0, ${translateY.toFixed(3)}vh, 0) scale(${scale.toFixed(4)})`;
      }
      if (eyebrowRef.current) {
        const eyebrowOpacity = Math.max(0, 1 - p * 3.2);
        eyebrowRef.current.style.opacity = eyebrowOpacity.toFixed(3);
      }
      if (progressBarRef.current) {
        progressBarRef.current.style.transform = `scaleX(${p.toFixed(4)})`;
      }
      if (fadeOverlayRef.current) {
        const endFade = p > 0.85 ? (p - 0.85) / 0.15 : 0;
        fadeOverlayRef.current.style.opacity = (0.34 + endFade * 0.62).toFixed(3);
      }
    };

    const tick = () => {
      rafRef.current = null;
      const diff = targetProgressRef.current - smoothProgressRef.current;
      const settled = Math.abs(diff) < 0.0008;
      smoothProgressRef.current = settled
        ? targetProgressRef.current
        : smoothProgressRef.current + diff * 0.24;

      const p = smoothProgressRef.current;
      applyProgressVisuals(p);

      if (
        video &&
        !videoFailed &&
        !video.seeking &&
        video.readyState >= 1 &&
        Number.isFinite(video.duration) &&
        video.duration > 0
      ) {
        if (!video.paused) {
          video.pause();
        }
        const targetTime = Number((p * video.duration).toFixed(3));
        if (Math.abs(targetTime - lastSeekRef.current) >= 0.012) {
          lastSeekRef.current = targetTime;
          video.currentTime = targetTime;
        }
      }

      if (!settled) {
        rafRef.current = window.requestAnimationFrame(tick);
      }
    };

    const scheduleTick = () => {
      if (rafRef.current !== null) return;
      rafRef.current = window.requestAnimationFrame(tick);
    };

    const onScrollOrResize = () => {
      const rect = container.getBoundingClientRect();
      const scrollable = Math.max(1, rect.height - window.innerHeight);
      targetProgressRef.current = Math.min(1, Math.max(0, -rect.top / scrollable));
      scheduleTick();
    };

    const onLoadedMetadata = () => {
      if (!video) return;
      video.pause();
      lastSeekRef.current = -1;
      onScrollOrResize();
    };

    const onSeeked = () => {
      if (!video || videoFailed) return;
      const expectedTime = Number((smoothProgressRef.current * (video.duration || 0)).toFixed(3));
      if (
        Math.abs(targetProgressRef.current - smoothProgressRef.current) >= 0.0008 ||
        Math.abs(expectedTime - lastSeekRef.current) >= 0.012
      ) {
        scheduleTick();
      }
    };

    onScrollOrResize();

    if (video) {
      video.addEventListener("loadedmetadata", onLoadedMetadata);
      video.addEventListener("seeked", onSeeked);
      if (video.readyState >= 1) {
        onLoadedMetadata();
      }
    }
    window.addEventListener("scroll", onScrollOrResize, { passive: true });
    window.addEventListener("resize", onScrollOrResize, { passive: true });

    return () => {
      if (video) {
        video.removeEventListener("loadedmetadata", onLoadedMetadata);
        video.removeEventListener("seeked", onSeeked);
      }
      window.removeEventListener("scroll", onScrollOrResize);
      window.removeEventListener("resize", onScrollOrResize);
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, [reducedMotion, videoFailed]);

  return (
    <section
      ref={containerRef}
      aria-label="KrishiNetra crop field showcase"
      className={reducedMotion ? "relative h-screen w-full" : "relative h-[205vh] md:h-[265vh] w-full"}
    >
      <div className="sticky top-0 h-screen w-full overflow-hidden bg-[#0a0a0a]">
        {!videoFailed ? (
          <video
            ref={videoRef}
            src={VIDEO_SRC}
            muted
            playsInline
            preload="metadata"
            aria-hidden="true"
            onError={() => setVideoFailed(true)}
            className="absolute inset-0 z-0 h-full w-full object-cover object-center"
          />
        ) : (
          <div
            className="absolute inset-0 z-0 h-full w-full kn-dot-grid kn-ambient-glow bg-[#0a0a0a]"
            aria-hidden="true"
          />
        )}

        {/* Subtle dark readability scrim */}
        <div
          ref={fadeOverlayRef}
          className="pointer-events-none absolute inset-0 z-[1] bg-[#0a0a0a]"
          style={{ opacity: 0.34 }}
          aria-hidden="true"
        />
        <div
          className="pointer-events-none absolute inset-0 z-[2] bg-gradient-to-b from-[#0a0a0a]/70 via-transparent to-[#0a0a0a]"
          aria-hidden="true"
        />

        {/* Hero Overlay Composition */}
        <div className="relative z-10 mx-auto flex h-full max-w-7xl flex-col justify-between px-4 pt-24 pb-10 sm:px-6 lg:px-8">
          <div className="flex-1 flex flex-col items-center justify-center text-center">
            <p
              ref={eyebrowRef}
              className="mb-3 text-[11px] font-medium uppercase tracking-[0.26em] text-[#c9b8a0]"
            >
              AGRICULTURAL INTELLIGENCE
            </p>
            <h1
              ref={titleRef}
              aria-label="KrishiNetra"
              className="font-editorial text-3xl sm:text-4xl md:text-5xl font-medium tracking-tight text-[#f5f5f5] drop-shadow-[0_4px_24px_rgba(0,0,0,0.85)] will-change-transform origin-center select-none"
              style={
                reducedMotion
                  ? undefined
                  : { opacity: 0.85, transform: "translate3d(0, 2vh, 0) scale(1)" }
              }
            >
              Krishi<span className="text-[#e8d5b7]">Netra</span>
            </h1>
          </div>

          <div className="space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
              <p className="max-w-md text-sm sm:text-base text-[#e4e4e7]/90 leading-relaxed">
                A healthier harvest begins with understanding—disease reporting, metric weather
                telemetry, and regional surveillance in one quiet interface.
              </p>
              <div className="flex flex-wrap items-center gap-3 shrink-0">
                <a href="#platform-overview">
                  <Button size="md">
                    Explore KrishiNetra
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                </a>
                <Link to={isAuthenticated ? "/dashboard" : "/register"}>
                  <Button variant="secondary" size="md">
                    {isAuthenticated ? "Open Portal" : "Create Account"}
                  </Button>
                </Link>
              </div>
            </div>

            {!reducedMotion && (
              <div className="flex items-center gap-3 text-[11px] uppercase tracking-[0.22em] text-[#c9b8a0]">
                <ArrowDown className="h-3.5 w-3.5 text-[#a78b71]" />
                <span>Scroll to explore</span>
              </div>
            )}
            <div className="h-px w-full bg-white/15 overflow-hidden">
              <div
                ref={progressBarRef}
                className="h-full w-full origin-left bg-[#a78b71]"
                style={{ transform: "scaleX(0)" }}
              />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
