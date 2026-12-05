import { ArrowRight, CloudSun, FilePlus2, FileText, MapPin } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError, apiClient, extractApiError } from "../api/client";
import type {
  CropListResponse,
  FarmerInsightsResponse,
  FarmerProfileResponse,
  ReportListResponse,
} from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { AppLayout } from "../components/Layout";
import { AlertBanner, Badge, Button, EmptyState, GlassPanel, LoadingState } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { getCropDisplayName } from "../i18n/translations";

export function DashboardPage() {
  const { user } = useAuth();
  const { lang, t } = useI18n();
  const [profile, setProfile] = useState<FarmerProfileResponse | null>(null);
  const [reports, setReports] = useState<ReportListResponse | null>(null);
  const [crops, setCrops] = useState<CropListResponse | null>(null);
  const [insights, setInsights] = useState<FarmerInsightsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setIsLoading(true);
      setError(null);
      try {
        const [profileRes, reportsRes, cropsRes, insightsRes] = await Promise.allSettled([
          apiClient.getMyProfile(),
          apiClient.listReports({ limit: 5, offset: 0 }),
          apiClient.listCrops({ limit: 6, offset: 0 }),
          apiClient.getMyInsights(),
        ]);
        if (!active) return;

        if (profileRes.status === "fulfilled") {
          setProfile(profileRes.value);
        } else if (!(profileRes.reason instanceof ApiError && profileRes.reason.status === 404)) {
          setError(extractApiError(profileRes.reason).detail);
        }

        if (reportsRes.status === "fulfilled") setReports(reportsRes.value);
        if (cropsRes.status === "fulfilled") setCrops(cropsRes.value);
        if (insightsRes.status === "fulfilled") setInsights(insightsRes.value);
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
  }, []);

  return (
    <AppLayout
      eyebrow={t.dash.eyebrow}
      title={`${t.dash.welcome}, ${user?.display_name ?? "Farmer"}`}
      italicAccent="KrishiNetra"
      subtitle={t.dash.subtitle}
      actions={
        <Link to="/report/new">
          <Button size="sm">
            <FilePlus2 className="h-4 w-4" />
            {t.dash.newReport}
          </Button>
        </Link>
      }
    >
      {error && <AlertBanner tone="error" message={error} />}

      {isLoading ? (
        <LoadingState count={3} />
      ) : (
        <div className="space-y-8">
          {/* Profile completion prompt if missing */}
          {!profile && (
            <div className="kn-glass-gold rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <p className="text-sm font-semibold text-[#e8d5b7]">Complete your farm profile</p>
                <p className="text-xs text-[#a1a1aa] mt-0.5">
                  Add your farm name, village, taluk, and district to personalize regional context.
                </p>
              </div>
              <Link to="/profile">
                <Button size="sm" variant="secondary">
                  Set up Profile
                </Button>
              </Link>
            </div>
          )}

          {/* Asymmetric Editorial Grid */}
          <div className="grid gap-6 lg:grid-cols-12">
            {/* Left 7 cols: Recent Disease Reports */}
            <GlassPanel className="lg:col-span-7 space-y-5">
              <div className="flex items-center justify-between border-b border-white/10 pb-3">
                <div>
                  <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.dash.recentReports}</h2>
                  <p className="text-xs text-[#a1a1aa]">
                    {reports?.total ?? 0} {t.dash.totalReports.toLowerCase()}
                  </p>
                </div>
                <Link to="/reports" className="text-xs font-medium text-[#c9b8a0] hover:text-[#e8d5b7] inline-flex items-center gap-1">
                  {t.dash.viewAll} <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              {reports && reports.items.length > 0 ? (
                <ul className="divide-y divide-white/10">
                  {reports.items.map((rep) => (
                    <li key={rep.id} className="py-3.5 flex items-center justify-between gap-4">
                      <div className="min-w-0">
                        <Link
                          to={`/reports/${rep.id}`}
                          className="text-sm font-medium text-[#f5f5f5] hover:text-[#e8d5b7] transition-colors block truncate"
                        >
                          {getCropDisplayName(
                            {
                              code: rep.crop_code,
                              name_en: rep.crop_name_en,
                              name_kn: rep.crop_name_kn,
                            },
                            lang,
                          )}
                        </Link>
                        <p className="text-xs text-[#a1a1aa] mt-0.5">
                          {new Date(rep.submitted_at).toLocaleDateString()}
                          {rep.description ? ` — ${rep.description}` : ""}
                        </p>
                      </div>
                      <Badge tone={rep.has_image ? "gold" : "neutral"}>{rep.status}</Badge>
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState
                  icon={<FileText className="h-5 w-5" />}
                  title={t.reports.emptyTitle}
                  description={t.dash.noReports}
                  action={
                    <Link to="/report/new">
                      <Button size="sm">{t.dash.newReport}</Button>
                    </Link>
                  }
                />
              )}
            </GlassPanel>

            {/* Right 5 cols: Weather & Regional Summary */}
            <div className="lg:col-span-5 space-y-6">
              <GlassPanel gold className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs uppercase tracking-[0.16em] text-[#a78b71]">
                    Weather Context
                  </span>
                  <CloudSun className="h-4 w-4 text-[#c9b8a0]" />
                </div>
                {insights?.current_weather ? (
                  <>
                    <p className="font-editorial text-4xl text-[#f5f5f5]">
                      {insights.current_weather.temperature_c.toFixed(1)}°C
                    </p>
                    <p className="text-sm text-[#c9b8a0]">
                      {insights.current_weather.weather_condition} ·{" "}
                      {insights.current_weather.relative_humidity_percent}% RH ·{" "}
                      {insights.current_weather.precipitation_mm.toFixed(1)} mm
                    </p>
                  </>
                ) : (
                  <p className="text-sm text-[#a1a1aa]">
                    {insights?.weather_note ?? "No verified farm or report coordinates available."}
                  </p>
                )}
                <Link to="/weather" className="inline-flex items-center gap-1 text-xs font-medium text-[#e8d5b7] hover:underline pt-1">
                  Open Weather <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </GlassPanel>

              <GlassPanel className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs uppercase tracking-[0.16em] text-[#a78b71]">
                    Regional Activity
                  </span>
                  <MapPin className="h-4 w-4 text-[#c9b8a0]" />
                </div>
                {insights?.regional_activity.status === "available" ? (
                  <p className="text-sm text-[#f5f5f5]">
                    {insights.regional_activity.total_reports_current_window} reported submission(s)
                    in the past {insights.regional_activity.window_days} days.
                  </p>
                ) : (
                  <p className="text-sm text-[#a1a1aa]">
                    {insights?.regional_activity.note ?? "Insufficient regional data."}
                  </p>
                )}
                <div className="flex items-center justify-between pt-2 border-t border-white/10 text-xs text-[#a1a1aa]">
                  <span>{crops?.total ?? 0} active crops in catalogue</span>
                  <Link to="/intelligence" className="text-[#e8d5b7] hover:underline">
                    Disease Map
                  </Link>
                </div>
              </GlassPanel>
            </div>
          </div>
        </div>
      )}
    </AppLayout>
  );
}
