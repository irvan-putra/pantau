describe('i18n', () => {
  const loadI18n = () => {
    jest.resetModules();
    return require('~/i18n');
  };

  beforeEach(() => {
    localStorage.clear();
    document.documentElement.removeAttribute('lang');
    document.documentElement.removeAttribute('dir');
  });

  afterEach(() => {
    jest.resetModules();
  });

  test('English is the only supported locale', () => {
    const { SUPPORTED, isAppLocale, LANGUAGE_NAMES } = loadI18n();
    expect(SUPPORTED).toEqual(['en']);
    expect(isAppLocale('en')).toBe(true);
    for (const gone of ['de', 'fr', 'ja', 'ar', 'id', 'zh-CN', 'pt-BR', '']) {
      expect(isAppLocale(gone)).toBe(false);
    }
    expect(LANGUAGE_NAMES).toEqual({ en: 'English' });
  });

  test('the interface starts in English whatever the browser asks for', () => {
    Object.defineProperty(navigator, 'language', { value: 'de-DE', configurable: true });
    const { i18n } = loadI18n();
    expect(i18n.locale).toBe('en');
    expect(document.documentElement.lang).toBe('en');
    expect(document.documentElement.dir).toBe('ltr');
  });

  test('a saved locale from before the translations were removed falls back to English', () => {
    localStorage.setItem('locale', 'ja');
    const { i18n } = loadI18n();
    expect(i18n.locale).toBe('en');
  });

  test('setAppLocale keeps English for anything that is not English', () => {
    const { setAppLocale, i18n } = loadI18n();
    setAppLocale('fr');
    expect(i18n.locale).toBe('en');
    expect(document.documentElement.lang).toBe('en');
    expect(document.documentElement.dir).toBe('ltr');
    expect(localStorage.getItem('locale')).toBe('en');
  });

  test('English messages still resolve through $t', () => {
    const { i18n } = loadI18n();
    expect(i18n.t('common.save')).toBe('Save');
    expect(i18n.t('settings.language.title')).not.toBe('settings.language.title');
  });
});
