import { CloudRain, MapPin } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { ApiError, apiClient, extractApiError } from "../api/client";
import type {
  FarmerProfileResponse,
  WeatherCurrentResponse,
  WeatherForecastResponse,
} from "../api/types";
import { FarmLocationPicker } from "../components/FarmLocationPicker";
import { AppLayout } from "../components/Layout";
import {
  AlertBanner,
  Badge,
  Button,
  EmptyState,
  GlassPanel,
  LoadingState,
} from "../components/ui";
import { useI18n } from "../i18n/I18nContext";

export function WeatherPage() {
  const { t } = useI18n();
  const [current, setCurrent] = useState<WeatherCurrentResponse | null>(null);
  const [forecast, setForecast] = useState<WeatherForecastResponse | null>(null);
  const [profile, setProfile] = useState<FarmerProfileResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [locationMissing, setLocationMissing] = useState<string | null>(null);
  const [isEditingLocation, setIsEditingLocation] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadWeather = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    setLocationMissing(null);
    try {
      const [curRes, fcRes, profileRes] = await Promise.all([
        apiClient.getCurrentWeather(),
        apiClient.getWeatherForecast(),
        apiClient.getMyProfile().catch(() => null),
      ]);
      setCurrent(curRes);
      setForecast(fcRes);
      setProfile(profileRes);
    } catch (err) {
      const apiErr = extractApiError(err);
      if (apiErr instanceof ApiError && apiErr.status === 422) {
        setLocationMissing(apiErr.detail);
        setCurrent(null);
        setForecast(null);
        const profileRes = await apiClient.getMyProfile().catch(() => null);
        setProfile(profileRes);
      } else {
        setError(apiErr.detail);
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadWeather();
  }, [loadWeather]);

  const handleLocationSaved = (updatedProfile: FarmerProfileResponse) => {
    setProfile(updatedProfile);
    setIsEditingLocation(false);
    setStatusMessage("Farm location saved. Fetching Open-Meteo weather...");
    void loadWeather();
  };

  return (
    <AppLayout
      eyebrow={t.weather.eyebrow}
      title={t.weather.title}
      italicAccent={t.weather.accent}
      subtitle={t.weather.subtitle}
      actions={
        !isLoading && (
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setIsEditingLocation((prev) => !prev)}
          >
            <MapPin className="h-4 w-4" />
            {locationMissing || profile?.farm_latitude == null
              ? t.weather.setLocation
              : t.weather.updateLocation}
          </Button>
        )
      }
    >
      {error && <AlertBanner tone="error" message={error} />}
      {statusMessage && <AlertBanner tone="info" message={statusMessage} />}

      {isEditingLocation && (
        <FarmLocationPicker
          initialLatitude={profile?.farm_latitude ?? null}
          initialLongitude={profile?.farm_longitude ?? null}
          onSaved={handleLocationSaved}
          onCancel={() => setIsEditingLocation(false)}
        />
      )}

      {isLoading ? (
        <LoadingState count={3} />
      ) : locationMissing ? (
        <div className="space-y-6">
          <EmptyState
            icon={<CloudRain className="h-5 w-5" />}
            title={t.weather.missingTitle}
            description={locationMissing}
            action={
              !isEditingLocation ? (
                <Button onClick={() => setIsEditingLocation(true)}>
                  <MapPin className="h-4 w-4" />
                  {t.weather.setLocation}
                </Button>
              ) : undefined
            }
          />
          {!isEditingLocation && (
            <FarmLocationPicker
              initialLatitude={profile?.farm_latitude ?? null}
              initialLongitude={profile?.farm_longitude ?? null}
              onSaved={handleLocationSaved}
            />
          )}
        </div>
      ) : current && forecast ? (
        <div className="space-y-8">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge tone="gold">Provider: {current.provider}</Badge>
            <Badge>Timezone: {current.timezone}</Badge>
            <Badge>{current.cache_hit ? "Cached response" : "Live fetch"}</Badge>
            <Badge>
              Source:{" "}
              {current.location_source === "verified_farm_location"
                ? "Verified farm location"
                : "Report location"}
            </Badge>
            {profile?.farm_latitude != null && profile?.farm_longitude != null && (
              <Badge>
                Coords: {profile.farm_latitude.toFixed(4)}, {profile.farm_longitude.toFixed(4)}
              </Badge>
            )}
            {current.district && <Badge>{current.district}</Badge>}
          </div>

          <GlassPanel gold className="grid gap-8 lg:grid-cols-12 items-center">
            <div className="lg:col-span-5 space-y-2">
              <p className="text-[11px] uppercase tracking-[0.2em] text-[#a78b71]">
                {t.weather.currentObs} · {current.observed_at}
              </p>
              <p className="font-editorial text-5xl sm:text-6xl text-[#f5f5f5]">
                {current.temperature_c.toFixed(1)}°C
              </p>
              <p className="text-base text-[#e8d5b7]">{current.weather_condition}</p>
            </div>

            <div className="lg:col-span-7 grid grid-cols-3 gap-4 border-t lg:border-t-0 lg:border-l border-white/10 pt-5 lg:pt-0 lg:pl-8">
              <div>
                <p className="text-xs text-[#a1a1aa]">{t.weather.humidity}</p>
                <p className="mt-1 font-editorial text-2xl text-[#f5f5f5]">
                  {current.relative_humidity_percent.toFixed(0)}%
                </p>
              </div>
              <div>
                <p className="text-xs text-[#a1a1aa]">{t.weather.precipitation}</p>
                <p className="mt-1 font-editorial text-2xl text-[#f5f5f5]">
                  {current.precipitation_mm.toFixed(1)} mm
                </p>
              </div>
              <div>
                <p className="text-xs text-[#a1a1aa]">{t.weather.wind}</p>
                <p className="mt-1 font-editorial text-2xl text-[#f5f5f5]">
                  {current.wind_speed_kmh.toFixed(1)} km/h
                </p>
              </div>
            </div>
          </GlassPanel>

          <GlassPanel className="space-y-5">
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <h2 className="font-editorial text-xl text-[#f5f5f5]">{t.weather.outlook}</h2>
              <span className="text-xs text-[#a1a1aa]">
                {t.weather.issued} {new Date(forecast.issued_at).toLocaleString()}
              </span>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-7">
              {forecast.days.map((day) => (
                <div
                  key={day.forecast_date}
                  className="rounded-xl border border-white/10 bg-white/[0.02] p-3.5 text-xs space-y-2"
                >
                  <p className="text-[#a78b71] font-medium">{day.forecast_date}</p>
                  <p className="text-[#f5f5f5] font-medium">{day.weather_condition}</p>
                  <p className="text-[#c9b8a0]">
                    {day.temperature_min_c.toFixed(0)}° / {day.temperature_max_c.toFixed(0)}°C
                  </p>
                  <p className="text-[#a1a1aa]">
                    Rain: {day.precipitation_sum_mm.toFixed(1)} mm
                    {day.relative_humidity_mean_percent !== null &&
                      ` · RH ${day.relative_humidity_mean_percent.toFixed(0)}%`}
                  </p>
                </div>
              ))}
            </div>
          </GlassPanel>

          <p className="text-xs text-[#71717a]">{current.limitations}</p>
        </div>
      ) : null}
    </AppLayout>
  );
}
