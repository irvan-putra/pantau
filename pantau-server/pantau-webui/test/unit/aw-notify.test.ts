import { parsePantauNotifyConfig, parseThresholds } from '~/util/pantau-notify';

describe('parseThresholds', () => {
  test('parses comma-separated positive whole minutes', () => {
    expect(parseThresholds('15, 30, 60')).toEqual([15, 30, 60]);
  });

  test('accepts the Arabic comma separator', () => {
    expect(parseThresholds('60، 120، 240')).toEqual([60, 120, 240]);
  });

  test.each(['', '60.5', '60, abc', '60, -5', '60, 0', '60,', '60،'])(
    'rejects invalid threshold input %p',
    input => {
      expect(parseThresholds(input)).toBeNull();
    }
  );
});

describe('parsePantauNotifyConfig', () => {
  const canonicalAlert = {
    category: 'Work',
    label: '💼 Work',
    thresholds_minutes: [60, 120, 240],
    positive: true,
  };

  test('accepts the full pantau-notify-rs config shape', () => {
    const config = {
      alerts: [canonicalAlert],
      hourly_checkins: true,
      new_day_greetings: false,
      server_monitoring: true,
      productivity_score: true,
      http_port: 0,
    };
    expect(parsePantauNotifyConfig(config)).toEqual(config);
  });

  test('accepts enabled: true', () => {
    const config = { enabled: true, alerts: [canonicalAlert] };
    expect(parsePantauNotifyConfig(config)).toEqual(config);
  });

  test('accepts enabled: false', () => {
    const config = { enabled: false, alerts: [] };
    expect(parsePantauNotifyConfig(config)).toEqual(config);
  });

  test('accepts missing enabled (undefined)', () => {
    const config = { alerts: [] };
    expect(parsePantauNotifyConfig(config)).toEqual(config);
  });

  test('preserves an explicitly empty alert list', () => {
    expect(parsePantauNotifyConfig({ alerts: [] })).toEqual({ alerts: [] });
  });

  test('migrates the original Android array shape', () => {
    expect(
      parsePantauNotifyConfig([
        { category: null, label: 'All', thresholdMinutes: [60, 240], positive: false },
      ])
    ).toEqual({
      alerts: [{ category: 'All', label: 'All', thresholds_minutes: [60, 240], positive: false }],
    });
  });

  test('migrates an empty original Android array', () => {
    expect(parsePantauNotifyConfig([])).toEqual({ alerts: [] });
  });

  test.each([
    null,
    { alerts: 'bad' },
    { alerts: [{ ...canonicalAlert, category: null }] },
    { alerts: [{ ...canonicalAlert, thresholds_minutes: [] }] },
    { alerts: [{ ...canonicalAlert, thresholds_minutes: [0] }] },
    { alerts: [canonicalAlert], hourly_checkins: 'yes' },
    { alerts: [canonicalAlert], http_port: 70000 },
    { alerts: [canonicalAlert], enabled: 'yes' },
  ])('rejects unsupported config %p', config => {
    expect(parsePantauNotifyConfig(config)).toBeNull();
  });
});
