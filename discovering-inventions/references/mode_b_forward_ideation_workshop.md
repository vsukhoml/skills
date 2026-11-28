# Mode B: Forward Co-Invention Workshop

Mode B starts from an unsolved bottleneck, a specification, a threat model, a
roadmap, or the gaps that a Mode A pass left, and runs a structured session
that the human inventor leads.

## 1. The human-conception rule (`90 FR 54636`)

Only natural persons can be inventors; an AI system is a tool.

* **The agent:** inventories the system, states the contradictions, exposes
  the assumptions in the spec, asks questions through the lenses below,
  stress-tests the user's ideas, and writes down the agreed mechanism.
* **The human inventor:** chooses the contradiction to attack, proposes the
  mechanism, chooses between alternative structures, and settles the
  trade-offs. Conception is a specific, settled idea of the complete
  operative mechanism. Before a mechanism is recorded, ask the human to
  state it whole in their own words; shaping or approving a mechanism that
  the agent laid out is not conception.
* **The conception log:** each Mode B brief records, under `## Human
  inventors and conception log`, every deciding step the human took. Describe
  the agent's part as "mapped", "asked", or "stress-tested". Never write a
  Mode B brief without at least one interactive round.

## 2. Step 1: frame the problem

Write a one-page problem map before any idea is discussed.

* **The problem behind the request.** "Make X faster" is a chosen solution.
  Ask what becomes possible, or stops hurting, if it succeeds.
* **Closed-world inventory.** List only what the system and its immediate
  surroundings already contain: actors, data flows, storage tiers,
  interfaces, signals, timing phases, failure states, metadata.
* **What is already free.** Idle bits and padding, passes that already touch
  the data, work the caller already did (ordering, validation, lifetime
  guarantees), knowledge available at build time, and the measured input
  profile. These are the cheapest parts to build a mechanism from.
* **Technical contradictions.** Write each as: improving `{A}` worsens `{B}`
  under `{constraint C}`.
* **Physical contradictions.** Cases where one element needs opposite
  properties: fast and unpredictable, linkable for routing and unlinkable for
  privacy, immutable for integrity and upgradable over time.
* **Is each contradiction binding?** Label it `[verified: source]`,
  `[reported: who]`, `[inferred: basis]`, or `[assumed]`. A contradiction
  that nobody measured is an assumption, and a mechanism that resolves a
  non-problem has no commercial tie. Ask the user: "what do you believe about
  this system that you have never checked?"
* **Problem class.** Give each contradiction the name its field uses
  (interval lookup, oblivious access, crash-consistent update). The name is
  what a later prior-art search needs, and the field's known limits come
  with it.
* **Orthodoxies.** List three to five rules of the form "everyone knows you
  must do X" or "you never do Y" that the spec or the field takes for
  granted.

## 3. Step 2: ask through the lenses

Pick the two to four lenses that fit the top contradictions and put them to
the inventor as questions. Do not present a list of forty ideas.

### Lens 1: the ideal final result

What if this step did not exist? In order of ambition: is the result ever
used (eliminate); can the work move to build time, provisioning, or first use
(precompute); can it move out of the loop (hoist); can it wait until
something observes it (defer)?

### Lens 2: the five closed-world moves (SIT)

Use only parts that are already in the inventory.

1. **Subtraction.** Which "essential" part, buffer, round trip, layer, or
   state variable can go, and which remaining part takes over its job?
2. **Task unification.** Which existing part (a decoder, a page table, a
   header field, a cache, an error path, an idle cycle) can do a second job?
3. **Division.** Can a step, key, payload, or message be split by function,
   place, or time and rearranged?
4. **Multiplication.** What if one element is copied and one property of the
   copy is changed (two queues, two clocks, two views)?
5. **Attribute dependency.** What if two unrelated variables are tied
   together, or a fixed coupling is broken?

### Lens 3: the four separations

When one element must be X and not X:

* **In time:** X during setup or idle, not X on the hot path.
* **In space or trust domain:** X at one tier, not X at another.
* **On condition:** the common case handled cheaply, the rare case handled
  correctly by a fallback.
* **Between whole and parts:** each part has X; the whole does not.

### Lens 4: orthodoxy inversion

Take a rule "never do Y" and ask under which narrow condition doing Y solves
the contradiction. When the literature warns against Y, a mechanism that
makes Y safe is hard to call obvious.

### Lens 5: transfer and hybrid

Which neighboring field already solved this abstract contradiction, and what
would have to be true for its solution to work here? Which two known
approaches could each supply one half? Many inventions are a neighboring
field's method adapted, or two known methods combined in a way that neither
suggests. In the default Corporate scope, never search for or cite
third-party patents, though generic lookup of public non-patent baselines
(standards, papers, open source) is allowed. In the Corporate, known
baselines only scope, run no external search at all and draw only on what
the inventor and inspected sources already name.

### Lens 6: other actors and design-arounds

After the inventor proposes a core mechanism:

* Who else touches the boundary (sender and receiver; hardware, driver, and
  compiler; client, edge, and backend; factory, field, and repair)?
* If a competitor reads one paragraph about this and wants most of the
  benefit without the mechanism, what do they build? Ask the inventor whether
  each answer is a variant of this brief or a brief of its own.

## 4. Cadence

* **Round 1.** Present the three to five sharpest contradictions with two or
  three questions each. The inventor picks one to three and proposes a
  mechanism.
* **Round 2.** Probe the edge cases, the failure modes, the single-actor
  boundary, and the design-arounds. The inventor fixes the core mechanism.
  If the inventor cannot answer the probes, do not fill the gaps: record
  the proposal and the open points in the session log, give the lead
  `Defer`, and end the round.
* **Round 3 (optional).** Sibling candidates from other actors or
  design-arounds.

Run the rounds before the uniqueness check of Phase 3. A known solution found
early tends to end the search for a different one, so let the session diverge
first and check afterwards.
