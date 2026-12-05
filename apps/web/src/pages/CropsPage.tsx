import { ChevronRight, Search, Sprout } from "lucide-react";
import { useEffect, useState } from "react";

import { apiClient, extractApiError } from "../api/client";
import type { CropResponse } from "../api/types";
import { CropDetailModal } from "../components/CropDetailModal";
import { AppLayout } from "../components/Layout";
import { AlertBanner, Badge, EmptyState, LoadingState } from "../components/ui";

import { useI18n } from "../i18n/I18nContext";
import { getCropDisplayName } from "../i18n/translations";

const ALL_CROPS_LIMIT = 50;

export function CropsPage() {
  const { lang, t } = useI18n();
  const [query, setQuery] = useState("");
  const [crops, setCrops] = useState<CropResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [selectedCrop, setSelectedCrop] = useState<CropResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setIsLoading(true);
      setError(null);
      try {
        const res = await apiClient.listCrops({
          q: query.trim() || undefined,
          limit: ALL_CROPS_LIMIT,
          offset: 0,
        });
        if (!active) return;
        setCrops(res.items);
        setTotal(res.total);
      } catch (err) {
        if (active) setError(extractApiError(err).detail);
      } finally {
        if (active) setIsLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [query]);

  return (
    <AppLayout
      eyebrow={t.crops.eyebrow}
      title={t.crops.title}
      italicAccent={t.crops.accent}
      subtitle={t.crops.subtitle}
    >
      {error && <AlertBanner tone="error" message={error} />}

      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#a1a1aa]" />
          <input
            type="search"
            aria-label={t.crops.searchPlaceholder}
            placeholder={t.crops.searchPlaceholder}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-xl border border-white/12 bg-[#111111] pl-10 pr-4 py-2.5 text-sm text-[#f5f5f5] placeholder:text-[#71717a] focus:border-[#a78b71]"
          />
        </div>
        <p className="text-xs text-[#a1a1aa]">
          {total} {t.crops.activeCount}
        </p>
      </div>

      {isLoading ? (
        <LoadingState count={4} />
      ) : crops.length === 0 ? (
        <EmptyState
          icon={<Sprout className="h-5 w-5" />}
          title={t.crops.noMatchTitle}
          description={t.crops.noMatchDesc}
        />
      ) : (
        <div className="grid gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {crops.map((crop) => {
            const isSelected = selectedCrop?.id === crop.id;
            const displayName = getCropDisplayName(crop, lang);
            return (
              <button
                key={crop.id}
                type="button"
                onClick={() => setSelectedCrop(crop)}
                className={`text-left h-full min-h-[112px] flex flex-col justify-between gap-3 rounded-2xl p-4 cursor-pointer ${
                  isSelected ? "kn-glass-gold" : "kn-glass"
                } kn-crop-card`}
              >
                <div className="flex items-start justify-between gap-2.5 w-full">
                  <div className="min-w-0">
                    <h2 className="font-editorial text-lg leading-snug text-[#f5f5f5] truncate">
                      {displayName}
                    </h2>
                  </div>
                  <Badge tone="gold">{crop.code}</Badge>
                </div>
                <div className="flex items-center justify-between text-[11px] text-[#c9b8a0] pt-1 border-t border-white/8">
                  <span>{t.crops.tapHint}</span>
                  <ChevronRight className="h-3.5 w-3.5 text-[#a78b71]" />
                </div>
              </button>
            );
          })}
        </div>
      )}

      <CropDetailModal crop={selectedCrop} onClose={() => setSelectedCrop(null)} />
    </AppLayout>
  );
}
