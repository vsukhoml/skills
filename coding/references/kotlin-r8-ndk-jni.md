# Build Types, R8, NDK & JNI

Load when editing build types or signing, R8/ProGuard rules, Gradle JDK settings, NDK/CMake targets, `external` JNI functions, or `.so` packaging.

## Contents

1. Three build types
2. R8 shrinking and crash symbolication
3. JNI isolation
4. 16 KB page alignment
5. Gradle JDK and verification
6. Checks after NDK or R8 changes

## 1. Three build types

- **`debug`:** fast incremental iteration for emulators and `connectedDebugAndroidTest`. AGP builds native CMake targets without optimization in debug variants; if vendored crypto, compression, or parser C code makes debug tests slow, set an explicit optimization level for those targets in `CMakeLists.txt`.
- **`benchmark` (or `staging`):** `initWith(getByName("release"))`, `isMinifyEnabled = true`, `isShrinkResources = true`, optionally a single ABI (`arm64-v8a`), and `signingConfig = signingConfigs.getByName("debug")`. Because it shares the debug signature it installs **in place** over a debug install (`./gradlew installBenchmark`), keeping keystore keys and app data. Install it on physical devices regularly to catch R8 stripping and to measure real startup, Compose, and native performance.
- **`release`:** reads upload-signing credentials from a gitignored `keystore.properties` and degrades cleanly when the file is absent, so `./gradlew build` works on a clean clone.
- **Never install a `release`-signed APK over a debug-signed install on a device you care about.** The signature mismatch forces an uninstall, which permanently destroys non-exportable keystore keys and app-private storage.
- Instrumented tests uninstall the app afterwards by default. If a stateful test flow must keep the install, check whether your AGP version has an option to leave APKs installed (a `gradle.properties` switch `android.injected.androidTest.leaveApksInstalledAfterRun=true` is used in the wild but is not in the official docs; verify before relying on it).

## 2. R8 shrinking and crash symbolication

- R8 full mode is the default since AGP 8.0. Do not set `android.enableR8.fullMode=false`. Full mode does not implicitly keep no-arg constructors and may change member visibility, so code reached by reflection needs explicit keep rules.
- Pair `isMinifyEnabled = true` and `isShrinkResources = true` with `getDefaultProguardFile("proguard-android-optimize.txt")`.
- Resource optimization inside R8 is available from AGP 8.12 (opt in with `android.r8.optimizedResourceShrinking=true` in `gradle.properties`; reported as the default from AGP 9.0, so check the release notes of the project's AGP).
- Limit packaged locales with the `androidResources` locale filter of the project's AGP (`localeFilters`, formerly `resourceConfigurations`), and exclude unneeded `META-INF` files with `packaging.resources.excludes`.
- Track the `benchmark` APK/AAB size across changes.
- **Narrow keep rules only.** Use `-keepclasseswithmembernames` / `-keepclassmembers` for `native` methods and for members that C code looks up with `GetMethodID` / `GetFieldID` or that serialization reads by name. Cross-reference each rule in a comment at both the `.pro` file and the C or Kotlin site that depends on it. Never `-keep class com.app.** { *; }`.
- Keep stack traces readable without leaking source paths:
  ```proguard
  -keepattributes SourceFile,LineNumberTable
  -renamesourcefileattribute SourceFile
  ```
- For NDK apps set `ndk.debugSymbolLevel = "FULL"` and an explicit `ndkVersion` in `:app`, so the bundle carries native debug symbols next to R8's `mapping.txt` while on-device `.so` files are stripped.

## 3. JNI isolation

- **Never call `external` functions from Compose or `ViewModel` code.** Put JNI behind a narrow repository or engine interface so the rest of the app, and its tests, never see it.
- Keep the C library's own headers free of JNI types when the same core is reused from KMP, desktop, or iOS; write a thin JNI shim on top.
- **One owner per non-thread-safe native handle.** Confine each handle (a connection, a database, a codec) to a single coroutine that drains a `Channel` of requests, or to a single-thread dispatcher.
- **Bound every blocking native call with an explicit deadline** enforced in the native loop or by the library's own timeout API. A socket receive timeout alone is not enough: a loop that retries on `EAGAIN` can spin forever on a dead mobile link.
- Native code crosses the trust boundary too: validate lengths and ranges of everything passed in either direction (see `references/c.md` / `references/rust.md`).

## 4. 16 KB page alignment

- Google Play requires apps that target Android 15 (API 35) or higher and ship native code to support 16 KB page sizes on 64-bit devices.
- NDK r28 and later align to 16 KB by default. With r27 or older, link with `-Wl,-z,max-page-size=16384` (and `-Wl,-z,common-page-size=16384`).
- Verify the packaged artifacts, including prebuilt third-party `.so` files: `llvm-readelf -l lib.so` must show `LOAD` segments with `Align 0x4000`.
- Run `./gradlew clean` after removing or renaming a native target so a stale `.so` from an earlier build is not packaged.

## 5. Gradle JDK and verification

- Decouple the JDK that runs Gradle (`gradle/gradle-daemon-jvm.properties`) from the bytecode target (`kotlin { compilerOptions { jvmTarget.set(JvmTarget.JVM_17) } }`), and keep both at what the project already uses.
- Enable the configuration cache and build cache only when the build passes with them; do not suppress their warnings.
- Run CI with dependency verification on (`gradle/verification-metadata.xml` committed; `--dependency-verification=strict`).

## 6. Checks after NDK or R8 changes

- Install the `benchmark` build on a physical device and exercise the changed path, including every JNI call and reflective lookup.
- Compare `benchmark` APK/AAB size with the previous build.
- Run `llvm-readelf -l` on each packaged `.so` and confirm `0x4000` alignment.
- Retrace one deliberately thrown exception with `mapping.txt` to confirm symbolication works.
