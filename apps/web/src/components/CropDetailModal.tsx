import { Bug, Droplets, ShieldAlert, Sun, Thermometer, Timer, X } from "lucide-react";
import { useEffect, useRef } from "react";

import type { CropResponse } from "../api/types";
import { CROP_GUIDES } from "../data/cropGuides";
import { useI18n } from "../i18n/I18nContext";
import { getCropDisplayName } from "../i18n/translations";
import { Badge } from "./ui";

interface CropDetailModalProps {
  crop: CropResponse | null;
  onClose: () => void;
}

export function CropDetailModal({ crop, onClose }: CropDetailModalProps) {
  const { lang } = useI18n();
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!crop) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeButtonRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);

    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [crop, onClose]);

  if (!crop) return null;

  const guide = CROP_GUIDES[crop.code];
  const diseases = guide?.commonConditions.filter((c) => c.kind === "disease") ?? [];
  const pests = guide?.commonConditions.filter((c) => c.kind === "pest") ?? [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/75 backdrop-blur-sm p-0 sm:p-4"
      onClick={onClose}
      role="presentation"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="crop-detail-title"
        onClick={(e) => e.stopPropagation()}
        className="w-full sm:max-w-2xl max-h-[88vh] flex flex-col rounded-t-2xl sm:rounded-2xl border border-[#a78b71]/40 bg-[#111111] shadow-[0_24px_60px_rgba(0,0,0,0.75)] overflow-hidden"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-white/10 px-5 py-4 sm:px-6">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="crop-detail-title" className="font-editorial text-2xl text-[#f5f5f5]">
                {getCropDisplayName(crop, lang)}
              </h2>
              <Badge tone="gold">{crop.code}</Badge>
            </div>
          </div>
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            aria-label="Close crop details"
            className="rounded-lg border border-white/10 p-1.5 text-[#a1a1aa] hover:border-[#a78b71]/50 hover:text-[#f5f5f5] transition-colors cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Scrollable Content */}
        <div className="overflow-y-auto px-5 py-5 sm:px-6 space-y-5 text-sm">
          {guide ? (
            <>
              <section className="space-y-1.5">
                <h3 className="text-[11px] uppercase tracking-[0.16em] text-[#a78b71]">
                  About This Crop
                </h3>
                <p className="text-[#f5f5f5] leading-relaxed">{guide.about}</p>
              </section>

              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-white/10 bg-white/[0.02] p-3.5 space-y-1">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-[#e8d5b7]">
                    <Thermometer className="h-3.5 w-3.5 text-[#a78b71]" />
                    Growing Conditions
                  </div>
                  <p className="text-xs text-[#a1a1aa] leading-relaxed">
                    {guide.growingConditions}
                  </p>
                </div>

                <div className="rounded-xl border border-white/10 bg-white/[0.02] p-3.5 space-y-1">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-[#e8d5b7]">
                    <Droplets className="h-3.5 w-3.5 text-[#a78b71]" />
                    Water Requirements
                  </div>
                  <p className="text-xs text-[#a1a1aa] leading-relaxed">{guide.water}</p>
                </div>

                <div className="rounded-xl border border-white/10 bg-white/[0.02] p-3.5 space-y-1">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-[#e8d5b7]">
                    <Sun className="h-3.5 w-3.5 text-[#a78b71]" />
                    Sunlight
                  </div>
                  <p className="text-xs text-[#a1a1aa] leading-relaxed">{guide.sunlight}</p>
                </div>

                <div className="rounded-xl border border-white/10 bg-white/[0.02] p-3.5 space-y-1">
                  <div className="flex items-center gap-1.5 text-xs font-medium text-[#e8d5b7]">
                    <Timer className="h-3.5 w-3.5 text-[#a78b71]" />
                    Growing Duration
                  </div>
                  <p className="text-xs text-[#a1a1aa] leading-relaxed">{guide.duration}</p>
                </div>
              </div>

              <section className="space-y-1.5">
                <h3 className="text-[11px] uppercase tracking-[0.16em] text-[#a78b71]">
                  Soil Requirements
                </h3>
                <p className="text-xs text-[#c9b8a0] leading-relaxed">{guide.soil}</p>
              </section>

              <section className="space-y-2.5">
                <h3 className="text-[11px] uppercase tracking-[0.16em] text-[#a78b71]">
                  Common Diseases &amp; Pests
                </h3>
                {diseases.length === 0 && pests.length === 0 ? (
                  <p className="text-xs text-[#a1a1aa]">
                    Monitored for healthy foliage; no specific disease classes are mapped yet.
                  </p>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    {diseases.map((d) => (
                      <Badge key={d.label} tone="amber">
                        <ShieldAlert className="h-3 w-3 mr-1 inline" />
                        Disease: {d.label}
                      </Badge>
                    ))}
                    {pests.map((p) => (
                      <Badge key={p.label} tone="red">
                        <Bug className="h-3 w-3 mr-1 inline" />
                        Pest: {p.label}
                      </Badge>
                    ))}
                  </div>
                )}
              </section>

              <section className="space-y-2 border-t border-white/10 pt-4">
                <h3 className="text-[11px] uppercase tracking-[0.16em] text-[#a78b71]">
                  Prevention Tips
                </h3>
                <ul className="list-disc pl-5 space-y-1.5 text-xs text-[#f5f5f5]">
                  {guide.preventionTips.map((tip) => (
                    <li key={tip} className="leading-relaxed">
                      {tip}
                    </li>
                  ))}
                </ul>
              </section>

              <p className="text-[11px] text-[#71717a] border-t border-white/10 pt-3">
                {guide.sourceNote}
              </p>
            </>
          ) : (
            <p className="text-xs text-[#a1a1aa]">
              Information not verified yet for this crop. Consult your local KVK for guidance.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
