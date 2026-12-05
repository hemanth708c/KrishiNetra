import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

import type { LanguageCode } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { TRANSLATIONS } from "./translations";

const LANG_STORAGE_KEY = "krishinetra_preferred_language";

function readStoredLanguage(): LanguageCode {
  try {
    const val = localStorage.getItem(LANG_STORAGE_KEY);
    return val === "kn" ? "kn" : "en";
  } catch {
    return "en";
  }
}

export interface I18nContextValue {
  lang: LanguageCode;
  setLang: (next: LanguageCode) => void;
  t: (typeof TRANSLATIONS)["en"] | (typeof TRANSLATIONS)["kn"];
}

const I18nContext = createContext<I18nContextValue | undefined>(undefined);

export function I18nProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [lang, setLangState] = useState<LanguageCode>(() => readStoredLanguage());

  useEffect(() => {
    if (user?.preferred_language === "kn" || user?.preferred_language === "en") {
      setLangState(user.preferred_language);
      try {
        localStorage.setItem(LANG_STORAGE_KEY, user.preferred_language);
      } catch {
        // Ignore storage errors in restricted environments.
      }
    }
  }, [user?.preferred_language]);

  const setLang = (next: LanguageCode) => {
    setLangState(next);
    try {
      localStorage.setItem(LANG_STORAGE_KEY, next);
    } catch {
      // Ignore storage errors.
    }
  };

  return (
    <I18nContext.Provider value={{ lang, setLang, t: TRANSLATIONS[lang] }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) {
    return {
      lang: "en",
      setLang: () => {},
      t: TRANSLATIONS.en,
    };
  }
  return ctx;
}
