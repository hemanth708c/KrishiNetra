import { MapPin } from "lucide-react";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { apiClient, extractApiError } from "../api/client";
import type { CropResponse, GeospatialHotspotsResponse, GeospatialSummaryResponse } from "../api/types";
import { HotspotMap } from "../components/HotspotMap";
import { AppLayout } from "../components/Layout";
import { AlertBanner, Badge, EmptyState, GlassPanel, LoadingState, Select } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { getCropDisplayName } from "../i18n/translations";

export function IntelligencePage() {
  const { lang, t } = useI18n();
  const [days, setDays] = useState(30);
  const [cropCode, setCropCode] = useState("");
  const [crops, setCrops] = useState<CropResponse[]>([]);
  const [summary, setSummary] = useState<GeospatialSummaryResponse | null>(null);
  const [hotspots, setHotspots] = useState<GeospatialHotspotsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiClient
      .listCrops({ limit: 50, offset: 0 })
      .then((res) => {
        if (active) setCrops(res.items);
      })
      .catch(() => {
        // Crop filter remains optional if crop list fails to load.
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    async function load() {
      setIsLoading(true);
      setError(null);
      try {
        const cropParam = cropCode || undefined;
        const [sumRes, hotRes] = await Promise.all([
          apiClient.getGeospatialSummary({ days, crop_code: cropParam, limit: 20, offset: 0 }),
          apiClient.getGeospatialHotspots({
            days,
            min_reports: 5,
            limit: 20,
            offset: 0,
          }),
        ]);
        if (!active) return;
        setSummary(sumRes);
        setHotspots(hotRes);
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
  }, [days, cropCode]);

  return (
    <AppLayout
      eyebrow={t.map.eyebrow}
      title={t.map.title}
      italicAccent={t.map.accent}
      subtitle={t.map.subtitle}
      actions={
        <div className="flex flex-wrap items-center gap-3">
          <div className="w-44">
            <Select
              id="intel-crop"
              label=""
              aria-label="Filter by crop"
              value={cropCode}
              onChange={(e) => setCropCode(e.target.value)}
            >
              <option value="">{t.map.allCrops}</option>
              {crops.map((c) => (
                <option key={c.code} value={c.code}>
                  {getCropDisplayName(c, lang)}
                </option>
              ))}
            </Select>
          </div>
          <div className="w-40">
            <Select
              id="intel-window"
              label=""
              aria-label="Time window"
              value={String(days)}
              onChange={(e) => setDays(Number(e.target.value))}
            >
              <option value="7">{t.map.last7}</option>
              <option value="30">{t.map.last30}</option>
              <option value="90">{t.map.last90}</option>
            </Select>
          </div>
        </div>
      }
    >
      <AlertBanner tone="info" message={t.map.banner} />
      {error && <AlertBanner tone="error" message={error} />}

      {isLoading ? (
        <LoadingState count={3} />
      ) : (
        <div className="space-y-8">
          <GlassPanel gold className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.map.mapTitle}</h2>
                <p className="text-xs text-[#a1a1aa]">{t.map.mapSub}</p>
              </div>
              <Badge tone={hotspots?.status === "available" ? "gold" : "amber"}>
                {hotspots?.status === "available"
                  ? `${hotspots.hotspots.length} ${t.map.activeCells}`
                  : t.map.insufficientBadge}
              </Badge>
            </div>

            {hotspots?.status === "available" && hotspots.hotspots.length > 0 ? (
              <HotspotMap hotspots={hotspots.hotspots} />
            ) : (
              <EmptyState
                icon={<MapPin className="h-5 w-5" />}
                title={t.map.insufficientTitle}
                description={t.map.insufficientDesc}
              />
            )}
          </GlassPanel>

          <div className="grid gap-6 lg:grid-cols-2">
            <GlassPanel className="space-y-4">
              <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.map.cropActivity}</h2>
              {summary && summary.crop_frequencies.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={summary.crop_frequencies}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
                      <XAxis dataKey="crop_name_en" tick={{ fontSize: 12, fill: "#a1a1aa" }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#a1a1aa" }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#111111",
                          borderColor: "rgba(167,139,113,0.35)",
                          color: "#f5f5f5",
                        }}
                      />
                      <Bar dataKey="report_count" fill="#a78b71" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-sm text-[#a1a1aa]">{t.map.noCropActivity}</p>
              )}
            </GlassPanel>

            <GlassPanel className="space-y-4">
              <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.map.classFreq}</h2>
              {summary && summary.persisted_prediction_frequencies.length > 0 ? (
                <ul className="divide-y divide-white/10 text-sm">
                  {summary.persisted_prediction_frequencies.map((item) => (
                    <li key={item.class_label} className="py-3 flex items-center justify-between">
                      <span className="text-[#f5f5f5]">{item.class_label}</span>
                      <Badge tone="gold">{item.prediction_count}</Badge>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-[#a1a1aa]">{t.map.noClassFreq}</p>
              )}
            </GlassPanel>
          </div>

          {summary && <AlertBanner tone="info" message={summary.note} />}
        </div>
      )}
    </AppLayout>
  );
}
