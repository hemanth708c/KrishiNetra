import { useEffect, useState, type FormEvent } from "react";

import { ApiError, apiClient, extractApiError } from "../api/client";
import type { FarmerProfileResponse, LanguageCode } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { AppLayout } from "../components/Layout";
import {
  AlertBanner,
  Badge,
  Button,
  GlassPanel,
  Input,
  LoadingState,
  Select,
} from "../components/ui";
import { useI18n } from "../i18n/I18nContext";

export function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const { setLang, t } = useI18n();
  const [profile, setProfile] = useState<FarmerProfileResponse | null>(null);
  const [isNewProfile, setIsNewProfile] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [displayName, setDisplayName] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState<LanguageCode>(
    user?.preferred_language ?? "en",
  );
  const [farmName, setFarmName] = useState("");
  const [village, setVillage] = useState("");
  const [taluk, setTaluk] = useState("");
  const [district, setDistrict] = useState("");
  const [stateName, setStateName] = useState("Karnataka");

  useEffect(() => {
    let active = true;
    async function load() {
      setIsLoading(true);
      try {
        const res = await apiClient.getMyProfile();
        if (!active) return;
        setProfile(res);
        setIsNewProfile(false);
        setDisplayName(res.display_name);
        setPreferredLanguage(res.preferred_language);
        setFarmName(res.farm_name ?? "");
        setVillage(res.village ?? "");
        setTaluk(res.taluk ?? "");
        setDistrict(res.district ?? "");
        setStateName(res.state);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError && err.status === 404) {
          setIsNewProfile(true);
        } else {
          setError(extractApiError(err).detail);
        }
      } finally {
        if (active) setIsLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSuccess(null);
    setIsSaving(true);

    const optional = (v: string) => (v.trim() ? v.trim() : null);
    try {
      if (isNewProfile) {
        const created = await apiClient.createMyProfile({
          farm_name: optional(farmName),
          village: optional(village),
          taluk: optional(taluk),
          district: optional(district),
          state: stateName.trim() || "Karnataka",
          preferred_language: preferredLanguage,
        });
        setProfile(created);
        setIsNewProfile(false);
        setLang(preferredLanguage);
        setSuccess(t.profile.createdSuccess);
        await refreshUser();
      } else {
        const updated = await apiClient.updateMyProfile({
          farm_name: optional(farmName),
          village: optional(village),
          taluk: optional(taluk),
          district: optional(district),
          state: stateName.trim() || "Karnataka",
          display_name: displayName.trim() || undefined,
          preferred_language: preferredLanguage,
        });
        setProfile(updated);
        setLang(preferredLanguage);
        setSuccess(t.profile.updatedSuccess);
        await refreshUser();
      }
    } catch (err) {
      setError(extractApiError(err).detail);
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <AppLayout
      eyebrow={t.profile.eyebrow}
      title={t.profile.title}
      italicAccent={t.profile.accent}
      subtitle={t.profile.subtitle}
    >
      {isLoading ? (
        <LoadingState count={2} />
      ) : (
        <form onSubmit={handleSubmit} className="max-w-3xl space-y-6">
          {error && <AlertBanner tone="error" message={error} />}
          {success && <AlertBanner tone="success" message={success} />}
          {isNewProfile && <AlertBanner tone="info" message={t.profile.newNotice} />}

          {profile && (
            <GlassPanel className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="font-editorial text-lg text-[#f5f5f5]">{profile.display_name}</p>
                <p className="text-xs text-[#a1a1aa]">{profile.phone_number ?? "No phone"}</p>
              </div>
              <Badge tone={profile.phone_verified ? "green" : "neutral"}>
                {profile.phone_verified ? t.profile.phoneVerified : t.profile.phoneUnverified}
              </Badge>
            </GlassPanel>
          )}

          <GlassPanel className="space-y-4">
            <h2 className="font-editorial text-lg text-[#e8d5b7]">{t.profile.accountSection}</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              {!isNewProfile && (
                <Input
                  id="profile-display-name"
                  label={t.auth.displayName}
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  required
                />
              )}
              <Select
                id="profile-language"
                label={t.common.languageLabel}
                value={preferredLanguage}
                onChange={(e) => setPreferredLanguage(e.target.value as LanguageCode)}
              >
                <option value="en">{t.common.english}</option>
                <option value="kn">{t.common.kannada}</option>
              </Select>
            </div>
          </GlassPanel>

          <GlassPanel gold className="space-y-4">
            <h2 className="font-editorial text-lg text-[#e8d5b7]">{t.profile.farmSection}</h2>
            <Input
              id="profile-farm-name"
              label={t.profile.farmName}
              placeholder="Nandi Organic Farm"
              value={farmName}
              onChange={(e) => setFarmName(e.target.value)}
            />
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                id="profile-village"
                label={t.profile.village}
                placeholder="Devanahalli"
                value={village}
                onChange={(e) => setVillage(e.target.value)}
              />
              <Input
                id="profile-taluk"
                label={t.profile.taluk}
                placeholder="Devanahalli"
                value={taluk}
                onChange={(e) => setTaluk(e.target.value)}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                id="profile-district"
                label={t.profile.district}
                placeholder="Bengaluru Rural"
                value={district}
                onChange={(e) => setDistrict(e.target.value)}
              />
              <Input
                id="profile-state"
                label={t.profile.state}
                value={stateName}
                onChange={(e) => setStateName(e.target.value)}
                required
              />
            </div>
            <div className="pt-2 flex justify-end">
              <Button type="submit" disabled={isSaving}>
                {isSaving ? t.profile.savingBtn : t.profile.saveBtn}
              </Button>
            </div>
          </GlassPanel>
        </form>
      )}
    </AppLayout>
  );
}
