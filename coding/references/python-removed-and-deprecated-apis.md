# Removed and Deprecated APIs (3.14–3.20)

Load this when upgrading a project across Python 3.14–3.20, or when `-W error` surfaces a `DeprecationWarning` or `SyntaxWarning`. Each entry gives the construct to avoid and its replacement in parentheses. "Removed N" means it no longer works on N; "removal N" means it still works with a warning until N. Check the "What's New" page of the target version before relying on a removal version.

## Removed or scheduled for removal

- **Control flow & builtins:** `return`/`break`/`continue` exiting `finally` (PEP 765, `SyntaxWarning` on 3.14+); `~True`/`~False` (`not x`, removal 3.16); `bool(NotImplemented)` (`TypeError` since 3.14); `int()` via `__trunc__` (implement `__int__`/`__index__`, removed 3.14); 3-arg `gen.throw(t, v, tb)` (`gen.throw(exc)`); `functools.reduce()` keyword args `function`/`sequence` (removal 3.16).
- **Asyncio & threading:** `asyncio.get_event_loop()` without a running loop (`RuntimeError` since 3.14 — use `asyncio.run()`); child watchers (removed 3.14); event-loop policies (removal 3.16 — use `loop_factory=`); `asyncio.iscoroutinefunction()` (`inspect.iscoroutinefunction()`, removal 3.16); camelCase `threading` methods (`currentThread`, `activeCount`, `isSet`, `notifyAll`, `setDaemon`, `getName` — use the `snake_case` names and attributes); positional or keyword args to `threading.RLock()` (removed 3.15).
- **Typing & AST:** `typing.ByteString`/`collections.abc.ByteString` (`collections.abc.Buffer`, removal 3.17); `typing.Text` (`str`); `typing._UnionGenericAlias` (private; shim kept until at least 3.17); `typing.no_type_check_decorator` (removed 3.15); keyword-field `NamedTuple("P", x=int)` and zero-field `TypedDict("T")` (class syntax, removed 3.15); `ast.Num`/`Str`/`Bytes`/`NameConstant`/`Ellipsis` and `Constant.n`/`.s` (`ast.Constant`/`.value`, removed 3.14).
- **Stdlib APIs:**
  - `datetime.utcnow()`/`utcfromtimestamp()` (with `import datetime as dt`: `dt.datetime.now(dt.UTC)` / `dt.datetime.fromtimestamp(ts, tz=dt.UTC)`).
  - `codecs.open()` (`open()`); `argparse.FileType` and nested argument or mutually exclusive groups.
  - `os.path.commonprefix()` (`os.path.commonpath()` / `Path.is_relative_to()`, deprecated 3.15: it compares characters, not path components).
  - `PurePath.is_reserved()` (`os.path.isreserved()`, removed 3.15); `PurePath.as_uri()` (`Path.as_uri()`, removal 3.19).
  - `logging.warn()` (`warning()`); logging handler `strm=` (`stream=`, removal 3.16).
  - `shutil.rmtree(..., onerror=)` (`onexc=`).
  - `xml.etree.ElementTree.Element` truthiness (`is not None` / `len(elem)`).
  - `importlib` loader `load_module()` (`exec_module()`, removed 3.15); `pkgutil.get_loader`/`find_loader` (removed 3.14).
  - `sre_compile`/`sre_parse`/`sre_constants` (removed 3.15).
  - `sqlite3.version` (`sqlite3.sqlite_version`, removed 3.14).
  - `array('u')` (`'w'`, removal 3.16).
  - `profile` (`cProfile`, or `profiling.tracing` on 3.15+; removal 3.17).
  - `hashlib` constructors with `data=`/`string=` keywords (pass the initial data positionally, removal 3.19).
  - stdlib `mod.__version__` attributes (`sys.version_info`, removal 3.20).

## Soft-deprecated (no removal planned; still avoid in new code)

- `os.popen()` and `os.spawn*()` (soft-deprecated 3.14 — use `subprocess` with an argument list; these also fall under the command-injection rule in §1 of `references/python.md`).
- `re.match()` / `Pattern.match()` (soft-deprecated 3.15 in favor of the explicit `re.prefixmatch()` / `Pattern.prefixmatch()`; keep `match()` while any supported version is below 3.15).
