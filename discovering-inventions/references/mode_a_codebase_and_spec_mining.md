# Mode A: Codebase, History, and Specification Mining

Engineers solve a hard constraint with a mechanism nobody has seen, ship it
in a commit or a design doc, and think of it as getting the feature to work.
Mode A finds those mechanisms. It applies to any technical field: software,
hardware, firmware, ML, distributed systems, protocols, tooling, or embedded
systems.

## 1. Where mechanisms hide

Do not read line by line for clever algorithms. Look for places where the
ordinary approach failed and the author changed the structure.

* **Workarounds and fences.** Comments with `WORKAROUND`, `HACK`, `ERRATA`,
  `QUIRK`, `INVARIANT:`, "do not reorder", "subtle", or "tricky"; mitigations
  for hardware errata, races, brownout, partial failure, clock skew, memory
  pressure, or hostile input.
* **Rejected baselines.** Design-doc sections named Alternatives Considered,
  Rejected Approaches, Trade-offs, Limitations, or Why not X; review threads
  and long commit messages that explain why the obvious approach broke. This
  is the best lead to the baselines and to why each one fails. It is not
  itself prior art, and it does not show that the result was not obvious.
* **Boundaries and contracts.** Wire formats, binary layouts, framing
  headers, ABI conventions, handshakes, and trust boundaries (client and
  server, kernel and user, host and peripheral, enclave and host, compiler
  and runtime). Constraints collide hardest at a boundary, and use by a
  competitor is easiest to see there.
* **Extreme constraints.** Zero-copy, lock-free, constant-time,
  bounded-memory, wear-limited, offline, or energy-capped paths that leave
  the standard idiom.
* **Automation of manual tuning.** Self-calibration, closed-loop control,
  layout or schema synthesis.
* **Gaps between a spec and reality.** Code that conforms to a standard or a
  legacy interface while getting around a flaw in it.

## 2. Protocol

1. **Map before reading deeply.** List the modules, design docs, ADRs, threat
   models, postmortems, and specs in scope.
2. **Find the publication boundary before mining the history.** Look for a
   public mirror, an open-source release, a published version of the spec,
   and the first product release. Split the sources into three zones: public
   or on sale for more than 12 months, public within the last 12 months, and
   unpublished. Read the first zone to learn the baselines; a mechanism found
   only there goes to the kill log on its date. Spend the mining time on the
   other two zones, and state the three zones on the portfolio's Bar-date
   alerts line.
3. **Run two passes, because each misses what the other finds.**
   * *Word pass:* run `scripts/mine_signals.py` on the directory or repo. It
     returns a bounded, ranked lead sheet.
   * *Structure pass:* whatever the word pass says, read every design doc in
     scope, every public interface and wire-format definition, and the entry
     points of each module. A mechanism whose author described it plainly,
     with none of the scanner's words, appears only in this pass.
   * For more than about five subsystems, give each one to a read-only
     subagent that returns two to five leads with exact pointers.
4. **Run the positive control.** Check that the known invention named at the
   scope gate was surfaced by one of the two passes. If it was missed, find
   out why and widen the pass before trusting the rest. Record the result in
   the portfolio.
5. **Rebuild the collision for each lead.** Read the surrounding code, the
   linked doc, and the commit message until four questions have answers:
   * Which two wanted properties fought each other?
   * What would a skilled engineer normally build here, and why exactly did
     it fail?
   * Which data structure, protocol step, boundary move, or circuit resolves
     the collision?
   * Where is the effect visible from outside (wire, timing, API, binary,
     file format, standard)?
6. **Ask what else explains the code, and drop shallow leads at once.** A
   workaround for a toolchain bug, a pattern the field already has a name
   for, and a behavior that a standard requires are not the team's
   inventions. Refactors, configuration changes, glue, library calls, and
   textbook fixes are routine. When a plainer explanation fits, the lead
   goes to the kill log with one line, so the user sees what was read and
   rejected.
7. **Pin the evidence as it is read.** Record path, line range, and commit
   hash (or PR/MR, or document version and date) at the moment of reading. The
   source moves on; a pointer without a revision cannot be checked later.
8. **Name the human authors.** Take them from `git log`, `git blame`, the
   PR/MR, or the doc, and add any reviewer who proposed the deciding change.
   Mark the list `{INVENTOR_CONFIRM: verify who conceived this}`. A commit
   shows who implemented the mechanism and when, which is evidence of
   reduction to practice; who conceived it is for the inventors to confirm.
   Record the author date, not only the committer date, which moves on a
   rebase. Apply the ownership check of law 1 in `SKILL.md` to each author.
9. **Record the dates.** For each surviving lead write down, with its label:
   * whether the code or spec is public, and since when (open-source push,
     published standard, paper, talk). Use the date it became public, such
     as the submit date on a public review server, not the author date;
   * when the mechanism first shipped in a product that was sold or offered
     for sale, was first used to deliver a product or service commercially,
     or was first used in public.

   Mode A reads shipped code, so these dates decide more leads than any
   other fact. What each date means for the verdict is in the date rules of
   Gate 4 (`triage_and_uniqueness.md`, loaded at Phase 3). When the date is not in the sources,
   write `{INVENTOR_CONFIRM: first sale date}` and label the line
   `[assumed]`.

## 3. Reading the lead sheet

`mine_signals.py` is read-only and uses only the standard library.

* **File leads.** Files are scored by the distinct kinds of cue they contain:
  workaround and errata words, stated invariants, concurrency and atomicity
  terms, extreme-constraint terms, and interface and wire-format
  definitions. Documents (`.md`, `.rst`, `.txt`, `.adoc`, `.org`) are scored
  on those cues and also on rejected alternatives, stated trade-offs, threat
  models, and proposal wording. Repeated hits of one kind are capped, so a
  comment convention cannot carry a file to the top.
* **Commit leads (`--git`).** Commits are scored by the reasoning in their
  messages. Each lead gives the author with the author date and the
  committer date. The history is limited to the target directory. A commit that
  mostly touches build or dependency files has its score halved and is
  tagged `mostly_build_files`.
* **Coverage.** The report states the number of files scanned, whether the
  `--max-files` cap stopped the scan, which files were skipped for size, how
  many files were not read because of their type (by extension: PDF, HTML,
  notebooks, and extensionless files such as `Makefile` are not scanned),
  which excluded directories were not entered (`build`, `out`, `dist`,
  `target`, `vendor`, `third_party`, and similar), and the scanned and
  flagged counts for each top-level directory. Hidden files and directories
  are skipped without a count. Read the unsupported specs and design docs by
  hand, and copy the limits into the portfolio's Coverage and calibration
  section.
* **What a score means.** A high score says "read this first". It does not
  say an invention is there, and a missing score does not say one is absent.
  Every lead goes through Phase 3 before it reaches a brief.
