// Every SFC in the dashboard is imported here, and the reason is coverage.
//
// jest instruments a file from its compiled form when a test imports it, and
// from its raw source when no test does. The raw source of an SFC is not JS, so
// istanbul cannot parse it: the run prints "Failed to collect coverage from
// .../X.vue", the file lands in the report at 0 of n, and the gate reads a file
// that was never measured as a file that measured zero. Four SFCs were in that
// state (SelectCategories, Buckets, Report, TopBucketData) while the other 64
// were fine, because those four were the only ones no test reached, not even
// transitively.
//
// The imports are static and use the same "~/" specifier every other test uses,
// so each one goes through the moduleNameMapper and @vue/vue2-jest exactly as
// the tests that already reach these components do. A require() with a computed
// path does not: it leaves the SFC untransformed, which is the same failure this
// exists to prevent.
import Sfc0 from '~/App.vue';
import Sfc1 from '~/components/BucketMerge.vue';
import Sfc2 from '~/components/BucketValidate.vue';
import Sfc3 from '~/components/CategoryEditModal.vue';
import Sfc4 from '~/components/CategoryEditTree.vue';
import Sfc5 from '~/components/ColorPicker.vue';
import Sfc6 from '~/components/DevOnly.vue';
import Sfc7 from '~/components/ErrorBoundary.vue';
import Sfc8 from '~/components/EventEditor.vue';
import Sfc9 from '~/components/Footer.vue';
import Sfc10 from '~/components/Header.vue';
import Sfc11 from '~/components/InputTimeInterval.vue';
import Sfc12 from '~/components/QueryOptions.vue';
import Sfc13 from '~/components/SelectCategories.vue';
import Sfc14 from '~/components/SelectCategoriesOrPattern.vue';
import Sfc15 from '~/components/SelectableEventView.vue';
import Sfc16 from '~/components/SelectableVisualization.vue';
import Sfc17 from '~/components/StopwatchEntry.vue';
import Sfc18 from '~/components/UncategorizedNotification.vue';
import Sfc19 from '~/components/WatcherLivenessBanner.vue';
import Sfc20 from '~/views/Alerts.vue';
import Sfc21 from '~/views/BillingView.vue';
import Sfc22 from '~/views/Bucket.vue';
import Sfc23 from '~/views/Buckets.vue';
import Sfc24 from '~/views/Dev.vue';
import Sfc25 from '~/views/Graph.vue';
import Sfc26 from '~/views/Home.vue';
import Sfc27 from '~/views/NotFound.vue';
import Sfc28 from '~/views/QueryExplorer.vue';
import Sfc29 from '~/views/Report.vue';
import Sfc30 from '~/views/Search.vue';
import Sfc31 from '~/views/Stopwatch.vue';
import Sfc32 from '~/views/Timeline.vue';
import Sfc33 from '~/views/TimespiralView.vue';
import Sfc34 from '~/views/Trends.vue';
import Sfc35 from '~/views/WorkReport.vue';
import Sfc36 from '~/views/activity/Activity.vue';
import Sfc37 from '~/views/activity/ActivityView.vue';
import Sfc38 from '~/views/settings/ActivePatternSettings.vue';
import Sfc39 from '~/views/settings/CategorizationSettings.vue';
import Sfc40 from '~/views/settings/CategoryBuilder.vue';
import Sfc41 from '~/views/settings/ColorSettings.vue';
import Sfc42 from '~/views/settings/DaystartSettings.vue';
import Sfc43 from '~/views/settings/DeveloperSettings.vue';
import Sfc44 from '~/views/settings/LandingPageSettings.vue';
import Sfc45 from '~/views/settings/LanguageSettings.vue';
import Sfc46 from '~/views/settings/PantauNotifySettings.vue';
import Sfc47 from '~/views/settings/PrivacyFilterSettings.vue';
import Sfc48 from '~/views/settings/Settings.vue';
import Sfc49 from '~/views/settings/Theme.vue';
import Sfc50 from '~/views/settings/TimelineDurationSettings.vue';
import Sfc51 from '~/views/settings/UncategorizedHintSettings.vue';
import Sfc52 from '~/visualizations/Calendar.vue';
import Sfc53 from '~/visualizations/CategoryTree.vue';
import Sfc54 from '~/visualizations/CustomVisualization.vue';
import Sfc55 from '~/visualizations/EventList.vue';
import Sfc56 from '~/visualizations/ForceGraph.vue';
import Sfc57 from '~/visualizations/PeriodUsage.vue';
import Sfc58 from '~/visualizations/Score.vue';
import Sfc59 from '~/visualizations/Summary.vue';
import Sfc60 from '~/visualizations/SunburstCategories.vue';
import Sfc61 from '~/visualizations/SunburstClock.vue';
import Sfc62 from '~/visualizations/TimelineBarChart.vue';
import Sfc63 from '~/visualizations/TimelineInspect.vue';
import Sfc64 from '~/visualizations/TimelineSimple.vue';
import Sfc65 from '~/visualizations/Timespiral.vue';
import Sfc66 from '~/visualizations/TopBucketData.vue';
import Sfc67 from '~/visualizations/VisTimeline.vue';

const SFCS = [Sfc0, Sfc1, Sfc2, Sfc3, Sfc4, Sfc5, Sfc6, Sfc7, Sfc8, Sfc9, Sfc10, Sfc11, Sfc12, Sfc13, Sfc14, Sfc15, Sfc16, Sfc17, Sfc18, Sfc19, Sfc20, Sfc21, Sfc22, Sfc23, Sfc24, Sfc25, Sfc26, Sfc27, Sfc28, Sfc29, Sfc30, Sfc31, Sfc32, Sfc33, Sfc34, Sfc35, Sfc36, Sfc37, Sfc38, Sfc39, Sfc40, Sfc41, Sfc42, Sfc43, Sfc44, Sfc45, Sfc46, Sfc47, Sfc48, Sfc49, Sfc50, Sfc51, Sfc52, Sfc53, Sfc54, Sfc55, Sfc56, Sfc57, Sfc58, Sfc59, Sfc60, Sfc61, Sfc62, Sfc63, Sfc64, Sfc65, Sfc66, Sfc67];

describe('every SFC is imported by a test', () => {
  it('found the dashboard', () => {
    expect(SFCS.length).toBe(68);
  });

  it('imports each of them, so none is instrumented from its raw source', () => {
    expect(SFCS.filter((sfc) => !sfc)).toEqual([]);
  });
});
