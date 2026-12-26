const mockGetSettings = jest.fn();

jest.mock('~/util/pantauclient', () => ({
  getClient: () => ({
    get_settings: mockGetSettings,
    req: {
      defaults: { timeout: 0 },
      post: jest.fn(),
    },
  }),
}));

import { setActivePinia, createPinia } from 'pinia';
import { useSettingsStore } from '~/stores/settings';
import { i18n } from '~/i18n';

describe('settings store locale loading', () => {
  let settingsStore;

  beforeEach(() => {
    setActivePinia(createPinia());
    settingsStore = useSettingsStore();
    settingsStore.$reset();
    settingsStore.$patch({ _loaded: false });
    mockGetSettings.mockReset();
    mockGetSettings.mockResolvedValue({});
    i18n.locale = 'en';
    localStorage.clear();
  });

  test('load ignores removed settings keys', async () => {
    mockGetSettings.mockResolvedValue({ showYearly: true, useMultidevice: true });
    localStorage.setItem('showYearly', 'true');
    localStorage.setItem('useMultidevice', 'true');

    await settingsStore.load();

    for (const key of ['showYearly', 'useMultidevice']) {
      expect(key in settingsStore.$state).toBe(false);
      expect(settingsStore._storedKeys).not.toContain(key);
    }
  });

  test('load ignores a locale the interface no longer ships', async () => {
    const warn = jest.spyOn(console, 'warn').mockImplementation(jest.fn());
    mockGetSettings.mockResolvedValue({ locale: 'de' });

    await settingsStore.load();

    expect(warn).toHaveBeenCalledWith('Ignoring invalid locale from server:', 'de');
    expect(settingsStore.locale).toBe('en');
    expect(i18n.locale).toBe('en');
    expect(document.documentElement.lang).toBe('en');
    expect(settingsStore.loaded).toBe(true);
    warn.mockRestore();
  });

  test('load ignores invalid locale from server', async () => {
    const warn = jest.spyOn(console, 'warn').mockImplementation(jest.fn());
    mockGetSettings.mockResolvedValue({ locale: 'pt' });

    await settingsStore.load();

    expect(warn).toHaveBeenCalledWith('Ignoring invalid locale from server:', 'pt');
    expect(settingsStore.locale).toBe('en');
    warn.mockRestore();
  });

  test('load ignores a saved locale the interface no longer ships', async () => {
    const warn = jest.spyOn(console, 'warn').mockImplementation(jest.fn());
    localStorage.setItem('locale', 'zh-CN');
    mockGetSettings.mockResolvedValue({});

    await settingsStore.load();

    expect(warn).toHaveBeenCalledWith('Ignoring invalid locale from storage:', 'zh-CN');
    expect(settingsStore.locale).toBe('en');
    expect(i18n.locale).toBe('en');
    warn.mockRestore();
  });

  test('load ignores invalid locale from localStorage', async () => {
    const warn = jest.spyOn(console, 'warn').mockImplementation(jest.fn());
    localStorage.setItem('locale', 'xx');
    mockGetSettings.mockResolvedValue({});

    await settingsStore.load();

    expect(warn).toHaveBeenCalledWith('Ignoring invalid locale from storage:', 'xx');
    expect(settingsStore.locale).toBe('en');
    warn.mockRestore();
  });
});
