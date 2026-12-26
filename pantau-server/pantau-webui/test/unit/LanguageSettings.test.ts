import { shallowMount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import LanguageSettings from '~/views/settings/LanguageSettings.vue';
import { useSettingsStore } from '~/stores/settings';
import { LANGUAGE_NAMES, SUPPORTED, setAppLocale } from '~/i18n';

describe('LanguageSettings', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    setAppLocale('en');
  });

  afterEach(() => setAppLocale('en'));

  test('offers every supported locale, in order, by its endonym', () => {
    useSettingsStore().$patch({ _loaded: true });
    const wrapper = shallowMount(LanguageSettings as any, {
      stubs: { 'b-select': { template: '<select><slot /></select>' } },
      mocks: { $t: (key: string) => key },
    });

    const options = wrapper.findAll('option').wrappers;
    expect(options.map(o => o.attributes('value'))).toEqual(SUPPORTED);
    expect(options.map(o => o.text())).toEqual(SUPPORTED.map(code => LANGUAGE_NAMES[code]));
    wrapper.destroy();
  });
});
