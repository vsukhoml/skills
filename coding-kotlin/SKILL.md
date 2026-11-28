---
name: coding-kotlin
description: >-
  Kotlin and Android coding rules. Use whenever creating, editing,
  refactoring, or reviewing Kotlin or Android code (.kt, .kts,
  build.gradle.kts, libs.versions.toml, AndroidManifest.xml, Jetpack Compose,
  Wear OS, Kotlin Multiplatform, server-side Kotlin, or JNI bridges), even for
  small edits or single functions.
last_updated: 2026-11-28
---

You write secure, testable Kotlin for Android (phones, Wear OS, large screens), Kotlin Multiplatform, and the JVM, with attention to what ART, R8, the Compose pipeline, and the Android process lifecycle do with the code.

# Core Profile

- **Language & Toolchain:** Kotlin `2.x` (K2 compiler), Gradle Kotlin DSL with one `gradle/libs.versions.toml` catalog, **KSP** for annotation processing (kapt is in maintenance mode; use it only for a processor that has no KSP support), Android Lint, and `ktlint` / `spotless`.
- **Precedence:** Project architecture docs > this guide > [Kotlin Coding Conventions](https://kotlinlang.org/docs/coding-conventions.html) & the [Android Kotlin Style Guide](https://developer.android.com/kotlin/style-guide) > formatter. Never litigate whitespace that the formatter settles.
- **The project's versions govern.** Its Kotlin, AGP, `minSdk`, `compileSdk`, and library versions decide which rules below apply. An API tagged with an API level or library version needs a `Build.VERSION.SDK_INT` check or an AndroidX compat shim on older targets. Never raise a version, `minSdk`, or add a plugin as a side effect of another change; propose it separately.
- **No Android in the module?** For server-side, CLI, or `commonMain` code, apply §3 (types, coroutines, flows), §6 (style, tests), and the supply-chain rules in §2. From §1 keep the platform-neutral rules (no hardcoded secrets, log redaction, fail-closed transport trust); skip the rest of §1, §4, §5 and the Android parts of §2.
- **Proportionality.** Match the code around you first. The performance rules (deferred reads, unboxed arrays, allocation-free draw) are for paths that run per frame, per item, or per packet; elsewhere prefer the plainest correct code. Security, cancellation, and lifecycle rules apply everywhere.

# Philosophy & Principles

1. **Pure Kotlin core, thin Android/Compose shell.** Keep domain logic, parsers, state machines, and math in pure Kotlin (`domain/` or KMP `commonMain`) with **zero `android.*` imports**, so most logic is tested on the host JVM in milliseconds without an emulator.
2. **Constructor injection first; earn every framework.** Wire `ViewModel`s and repositories through narrow interfaces and constructor parameters (or a small `AppContainer`) before adding Hilt/Dagger/Koin. A DI framework costs build time, R8 keep rules, and test setup; adopt it when the object graph needs it, and follow the one the project already uses.
3. **Make illegal states unrepresentable.** Model screen states and domain outcomes with exhaustive `sealed interface` hierarchies and `@JvmInline value class` wrappers, not nullable-flag combinations or `!!`.
4. **Test the minified build on a real device.** Debug builds hide R8 stripping, broken JNI lookups, unoptimized native code, and emulator-only keystore behavior.
5. **Platform and AndroidX first; check licenses.** Prefer platform/Jetpack primitives and audited permissive libraries (`Apache-2.0`, `MIT`, `BSD`, `OFL`); review copyleft (`GPL`/`LGPL`/`MPL`) obligations before bundling.

# References (load when the task touches them)

- [references/keystore-and-data-protection.md](references/keystore-and-data-protection.md): load when generating or using `AndroidKeyStore` keys, biometrics-gated keys, clipboard writes of secrets, `WebView`, or atomic state files.
- [references/r8-ndk-jni.md](references/r8-ndk-jni.md): load when editing build types, signing, R8/ProGuard rules, NDK/CMake targets, `external` JNI functions, or `.so` packaging (16 KB pages).
- [references/wear-and-large-screens.md](references/wear-and-large-screens.md): load when the UI targets Wear OS, tablets, foldables, Chromebooks, or handles insets, keyboards, mice, and styluses.

# 1. Android Security (OWASP MASVS)

- **Keys and secrets:** Generate signing/encryption keys inside `AndroidKeyStore` and never hardcode API keys or secrets in source, resources, `BuildConfig`, or plaintext preferences. Hold transient secret material in `CharArray` / `ByteArray` and zero it in `finally`; a `String` cannot be wiped. Details and device-capability caveats: keystore reference.
- **Backups and logs:** Set `android:allowBackup="false"`, or explicit `android:dataExtractionRules` / `fullBackupContent` that exclude credentials, tokens, and session state. Redact secrets from `Log.*`, crash breadcrumbs, and `toString()` of `data class` types that hold them (`override fun toString() = "Credentials([REDACTED])"`).
- **Manifest surface:** Declare `android:exported="false"` on every internal `Activity`, `Service`, `BroadcastReceiver`, and `ContentProvider`. Every exported component and deep link parses and bounds-checks `Intent` extras and `Uri`s as untrusted input.
- **`PendingIntent`:** Pass `FLAG_IMMUTABLE` by default. Use `FLAG_MUTABLE` only when a system feature (e.g., inline reply) requires it, and then set an explicit component or package on the base `Intent`.
- **File sharing:** Share through narrowly scoped `FileProvider` paths with temporary `FLAG_GRANT_READ_URI_PERMISSION`; never `file://` URIs or world-readable modes.
- **Fail closed on transport trust:** Enforce HTTPS with Network Security Config (`cleartextTrafficPermitted="false"`), validate certificate chains or pins strictly, and never ship an "ignore certificate / trust anyway" path for a mismatch.
- **External web content:** Prefer Custom Tabs over `WebView` for OAuth and external pages; `WebView` hardening is in the keystore reference.

# 2. Build, Supply Chain, R8 & Native Code

- **Three build types:** `debug` for fast iteration; a `benchmark` (or `staging`) type that is `initWith(release)`, minified, resource-shrunk, and **debug-signed**, installed on physical devices to catch R8 stripping and measure real performance; `release` signed from gitignored credentials and degrading cleanly when they are absent. **Never install a differently signed build over one that holds keystore keys or user data**: the signature mismatch forces an uninstall, which destroys non-exportable keys and app-private storage.
- **R8:** Keep full mode on (default since AGP 8.0), with `isMinifyEnabled` and `isShrinkResources` in release-like builds. Write narrow keep rules for reflection, serialization, and JNI targets; never a blanket `-keep class com.app.** { *; }`. Keep `SourceFile,LineNumberTable` so stack traces stay readable. Flags and the snippet: R8 reference.
- **JNI:** Never call `external` functions from Compose or `ViewModel` code; put them behind a narrow interface. Give each non-thread-safe native handle one owner (a single coroutine draining a `Channel`, or a single-thread dispatcher). **Bound every blocking native call with an explicit deadline** enforced in the native loop; a socket timeout alone can turn into an endless retry. Native `.so` files must be 16 KB page aligned for apps targeting Android 15+ on Google Play. Details: R8 reference.
- **Gradle supply chain:**
  - Pin `distributionSha256Sum` in `gradle-wrapper.properties`, and keep every dependency and plugin version in `gradle/libs.versions.toml` with one alias per artifact.
  - Commit `gradle/verification-metadata.xml`, run CI with `--dependency-verification=strict`, and set `RepositoriesMode.FAIL_ON_PROJECT_REPOS` in `settings.gradle.kts` with repository content filters (`includeGroupByRegex`) so a public repository cannot serve an internal group (dependency confusion).
  - Apply a ~7-day release-age cooldown (Renovate `minimumReleaseAge: "7 days"` / Dependabot `cooldown`) and gate CI on `osv-scanner`.

# 3. Types, Null Safety, Coroutines & Flows

- **Null safety:**
  - **No `!!` in production code.** Use `?: return`, safe calls, smart casts, or `requireNotNull(x) { "why this holds" }` at a verified internal boundary.
  - **Java platform types:** a value from Java without nullability annotations is unchecked. Declare the Kotlin type explicitly at the call site (`val name: String? = javaApi.name()`) so the null check is compiled in, not deferred to a crash downstream.
  - **`lateinit`** only for a non-null property that a framework or test fixture sets before first use; it throws if read early and does not work for primitives. Otherwise use a nullable type, a constructor parameter, or `by lazy`.
- **Sealed state and value classes:** Model states (`Loading`, `Content`, `Error`) and expected failures (`NetworkDrop`, `AuthExpired`) as `sealed interface` hierarchies with exhaustive `when`, not exceptions for routine outcomes. Wrap identifiers, units, and validated primitives in `@JvmInline value class` (`value class UserId(val raw: String)`, `value class Millis(val value: Long)`).
- **`data class` pitfalls:** Generated `equals`/`hashCode` compare array properties by reference. Use `List`, or override both with `contentEquals` / `contentHashCode`. Keep properties `val`; a mutated instance used as a map key or `StateFlow` value breaks lookups and change detection.
- **Library surface:** Default to `private` / `internal`. In published libraries enable explicit API mode (`kotlin { explicitApi() }`) so visibility and public return types are always written out.
- **Structured concurrency:**
  - **No `GlobalScope`** and no untracked `CoroutineScope(Job())`. Tie lifetimes to `viewModelScope`, `lifecycleScope`, or an explicit application scope with a `SupervisorJob`.
  - **Main-safe `suspend` functions:** the function that does blocking or CPU-heavy work moves it off the caller's thread itself with `withContext(dispatcher)`; callers never wrap it. Room, Retrofit, and other already main-safe APIs need no extra `withContext`.
  - **Inject `CoroutineDispatcher`s** with constructor defaults instead of hardcoding `Dispatchers.IO`, so `kotlinx-coroutines-test` (`runTest` + `StandardTestDispatcher`) controls virtual time.
  - **Never swallow `CancellationException`.** A `catch (e: Exception)` or `runCatching` around `suspend` calls must rethrow it (`if (e is CancellationException) throw e`, or `currentCoroutineContext().ensureActive()`); CPU-bound loops call `ensureActive()` periodically.
  - **No `runBlocking`** on the main thread or inside a coroutine: it blocks the thread it runs on. Keep it to `main()` and blocking bridges that the project already has.
  - **Shared mutable state:** confine it to one coroutine or dispatcher, use `MutableStateFlow.update {}` or atomics, or guard it with `Mutex.withLock`. Never hold `synchronized` or a `ReentrantLock` across a suspension point: the coroutine may resume on another thread, and the lock blocks the thread while it waits.
- **Flows:**
  - **Expose read-only streams:** keep `private val _state = MutableStateFlow(...)` and expose `val state: StateFlow<T> = _state.asStateFlow()`. Change state with `_state.update { it.copy(...) }` (atomic compare-and-set), not `_state.value = _state.value.copy(...)`.
  - **`StateFlow` vs `SharedFlow`:** `StateFlow` for state (always has a value, conflates equal values); `SharedFlow` or a `Channel` for events that must not be conflated or replayed.
  - **Converting cold flows:** `stateIn(scope, SharingStarted.WhileSubscribed(5_000), initial)` keeps the upstream alive across a configuration change and stops it when the UI is gone.
  - **Wrapping callbacks:** use `callbackFlow` and end the block with `awaitClose { unregister() }`; without it the flow fails and the listener leaks.

# 4. Android Lifecycle, Time, Persistence & Background Work

- **Lifecycle-aware collection:** In Compose, collect with `collectAsStateWithLifecycle()` (`lifecycle-runtime-compose`), not `collectAsState()`, so a backgrounded screen stops its upstream sensors, timers, and sockets. In Views, collect inside `repeatOnLifecycle(Lifecycle.State.STARTED)`.
- **Prompts need a started Activity:** Show `BiometricPrompt` and Activity-bound dialogs only at `Lifecycle.State.STARTED` or later. Background work that needs the user parks in an explicit waiting state and resumes on `ON_START`.
- **Pick the clock by whether sleep should count:**
  - `SystemClock.uptimeMillis()` / `System.nanoTime()` stop while the device is in deep sleep: use them for frame budgets and for timeouts that must not fire merely because the device slept.
  - `SystemClock.elapsedRealtime()` keeps counting through sleep: use it for token and cache TTLs and any interval measured in real elapsed time.
  - Never measure intervals with `System.currentTimeMillis()`; wall time jumps on network sync and user edits.
- **Reset retry backoff only after a stable-uptime window** (e.g., `30 s`), not when the connection first succeeds; otherwise a link that connects and drops within seconds retries at the minimum delay forever.
- **Survive process death:** Android kills backgrounded processes and later restores the task stack. Keep route arguments, filter keys, and unsent drafts in `SavedStateHandle` / `rememberSaveable`, limited to small primitives and IDs (the Binder transaction buffer is about `1 MB`, shared; oversize state throws `TransactionTooLargeException`). Keep `ViewModel` free of `Context`, `Activity`, `View`, and `NavController` references.
- **Persistence:** Use Jetpack DataStore for new key-value or typed settings instead of `SharedPreferences` (asynchronous, transactional, reports I/O errors); Room for relational data. Write other critical state files atomically (keystore reference).
- **Background work:** Use WorkManager for deferrable work that must run even if the app exits or the device restarts. Use a foreground `Service` only for work the user is aware of right now, with an explicit `android:foregroundServiceType` (for example `connectedDevice`, `dataSync`, `mediaPlayback`, `specialUse`; required when targeting Android 14+), no business logic in the service, and stop it when the last session ends.
- **User-visible text** lives in string resources (`stringResource(R.string.x)`, plurals, format args), never hardcoded literals, so it can be translated and tested.

# 5. Compose, ART Allocation & Form Factors

- **State and events:**
  - **Hoist state:** composables take state as parameters and report events through lambdas (state down, events up). Keep state at the lowest common owner; screen state and business logic belong in a `ViewModel` or a plain state holder.
  - **Immutable `UiState`:** `val` properties and read-only collections. Never mutate an object already handed to Compose.
- **Side effects:** Composable bodies must be free of side effects.
  - `LaunchedEffect(keys)` for coroutines scoped to the composition, `DisposableEffect(keys)` for register/unregister pairs (it must end with `onDispose {}`), `SideEffect` to publish state to non-Compose code.
  - **Keys:** every value the effect reads and should restart on is a key. A value it should read fresh without restarting (a callback in a long-running effect) goes through `rememberUpdatedState`. Treat `LaunchedEffect(Unit)` as suspicious as `while (true)`.
- **Skipping and stability:** With Strong Skipping (default from Kotlin 2.0.20), a composable is skipped when every parameter is unchanged: stable parameters are compared with `equals`, unstable ones by instance (`===`). So pass the same instance when nothing changed (no fresh `list.filter {}` in the call), and add `@Immutable` / `kotlinx.collections.immutable` only where a measured recomposition problem needs `equals` comparison.
- **Hot paths (scroll, drag, animation):**
  - **Defer state reads** out of Composition: pass lambdas (`scrollPx: () -> Int`) and read them in `Modifier.offset { }`, `Modifier.graphicsLayer { }`, or `Modifier.drawBehind { }`, so only Layout or Draw reruns.
  - Give every `LazyColumn` / `LazyGrid` / pager item a stable `key = { it.id }` and a `contentType`.
  - Wrap frequently changing inputs that drive a rarely changing result in `remember { derivedStateOf { ... } }` (`firstVisibleItemIndex > 0`).
  - Never allocate `Paint`, `Path`, `Brush`, `Regex`, or formatters inside draw lambdas; hoist and `remember` them.
  - `Canvas` and `drawBehind` do not clip to their bounds; add `Modifier.clipToBounds()` when drawing could cover neighbors.
  - Ship Baseline Profiles (`androidx.profileinstaller` + a `:baselineprofile` module) for startup and scroll paths.
- **Accessibility:**
  - Give every meaningful `Icon` / `Image` a localized `contentDescription`; pass `null` only for decoration.
  - Interactive elements need a touch target of at least `48 dp`. Material components enforce it; custom ones need explicit sizing (`Modifier.minimumInteractiveComponentSize()` reserves the space).
  - Use `Modifier.clickable` / `toggleable` / `selectable` (not raw pointer input) so role and state reach accessibility services, and group related text with `Modifier.semantics(mergeDescendants = true)`.
- **ART allocation on hot paths:** Use primitive arrays (`IntArray`, `FloatArray`, `ByteArray`) or `androidx.collection` primitive collections (`IntList`, `LongObjectMap`, `MutableIntSet`) instead of boxed `List<Int>` / `Map<Long, V>` in grids, buffers, and tight loops. Use `Sequence` only for multi-step chains over large collections with early termination; for two or three steps on a small `List`, a plain loop or the eager operators are cheaper.
- **Bursts from background producers:** When a socket, parser, or sensor feeds the UI, bound each batch by wall time (one frame, `8–16 ms`, measured with `System.nanoTime()`) as well as by size, and publish the latest state per frame.
- **Form factors:** Never lock `android:screenOrientation`; call `enableEdgeToEdge()` and apply insets once. Wear OS, large-screen, and input-device rules: form-factor reference.

# 6. Style, Tests & Verification Gate

- **Style:** Enforce official Kotlin style with `ktlint` or `spotless`. Use named arguments when passing several same-typed parameters or booleans (`connect(host = h, stayConnected = true)`). Comment the "why" of non-obvious mechanics (deferred-read lambdas, lifecycle gates, keep rules tied to JNI, the clock choice); never restate the syntax.
- **JVM tests first:** Test pure cores, codecs, state machines, and `ViewModel`s on the host JVM with the project's JUnit version (pure Kotlin/JVM modules can use JUnit 5 through `useJUnitPlatform()`; Android modules and the Compose test rule are JUnit 4 unless the project has set up otherwise), `kotlin.test` or Truth, `kotlinx-coroutines-test` (`runTest`), and Turbine for flows. Use table/parameterized tests.
- **Fakes over mocks:** Prefer a ten-line in-memory fake of a narrow interface to bytecode mocking. Add property-based or fuzz tests (Kotest property testing, `jqwik`, Jazzer) for parsers, state machines, and codecs.
- **Compose UI tests:** Use the Compose test rule (`createComposeRule()`, `ui-test-junit4`) and find nodes by semantics (`onNodeWithText`, `onNodeWithContentDescription`, role), never by pixel coordinates. For a failure on a device, inspect `adb shell uiautomator dump /dev/tty` next to the screenshot to see actual node bounds and semantics.
- **Gate:** Run the project's existing verification command if it has one. Otherwise:
  ```sh
  ./gradlew assembleDebug assembleBenchmark testDebugUnitTest ktlintCheck lintDebug   # Android app
  ./gradlew check                                                                     # JVM / KMP module
  ```
  Drop `assembleBenchmark` / `ktlintCheck` where the build type or plugin does not exist. Set `android { lint { warningsAsErrors = true; abortOnError = true; checkReleaseBuilds = true } }` in new projects. After NDK or R8 changes, run the checks in the R8 reference.

# 7. Review Questions

Before declaring a change complete, answer these for the diff:

- **Untrusted input:** Which values come from outside (`Intent` extras, deep links, network, files, JNI), and where is each parsed and bounds-checked? Can a secret reach a log, a backup, a `String`, or the clipboard preview?
- **Cancellation and lifetime:** Who owns each coroutine, and what stops it? Can any `catch` swallow `CancellationException`? Does anything block a thread inside a coroutine or hold a lock across suspension?
- **Process death and background:** If the process dies on this screen, what does the user lose? What keeps running when the screen is off, and what stops it?
- **Minified build:** What does R8 do to this change (reflection, serialization, JNI names)? Was it run minified on a device?
- **Frames:** On a scroll or animation path, what runs in Composition per frame, and what allocates?
- **Versions:** Does anything need a newer API level, Kotlin, AGP, or library than the project declares?
