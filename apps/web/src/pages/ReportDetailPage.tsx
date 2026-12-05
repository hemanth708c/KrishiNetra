import { ArrowLeft, Cpu, RefreshCw, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError, apiClient, extractApiError } from "../api/client";
import type { PredictionResponse, ReportResponse } from "../api/types";
import { AppLayout } from "../components/Layout";
import { AlertBanner, Badge, Button, GlassPanel, LoadingState } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { getConditionDisplayName, getCropDisplayName } from "../i18n/translations";

export function ReportDetailPage() {
  const { reportId } = useParams<{ reportId: string }>();
  const { lang, t } = useI18n();
  const [report, setReport] = useState<ReportResponse | null>(null);
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [prediction, setPrediction] = useState<PredictionResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRunningAi, setIsRunningAi] = useState(false);
  const [isUpdatingCrop, setIsUpdatingCrop] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);

  useEffect(() => {
    if (!reportId) return;
    let active = true;
    let objectUrl: string | null = null;

    async function load() {
      setIsLoading(true);
      setError(null);
      setAiError(null);
      try {
        const rep = await apiClient.getReport(reportId!);
        if (!active) return;
        setReport(rep);

        if (rep.has_image) {
          try {
            const blob = await apiClient.fetchReportImageBlob(rep.id);
            if (active) {
              objectUrl = URL.createObjectURL(blob);
              setImageUrl(objectUrl);
            }
          } catch {
            // Keep page functional if image fetch fails.
          }
        }

        try {
          const pred = await apiClient.getPrediction(rep.id);
          if (active) setPrediction(pred);
        } catch (err) {
          if (!(err instanceof ApiError && err.status === 404)) {
            if (active) setAiError(extractApiError(err).detail);
          }
        }
      } catch (err) {
        if (active) setError(extractApiError(err).detail);
      } finally {
        if (active) setIsLoading(false);
      }
    }

    void load();
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [reportId]);

  const handleRunPrediction = async () => {
    if (!report) return;
    setIsRunningAi(true);
    setAiError(null);
    try {
      const pred = await apiClient.runPrediction(report.id);
      setPrediction(pred);
    } catch (err) {
      const apiErr = extractApiError(err);
      if (apiErr.status === 503) {
        setAiError(
          "AI disease detection is temporarily unavailable because no trained model weights are active on this server.",
        );
      } else {
        setAiError(apiErr.detail);
      }
    } finally {
      setIsRunningAi(false);
    }
  };

  const handleConfirmDetectedCrop = async () => {
    if (!report || !prediction?.detected_crop_code) return;
    setIsUpdatingCrop(true);
    setAiError(null);
    try {
      const cropsRes = await apiClient.listCrops({ limit: 100, offset: 0 });
      const matchedCrop = cropsRes.items.find(
        (c) => c.code.toLowerCase() === prediction.detected_crop_code!.toLowerCase(),
      );
      if (!matchedCrop) {
        setAiError("Detected crop is not in the active catalogue.");
        return;
      }
      const updatedReport = await apiClient.updateReportCrop(report.id, matchedCrop.id);
      setReport(updatedReport);
      const refreshedPrediction = await apiClient.runPrediction(updatedReport.id);
      setPrediction(refreshedPrediction);
    } catch (err) {
      setAiError(extractApiError(err).detail);
    } finally {
      setIsUpdatingCrop(false);
    }
  };

  const reportCropName = report
    ? getCropDisplayName(
        {
          code: report.crop_code,
          name_en: report.crop_name_en,
          name_kn: report.crop_name_kn,
        },
        lang,
      )
    : t.reportNew.cropLabel;

  const detectedCropName = prediction?.detected_crop_code
    ? getCropDisplayName({ code: prediction.detected_crop_code }, lang)
    : null;

  const conditionKindLabel = (kind?: string) => {
    if (kind === "pest") return t.reportDetail.kindPest;
    if (kind === "healthy") return t.reportDetail.kindHealthy;
    if (kind === "uncertain") return t.reportDetail.kindUncertain;
    return t.reportDetail.kindDisease;
  };

  const visibleRanked =
    prediction?.ranked_probabilities.filter(
      (item) => (item.probability * 100).toFixed(1) !== "0.0",
    ) ?? [];

  return (
    <AppLayout
      eyebrow={t.reportDetail.eyebrow}
      title={reportCropName}
      italicAccent={t.reportDetail.accent}
      subtitle={t.reportDetail.subtitle}
      actions={
        <Link to="/reports">
          <Button variant="secondary" size="sm">
            <ArrowLeft className="h-4 w-4" />
            {t.reportDetail.backToReports}
          </Button>
        </Link>
      }
    >
      {error && <AlertBanner tone="error" message={error} />}

      {isLoading ? (
        <LoadingState count={2} />
      ) : report ? (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left: Private Image & Metadata */}
          <GlassPanel className="lg:col-span-6 space-y-4">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <h2 className="font-editorial text-xl text-[#f5f5f5]">
                {t.reportDetail.photoTitle}
              </h2>
              <Badge>{report.status}</Badge>
            </div>

            {report.description && (
              <p className="text-sm text-[#c9b8a0]">{report.description}</p>
            )}

            {imageUrl ? (
              <div className="overflow-hidden rounded-xl border border-white/10 bg-black">
                <img
                  src={imageUrl}
                  alt={`${reportCropName} leaf`}
                  className="w-full max-h-96 object-contain"
                />
              </div>
            ) : (
              <p className="text-xs text-[#a1a1aa]">
                {report.has_image ? t.reportDetail.loadingPhoto : t.reportDetail.noPhoto}
              </p>
            )}
          </GlassPanel>

          {/* Right: AI Screening */}
          <GlassPanel gold className="lg:col-span-6 space-y-5">
            <div className="flex items-center justify-between gap-3 border-b border-white/10 pb-3">
              <div className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-[#a78b71]" />
                <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.reportDetail.aiTitle}</h2>
              </div>
              {report.has_image && (
                <Button size="sm" onClick={() => void handleRunPrediction()} disabled={isRunningAi}>
                  {isRunningAi
                    ? t.reportDetail.runningAi
                    : prediction
                      ? t.reportDetail.rerunAi
                      : t.reportDetail.runAi}
                </Button>
              )}
            </div>

            {aiError && <AlertBanner tone="warning" title="AI Detection Status" message={aiError} />}

            {prediction ? (
              <div className="space-y-4">
                {prediction.crop_mismatch && detectedCropName && (
                  <div className="rounded-xl border border-amber-400/35 bg-amber-950/30 p-4 space-y-3">
                    <div className="flex items-center gap-2 text-amber-200 text-sm font-medium">
                      <ShieldAlert className="h-4 w-4 shrink-0" />
                      <span>{t.reportDetail.mismatchTitle}</span>
                    </div>
                    <p className="text-xs text-amber-100/90 leading-relaxed">
                      {t.reportDetail.mismatchDesc} ({t.reportDetail.selectedCrop}:{" "}
                      <strong>{reportCropName}</strong> · {t.reportDetail.detectedCrop}:{" "}
                      <strong>{detectedCropName}</strong>)
                    </p>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void handleConfirmDetectedCrop()}
                      disabled={isUpdatingCrop}
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      {isUpdatingCrop
                        ? t.reportDetail.confirmingCrop
                        : t.reportDetail.confirmDetectedBtn}
                    </Button>
                  </div>
                )}

                {prediction.is_uncertain && (
                  <AlertBanner
                    tone="warning"
                    title={t.reportDetail.uncertainTitle}
                    message={t.reportDetail.uncertainDesc}
                  />
                )}

                <div className="rounded-xl border border-white/10 bg-white/[0.02] p-4 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs text-[#a1a1aa]">{t.reportDetail.outcome}</span>
                    <Badge
                      tone={
                        prediction.is_uncertain || prediction.crop_mismatch
                          ? "amber"
                          : prediction.detected_condition_kind === "pest"
                            ? "red"
                            : "green"
                      }
                    >
                      {prediction.crop_mismatch
                        ? t.reportDetail.mismatchTitle
                        : prediction.is_uncertain
                          ? t.reportDetail.kindUncertain
                          : getConditionDisplayName(prediction.disease_name, lang)}
                    </Badge>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-xs text-[#c9b8a0]">
                    <span>
                      {t.reportDetail.selectedCrop}: {reportCropName}
                    </span>
                    {detectedCropName && (
                      <span>
                        {t.reportDetail.detectedCrop}: {detectedCropName}
                      </span>
                    )}
                    <span>
                      {t.reportDetail.conditionKind}:{" "}
                      {conditionKindLabel(prediction.detected_condition_kind)}
                    </span>
                    <span>
                      {t.reportDetail.confidence}: {(prediction.confidence * 100).toFixed(1)}%
                    </span>
                    <span>
                      {t.reportDetail.model}: {prediction.model_name} v{prediction.model_version}
                    </span>
                    <span>
                      {t.reportDetail.calibrated}:{" "}
                      {prediction.is_calibrated ? t.reportDetail.yes : t.reportDetail.no}
                    </span>
                  </div>
                </div>

                {visibleRanked.length > 0 && (
                  <div className="space-y-2">
                    <h3 className="text-xs uppercase tracking-[0.16em] text-[#a78b71]">
                      {t.reportDetail.rankedTitle}
                    </h3>
                    <ul className="space-y-1.5">
                      {visibleRanked.map((item) => (
                        <li
                          key={item.class_label}
                          className="text-xs flex items-center justify-between text-[#f5f5f5]"
                        >
                          <span>
                            {getCropDisplayName({ code: item.crop_code }, lang)} ·{" "}
                            {getConditionDisplayName(item.disease_name, lang)}
                          </span>
                          <span className="text-[#c9b8a0] font-medium">
                            {(item.probability * 100).toFixed(1)}%
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="space-y-2 border-t border-white/10 pt-3">
                  <h3 className="text-xs uppercase tracking-[0.16em] text-[#a78b71]">
                    {t.reportDetail.guidanceTitle}
                  </h3>
                  <p className="text-sm text-[#f5f5f5]">{prediction.recommendations.summary}</p>
                  {prediction.recommendations.preventive_practices.length > 0 && (
                    <ul className="list-disc pl-5 text-xs text-[#a1a1aa] space-y-1">
                      {prediction.recommendations.preventive_practices.map((tip) => (
                        <li key={tip}>{tip}</li>
                      ))}
                    </ul>
                  )}
                  <p className="text-[11px] text-[#71717a] flex items-start gap-1.5 pt-2">
                    <ShieldAlert className="h-3.5 w-3.5 shrink-0 mt-0.5 text-[#a78b71]" />
                    <span>{t.reportDetail.preliminaryNote}</span>
                  </p>
                </div>
              </div>
            ) : (
              <p className="text-xs text-[#a1a1aa]">{t.reportDetail.noPhoto}</p>
            )}
          </GlassPanel>
        </div>
      ) : null}
    </AppLayout>
  );
}
