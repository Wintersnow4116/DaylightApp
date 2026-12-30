# Phase 3C.1–3C.2 native UI implementation handoff

Date: 2026-12-20. Status: implementation ready for independent UI review;
Apple-platform compilation, simulator interaction, and visual acceptance remain pending.
Phase 3C.3 has not started. No staging, commit, push, or remote CI dispatch performed.

## Scope and exact task files

- `iOSApp/DaylightDesignSystem.swift` (new): adaptive color tokens, semantic typography,
  spacing, radii, opaque cards, atmospheric background, solar ring, action button,
  native navigation tint modifier.
- `iOSApp/DaylightTodayView.swift` (new): the single Today implementation, extracted
  from the original root view and restyled with the shared components.
- `iOSApp/DaylightProgressView.swift`: removes the old private Today implementation
  and applies the shared navigation tint. The existing TabView and its tab order,
  loading/retry state, alert, and scene-active refresh remain in place.
- `docs/PHASE3C1-2-UI-HANDOFF.md` (new): this review handoff and validation record.

No changes made to SharedCore, Store, History/manual entry, Settings, Watch,
UI-test isolation, test assertions, project configuration, or CI. The prototype was
read only as a reference; nothing within `prototypes/daylight-web/` was changed.

## Implementation decisions

- Preserve the existing Chinese-language native interface. The primary metric is
  “日光时间”, with whole recorded minutes prominent and the goal/remaining minutes
  secondary. VoiceOver retains the exact accumulated duration in hours/minutes/seconds.
- Consume `DailyDaylightSummary` without modifying its calculation. Active-session
  provisional time, current calendar/time-zone segmentation, whole-minute rounding,
  remaining minutes, and goal persistence retain their existing semantics.
- A thin neutral track carries a gold arc with rounded caps and a localized gold
  endpoint. Geometry defensively clamps finite input to 0...1; the underlying core
  already caps progress. The endpoint represents goal progress, not solar position.
- Use a pale-blue-to-ivory background, a localized warm glow, quiet opaque cards,
  and neutral ink. Dark mode uses neutral navy surfaces and readable gold. Solar
  colors are separate from semantic warning colors. No font downloads/dependencies.
- Native semantic text styles support Dynamic Type. At accessibility text sizes,
  the central metric moves below the ring; content remains in a natural ScrollView.
  Buttons have a minimum 48-point content height and can grow with text. Ring
  decoration is hidden from VoiceOver; the metric supplies its label/value. Existing
  test identifiers and active-session UUID marker remain on their original controls.
- No custom tab-bar overlay: native TabView owns safe areas, materials, focus,
  selected states, and navigation interaction. Only its tint is shared. History and
  Settings retain their native layouts and interactions.
- No new transitions, looping animation, or glow animation. Reduced transparency
  removes the endpoint halo; cards and controls use opaque surfaces. Increased
  contrast strengthens card boundaries and the incomplete ring track. These code
  paths require actual device/simulator accessibility validation.
- Recommendations depend only on the current recording state and existing goal
  summary. They explicitly disclose missing live UV/weather data, prioritize
  protection, and never encourage exposure to close a goal. The footer explains
  manual outdoor-time semantics, including that nighttime records are not excluded.

## Executed validation

- Existing installed Swift 6.4.2 Windows toolchain, documented in the README, was
  accessible using an approved sandbox escalation. No installation performed.
- `swift test --package-path SharedCore`: exit 0; Swift Testing reported **44 tests
  passed**. Its separate XCTest runner reported zero tests; the 44 count is from
  Swift Testing. Coverage includes session start/finish/restoration, manual overlap
  validation, invalid goals, progress capping, persistence reliability, time-zone
  segmentation, daylight-saving days, and midnight boundaries.
- `swift -frontend -parse iOSApp/DaylightDesignSystem.swift
  iOSApp/DaylightTodayView.swift iOSApp/DaylightProgressView.swift`: exit 0. This is
  syntax parsing only, not SwiftUI type checking, linking, or an iOS application build.
