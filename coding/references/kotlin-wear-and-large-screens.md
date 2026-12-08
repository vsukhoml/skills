# Wear OS, Large Screens, Insets & Input Devices

Load when the UI targets Wear OS, tablets, foldables, or Chromebooks, or when handling window insets, the on-screen keyboard, hardware keyboards, mice, or styluses.

## Contents

1. Edge-to-edge and insets
2. Wear OS
3. Tablets, foldables, Chromebooks
4. Keeping frames smooth under bursts

## 1. Edge-to-edge and insets

- Call `enableEdgeToEdge()` and handle `WindowInsets.safeDrawing` and `Modifier.imePadding()` deliberately. Apply each inset once: a nested `Scaffold` that also consumes insets double-pads.
- Never hardcode `android:screenOrientation="portrait"`; large-screen devices ignore or letterbox it, and the layout must work in both orientations.
- The on-screen keyboard animates its size. Debounce expensive work triggered by `WindowInsets.ime` changes (reallocating buffers, telling a remote peer about a new size) until the size has settled (about `150 ms`).

## 2. Wear OS

- Build round, small-screen layouts with Wear Compose (`ScalingLazyColumn` or `TransformingLazyColumn`, `AppScaffold` / `ScreenScaffold`), using the list component of the Wear Compose Material version the project already depends on.
- Wire the rotating crown or bezel to scrolling (`rotaryScrollable`) and make sure the scrollable has focus.
- Keep touch targets generous and content glanceable.
- Give lazy lists stable `key`s and `contentType`, as on phones.
- Remove background wakeups and polling; a watch battery is small.

## 3. Tablets, foldables, Chromebooks (`>= 840 dp` width)

- Turn single-pane phone flows into adaptive two-pane layouts with window size classes (`WindowWidthSizeClass`) and `ListDetailPaneScaffold`.
- Support a hardware keyboard: handle `Ctrl` / `Alt` / `Esc` / `Tab` chords in `onPreviewKeyEvent`, and keep focus order sensible.
- Distinguish pointer types: `PointerType.Mouse` and `PointerType.Stylus` get immediate precise drag and selection plus secondary/barrel buttons; `PointerType.Touch` keeps long-press to disambiguate.

## 4. Keeping frames smooth under bursts

- The rule itself (bound each batch by wall time, one frame, and publish the latest state per frame) is in `references/kotlin.md` under ART allocation and bursts; it applies with extra force on watch-class CPUs.
