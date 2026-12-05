import { CheckCircle2, Cpu, FilePlus2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { apiClient, extractApiError } from "../api/client";
import type { CropResponse, PredictionResponse, ReportResponse } from "../api/types";
import { ImageUploader } from "../components/ImageUploader";
import { AppLayout } from "../components/Layout";
import {
  AlertBanner,
  Button,
  ConfirmDialog,
  GlassPanel,
  LoadingState,
  Select,
  Textarea,
} from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { getConditionDisplayName, getCropDisplayName } from "../i18n/translations";

export function ReportCreatePage() {
  const { lang, t } = useI18n();
  const navigate = useNavigate();
  const [crops, setCrops] = useState<CropResponse[]>([]);
  const [selectedCropId, setSelectedCropId] = useState("");
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File | null>(null);

  const [isLoadingCrops, setIsLoadingCrops] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdReport, setCreatedReport] = useState<ReportResponse | null>(null);
  const [autoPrediction, setAutoPrediction] = useState<PredictionResponse | null>(null);
  const [aiWarning, setAiWarning] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function loadCrops() {
      setIsLoadingCrops(true);
      try {
        const res = await apiClient.listCrops({ limit: 100, offset: 0 });
        if (!active) return;
        setCrops(res.items);
        if (res.items.length > 0) {
          setSelectedCropId(res.items[0].id);
        }
      } catch (err) {
        if (active) setError(extractApiError(err).detail);
      } finally {
        if (active) setIsLoadingCrops(false);
      }
    }
    void loadCrops();
    return () => {
      active = false;
    };
  }, []);

  const validateAndOpenConfirm = (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!selectedCropId) {
      setError(t.reportNew.errCrop);
      return;
    }
    if (!file) {
      setError(t.reportNew.errFile);
      return;
    }
    setConfirmOpen(true);
  };

  const handleConfirmedSubmit = async () => {
    setConfirmOpen(false);
    setError(null);
    setAiWarning(null);
    setIsSubmitting(true);
    try {
      let report = createdReport;
      if (!report) {
        report = await apiClient.createReport({
          crop_id: selectedCropId,
          submission_type: "disease",
          description: description.trim() ? description.trim() : null,
        });
        if (file) {
          await apiClient.uploadReportImage(report.id, file);
        }
        report = await apiClient.getReport(report.id);
        setCreatedReport(report);
      }

      try {
        const pred = await apiClient.runPrediction(report.id);
        setAutoPrediction(pred);
        navigate(`/reports/${report.id}`);
      } catch (aiErr) {
        setAiWarning(extractApiError(aiErr).detail);
      }
    } catch (err) {
      setError(extractApiError(err).detail);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AppLayout
      eyebrow={t.reportNew.eyebrow}
      title={t.reportNew.title}
      italicAccent={t.reportNew.accent}
      subtitle={t.reportNew.subtitle}
    >
      {isLoadingCrops ? (
        <LoadingState count={2} />
      ) : createdReport ? (
        <GlassPanel gold className="max-w-2xl space-y-5">
          <div className="flex items-center gap-3 text-[#e8d5b7]">
            <CheckCircle2 className="h-6 w-6 text-[#a78b71]" />
            <h2 className="font-editorial text-2xl font-medium">{t.reportNew.successTitle}</h2>
          </div>

          {aiWarning && <AlertBanner tone="warning" message={aiWarning} />}

          <p className="text-sm text-[#c9b8a0]">
            {getCropDisplayName(
              {
                code: createdReport.crop_code,
                name_en: createdReport.crop_name_en,
                name_kn: createdReport.crop_name_kn,
              },
              lang,
            )}
            {autoPrediction && (
              <>
                {" · "}
                <span className="font-semibold text-[#f5f5f5]">
                  {getConditionDisplayName(autoPrediction.disease_name, lang)} (
                  {(autoPrediction.confidence * 100).toFixed(1)}%)
                </span>
              </>
            )}
          </p>

          <div className="flex flex-wrap gap-3 pt-2">
            <Link to={`/reports/${createdReport.id}`}>
              <Button>{t.reportNew.openReportBtn}</Button>
            </Link>
            <Button
              variant="secondary"
              onClick={() => {
                setCreatedReport(null);
                setAutoPrediction(null);
                setAiWarning(null);
                setDescription("");
                setFile(null);
              }}
            >
              <FilePlus2 className="h-4 w-4" />
              {t.reportNew.anotherBtn}
            </Button>
          </div>
        </GlassPanel>
      ) : (
        <form onSubmit={validateAndOpenConfirm} className="max-w-3xl space-y-6">
          {error && <AlertBanner tone="error" message={error} />}

          {/* Stage 01: Select Crop */}
          <GlassPanel className="space-y-4">
            <div className="border-b border-white/10 pb-3">
              <p className="text-[11px] uppercase tracking-[0.18em] text-[#a78b71]">
                {t.reportNew.stage1Title}
              </p>
              <p className="text-xs text-[#a1a1aa] mt-1">{t.reportNew.stage1Hint}</p>
            </div>
            <Select
              id="report-crop"
              label={t.reportNew.cropLabel}
              value={selectedCropId}
              onChange={(e) => setSelectedCropId(e.target.value)}
            >
              {crops.map((crop) => (
                <option key={crop.id} value={crop.id}>
                  {getCropDisplayName(crop, lang)}
                </option>
              ))}
            </Select>
          </GlassPanel>

          {/* Stage 02: Upload Photograph */}
          <GlassPanel className="space-y-4">
            <div className="border-b border-white/10 pb-3">
              <p className="text-[11px] uppercase tracking-[0.18em] text-[#a78b71]">
                {t.reportNew.stage2Title}
              </p>
              <p className="text-xs text-[#a1a1aa] mt-1">{t.reportNew.stage2Hint}</p>
            </div>
            <ImageUploader file={file} onChange={setFile} />
          </GlassPanel>

          {/* Stage 03: Optional Description */}
          <GlassPanel className="space-y-4">
            <div className="border-b border-white/10 pb-3">
              <p className="text-[11px] uppercase tracking-[0.18em] text-[#a78b71]">
                {t.reportNew.stage3Title}
              </p>
              <p className="text-xs text-[#a1a1aa] mt-1">{t.reportNew.stage3Hint}</p>
            </div>
            <Textarea
              id="report-description"
              label={t.reportNew.descLabel}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder={t.reportNew.descPlaceholder}
              rows={3}
            />
          </GlassPanel>

          {/* Stage 04: Submit & Automatic AI Screening */}
          <GlassPanel gold className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-2 text-xs text-[#c9b8a0]">
              <Cpu className="h-4 w-4 text-[#a78b71]" />
              <span>{t.reportNew.stage4Title}</span>
            </div>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? t.reportNew.submittingBtn : t.reportNew.submitBtn}
            </Button>
          </GlassPanel>
        </form>
      )}

      <ConfirmDialog
        open={confirmOpen}
        title={t.reportNew.confirmTitle}
        description={t.reportNew.confirmMsg}
        confirmLabel={t.reportNew.confirmBtn}
        onConfirm={() => void handleConfirmedSubmit()}
        onCancel={() => setConfirmOpen(false)}
      />
    </AppLayout>
  );
}