- Static comparison against HEAD: all seven existing Today/screen accessibility
  identifiers retained; the entire calendar/session/summary calculation preceding
  the ScrollView is unchanged.
- Scoped `git diff --check` passed. Protected tracked native files have no diff.

## Unperformed validation and review checklist

This Windows host has no `xcodebuild`, XcodeGen, Apple SDK, or iOS simulator. No
native screenshots or simulator evidence are available. The eight existing iOS UI
tests were not run. Package test success does not establish native UI acceptance.

On the existing macOS validation host, without changing CI infrastructure:

1. Generate the existing XcodeGen project and build DaylightIOS with the configured
   compatible Xcode/Swift toolchain. Run the existing DaylightUITests scheme using
   its isolated UITesting bundle/storage namespace.
2. Verify empty, partial, completed, and over-goal Today states; test elapsed seconds,
   save-in-progress behavior, relaunch restoration, and error recovery.
3. Start and finish a real test recording. Confirm the saved History row/detail,
   manual-entry validation and save, goal changes and relaunch persistence.
4. Navigate Today / History / Settings; verify all identifiers, alerts, sheets,
   native tab accessibility and keyboard/VoiceOver focus remain usable.
5. Review Light/Dark at 393 × 852 and 375 × 667, plus iPad. Verify ring circularity,
   readable secondary labels, natural scrolling, unobscured recording controls,
   and bottom content reachable above the native tab bar.
6. Check all Dynamic Type sizes (including accessibility sizes), VoiceOver reading
   order/exact-duration announcement, increased contrast, Reduce Transparency,
   Reduce Motion, and button enabled/disabled/focus states.
7. Capture matching Today screenshots (idle, recording, large text, dark mode)
   for the independent UI Reviewer. Visual polish is not accepted by this handoff.

## Navigation recommendation — review required, not implemented

Keep the current three destinations for this implementation. Recommend a future
four-tab native TabView in this order: **Today / UV Forecast / History / Settings**.
Today remains focused on recorded outdoor time; UV Forecast is a separate planning
destination with an explicit data source, freshness, location/time zone, unavailable
state, and protection guidance. Do not show prototype/mock values as live native data.

Review product scope, forecast source and permissions, unavailable/offline behavior,
and tab labels before introducing UV Forecast. Existing tab identifiers should remain
stable; adding a destination changes index-based UI-test fallbacks, so coordinate
that specific test update with the infrastructure owner after approval. Do not add
a placeholder UV tab, networking, location permission, or new business rule now.

## Git / parallel development

Started on `main`, HEAD `c047a6a`, original worktree
`C:/Users/Administrator/Projects/DaylightApp`. Initial working tree already contained
`M scripts/ci/tests/test_run_watch_smoke.py` and `?? prototypes/`; both are unrelated
to this task and were preserved. Do not include them in any future UI commit.

The task adds only the four listed UI/handoff files to that baseline (one modified,
three new). The primary parallel-development risk is CI testing a changing worktree;
there are no intentional overlapping infrastructure edits. Existing tab order and
storage/test contracts are preserved. Shared design types are iOS-only and are not
compiled into the separate Watch target. No reviewer responsibilities were delegated
or performed on behalf of the independent UI Reviewer.

Stop here for independent review before Phase 3C.3.

## Review submission reconciliation — December 30, 2026 (current authority)

This section supersedes future navigation and appearance acceptance proposals above
for this checkpoint. Existing implementation is submitted unchanged for independent
UI Reviewer findings; no visual corrections were made during preparation.

### Exact scope and reproducible diff

Current base is main at aab2bc4 (full object ID recorded in the patch header).
There is no UI commit range: this checkpoint is an uncommitted working-tree change.
`docs/PHASE3C1-2-REVIEW.patch` contains the complete three-file implementation diff
plus this handoff, including full new-file contents, against that base. The patch
artifact itself is review packaging, not application code. Apply only in a clean
review checkout, never over an existing developer's working-tree changes.

Canonical implementation and context to inspect:

