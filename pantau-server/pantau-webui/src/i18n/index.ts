import Vue from 'vue';
import VueI18n from 'vue-i18n';
import moment from 'moment';

import en from './locales/en';

Vue.use(VueI18n);

/**
 * The interface ships in English only.
 *
 * The translations that used to live beside `en.ts` were removed at the owner's
 * request: they were not used, and a locale nobody reads is a file that rots
 * silently. The i18n layer stays because every view already asks `$t()` for its
 * strings, and that is what keeps the English copy in one place.
 */
export type AppLocale = 'en';

export const SUPPORTED: AppLocale[] = ['en'];

/** Each language's name in that language (its endonym), shown in the language picker. */
export const LANGUAGE_NAMES: Record<AppLocale, string> = {
  en: 'English',
};

export function isAppLocale(value: string | null | undefined): value is AppLocale {
  return SUPPORTED.includes(value as AppLocale);
}

const HTML_LANG: Record<AppLocale, string> = {
  en: 'en',
};

export function getInitialLocale(): AppLocale {
  return 'en';
}

const MOMENT_LOCALE: Record<AppLocale, string> = {
  en: 'en',
};

const initialLocale = getInitialLocale();

export const i18n = new VueI18n({
  locale: initialLocale,
  fallbackLocale: 'en',
  messages: {
    en,
  },
  silentTranslationWarn: process.env.NODE_ENV === 'production',
});

export function isRtlLocale(locale: AppLocale): boolean {
  return locale !== 'en';
}

function applyDocumentLocale(locale: AppLocale): void {
  if (typeof document === 'undefined') return;
  document.documentElement.lang = HTML_LANG[locale];
  document.documentElement.dir = isRtlLocale(locale) ? 'rtl' : 'ltr';
}

moment.locale(MOMENT_LOCALE[initialLocale]);
applyDocumentLocale(initialLocale);

export function setAppLocale(locale: string): void {
  const next = isAppLocale(locale) ? locale : 'en';
  i18n.locale = next;
  moment.locale(MOMENT_LOCALE[next]);
  applyDocumentLocale(next);
  try {
    localStorage.setItem('locale', next);
  } catch {
    /* ignore */
  }
}
