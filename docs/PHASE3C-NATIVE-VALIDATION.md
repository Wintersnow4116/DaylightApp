# Phase 3C native validation — blocked execution / Infrastructure handoff

December 30, 2026. No native build or runtime checks executed in this session.
Acceptance remains BLOCKED, not passed or skipped by a successful test runner.

## Snapshot to test

Base: aab2bc4ea127736e096c96dfe841fb17e0a97156. Apply the existing
`docs/PHASE3C1-2-REVIEW.patch` in a clean checkout of that revision. This contains
both new SwiftUI files and the root integration, not just committed main.
Do not apply over the developer's current working tree. No commit/push is required
for a directly accessible macOS checkout. A remote branch rerun alone is insufficient.

SHA256 of current exact file bytes (line endings matter):
- iOSApp\DaylightDesignSystem.swift: `8B88E19D3B8F85E24CB46654E1A7AE65CD1B25903434F4C6B230E20A2B13833C`
- iOSApp\DaylightTodayView.swift: `88EB46BC3B24C060DB2BD14C2718AD7154D5C341479F65CB5CA43AA275336413`
- iOSApp\DaylightProgressView.swift: `B218CD16048E709C8E857BA28FB376E6BD9FD4DD808EF9BAD596AE7EECEFCD11`
- DaylightUITests\DaylightUITests.swift: `EF76F7491C7670BCA6205BF963C764A7B9F3B34C53C3A76A6B2421E572CC5389`
- docs\PHASE3C1-2-REVIEW.patch: `85893A420472A263B543AE6D3DA14174954FB95B74F4534D0B605ACF110BA6DA`
After transfer, retain the patch, `git rev-parse HEAD`, `git status --short`, the
applied diff (including untracked new files), and SHA256 hashes with the results.
Git may normalize CRLF/LF; report that explicitly and compare normalized source
contents before attributing evidence to this snapshot.

## Specific execution blocker

This session is Windows: xcodebuild, xcrun and xcodegen are absent from PATH.
Repository evidence identifies the compatible environment as the existing Actions
xcode-27 runner with DEVELOPER_DIR=/Applications/Xcode_27.1.app/Contents/Developer.
No macOS execution connection is exposed here. Available GitHub tools provide
artifact/log retrieval and reruns, not transfer/execution of this uncommitted snapshot.
No remote rerun, commit, push, CI edit, source edit or dependency installation was made.
Historical SharedCore/syntax checks are not substitutes and were not rerun.

## Reproducible native procedure (Infrastructure Team)

Use the existing compatible macOS host, existing installed tools and project.yml.
Use a fresh evidence directory per attempt; retain failures, never overwrite them.
From the clean patched checkout:

```bash
export DEVELOPER_DIR=/Applications/Xcode_27.1.app/Contents/Developer
set -euo pipefail
mkdir -p build/validation build/ui-diagnostics build/TestResults
xcodebuild -version 2>&1 | tee build/validation/xcode-version.log
xcrun swift --version 2>&1 | tee build/validation/swift-version.log
xcodegen generate --spec project.yml 2>&1 | tee build/validation/xcodegen.log
xcodebuild -project DaylightApp.xcodeproj -scheme DaylightIOS \
  -configuration Debug -sdk iphonesimulator \
  -destination 'generic/platform=iOS Simulator' -derivedDataPath build/iOS \
  CODE_SIGNING_ALLOWED=NO build 2>&1 | tee build/validation/iOS-Debug.log
python3 scripts/ci/select_simulator.py --minimum-ios 17.0
```

Take the selected eligible UDID from discovery output; record model, runtime and
UDID. Run the unchanged existing suite using the workflow's command below, replacing
UDID. The suite itself supplies a fresh UUID DAYLIGHT_UI_TEST_NAMESPACE per test and
keeps it across relaunch checks; do not replace its isolation mechanism.