- iOSApp/DaylightDesignSystem.swift: all shared presentation components.
- iOSApp/DaylightTodayView.swift: the sole Today implementation.
- iOSApp/DaylightProgressView.swift: extraction plus shared tint; three tabs unchanged.
- DaylightUITests/DaylightUITests.swift: unchanged affected regression suite (eight
  tests: launch, History, Settings, recording start/end, completed-record persistence,
  goal persistence, active-session restoration). No new visual/accessibility tests.
- iOSApp/DaylightStore.swift and SharedCore: unchanged state/persistence/calculation
  context. DaylightIOSApp owns the StateObject; child screens observe the same Store.
- project.yml: unchanged iOSApp directory source discovery, isolated UITesting
  configuration and bundle; tests use DAYLIGHT_UI_TEST_NAMESPACE.

Repository instructions: README.md (platform/toolchain/run instructions) and
`docs/COLLABORATION-BOUNDARIES.md` (prototype protection, unfamiliar-change
preservation, explicit staging only). No AGENTS.md was found by repository search.
The user's explicit native Today scope governs this checkpoint; no prototype,
SharedCore, Watch or CI edits are included. Current unrelated `?? prototypes/` stays
outside the review patch. The previously dirty infrastructure test is now committed
in aab2bc4, not part of the UI diff.

### Actual appearance scope

Implemented: adaptive system Light/Dark using SwiftUI colorScheme, shared native
TabView tint, opaque card surfaces, atmospheric gradients, gold ring and endpoint,
Dynamic Type layout branch, increased-contrast borders/track, and reduced-transparency
endpoint-halo removal. No animation was added. No custom floating glass tab bar.

Not implemented or required for this checkpoint: Follow Daylight, Fixed Palette,
Theme Gallery, saved appearance choices, temporary hour overrides or astronomical
sky resolution. Those prototype behaviors must not be used as acceptance criteria
for this native submission. Review any later native appearance expansion separately.
The native Chinese label 日光时间 represents the approved Daylight Time terminology;
there is no exposure sensing or nighttime exclusion.

### Bounded acceptance and deferred decisions

Retain Today / History / Settings. UV forecast provider, privacy/permissions,
unavailable states and future four-destination navigation are deferred to future
UV scope, not blockers or implementation requests for this review. Current guidance
merely discloses no live UV/weather data; it implements no forecast capability.

Required checkpoint review: compile the existing native implementation, run isolated
regression tests, inspect Today hierarchy/gold ring at partial/completed/over-goal,
verify controls and bottom-content access on small screens and enlarged text, and
exercise Light/Dark, VoiceOver, focus, increased contrast, reduced transparency/motion,
foreground restoration and existing persistence/manual-entry/goal integrations.
Do not require additional pages, custom theme controls or prototype-only studies.

### Evidence inventory and known limits

Historical evidence, December 20: 44 SharedCore tests passed and three Swift files
passed frontend syntax parsing, as recorded above. These are historical execution
reports, not newly generated results or retained Xcode logs. No native UI acceptance
can be inferred from them.

New evidence, December 30: repository/source reconciliation, complete scoped diff
packaging and whitespace checks only. No tests, Xcode build, simulator run or native
screenshots newly produced. xcodebuild/XcodeGen are not available on this Windows
host. No matching native build logs, xcresult bundles or screenshots were located
in the repository search; the xcode-27.1-destinations.log under CI fixtures is a test
fixture, not a build result. Remote artifacts were not fetched or CI dispatched.
The eight isolated iOS UI tests remain unexecuted for this implementation.

No runtime defect has been substantiated by available evidence; this is not a
claim of defect-free code. SwiftUI type checking/linking, actual ring layout, visual
contrast, disabled/focus states, VoiceOver order, large-text overflow, tab safe areas,
recording/manual entry, persistence and lifecycle interactions remain unverified.
The custom action style uses the same gold presentation for start and destructive
finish; review its affordance without silently changing it before findings. Native
materials remain platform defaults rather than a literal prototype glass recreation.

Independent UI Reviewer: inspect the actual source/patch and return actionable
findings. Implementation remains owned by the native UI Developer. Stop here; no
Phase 3C.3, staging, commit or push is authorized by this submission.