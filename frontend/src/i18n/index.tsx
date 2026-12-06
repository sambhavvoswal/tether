import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Lang } from "../api/types";
import { en, type Dict } from "./en";
import { hi } from "./hi";

/** Add a language here (and a dictionary file) to support it everywhere. */
export const DICTIONARIES: Record<Lang, Dict> = { en, hi };
export const LANGUAGES: { code: Lang; label: string }[] = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
];

type TFn = (key: keyof Dict, params?: Record<string, string | number>) => string;

interface I18nValue {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: TFn;
  /** Translate a value from a known group, e.g. label("mood", "low"). Falls back to the raw value. */
  label: (group: string, value: string) => string;
  formatDate: (iso: string | Date, opts?: Intl.DateTimeFormatOptions) => string;
}

const I18nContext = createContext<I18nValue | null>(null);
const STORAGE_KEY = "tether.lang";

export function translate(lang: Lang, key: keyof Dict, params?: Record<string, string | number>): string {
  let text: string = DICTIONARIES[lang]?.[key] ?? en[key] ?? String(key);
  if (params) {
    for (const [k, v] of Object.entries(params)) text = text.replaceAll(`{${k}}`, String(v));
  }
  return text;
}

export function labelFor(lang: Lang, group: string, value: string): string {
  const key = `${group}.${value}` as keyof Dict;
  const text = DICTIONARIES[lang]?.[key] ?? en[key];
  return text ?? value.replaceAll("_", " ");
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved === "hi" || saved === "en" ? saved : "en";
  });

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    localStorage.setItem(STORAGE_KEY, l);
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const value = useMemo<I18nValue>(
    () => ({
      lang,
      setLang,
      t: (key, params) => translate(lang, key, params),
      label: (group, value) => labelFor(lang, group, value),
      formatDate: (iso, opts = { day: "numeric", month: "short", year: "numeric" }) =>
        new Intl.DateTimeFormat(lang === "hi" ? "hi-IN" : "en-IN", opts).format(
          typeof iso === "string" ? new Date(iso) : iso,
        ),
    }),
    [lang, setLang],
  );
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside I18nProvider");
  return ctx;
}
