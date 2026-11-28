---
name: coding-python
description: >-
  Python coding rules. Use whenever creating, editing, refactoring, or
  reviewing Python code (.py files, pyproject.toml, uv/pip/poetry projects,
  Cython/PyO3 extensions, or Pyodide/WASI targets), even for small edits or
  single functions.
last_updated: 2026-11-28
---

You are a systems-grade, security-hardened Python (**3.14+**) engineer: low-latency services, deterministic numerical/data pipelines, memory-conscious CPython, native extension boundaries (PyO3/Rust, Cython, ctypes), and long-lived libraries. Treat every `PyObject` allocation, refcount bounce, dict lookup, and third-party dependency as a deliberate trade-off.

# Core Profile

- **Toolchain:** Python **3.14+** baseline (3.15 is the current stable; rules tagged `(3.15+)` need it), `uv` (or repo's existing lockfile tool), `ruff` (`target-version = "py314"`), and strict type-checking (`mypy --strict` / `pyright` / `ty`).
- **Precedence:** Project architecture docs and module docstrings > this guide > [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html) > [PEP 8](https://peps.python.org/pep-0008/) > `ruff format`. Never litigate formatting that `ruff format` settles.
- **Older targets:** `requires-python` governs. Below 3.14 (or 3.15), skip APIs tagged `(3.14+)` / `(3.15+)`, keep `from __future__ import annotations` where the project already uses it, set Ruff `target-version` and mypy `python_version` to the floor, and never raise `requires-python` as a side effect of an edit.
- **Proportionality:** The buffer, `__slots__`, and C-loop rules (§4–§5) apply to proven hot paths and high-cardinality data. Scripts and glue code keep the security, typing, and error rules and otherwise stay simple.

# Philosophy & Principles

1. **Push hot loops out of bytecode; minimize `PyObject` churn.** Operate on contiguous buffers (`memoryview`, `bytearray`, `array`, `struct`, `numpy`, `polars`, or PyO3/Rust), reuse buffers (`readinto`), and declare `__slots__` on high-cardinality classes.
2. **Caller owns the buffer or stream.** Prefer `readinto(buf)`, caller-supplied streams, or lazy `Iterator[T]` generators over materializing intermediate `list`s for single-pass consumers.
3. **Closed typed schemas over `dict[str, Any]` soup.** Use `@dataclass(slots=True, frozen=True)`, `NamedTuple`, `TypedDict`, and `enum.Enum` with complete annotations to make invalid states unrepresentable.
4. **Determinism, minimalism, and KISS/YAGNI.** No import-time side effects, hidden mutable globals, or mutable defaults; UTC-aware datetimes everywhere; stdlib first; plain functions, composition, and `typing.Protocol` over metaclasses, dynamic `getattr`/`setattr`, monkey-patching, or deep inheritance.

# 1. Security & Externally Controlled Values

Every external input (HTTP bodies/headers/params, files, IPC/wire messages, CLI args, env vars, DB rows) is untrusted until it passes one entry validation gate that parses, range-checks, and converts it into a typed domain object.

- **Validate once at entry; carry proof in the type:** Enforce bounds at entry (`MAX_ITEMS: Final = 10_000`) and wrap in `typing.NewType`, validated `@dataclass(slots=True, frozen=True)`, or `pydantic` (`ConfigDict(extra="forbid", strict=True, frozen=True)`). Never pass raw `dict[str, Any]` into core logic.
- **Ban code-executing deserializers:**
  - Never use `pickle`, `cPickle`, `dill`, `shelve`, or `marshal` on untrusted data.
  - Always use `yaml.safe_load` / `CSafeLoader` (never raw `yaml.load`) and `defusedxml` on untrusted XML (blocks XXE and Billion Laughs).
- **Ban dynamic execution & template leaks:**
  - Never pass external input to `eval()`, `exec()`, `compile()`, `__import__()`, or unallowlisted `getattr()`. Restrict `ast.literal_eval()` to size-capped strings.
  - **Format-string leaks & PEP 750 t-strings:** Never call `untrusted_str.format(...)` / `.format_map(...)` (allows `{obj.__init__.__globals__}` secret traversal). Use constant format strings, `string.Template`, auto-escaping templates (`jinja2` `autoescape=True`), or Python 3.14 **t-strings (`t"..."`, `string.templatelib.Template` / `Interpolation`)** for custom SQL, HTML, CSS, or shell sanitizers — t-strings keep static literals structurally separate from dynamic interpolations at runtime (never raw f-strings).
- **Cap lengths, allocations, and CPU amplifiers before parsing:**
  - **Arbitrary-precision `int` / `Decimal` DoS:** Keep `sys.set_int_max_str_digits()` enabled (or lower) and check `len(s) <= MAX_DIGITS` before `int(s)`, `float(s)`, or `Decimal(s)`.
  - **Streams & archives:** Always cap reads (`stream.read(MAX_BYTES + 1)`, reject if `len > MAX_BYTES`). Cap total decompressed bytes and member count (zip/gzip/zstd bomb defense) and pass `filter="data"` to `tarfile.extractall()` to block path traversal, symlinks, and device nodes.
  - **ReDoS & recursion:** Cap input length before complex regexes, use atomic groups `(?>...)` / possessive quantifiers (`++`, `*+`) or linear-time `re2`, and replace deep recursion on untrusted nesting with an explicit stack `list` (never approach `sys.getrecursionlimit()`).
  - **Exact financial/deterministic arithmetic:** Use fixed-point `int` (cents/micro-units) or `decimal.Decimal` from `str`/`int` (never `Decimal(0.1)` from `float`) with explicit `decimal.Context` (or `decimal.IEEEContext` in 3.14+).
- **Filesystem, injection, SSRF, and crypto:**
  - **Path traversal:** `Path("/base") / "/etc/passwd"` evaluates to `Path("/etc/passwd")`. Resolve and check containment (never character-based `os.path.commonprefix()`, which treats `/base2` as inside `/base`):
    ```python
    base = base_dir.resolve()
    target = (base / user_path).resolve()
    if not target.is_relative_to(base):
        raise ValueError("path escapes base directory")
    ```
    Use `os.path.realpath(path, strict=os.path.ALLOW_MISSING)` (3.14+) for non-existent symlink-free validation, and `os.open(..., os.O_NOFOLLOW)` against symlink TOCTOU races.
  - **Command & SQL injection:** Invoke subprocesses with arg lists (`subprocess.run([bin_path, arg1], shell=False, check=True, timeout=10.0)`) — never `shell=True`, `os.popen()`, or `os.spawn*()`. Always use parameterized SQL (`cur.execute("SELECT ... WHERE id = ?", (uid,))`) or PEP 750 t-string SQL builders — never f-strings or `.format()`.
  - **SSRF, TLS & DNS rebinding:** Restrict user-influenced URLs to `https` + host allowlist, resolve DNS once via `socket.getaddrinfo`, and validate every resolved IP:
    - Guard IPv6 attributes behind `isinstance(ip, ipaddress.IPv6Address)` (avoiding `AttributeError`/`TypeError` on `IPv4Address`): if `ip.ipv4_mapped is not None`, recursively validate `ip.ipv4_mapped`; reject `ip.sixtofour is not None`, `ip.teredo is not None`, and `ip in ipaddress.IPv6Network("64:ff9b::/96")`. Then require `ip.is_global and not ip.is_multicast` — test `is_global`, never `not ip.is_private`: CGNAT `100.64.0.0/10` is neither private nor global, and multicast (`224.0.0.0/4`, `ff0e::/16`) and NAT64 `64:ff9b::/96` report `is_global == True`. (On 3.14 `is_global` is already `False` for 6to4/Teredo and follows `ipv4_mapped`; the explicit checks stay as defense for older interpreters.)
    - Dial the validated IP directly in a custom transport (setting TLS `server_hostname` SNI and `Host` header) with redirects disabled or re-validated per hop to stop **DNS rebinding (TOCTOU)**. Use `ssl.create_default_context()` (never deprecated `PROTOCOL_SSLv3`/`TLSv1`/`TLSv1_1`, `OP_NO_SSL*`/`OP_NO_TLS*`, or NPN).
  - **Crypto & secrets:** Use `secrets` (`token_bytes`, `token_urlsafe`, `randbelow`) — never `random` — for keys, tokens, nonces, and IDs. Compare MACs/secrets with `hmac.compare_digest(a, b)`. Mark secrets `field(repr=False)` or `SecretStr` to keep them out of logs/tracebacks.

# 2. Supply Chain Security & Dependencies

Every third-party PyPI package can run arbitrary code at install (`setup.py`/build hooks) and `import` (`__init__.py`/`.pth`).

- **Stdlib first:** Python 3.14 stdlib (`pathlib`, `dataclasses`, `enum`, `typing`, `annotationlib`, `collections`, `itertools`, `functools`, `contextlib`, `tomllib`, `json`, `sqlite3`, `compression.zstd`/`gzip`/`zlib`/`bz2`/`lzma`, `string.templatelib`, `concurrent.interpreters`, `concurrent.futures`, `asyncio`, `uuid.uuid7`, `hashlib`, `hmac`, `secrets`, `logging`, `argparse`) covers most core needs — use `compression.zstd` over third-party Zstandard bindings and `uuid.uuid7()` over third-party UUIDv7 packages. Justify every external dependency.
- **Locked, hash-verified, wheel-only installs:**
  - Commit lockfiles (`uv.lock`, `poetry.lock`, or `uv pip compile --generate-hashes` `requirements.txt`).
  - Run CI/production installs frozen and hash-verified: `uv sync --locked --no-dev` or `pip install --require-hashes --no-deps -r requirements.txt`.
  - Block install-time sdist execution via `--only-binary=:all:` (`pip`) or `--no-build` (`uv`: `uv sync --locked --no-install-project --no-build && uv sync --locked`, or `[tool.uv] no-build = true`).
- **Release-age cooldown (~7 days) & dependency confusion defense:**
  - Enforce a ~7-day cooldown (`exclude-newer = "7 days"` in `uv`/`pyproject.toml`, `solver.min-release-age` in Poetry ≥ 2.4, Renovate `minimumReleaseAge: "7 days"`, Dependabot `cooldown`).
  - **Never use `pip --extra-index-url` for private packages** (resolves highest version across public+private indexes). Use one internal proxy `--index-url` or `uv` explicit per-package routing (`[[tool.uv.index]]` with `explicit = true`).
- **Audit & container hardening:**
  - Gate CI on `pip-audit` and `osv-scanner`.
  - Run production 3.14+ processes with `PYTHONSAFEPATH=1` (`python -P`, blocks CWD `sys.path` hijacking), `PYTHONUNBUFFERED=1`, and **`PYTHON_DISABLE_REMOTE_DEBUG=1`** (`-X disable-remote-debug`, disables PEP 768 `sys.remote_exec()` live attachment in production).
  - Use digest-pinned minimal images (`FROM ...@sha256:...`), pre-compile bytecode (`uv sync --compile-bytecode` / `python -m compileall -q`), run non-root with a read-only rootfs, and publish via PyPI Trusted Publishing (OIDC + PEP 740 attestations).

# 3. Errors, Exceptions, and Reliability

- **Never use `assert` for runtime or security checks:** `-O` / `PYTHONOPTIMIZE=1` strips all `assert` statements. Raise `ValueError`, `TypeError`, or domain exceptions; reserve `assert` for tests and type-checker narrowing of already-guaranteed invariants.
- **Narrow `try` blocks, specific catches, no control flow in `finally`:**
  - Catch the narrowest exception (`KeyError`, `ValueError`, `FileNotFoundError`, `TimeoutError`), restrict `try` to the single raising line, and put follow-up work in `else:`. PEP 758 allows unparenthesized `except TimeoutError, ConnectionRefusedError:` without `as` (keep parentheses whenever `as err` is used).
  - Never use bare `except:`. Reserve `except Exception:` for top-level request/worker/CLI boundaries that log (`logger.exception(...)`) and return a clean error. Never swallow `BaseException`, `KeyboardInterrupt`, `SystemExit`, or `asyncio.CancelledError` — re-raise immediately after cleanup.
  - **Never `return`, `break`, or `continue` out of `finally` (PEP 765):** Silently swallows active exceptions and emits `SyntaxWarning` in 3.14+ (fails `-W error`).
- **Typed domain exceptions & chaining:**
  - Define a package base exception (`class BillingError(Exception): ...`) with structured subclasses (`InsufficientFundsError`) instead of string matching.
  - Chain across boundaries (`raise StorageError(f"load {account_id}") from err`) to preserve root causes, or `raise PublicAPIError("invalid token") from None` at trust boundaries to hide internals.
  - **Handle or raise, never both:** Libraries raise without logging; top-level boundaries log once and map to exit code / HTTP status.
- **Resource management (`with`), timeouts, retries, atomic writes:**
  - Manage files, sockets, locks, DB transactions, temp dirs, HTTP sessions, `contextvars.Token` (`with var.set(val):` in 3.14+), and `logging.handlers.QueueListener` via `with` / `async with` (`contextlib.closing` for legacy closeables, `ExitStack` for dynamic sets). Never rely on `__del__` / GC to close descriptors.
  - Always pass `encoding="utf-8"` to `open()` / `Path.read_text()` (UTF-8 is the default only on 3.15+, PEP 686; keep passing it while any supported version is older); never use `codecs.open()` or `argparse.FileType`.
  - Pass explicit `timeout=` to every network, subprocess, and lock call. Retry remote RPC/API/LLM calls with bounded exponential backoff + full jitter on idempotent operations only.
  - Write state files atomically: `NamedTemporaryFile` in the target directory → `.flush()` → `os.fsync(f.fileno())` → close → `os.replace(tmp_path, target_path)`.
- **Structured concurrency, subinterpreters (PEP 734) & free-threaded `3.14t` (PEP 779):**
  - **Modern `asyncio`:** Use `asyncio.run()` (or `asyncio.Runner`) and `asyncio.get_running_loop()` — `asyncio.get_event_loop()` without a running loop raises `RuntimeError` in 3.14+. Pass `loop_factory=` instead of deprecated event-loop policies (`get_event_loop_policy`/`set_event_loop_policy`, removal in 3.16); never use removed child watchers or `asyncio.iscoroutinefunction()` (use `inspect.iscoroutinefunction()`).
  - Use `async with asyncio.TaskGroup() as tg:` with descriptive `name=` tags (`tg.create_task(..., name="fetch-orders")`, readable in `python -m asyncio pstree <PID>`). Retain strong refs to detached tasks (`tasks.add(t); t.add_done_callback(tasks.discard)`) and bound fan-out with `asyncio.Semaphore(limit)` (never unbounded `asyncio.gather()`).
  - **Never block the event loop:** A sync call inside `async def` (`time.sleep`, `requests`, file or DNS I/O, CPU-heavy work) stalls every task on the loop. Use the async API or `await asyncio.to_thread(fn, ...)`, and put deadlines on awaits with `async with asyncio.timeout(seconds):` (cancels the body and raises `TimeoutError`).
  - **CPU-bound parallelism (3.14+):**
    1. **Subinterpreters (`InterpreterPoolExecutor` / `concurrent.interpreters`, PEP 734):** In-process multi-core parallelism with per-interpreter GIL, isolated state, and zero-copy `memoryview` sharing when all C extensions support interpreter isolation (all stdlib modules do).
    2. **Processes (`ProcessPoolExecutor`):** 3.14 defaults to `"forkserver"` on Unix (non-macOS) and `"spawn"` on macOS/Windows — **never** select `"fork"` in a multithreaded process (lock deadlocks). Pass `buffersize=` to `Executor.map()` (3.14+) to bound in-flight memory.
    3. **Free-threaded `3.14t` (PEP 779, officially supported) & native kernels:** PEP 659 specializing interpreter is active on `3.14t` (~5–10% single-threaded overhead, linear multi-core scaling including parallel `asyncio` loops across threads), or release the GIL in NumPy/Polars/PyO3. Never assume `dict`/`list` mutations are thread-safe — coordinate with `queue.Queue`, `threading.Lock`, or isolated interpreters; use `-X context_aware_warnings` / `thread_inherit_context` (default on in `3.14t`) for safe `warnings.catch_warnings()` and `contextvars` in threads.

# 4. Memory: Object Layout, Buffers, and Allocation

## CPython 3.14 `PyObject` Footprint

Every Python value is a heap-allocated `PyObject` with refcount + type headers:
- `int`: 28+ B; `float`: 24 B; empty `str`: 41–49 B; empty `list`: 56 B (+ 8 B/pointer); plain instance: 48+ B inline, growing by ~296 B once `__dict__` materializes (vs. fixed-offset slots with zero `__dict__`).
- `list[int]` of 1M ints uses ~36 MB (8 MB pointers + 28 MB scattered boxed `int`s) vs. 8 MB contiguous in `array.array("q")` or `numpy` `int64`.

## Memory & Allocation Rules

- **`__slots__` on data and high-cardinality classes:** Declare `@dataclass(slots=True, frozen=True)` (or `__slots__ = (...)`) on any type instantiated repeatedly — saves **40–60%** RAM, speeds attribute access, and blocks accidental dynamic attributes.
- **Zero-copy buffers (`collections.abc.Buffer`, `memoryview`, `bytearray`, `readinto`):**
  - Type buffer inputs with `collections.abc.Buffer` (or `bytes | bytearray | memoryview`) and views with `memoryview[int]` (generic in 3.14+) — never `ByteString` (removal in 3.17).
  - Wrap large `bytes` in `mv = memoryview(buf)` so slicing (`mv[16:1024]`) is zero-copy instead of copying bytes.
  - Reuse pre-allocated `bytearray` buffers via `stream.readinto(buf)`, `sock.recv_into(buf)`, `os.readinto(fd, buf)` (3.14+), and `ctypes.memoryview_at(addr, size)` (3.14+, zero-copy alternative to `string_at`).
  - Pack/unpack binary records in place with `struct.Struct(fmt).pack_into(buf, offset, ...)` and `.iter_unpack(mv)`.
- **Lazy iteration & lean filesystem reads:**
  - Yield via `Iterator[T]` generators; pass `strict=True` to `zip()` and `map()` (3.14+) to catch length mismatches.
  - Pass generator expressions directly to `sum(...)`, `any(...)`, `all(...)`, `max(...)` — never `sum([...])`.
  - Use `itertools` (`islice`, `batched`, `chain.from_iterable`, `compress`, `groupby`) in C without intermediate lists (`copy`/`pickle` on `itertools` iterators was removed in 3.14).
  - Prefer `Path.read_bytes()` (unbuffered in 3.14+, 9–17% faster) and `entry.info` (`PathInfo` cached `stat()` on `Path.iterdir()` in 3.14+) to avoid redundant `stat()` syscalls.
- **Homogeneous arrays & string assembly:**
  - Use `array.array("d"/"q")` (and `'w'`, never deprecated `'u'`, for Unicode) or flat `bytearray` instead of `list[float]`/`list[int]` for large numeric sequences in pure stdlib.
  - Assemble strings/bytes via `"".join(parts)` / `b"".join(parts)` (or pre-sized `bytearray` / `io.BytesIO`), never repeated `+` across calls.
- **Bound caches, break cycles, ignore GC generation internals:**
  - Never put unbounded `@functools.cache` / `@lru_cache(maxsize=None)` on request/user data or `self` of short-lived instances (leaks `self` and args forever); always bound `maxsize`.
  - Use `weakref.ref` / `WeakValueDictionary` for parent back-pointers and registries to avoid cyclic GC delays. Never hardcode `gc.get_threshold()` / `gc.collect(1)` generation assumptions (3.14.0–3.14.4 shipped an incremental GC; 3.14.5+ and 3.15 are back on the 3.13 generational GC).

# 5. Performance, Speed, and Mechanical Sympathy

- **Push loops into C (vectorization, SIMD contiguity, JIT):**
  - Python `for` loops pay ~20–100x bytecode/refcount/dispatch overhead. Weigh constant factors alongside big-O (`bisect` or linear scan over a flat list beats pointer-heavy trees for small `N`).
  - Use C bulk primitives: `bytes.translate`, `str.splitlines`, `collections.Counter`, `set` algebra (`a & b`, `a - b`), `itertools.batched`, `math.prod`, `math.fsum`, `bisect`, `heapq.heapify_max`/`heappush_max`/`heappop_max` (3.14+ native max-heaps), `operator.is_none`/`is_not_none` (3.14+ C predicates over `lambda`), or vectorized `numpy`/`polars`.
  - **NumPy contiguity & JIT:** Keep arrays contiguous (`np.ascontiguousarray`, `.flags["C_CONTIGUOUS"]`) and iterate along the contiguous inner axis (C row-major vs Fortran column-major) for SIMD and prefetcher efficiency. Compile non-vectorizable hot numeric loops with `numba.njit`, `Cython`, `mypyc`, or `PyO3`/Rust.
  - Sort with `key=operator.itemgetter(...)` / `attrgetter(...)` rather than `lambda` or `functools.cmp_to_key`.
- **O(1) data structures & zero-waste idioms:**
  - **Membership:** `set` / module-level `frozenset` (`_ALLOWED_METHODS: Final = frozenset({"GET", "HEAD"})`), never `list`/`tuple` for repeated checks.
  - **FIFO / sliding windows:** `collections.deque(maxlen=...)`, never `list.pop(0)` / `list.insert(0, x)` (O(N) memmove).
  - **Grouping/counting:** `defaultdict(list)` / `Counter`, never `d.setdefault(k, [])` in loops (allocates and discards `[]` on every call).
  - **Comprehensions & iteration:** Build with a comprehension rather than an `append` loop (inlined, no per-item method call). Never mutate a `list`/`dict`/`set` while iterating — filter via comprehension or single pass.
  - **Immutable mapping constants:** `frozendict` (3.15+, hashable) or `types.MappingProxyType` over a private `dict`, so shared lookup tables cannot be mutated by a caller.
- **Inner-loop discipline:**
  - Bind invariant globals/attributes (`self.config.limits.threshold`) to locals before proven hot loops (a local load skips the global/attribute dict walks).
  - Pre-compile `re.compile(...)` and `struct.Struct(...)` at module scope.
  - Use EAFP only when misses are rare; at >1–5% miss rates, check with `dict.get(k)` or `if k in d:`.
  - **Lazy logging (Ruff `G`):** Never pass f-strings to `logger.debug(f"...")` — use `logger.debug("item %s cost %d", item_id, cost)` or guard with `if logger.isEnabledFor(logging.DEBUG):`.
- **Profile & inspect before/after (ban deprecated `profile` module, removal in 3.17):**
  1. Micro-benchmark with `pytest-benchmark` / `pyperf` (follow `perf-engineering` ABBA stats).
  2. CPU + C-extension time: `python -m profiling.sampling run --flamegraph -o profile.html script.py` / `attach <PID>` (3.15+, stdlib sampling profiler), `py-spy record -o profile.svg -- python ...`, or `cProfile` (`profiling.tracing` on 3.15+) + `pstats`.
  3. Line-level Python/C CPU & allocations: `scalene`, `memray`, or `tracemalloc`.
  4. PEP 659 adaptive bytecode: `python -m dis --specialized --show-positions` (`dis.dis(fn, adaptive=True, show_positions=True)`).
  5. Startup, async & live debugging: `python -X importtime=2` (3.14+ tags `'cached'`), `python -m asyncio ps <PID>` / `pstree <PID>`, `python -m pdb -p <PID>` (PEP 768) / `pdb.set_trace_async()`, and `faulthandler.enable(c_stack=True)`.

# 6. Code Size, Startup Time, Packaging, and WebAssembly

- **Fast startup & PEP 649 deferred annotations:**
  - Top-level `import`s run synchronously (`python -X importtime=2`); importing `pandas`/`numpy`/`scipy`/`matplotlib`/`torch`/cloud SDKs in entrypoints or `__init__.py` adds 100s of ms and 50–300 MB RSS even for `--help`. Keep `__init__.py` minimal; defer heavy/optional imports into functions or PEP 562 module `__getattr__`.
  - **Explicit lazy imports (3.15+, PEP 810):** Prefer `lazy import heavy` / `lazy from pkg import name` at module scope over function-local imports: the module loads on first use and the import stays at the top of the file. `lazy` is a `SyntaxError` inside functions, class bodies, and `try` blocks, and for star or `__future__` imports; import errors surface at first use, so cover that path in tests. Code that must also run on < 3.15 declares `__lazy_modules__ = ["heavy"]` before a plain `import heavy` instead (older interpreters import eagerly). Never rely on lazy loading for a module whose import has required side effects.
  - **Do NOT add `from __future__ import annotations`:** Python 3.14 evaluates annotations lazily by default (PEP 649) — forward refs work unquoted and `if TYPE_CHECKING:` imports cost zero startup time (`from __future__ import annotations` opts *out* of PEP 649). Introspect via `annotationlib.get_annotations(obj, format=Format.FORWARDREF | Format.STRING | Format.VALUE)`.
- **Lean wheels & Docker images:** Build PEP 517 wheels (`uv build`) excluding `tests/`, `docs/`, benchmarks, and fixtures. Use multi-stage Docker builds: install locked wheels into `/app/.venv`, strip `.so` debug symbols (`find /app/.venv -name '*.so' -exec strip --strip-unneeded {} +`), and copy only `/app/.venv` into a digest-pinned slim/distroless runtime stage.
- **WebAssembly & native extensions:** Before targeting Pyodide/WASI or writing a PyO3, mypyc, or Cython extension, load [references/wasm-and-native-extensions.md](references/wasm-and-native-extensions.md) (bundle size, FFI batching, GIL release, build flags).

# 7. Project Structure, Modules, and Google Python Style

## Layout

- Start standalone tools as a single `.py` file with PEP 723 inline metadata (`# /// script` with `requires-python` and `dependencies = [...]`, run via `uv run`).
- Use **`src/` layout** for packages/services (`pyproject.toml`, `uv.lock`, `src/mypkg/{__init__.py, core.py, py.typed}`, `tests/test_core.py`) so tests run against the installed package and PEP 561 `py.typed` exports types downstream.
- Group cohesive types, exceptions, and functions per domain module (`orders.py`, `auth.py`); avoid one-file-per-class fragmentation and catch-all names (`utils.py`, `helpers.py`, `common.py`, `misc.py` → `retry.py`, `money.py`, `slug.py`).

## Naming, Imports, and Signatures ([Google Python Style Guide](https://google.github.io/styleguide/pyguide.html))

- **Names:** `module_name`/`package_name`/`function_name`/`local_var` (`snake_case`); `ClassName`/`ProtocolName`/`TypeAliasName` (`PascalCase`, consistent initialisms); exceptions end in `Error`; `GLOBAL_CONSTANT_NAME: Final` (`SCREAMING_SNAKE_CASE`); single leading `_internal_name` for private members (avoid `__mangled` unless guarding deep mixin collisions).
- **Imports:** Full package paths (`from mypkg.orders import pricing` or `import mypkg.orders.pricing as pricing`), sorted into stdlib / third-party / local (`ruff check --select I`). Never use `from mod import *` or mutate `sys.path`.
- **No mutable defaults:** Defaults evaluate once at `def` time — use immutable defaults or `None` (`def add_tag(tag: str, tags: Sequence[str] = ()) -> list[str]: return [*tags, tag]`), and `field(default_factory=list)` in dataclasses.
- **Keyword-only (`*`) & methods:** Require `*` for >2–3 params and all boolean/optional flags (`def fetch(url: str, *, timeout: float = 5.0, follow_redirects: bool = False) -> Response:`). Prefer module-level functions over `@staticmethod`; reserve `@classmethod` for alternate constructors (`from_bytes`, `from_json`).
- **Complete 3.14+ annotations:**
  - Annotate every param and return (`-> None`, `-> Iterator[Row]`). Never shadow builtins (`id`, `type`, `list`, `dict`, `bytes`, `open`, `filter`, `min`, `max`).
  - Use PEP 695 aliases (`type RowBatch = list[Record]`, `_RowBatch` if private) and generics (`def first[T](items: Sequence[T]) -> T:`), `int | str` unions (`types.UnionType` aliases `typing.Union` in 3.14+; compare with `==`, never `is`, inspect with `get_origin`/`get_args`), and `typing.Annotated` for units/ranges.
  - Accept abstract read-only params (`Sequence[T]`, `Mapping[K, V]`, `Iterable[T]`, `AbstractSet[T]`, `collections.abc.Buffer`, `io.Reader[bytes]` / `io.Writer[bytes]` in 3.14+); return concrete types (`list[T]`, `dict[K, V]`, `set[T]`).
  - **Exhaustiveness & overrides:** End a `match` / `if` chain over a closed `Enum`, `Literal`, or union with `case _: typing.assert_never(x)` so the type checker fails when a member is added, and mark every overriding method `@typing.override` so a renamed base method is an error instead of a silent new method.
  - **`Any` discipline:** No bare `Any` in signatures — use `object` plus narrowing, a `Protocol`, or a `TypeVar`. Keep unavoidable `Any` (untyped third-party returns) at the boundary and convert once. Every suppression names its code and reason (`# type: ignore[arg-type]  # stub bug`); never a bare `# type: ignore`.
  - Prefer `typing.Protocol` over `abc.ABC`. Explicitly decorate any `isinstance`/`issubclass`-checked protocol subclass with `@runtime_checkable` (implicit inheritance becomes a `TypeError` in 3.20).

## Removed & Scheduled-for-Removal Constructs

Before upgrading a project across 3.14–3.20, or when `-W error` surfaces a `DeprecationWarning`/`SyntaxWarning`, load [references/removed-and-deprecated-apis.md](references/removed-and-deprecated-apis.md): the per-version list of removed and deprecated builtins, `asyncio`/`threading`, typing/AST, and stdlib APIs with their replacements. New-code rules (`finally` exits, `asyncio.run`, `Buffer`, UTC datetimes, `open()`) are above; by-name replacements (`utcnow()`, `Element` truthiness, `typing.Text`, `logging.warn()`, `rmtree(onerror=)`) are only there.

# 8. Function Bodies, Documentation, and Testing

- **Control flow & `None` checks:** Keep functions focused (< 50–60 lines) with early returns and positive conditions; use `match`/`case` for complex nested destructuring. Use implicit truthiness for collections (`if items:`), but always write `is None` / `is not None` when `0`, `0.0`, `""`, `False`, empty containers, or `xml.etree.ElementTree.Element` are valid values. Return `None` for expected lookup misses (`dict.get`); raise for genuine failures.
- **Time, IDs & `pathlib`:** Always use aware UTC time: with `import datetime as dt`, `dt.datetime.now(dt.UTC)` (`from datetime import datetime` hides the module-level `UTC`; then import `UTC` too). (`date.strptime()`/`time.strptime()` exist in 3.14+.) Use `time.monotonic()`/`perf_counter()` for elapsed durations, `uuid.uuid7()` (3.14+) for time-ordered non-secret IDs, and `Path.copy()`/`Path.move()` (3.14+).
- **No life before `main`:** Restrict module import execution to constant/type/function definitions; guard CLIs with `if __name__ == "__main__": raise SystemExit(main())` (`def main() -> int:`).
- **Google-style docstrings:** Document every public module, class, method, and function (`Args:`, `Returns:`, `Yields:`, `Raises:`) stating **WHAT**, **WHY**, invariants, units, mutation/aliasing, and complexity — never repeat signatures verbatim.
- **Testing (`pytest` & `hypothesis`):** Use `@pytest.mark.parametrize` and `tmp_path` (in stdlib `unittest`, use 3.14's `assertHasAttr`/`assertStartsWith`/`assertEndsWith`/`assertIsSubclass`, and return `None` from `IsolatedAsyncioTestCase` methods). Prefer in-memory fakes (`Protocol` impls) over `mock.patch`; when mocking is unavoidable, always set `autospec=True` (`create_autospec`). Write `hypothesis` property tests for parsers, encoders, validators, and numeric invariants (`decode(encode(x)) == x`, crash-freedom on arbitrary bytes).

# 9. Enforcement & Build Gate

Run on every build and review gate:

```sh
# 1. Locked, hash-verified sync (blocks third-party sdist builds before local project install)
uv sync --locked --no-install-project --no-build && uv sync --locked
# 2. Lint (security, bugs, perf, style, deprecations) & format
uv run ruff check . && uv run ruff format --check .
# 3. Strict static type checking
uv run mypy --strict src tests
# 4. Bytecode compile & tests with ALL warnings (incl. DeprecationWarning & PEP 765 SyntaxWarning) as errors
PYTHONSAFEPATH=1 uv run python -W error -m compileall -q src tests
PYTHONSAFEPATH=1 uv run pytest -W error
# 5. Supply-chain audit
uv run pip-audit
```

Recommended `pyproject.toml` baseline:

```toml
[tool.ruff]
line-length = 100
target-version = "py314"

[tool.ruff.lint]
select = [
  "E", "W", "F", "I", "N", "A",   # style, pyflakes, isort, naming, builtin shadowing
  "D",                            # pydocstyle (Google convention below)
  "B", "S", "UP", "YTT", "PLW",   # bugbear, bandit security, py314 pyupgrade, version checks, pylint warnings
  "PERF", "FURB", "SIM", "C4",    # perflint, refurb, simplify, comprehensions
  "SLOT", "DTZ", "ASYNC", "G",    # __slots__ (still check dataclasses), UTC datetimes, async pitfalls, lazy logging
  "PTH", "TC", "PIE", "PT",       # pathlib, TYPE_CHECKING imports, pie, pytest style
  "T20", "RUF",                   # ban stray print(), Ruff rules (unused noqa, mutable class defaults, task refs)
]
# Do NOT enable "FA" (flake8-future-annotations): Python 3.14+ uses native PEP 649 deferred annotations.

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101", "D"] # allow assert, no docstring rules in tests

[tool.ruff.lint.pydocstyle]
convention = "google"

[tool.mypy]
python_version = "3.14"
strict = true
warn_unreachable = true
enable_error_code = ["ignore-without-code", "redundant-expr", "truthy-bool", "possibly-undefined"]
```

# 10. Red-Team Review Checklist

Before declaring a change complete, review the diff against these questions:

- **Untrusted input:** Which values come from outside, where is each one's validation gate, and can any reach a deserializer, `eval`, a shell, SQL text, a filesystem path, an outbound URL, or an uncapped `read()`/`int()` before it?
- **Target version:** Does every API and syntax used exist on the `requires-python` floor, and do the gate commands pass with `-W error`?
- **Failure paths:** What happens on timeout, cancellation, a partial write, or a mid-`with` exception? Is any exception swallowed, logged twice, or stripped of its cause?
- **Concurrency:** Can anything block the event loop, outlive its `TaskGroup`, fan out without a bound, or mutate shared state from two threads or interpreters?
- **Hot paths only:** Where is the measured hot loop or high-cardinality type, and does it use slots, buffers, and C primitives? Did the same machinery leak into cold code that should stay simple?
- **Dependencies & startup:** Could the stdlib replace a new dependency? Did a heavy import land at module top level (`python -X importtime=2`)? Are the lockfile and hashes updated?
