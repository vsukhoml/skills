# AndroidKeyStore, Clipboard, WebView & Atomic State Files

Load when generating or using `AndroidKeyStore` keys, gating keys on biometrics, copying secrets to the clipboard, embedding `WebView`, or writing critical state files.

## Contents

1. Hardware-backed keys
2. Clipboard
3. Atomic state files
4. WebView

## 1. Hardware-backed keys (`AndroidKeyStore`, KeyMint TEE / StrongBox)

- Generate signing and encryption keys inside `AndroidKeyStore` with `KeyGenParameterSpec.Builder`. Request StrongBox with `setIsStrongBoxBacked(true)` when `PackageManager.FEATURE_STRONGBOX_KEYSTORE` is present, catch `StrongBoxUnavailableException`, and fall back to the TEE.
- Gate sensitive keys on user authentication with `setUserAuthenticationParameters(timeoutSeconds, KeyProperties.AUTH_BIOMETRIC_STRONG or KeyProperties.AUTH_DEVICE_CREDENTIAL)`.
- **Algorithm support depends on the device and API level.** StrongBox implements a reduced set (the Android Keystore guide lists RSA 2048, AES 128/256, ECDSA and ECDH on P-256, HMAC-SHA256, Triple DES). ECDSA P-256 is the portable choice. Curve25519 support arrived with Android 13 (KeyMint v2) and is not on the StrongBox list, so treat it as TEE-only and API 33+ at best. Before relying on any other curve or on key import, test generation and use on the oldest device you support and keep a P-256 fallback.
- Hold a transient passphrase or imported key material in `CharArray` / `ByteArray` and zero it (`.fill('\u0000')` / `.fill(0)`) in `finally`. Never put secrets in a `String`: it is immutable and stays in the heap until collected.
- Never hardcode API keys or secrets in Kotlin source, resources, `BuildConfig`, or plaintext `SharedPreferences`.
- **Emulators and debug builds mislead:** an emulator keystore may be software-only. Test key generation, authentication gating, and invalidation (new biometric enrolled, lock screen removed) on physical hardware.
- **Keys die with the install.** Uninstalling the app, or installing a build with a different signature, removes its keystore keys and app-private storage. Plan re-enrollment, and never assume a key still exists: handle `KeyPermanentlyInvalidatedException` and a missing alias.

## 2. Clipboard

- When copying a secret, mark the clip as sensitive so Android 13+ hides it in the copy confirmation: put `ClipDescription.EXTRA_IS_SENSITIVE` (API 33+; the string key `"android.content.extra.IS_SENSITIVE"` when compiling against a lower SDK) as `true` in a `PersistableBundle` on `clip.description.extras` before `setPrimaryClip()`.
- The flag is a display hint only; it adds no protection to the clip contents.
- Never read the clipboard except on an explicit user paste action.

## 3. Atomic state files

- Write critical local profile or state files through `androidx.core.util.AtomicFile` (`startWrite()` → write → `finishWrite()`, or `failWrite()` on error), so a power loss or process kill never leaves a truncated file.
- For settings and small typed state prefer Jetpack DataStore, which is already transactional.

## 4. WebView

- Prefer Custom Tabs (`CustomTabsIntent`) for OAuth and external pages: the page runs in the user's browser, outside your process, with its own cookies and safe-browsing.
- If `WebView` is unavoidable:
  - set `allowFileAccess = false` and `allowContentAccess = false`;
  - keep `javaScriptEnabled = false` unless the content needs it, and then load only from an HTTPS origin allowlist (check the URL in `shouldOverrideUrlLoading`);
  - never expose `addJavascriptInterface` to content you do not fully control.
