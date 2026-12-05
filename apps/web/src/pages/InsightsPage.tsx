import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { apiClient, extractApiError } from "../api/client";
import type { FarmerInsightsResponse } from "../api/types";
import { AppLayout } from "../components/Layout";
import { AlertBanner, Badge, Button, GlassPanel, LoadingState, Select } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { getConditionDisplayName, getCropDisplayName } from "../i18n/translations";

const SUPPORTED_SUITABILITY_RULES: Record<string, readonly string[]> = {
  apple: ["apple_scab", "black_rot", "cedar_apple_rust"],
  bell_pepper: ["bacterial_spot"],
  cherry: ["powdery_mildew"],
  grape: ["black_rot", "leaf_blight_isariopsis_leaf_spot"],
  maize: ["northern_leaf_blight", "common_rust", "cercospora_leaf_spot_gray_leaf_spot"],
  peach: ["bacterial_spot"],
  potato: ["early_blight", "late_blight"],
  squash: ["powdery_mildew"],
  strawberry: ["leaf_scorch"],
  tomato: [
    "late_blight",
    "early_blight",
    "leaf_mold",
    "bacterial_spot",
    "septoria_leaf_spot",
    "target_spot",
  ],
};

export function InsightsPage() {
  const { lang, t } = useI18n();
  const [cropCode, setCropCode] = useState("tomato");
  const [diseaseName, setDiseaseName] = useState("late_blight");
  const [insights, setInsights] = useState<FarmerInsightsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadInsights = async (crop?: string, disease?: string) => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await apiClient.getMyInsights({
        crop_code: crop?.trim() || undefined,
        disease_name: disease?.trim() || undefined,
      });
      setInsights(res);
    } catch (err) {
      setError(extractApiError(err).detail);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    void loadInsights("tomato", "late_blight");
  }, []);

  const availableDiseases = SUPPORTED_SUITABILITY_RULES[cropCode] ?? [];

  const handleCropChange = (nextCrop: string) => {
    setCropCode(nextCrop);
    const nextDiseases = SUPPORTED_SUITABILITY_RULES[nextCrop] ?? [];
    setDiseaseName(nextDiseases[0] ?? "");
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void loadInsights(cropCode, diseaseName);
  };

  return (
    <AppLayout
      eyebrow={t.insights.eyebrow}
      title={t.insights.title}
      italicAccent={t.insights.accent}
      subtitle={t.insights.subtitle}
    >
      <GlassPanel className="space-y-4">
        <p className="text-xs text-[#a1a1aa] leading-relaxed">{t.insights.suitabilityHint}</p>
        <p className="text-xs text-[#c9b8a0] leading-relaxed">{t.insights.supportedCropsNote}</p>
        <form onSubmit={handleSubmit} className="grid gap-4 sm:grid-cols-3 items-end pt-3 border-t border-white/10">
          <Select
            id="insight-crop"
            label={t.insights.cropLabel}
            value={cropCode}
            onChange={(e) => handleCropChange(e.target.value)}
          >
            {Object.keys(SUPPORTED_SUITABILITY_RULES).map((code) => (
              <option key={code} value={code}>
                {getCropDisplayName({ code }, lang)}
              </option>
            ))}
          </Select>
          <Select
            id="insight-disease"
            label={t.insights.diseaseLabel}
            value={diseaseName}
            onChange={(e) => setDiseaseName(e.target.value)}
          >
            {availableDiseases.map((disease) => (
              <option key={disease} value={disease}>
                {getConditionDisplayName(disease, lang)}
              </option>
            ))}
          </Select>
          <Button type="submit">{t.insights.updateBtn}</Button>
        </form>
      </GlassPanel>

      {error && <AlertBanner tone="error" message={error} />}

      {isLoading ? (
        <LoadingState count={3} />
      ) : insights ? (
        <div className="space-y-6">
          <GlassPanel className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.insights.weatherSec}</h2>
              <Badge tone={insights.weather_status === "available" ? "gold" : "amber"}>
                {t.insights.weatherStatusLabels[insights.weather_status]}
              </Badge>
            </div>
            <p className="text-sm text-[#a1a1aa]">
              {insights.weather_status === "available"
                ? insights.weather_note
                : t.insights.weatherUnavailableNote}
            </p>
            {insights.weather_status === "location_unavailable" && (
              <div className="pt-1">
                <Link to="/weather">
                  <Button variant="secondary" size="sm">
                    {t.insights.setLocBtn}
                  </Button>
                </Link>
              </div>
            )}
            {insights.current_weather && (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-sm">
                <div className="rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2">
                  <span className="text-xs text-[#a1a1aa] block">{t.insights.tempLabel}</span>
                  <span className="font-medium text-[#e8d5b7]">
                    {insights.current_weather.temperature_c.toFixed(1)}°C
                  </span>
                </div>
                <div className="rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2">
                  <span className="text-xs text-[#a1a1aa] block">{t.insights.humidityLabel}</span>
                  <span className="font-medium text-[#e8d5b7]">
                    {insights.current_weather.relative_humidity_percent}%
                  </span>
                </div>
                <div className="rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2">
                  <span className="text-xs text-[#a1a1aa] block">{t.insights.rainLabel}</span>
                  <span className="font-medium text-[#e8d5b7]">
                    {insights.current_weather.precipitation_mm.toFixed(1)} mm
                  </span>
                </div>
              </div>
            )}
          </GlassPanel>

          <div className="grid gap-6 lg:grid-cols-2">
            <GlassPanel className="space-y-3">
              <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.insights.reportsSec}</h2>
              {insights.farmer_reports.length > 0 ? (
                <ul className="divide-y divide-white/10 text-sm">
                  {insights.farmer_reports.map((rep) => (
                    <li key={rep.report_id} className="py-2.5 flex items-center justify-between">
                      <span className="font-medium text-[#f5f5f5]">
                        {getCropDisplayName({ code: rep.crop_code }, lang)}
                      </span>
                      <Badge>{rep.status}</Badge>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-[#a1a1aa]">{t.insights.noReports}</p>
              )}
            </GlassPanel>

            <GlassPanel className="space-y-3">
              <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.insights.predsSec}</h2>
              {insights.persisted_predictions.length > 0 ? (
                <ul className="divide-y divide-white/10 text-sm">
                  {insights.persisted_predictions.map((pred) => {
                    const parts = pred.predicted_class.split("__");
                    const label =
                      parts.length >= 2
                        ? `${getCropDisplayName({ code: parts[0] }, lang)} · ${getConditionDisplayName(parts.slice(1).join("__"), lang)}`
                        : getConditionDisplayName(pred.predicted_class, lang);
                    return (
                      <li key={pred.prediction_id} className="py-2.5 flex items-center justify-between">
                        <span className="text-[#f5f5f5]">{label}</span>
                        <Badge tone="gold">{(pred.confidence * 100).toFixed(0)}%</Badge>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="text-sm text-[#a1a1aa]">{t.insights.noPredictions}</p>
              )}
            </GlassPanel>
          </div>

          <GlassPanel className="space-y-2">
            <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.insights.regionalSec}</h2>
            <p className="text-sm text-[#a1a1aa]">
              {insights.regional_activity.total_reports_current_window}{" "}
              {t.insights.regionalWindowSuffix} {insights.regional_activity.window_days}{" "}
              {t.insights.regionalDaysSuffix}
            </p>
          </GlassPanel>

          <GlassPanel gold className="space-y-4">
            <h2 className="font-editorial text-xl text-[#e8d5b7]">{t.insights.riskSec}</h2>
            {insights.environmental_risk_assessments.length > 0 ? (
              insights.environmental_risk_assessments.map((risk) => {
                const riskLevelLabel = t.insights.riskLevels[risk.risk_level];
                const preventiveMeasures = t.insights.preventiveByRisk[risk.risk_level];
                return (
                  <div
                    key={`${risk.crop_code}-${risk.disease_name}`}
                    className="rounded-xl border border-white/12 bg-white/[0.02] p-4 space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-sm text-[#f5f5f5]">
                        {getCropDisplayName({ code: risk.crop_code }, lang)} ·{" "}
                        {getConditionDisplayName(risk.disease_name, lang)}
                      </span>
                      <Badge
                        tone={
                          risk.risk_level === "high"
                            ? "red"
                            : risk.risk_level === "moderate"
                              ? "amber"
                              : risk.risk_level === "low"
                                ? "green"
                                : "neutral"
                        }
                      >
                        {t.insights.riskPrefix}: {riskLevelLabel}
                      </Badge>
                    </div>

                    <p className="text-sm text-[#f5f5f5]">
                      {!risk.rule_available
                        ? t.insights.unsupportedTitle
                        : risk.risk_level === "unknown"
                          ? t.insights.weatherMissingForRule
                          : lang === "kn"
                            ? t.insights.whyExplanations[risk.risk_level]
                            : risk.summary}
                    </p>

                    {risk.rule_available && (
                      <div className="space-y-1">
                        <p className="text-xs font-medium text-[#e8d5b7]">{t.insights.whyTitle}</p>
                        <p className="text-xs text-[#d4d4d8]">
                          {risk.risk_level === "unknown"
                            ? t.insights.weatherMissingForRule
                            : t.insights.whyExplanations[risk.risk_level]}
                        </p>
                      </div>
                    )}

                    {risk.contributing_factors.length > 0 && (
                      <div className="space-y-1">
                        <p className="text-xs font-medium text-[#e8d5b7]">
                          {t.insights.factorsTitle}
                        </p>
                        <ul className="list-disc pl-5 text-xs text-[#c9b8a0] space-y-1">
                          {risk.contributing_factors.map((f) => (
                            <li key={f}>{f}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <div className="space-y-1">
                      <p className="text-xs font-medium text-[#e8d5b7]">
                        {t.insights.preventiveTitle}
                      </p>
                      <ul className="list-disc pl-5 text-xs text-[#d4d4d8] space-y-1">
                        {preventiveMeasures.map((tip) => (
                          <li key={tip}>{tip}</li>
                        ))}
                      </ul>
                    </div>

                    {risk.limitations && (
                      <div className="space-y-1 pt-1 border-t border-white/10">
                        <p className="text-xs font-medium text-[#a1a1aa]">
                          {t.insights.limitationsTitle}
                        </p>
                        <p className="text-xs text-[#a1a1aa]">{risk.limitations}</p>
                      </div>
                    )}

                    <p className="text-xs text-[#a1a1aa]">{t.insights.distinctionNote}</p>
                  </div>
                );
              })
            ) : (
              <p className="text-sm text-[#a1a1aa]">{t.insights.selectPrompt}</p>
            )}
          </GlassPanel>
        </div>
      ) : null}
    </AppLayout>
  );
}
