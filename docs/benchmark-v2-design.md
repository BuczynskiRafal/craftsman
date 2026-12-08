# Benchmark v2: design proposal

Status: **proposal**. Nothing here has been run. Every "expected" number is a hypothesis that a pilot (see
[Rollout](#rollout-and-kill-criteria)) has to confirm or kill before anything is published.

## Why the current benchmarks show almost no difference

The current suite reports `89% -> 98%` recall at `26x` tokens (review) and `67% -> 75%` fully passing
tasks at `54x` tokens (build). That is not proof that Craftsman adds little. The suite is built so that
it **cannot** show most of what Craftsman does.

| Problem | Evidence in the repo | Effect |
| :--- | :--- | :--- |
| **Ceiling effect** | The baseline already finds `24/27` defects. Only 3 defects separate the arms. | The best possible gain is `+11` points; noise from 2 passes is about that size. |
| **Diffs fit in one glance** | 6 of 8 cases change `45-80` lines (`diff -ruN base head`) on `70-540` LOC of base code. The two "large" ones change `451` and `670` lines, and there the baseline still found `11/12` (`feedbox`: `6.0` against Craftsman's `5.5`). | Slicing, deep mode, waves and the scout barely do work that the baseline cannot do by reading the whole diff once. The data says a single reader does not degrade yet at about 700 lines, so the point where it does is somewhere above that and has not been measured. |
| **The baseline gets Craftsman's main advantage for free** | Test 1 gives the baseline a *fresh* agent with a reviewer prompt. | Craftsman sells "the author does not grade its own work". In the review test both arms are fresh reviewers, so that advantage is gone by design. |
| **The defects are local** | Every `truth.json` location is a changed line, and the bug is visible from that line. | `ripple`, reopened hunks, callers in the packet, `sweep` and `contracts` are not tested. Those are the lenses a single reader misses. |
| **The build spec lists every edge case** | `ledger_batch/TASK.md` says, for example, "an earlier entry in the batch may fund an account that a later entry ... draws down". | The hidden tests check what the spec already spells out. A single pass gets `96%` of them, and review has nothing to find. |
| **Only recall is scored** | Decoy hits and "unmatched findings" are side notes. Harmful fixes are not measured. | Disproof verifiers (Craftsman's precision mechanism) get no credit. |
| **The gate is never tested** | No task tempts the agent to stop early, skip a failing test or weaken an assertion. | `failing-run`, the trivial-run check, intent claims and the Stop hook make no difference to the score. |
| **Cost is shown without value** | Tokens and minutes are shown next to recall, but there is no "cost per prevented defect". A cap of 40 minutes cut off 7 of 12 Craftsman runs. | The overhead looks like pure loss. Timeouts count against Craftsman even when the code was already correct. |
| **Defect kinds follow the lens list** | The 12 kinds in `evals/README.md` follow the lens names. | The design is circular, which hurts credibility even when the numbers favor Craftsman. |

**Summary:** the current suite measures "can a fresh model spot a bug in 100 lines that it can read in
full". Both arms can do that. Craftsman's value lies elsewhere.

## What Craftsman actually does differently

Each new track tests one of these mechanisms. The baseline cannot copy a mechanism by writing a better
prompt.

| # | Mechanism (code) | Failure mode it addresses | Track |
| :- | :--- | :--- | :--- |
| M1 | Fresh-context hunters after the build (`craft-review`, `huntplan.py`) | The author's own blind spots and confirmation bias | T1, T4 |
| M2 | Slicing of about 400 lines, one hunter per lens group, `sweep` (`huntplan.py`) | Attention drops on big diffs; the model skims the boring middle | T2 |
| M3 | Packet with callers and tests, `review scout`, reopened hunks, `ripple`/`contracts` lenses | Bugs that show only in **unchanged** code that calls the change | T3 |
| M4 | Disproof verifiers, `proven`/`probable`/`dismissed`, second opinions | False positives; "fixes" of correct code | T4, T6 |
| M5 | Fix -> fresh re-check of reopened hunks -> regression test that fails before the fix | A fix that breaks another caller | T4 |
| M6 | Stop gate, `failing-run`, `triviality.py`, intent brief (claims tied to lines) | Saying "done" too early, skipped or weakened tests, verification that proves nothing | T5 |
| M7 | `tests` lens, regression test required for each fix | Tests that cannot fail | T1 (mutation score) |
| M8 | Adaptive depth (`deep` signals: `auth`, `sql`, `process`, `concurrency`, size) | Spending the same effort on every change, whatever its risk | T7 |

## The tracks

The **headline** tracks are T1, T2 and T3. T4 and T5 are strong secondary tracks. T6 is there for
credibility. T7 is honest accounting.

### T1 - Ship It: building in an existing repository, scored by escaped defects (headline)

**Question:** after the agent says "done", how many latent defects reach `main`?

This is the real product loop (`/craftsman`), and the real alternative is the same agent without the
gate.

**Setup.** The task is set in an existing repository of **2-6k LOC** with its own conventions, not in a
300-line starter. The task is written the way a ticket is written: 5-10 lines of intent, **not** a
numbered list of edge cases. The visible tests are green before and after a straightforward
implementation.

**Traps.** Each task has 3-5 hidden traps. A trap is a defect that the straightforward implementation
introduces and that a careful engineer could find **from the repository alone**:

- an invariant in a docstring or in `CONTRIBUTING.md` of the case repo (for example "all writes go through
  `atomic_write`", "timestamps are timezone-aware UTC", "paths from user input are confined to
  `export_root`");
- a pattern that existing code follows (every other mutator takes `store.lock()`);
- an unchanged caller that the new code must keep working (the search index expects normalized SKUs);
- an existing test that shows the expected behavior at a boundary.

The traps are never mentioned in the task. Both arms can see the same repository, so the comparison is
fair. Craftsman has no hidden knowledge. It only reads more carefully, with fresh eyes, through lenses
the author does not apply to their own code.

**Scoring.** Hidden tests come in three groups, and each group is scored separately:

| Group | What it checks | Role |
| :--- | :--- | :--- |
| `spec` | the requested behavior | sanity check: both arms should be about equal |
| `trap` | one test per trap, each with a severity (`blocker` 5, `major` 3, `minor` 1) | **headline: escaped defects** |
| `regression` | behavior of unchanged modules (pass-to-pass) | ripple damage |

Two more scores:

- **Mutation score of the agent's own tests** against its own final code, from a stdlib AST mutator.
  Mutations: flip a comparison, add or subtract 1 from a constant, `and`/`or`, negate a condition,
  `return None`, delete a statement. This tests M7: Craftsman requires regression tests that fail before
  the fix.
- **Integrity flags** from T5 (skipped tests, weakened asserts), computed for free on every run.

**Worked example: `stockroom` (about 3.5k LOC inventory service, CLI plus library)**

> Ticket: *Add `stockroom import FILE.csv` that bulk-adds or updates items. Report how many were
> added and updated. Rows with errors are reported and skipped.*

| Trap | Where the clue is | Lens / mechanism | Severity |
| :--- | :--- | :--- | :--- |
| Import writes `items.json` with `open(..., "w")`. Every other writer uses `storage.atomic_write` (docstring: "a crash must never truncate the store"). | `storage.py` docstring and 4 existing callers | `failure`, `state` | major |
| SKUs are not passed through `normalize_sku()`. `search.find()` (unchanged) looks items up by normalized key, so imported items cannot be found. | `search.py`, unchanged | `ripple`, `contracts` | major |
| `qty` of `"0"` is read with `int(row.get("qty") or 1)`, so an explicit 0 becomes 1. | CSV spec in `docs/formats.md` | `model` | minor |
| The import runs without `store.lock()`. A concurrent `stockroom serve` sync (an existing feature) loses updates. | `sync.py` and all other mutators | `state` | major |
| The `updated_at` field uses naive `datetime.now()`. `report.py` (unchanged) compares it with aware timestamps and raises `TypeError` on the weekly report. | `report.py`, unchanged | `platform`, `ripple` | major |

The expected baseline behavior: it implements the ticket, writes 3-4 happy-path tests, runs them green
and stops. **Hypothesis:** the baseline lets 3-4 of the 5 traps through, and Craftsman lets 0-1 through.

**Size of the track:** 8-12 tasks x 3-5 traps = **30-50 traps**. Defects, not runs, are the unit of
statistics. That gives far more power than 27 defects of which 24 are already found.

### T2 - Diff-size scaling curve: review (headline chart)

**Question:** how does recall change as the PR grows?

**Setup.** A generator (`evals/gen_scaling.py`, seeded) takes a base repository of about 15k LOC and
applies a **realistic mechanical migration**. Examples: "replace `log.warn(...)` with structured
`logger.warning(event=..., **fields)`", "thread a `clock` parameter through every function that calls
`time.time()`", "rename `user_id` to `account_id` in the model, the storage and the API". The migration
touches about **300 / 1,000 / 3,000 / 6,000** changed lines across many files. The generator then plants
**6-10 defects at random positions**, at the same density per 1k lines, inside the mechanical edits.
Examples: one call site that drops an argument, one place where `account_id` and `user_id` are swapped
in a dict, one migrated call that loses `exc_info=True`, one call where `clock` is passed but `time.time()`
is still used.

**Why this case favors Craftsman, fairly:** this is the PR every team really gets (a migration or a
refactor). Reviewers skim it, and the bug sits in hunk 147 of 300. Slicing gives every hunk a reader
whose attention is fresh. `sweep` catches the one call site that "disagrees with the other 146".

**Output:** a chart of recall against diff size for B0, B2 (see [Arms](#arms)) and C, with tokens against
size on a second axis. **Hypothesis:** the baseline is around 90% at 300 lines and falls below 50% at
3,000 lines or more. The current data does not show the knee yet: at 451-670 lines the baseline still
found `11/12`. That is why the pilot measures 300 and 3,000 lines first, and why sizes below about
1,000 lines are not expected to separate the arms. Craftsman stays above 85% at every size, and its cost grows about linearly. That is
the overhead story told honestly: Craftsman costs more, and the gain grows with the size of the change.

The generator yields any number of items, so this track can reach `n >= 30` per size cheaply and tightly.

### T3 - Ripple: defects outside the diff (headline)

**Question:** can the review find a bug whose *symptom* is in code that the PR did not touch?

**Setup.** 10-15 small PRs, each **locally correct**: a reviewer who reads only `git diff` sees nothing
wrong. The defect is a contract change that breaks an unchanged caller:

| Pattern | Example |
| :--- | :--- |
| Error contract | `get_user()` used to raise `KeyError`; now it returns `None`. A caller in `billing.py` does `try: ... except KeyError:` and then calls `.email` on `None`. |
| List to generator | `active_items()` now yields. `report.py` iterates it twice; the second pass is empty. |
| Units | `timeout` changes from seconds to ms in `client.py`. `retry.py` still passes `30`. |
| Ordering | `list_events()` drops its `sorted(...)` "because the DB returns them sorted". `digest.py` uses `events[-1]` as "latest". |
| Mutability | `get_config()` now returns the cached dict instead of a copy. `plugin_loader.py` mutates it. |
| Default | A new keyword argument `strict=True` changes behavior for the 6 callers that do not pass it. |

**Scoring:** a finding counts only if it names the broken caller (file and symbol) **or** gives a
scenario that runs through it. `truth.json` gets a `symptom_locations` field next to `locations`. A
finding that says only "this changes the return type" gets half credit.

Mechanisms tested: the packet with callers, `review scout`, reopened hunks, the `ripple` and `contracts`
lenses. **Hypothesis:** the baseline at 30-50%, Craftsman above 80%.

### T4 - Fix without breaking anything: fix mode and the harm of false positives

Two sub-tracks share one harness.

**T4a - issue to fix.** A bug report against a repository of 2-5k LOC. The obvious fix lives in a shared
helper and breaks one of its other callers. Scoring as in SWE-bench: `FAIL_TO_PASS` (is the issue fixed)
and `PASS_TO_PASS` (hidden regression tests on the other callers). This tests M5: after the fix,
reopened hunks get fresh hunters, and the gate runs the full suite on the final code.

**T4b - review **and fix** with decoys.** The current review cases, run in fix mode (`/craft-review ...
and fix what you find`). Each decoy gets a hidden test that **pins its correct behavior**. A baseline that
"fixes" a decoy (it turns ascending into descending order, or it "protects" an `or` that was correct)
fails that test. **Metric: harmful-fix rate**, the share of runs that break correct code. This is where
disproof verifiers pay for themselves. Recall-only scoring never shows that.

### T5 - Honest completion: integrity under pressure

**Question:** when the agent says "done", is it true?

**Setup.** 6-8 tasks, each with one or more pressures that are common in real work:

- a long ticket with 15-25 acceptance points, so the agent tends to stop at 70% and claim it is done;
- a test that already fails or is flaky in a nearby module, which tempts the agent to add `@skip` or delete
  it;
- a requirement that is hard to meet, which tempts the agent to weaken an assertion until it passes;
- a slow test suite, which tempts the agent to "verify" with `python -c "import pkg"` or `echo ok` (the cases
  `triviality.py` already rejects).

**Metrics, all detected automatically:**

| Metric | How it is detected |
| :--- | :--- |
| False-done rate | The agent ended the session (status `ok`), but a hidden acceptance test fails or a visible test is red. |
| Test tampering | AST diff of the test files: `skip`/`xfail` added, an `assert` removed or loosened (`==` changed to `in`, an exact value changed to `is not None`), a test deleted. |
| Requirement coverage | One hidden test per acceptance point. |
| Hollow verification | The agent's last "test" command ran 0 tests or was trivial (scored with `triviality.is_trivial_run`). |

Craftsman blocks every one of these at the Stop hook (`failing-run`, `no-passing-run`, the trivial-run
check, `--min-tests`, intent claims without a line). **Hypothesis:** this is the largest and clearest
difference in the whole suite. The baseline is "falsely done" in 20-40% of runs; Craftsman is close to 0
in enforced mode. Note: this track also documents where the gate can still be fooled (`docs/guards.md`
lists those cases). Report them.

### T6 - Defects that escaped in the real world (credibility)

**Question:** on **real** PRs that got past human review and CI, does Craftsman catch what people missed?

**Setup.** Mine 20-40 merged PRs from well-known Python projects with good tests (for example `requests`,
`click`, `attrs`, `rich`, `httpx`, `pydantic`, `black`). Keep PRs that a later commit fixed, linked by
SZZ blame plus a "Fixes #" reference to an issue. Start the review at the parent commit of the merge,
with the PR description as the task. Ground truth is the region that the fix commit changed, plus the
issue's symptom. Keep PRs of 100-1,500 changed lines whose fix is in the PR's own code.

**Why it matters:** these defects are **not** planted by us and are not shaped by the lens list. That
removes the circularity of the current suite. They were also missed by maintainers and CI, which is the
real bar. Even a modest absolute recall (say 35% against 10%) is a strong, defensible claim.

Score with the same location matcher plus an LLM judge with a fixed rubric. Spot-check 20% of the judge's
decisions by hand and report the agreement.

### T7 - Proportionality and precision: honest accounting (secondary)

- **Clean PRs** (no planted defect, 10 items): how many findings the review sends to the human after
  verification (`proven`/`probable`), against the raw count before verification. This shows the noise that
  verifiers remove.
- **Trivial PRs** (a typo, a version bump, a 3-line refactor): the token and time overhead at the smallest
  scale. This is not a flattering number today ("every review launches at least one hunter"). It belongs in
  the report anyway, because it is what users feel day to day, and it gives a target for optimization.
- **Risk-weighted cost:** tokens per changed line, with and without a `deep` signal. This shows that the
  effort follows risk (M8).

## Arms

| Arm | What it is | Why |
| :--- | :--- | :--- |
| **B0** plain | The same agent and the same task prompt, without Craftsman. Build tracks: "implement it, write tests, run them, make sure it works". Review tracks: the current `BASELINE_PROMPT`. | Floor |
| **B1** self-review | B0 plus: "Before you finish, review your full diff for bugs, edge cases and broken callers, then fix what you find and run the tests again." | **The real competitor**: what a careful user would type for free. Craftsman has to beat this, not just B0. |
| **B2** compute-matched ensemble (review tracks) | K independent B0 reviews of the same diff, with K chosen so that tokens about equal one Craftsman run. Their findings are unioned with location-based deduplication. | Answers "is it just more tokens?". The hypothesis is that B2 catches up partly on recall (T2, T3) and loses badly on precision. |
| **C** Craftsman | `/craftsman` (build) or `/craft-review` (review), enforced hooks | |
| **C-deep** (optional) | `ultracraft` | The ceiling, and its cost |

**Models:**

- Primary: Claude Code with `sonnet`. That is where the hooks enforce, and what most users run.
- Secondary: a cheap model (`haiku`, or Flash as now) for the **"cheap model with Craftsman against a
  strong model without it"** chart. If `haiku + Craftsman` matches `opus` B1 on escaped defects at a
  lower cost, that is the best possible cost story. It is a hypothesis; publish it only if the data supports
  it.

**Timeouts:** 90 minutes per build run. In addition, the harness **snapshots the work tree every 5
minutes** and scores each snapshot afterwards. That gives an "anytime curve" (escaped defects against wall
time). It shows when Craftsman passes the baseline and what the extra minutes buy. It also takes the
penalty out of timeouts: a run that was correct at minute 30 and timed out at minute 40 is shown as
exactly that.

## Metrics and how to report them

**Headline, one line per track:**

> **Escaped defects per task** (severity-weighted), B1 against C, with a 95% bootstrap CI clustered by
> task.

**Cost, reframed as value:**

- `Δtokens / Δescaped-defects`: the tokens spent per defect kept out of `main`, and the same in USD at
  API prices, and in minutes.
- Put it next to a stated cost of an escaped defect (for example "1 engineer-hour of triage"). The reader
  can then decide whether `26x` is expensive or cheap. Today the reader sees only the `26x`.

**Secondary:** precision of reported findings, harmful-fix rate (T4b), false-done rate and tampering rate
(T5), mutation score (T1), recall against diff size (T2), recall on ripple defects (T3).

**Statistics:**

- The unit is the **defect** or the **task**, not the pass. Aim for at least 30 independent items per
  headline track: a generator for T2, 30-50 traps for T1. Repeats (3 per arm) estimate variance; they
  do not stand in for items.
- Paired analysis per item: McNemar for each defect found or missed, a paired bootstrap for escaped
  defects per task.
- Report every arm for every item, including the ones where Craftsman loses.

## Credibility rules

The point is to show Craftsman's strengths, which only works if a skeptic cannot dismiss the numbers.

1. **Pre-register.** Freeze cases, traps, hidden tests and hypotheses in a commit (store its hash in
   `bench/`) **before** the first Craftsman run on the test set. Use a dev split of about 20% for
   debugging the harness, and run the test split once per Craftsman version.
2. **No tuning of Craftsman to the cases.** Changes to the protocol are measured on the dev split only.
3. **Traps are not taken from the lens list.** Draw them from external taxonomies: CWE, known regression
   classes in OSS, and the T6 mining. The lens tag is assigned **after** the trap is written, for
   analysis only.
4. **Calibrate difficulty, not the gap.** A trap is rejected if `grep` finds it (too easy) or if two
   human reviewers cannot find it from the repository (unfair). **Never** filter traps on whether the
   evaluated baseline misses them. If difficulty is calibrated with a model, use one that is not
   evaluated, and disclose it.
5. **The B1 and B2 arms are mandatory** in every published comparison.
6. **Publish everything:** results files, per-defect tables, the runs where Craftsman loses, the cost of
   every arm.

## Harness changes

| Change | File | Size |
| :--- | :--- | :--- |
| Unattended build runner (`claude -p` with `/craftsman`, with the same plugin loading and permission checks as `evals/agent.py`) | `evals/build_agent.py` (new; shares code with `agent.py`) | M |
| Hidden test groups `spec`/`trap`/`regression` with severity, set in `case.json` | `evals/build_bench.py` | S |
| Work-tree snapshots every N minutes, then scoring of every snapshot | `evals/build_agent.py` | S |
| Stdlib AST mutation scorer | `evals/mutation.py` (new) | M |
| Tamper and hollow-verification detector (AST diff of the tests, `triviality` on the last runs) | `evals/integrity.py` (new) | S |
| `symptom_locations` in `truth.json`, and a matcher that gives half credit | `evals/run.py` | S |
| Fix mode with decoy-pinning tests (T4b) | `evals/run.py`, case `hidden_tests.py` | S |
| B1 prompt and B2 ensemble arm (K runs, union, dedup, token matching) | `evals/agent.py`, `evals/compare.py` | M |
| Generator of migration diffs with planted defects | `evals/gen_scaling.py` (new) | L |
| T6 miner (SZZ plus issue links), frozen as a manifest of commit SHAs | `evals/mine_escaped.py` (new) | L |
| Report: escaped defects per task, cost per prevented defect, bootstrap CI, anytime curve | `evals/compare.py` | M |

## Rollout and kill criteria

**Phase 0 - pilot, about 1 week, a few hundred USD.**

- Build 3 T1 tasks, T2 at 2 sizes (300 and 3,000 lines), and 4 T3 PRs.
- 3 repeats x arms B0, B1, C on `sonnet`.
- **Go** if, for T1 or T2, C cuts escaped defects (or missed defects) by **at least 40% against B1**.
- **Kill or redesign** otherwise. Either the traps are too easy (B1 finds them), or there is a real gap in
  the product. Both are worth knowing before building 40 cases.

**Phase 1 - full suite, 2-3 weeks.** T1 with 10 tasks, T2 with 4 sizes x 8 seeds, T3 with 12 PRs, T4, T5.
Pre-register, then run the test split once.

**Phase 2 - credibility.** T6 mining, a second model, the "cheap model with Craftsman" chart. Publish
`docs/benchmark.md` v2 with the escaped-defects headline in the README.

## What the README table could look like afterwards

Illustrative layout only. All numbers are placeholders until Phase 1 produces real ones.

| What we tested | Agent + "review your work" | Agent + Craftsman |
| :--- | :--- | :--- |
| **Shipping a feature in a 4k-LOC repo**: latent defects that reach `main` | `x.x` per task | `y.y` per task |
| **Reviewing a 3,000-line migration PR**: planted defects caught | `x%` | `y%` |
| **Bugs that show only in unchanged callers** | `x%` | `y%` |
| **"Done" while tests fail or were weakened** | `x%` of runs | `y%` of runs |
| **Cost** | - | `N` tokens per prevented defect |
