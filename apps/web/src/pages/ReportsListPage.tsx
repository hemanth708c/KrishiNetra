import { ArrowRight, FilePlus2, FileText } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError, apiClient, extractApiError } from "../api/client";
import type { PredictionResponse, ReportResponse } from "../api/types";
import { AppLayout } from "../components/Layout";
import { AlertBanner, Badge, Button, EmptyState, GlassPanel, LoadingState } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { getConditionDisplayName, getCropDisplayName } from "../i18n/translations";

const PAGE_SIZE = 10;

export function ReportsListPage() {
  const { lang, t } = useI18n();
  const [items, setItems] = useState<ReportResponse[]>([]);
  const [predictionsByReport, setPredictionsByReport] = useState<Record<string, PredictionResponse>>({});
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setIsLoading(true);
      setError(null);
      try {
        const res = await apiClient.listReports({ limit: PAGE_SIZE, offset });
        if (!active) return;
        setItems(res.items);
        setTotal(res.total);

        const preds = await Promise.allSettled(
          res.items.map(async (rep) => ({ id: rep.id, pred: await apiClient.getPrediction(rep.id) })),
        );
        if (!active) return;
        const nextMap: Record<string, PredictionResponse> = {};
        for (const outcome of preds) {
          if (outcome.status === "fulfilled") {
            nextMap[outcome.value.id] = outcome.value.pred;
          } else if (!(outcome.reason instanceof ApiError && outcome.reason.status === 404)) {
            // Ignore absent predictions cleanly.
          }
        }
        setPredictionsByReport(nextMap);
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
  }, [offset]);

  return (
    <AppLayout
      eyebrow={t.reports.eyebrow}
      title={t.reports.title}
      italicAccent={t.reports.accent}
      subtitle={t.reports.subtitle}
      actions={
        <Link to="/report/new">
          <Button size="sm">
            <FilePlus2 className="h-4 w-4" />
            {t.nav.newReport}
          </Button>
        </Link>
      }
    >
      {error && <AlertBanner tone="error" message={error} />}

      {isLoading ? (
        <LoadingState count={3} />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-5 w-5" />}
          title={t.reports.emptyTitle}
          description={t.reports.emptyDesc}
          action={
            <Link to="/report/new">
              <Button size="sm">{t.nav.newReport}</Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-4">
          <ol className="relative border-l border-[#a78b71]/30 ml-3 space-y-5 pl-6">
            {items.map((rep) => {
              const pred = predictionsByReport[rep.id];
              return (
                <li key={rep.id} className="relative">
                  <span
                    className="absolute -left-[31px] top-6 h-3 w-3 rounded-full border border-[#e8d5b7] bg-[#0a0a0a]"
                    aria-hidden="true"
                  />
                  <GlassPanel className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:border-[#a78b71]/40 transition-colors">
                    <div className="space-y-1.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-2 text-xs text-[#a1a1aa]">
                        <span>{new Date(rep.submitted_at).toLocaleString()}</span>
                        <span>·</span>
                        <span className="capitalize text-[#c9b8a0]">{rep.submission_type}</span>
                      </div>
                      <h2 className="font-editorial text-xl text-[#f5f5f5] truncate">
                        {getCropDisplayName(
                          {
                            code: rep.crop_code,
                            name_en: rep.crop_name_en,
                            name_kn: rep.crop_name_kn,
                          },
                          lang,
                        )}
                      </h2>
                      {rep.description && (
                        <p className="text-sm text-[#a1a1aa] line-clamp-2">{rep.description}</p>
                      )}
                      {pred && (
                        <p className="text-xs text-[#e8d5b7] pt-1">
                          {t.reportDetail.aiTitle}:{" "}
                          <span className="font-semibold">
                            {pred.is_uncertain
                              ? t.reportDetail.kindUncertain
                              : getConditionDisplayName(pred.disease_name, lang)}
                          </span>{" "}
                          ({(pred.confidence * 100).toFixed(1)}% · v{pred.model_version})
                        </p>
                      )}
                    </div>

                    <div className="flex items-center gap-3 shrink-0">
                      <Badge tone={rep.has_image ? "gold" : "neutral"}>
                        {rep.has_image ? t.reports.photoAttached : t.reports.noPhoto}
                      </Badge>
                      <Badge tone={rep.status === "resolved" ? "green" : "neutral"}>
                        {rep.status}
                      </Badge>
                      <Link to={`/reports/${rep.id}`}>
                        <Button variant="secondary" size="sm">
                          {t.reports.openDetails} <ArrowRight className="h-3.5 w-3.5" />
                        </Button>
                      </Link>
                    </div>
                  </GlassPanel>
                </li>
              );
            })}
          </ol>

          {total > PAGE_SIZE && (
            <div className="flex items-center justify-between pt-3">
              <Button
                variant="secondary"
                size="sm"
                disabled={offset === 0}
                onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
              >
                Previous
              </Button>
              <span className="text-xs text-[#a1a1aa]">
                {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
              </span>
              <Button
                variant="secondary"
                size="sm"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
              >
                Next
              </Button>
            </div>
          )}
        </div>
      )}
    </AppLayout>
  );
}