```bash
xcodebuild -project DaylightApp.xcodeproj -scheme DaylightUITests \
  -configuration UITesting -sdk iphonesimulator \
  -destination 'platform=iOS Simulator,id=UDID' -destination-timeout 120 \
  -derivedDataPath build/UITests \
  -resultBundlePath build/TestResults/DaylightUITests.xcresult \
  -parallel-testing-enabled NO -maximum-concurrent-test-simulator-destinations 1 \
  -test-timeouts-enabled YES -default-test-execution-time-allowance 120 \
  -maximum-test-execution-time-allowance 180 -only-testing:DaylightUITests \
  CODE_SIGNING_ALLOWED=NO test 2>&1 | tee build/ui-diagnostics/xcodebuild-test.log
```

Report each of the eight test outcomes, skipped tests and discovered count from
xcresult. Preserve xcresult and build/UITests/Logs/Test. Even after failure, run
`python3 -B scripts/ci/collect_ios_diagnostics.py --output build/ui-diagnostics
--simulator UDID` as a separate best-effort step. Retain original build/test exit
codes. Existing workflow artifact paths and retention are documented in
PHASE3A5.1-WORKFLOW.md; no infrastructure change is needed.

## Runtime matrix and evidence protocol — all UNEXECUTED here

Use devices with logical sizes 393 × 852 and 375 × 667 (record actual model/runtime;
if unavailable, report the missing size rather than substituting silently). For each
size, capture Light/Dark × default/XXX Large (largest non-accessibility)/one explicitly
named accessibility text size × empty/partial/recording/completed/over-goal: 60
combinations. Record actual point size separately from screenshot pixel dimensions.
Use simulator Settings/Accessibility Inspector for text and appearance settings.

For deterministic states, use a fresh dedicated UITesting namespace and the existing
manual-entry and goal UI, not production data or invented sensor values. Empty: fresh
journal. Partial: nonoverlapping past manual interval shorter than the default 30-minute
goal. Completed: recorded whole minutes equal the goal. Over-goal: recorded minutes
exceed it. Recording: start the existing timer. Use current-local-day intervals and
record timestamps, goal and namespace; avoid midnight or document it. Preserve each
fixture's exact journal and setup sequence alongside the screenshot, with no source
or SharedCore changes. Launch the isolated bundle with its required UUID environment
(e.g. SIMCTL_CHILD_DAYLIGHT_UI_TEST_NAMESPACE with simctl launch); never use a normal
production journal for fixture manipulation.

Name captures size-appearance-textSize-state.png; capture via
`xcrun simctl io UDID screenshot PATH`. For each inspect ring circularity, 100% cap,
wrapping/clipping within the 208-point layout, localized halo, scrolling and reachability
above the tab bar. Include scrolled bottom and focused-control evidence where needed.

Exercise start/end/save, active-session relaunch restoration, saved-record restoration,
manual entry, goal change/persistence and all three tabs; retain recordings and actual
outcomes. Verify VoiceOver on a supported native environment (device if simulator
support is insufficient), reading order and exact duration/progress labels. Do not
count Accessibility Inspector inspection alone as a VoiceOver interaction pass.

Check hardware-keyboard focus and offscreen focus reveal; increased contrast;
Reduce Transparency; Reduce Motion; normal, held/pressed, disabled-during-save and
focused custom action buttons. If save completes too quickly to capture disabled
state without modifying code, report it unverified. Record setting, device, input
method and evidence filename for each result. Return reproducible steps and logs for
any defect; do not make speculative corrections before independent review.

## Current result

Native build: NOT EXECUTED. Eight isolated UI tests: NOT EXECUTED. Screenshot matrix,
functional interactions and accessibility checks: NOT EXECUTED. No new native logs,
xcresult or screenshots exist from this attempt; no new runtime defect substantiated.
Only snapshot inventory and procedure preparation completed. Historical December 20
package/syntax results remain historical. Independent acceptance stays blocked until
Infrastructure supplies native evidence for this exact source snapshot.