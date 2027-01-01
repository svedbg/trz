# Working in this repository

This repo ships one thing: `skills/trz-expert`, a Claude Code skill that audits
Bulgarian payroll documents. Everything under `test/` exists to keep it honest.
`CONTRIBUTING.md` is the full guide — this file is the part that is easy to get
wrong without noticing.

## The rules that are not negotiable

**No rate from memory. Ever.** Not a minimum wage, not a contribution percentage,
not a threshold — not in the skill, not in the tests, not in an answer to the user.
Every figure comes from `skills/trz-expert/references/stavki.md` with a source, a
status and a date. If a figure is missing, ask; do not reconstruct it, and do not
convert one from another year.

**The reference file leads; the test model follows.** `test/trz_model.py` keeps its
own copy of the rates because Python cannot compute without them. When the two
disagree, `stavki.md` is right and the model is wrong — never the reverse.
`test/rates_test.py` enforces this and is the only test that reads the rates.

**No real payroll data, anywhere.** Payrolls are personal data under the GDPR and
sick-leave records are health data. Every fixture is invented and derived from a
seed. Need a realistic case? `python test/generate_wide.py --seed 12345`.

**A finding needs a basis.** Statutory reference for groups A–J; for group K say
plainly that it rests on arithmetic. Do not invent an article to fill the field.

**Two sides that check each other must not compute the same way.** `trz_model.py`
(the fixture generator) and `scripts/rates.py` (the auditor's own rate reader) get
their numbers by two different paths on purpose — one a hardcoded copy
`rates_test.py` cross-checks, the other extracted fresh from the reference text at
call time — so a mistake in one is not invisible to the other. This was learned the
hard way, not assumed: `sick_daily_base()` was once called by both the generator and
`structural_test.py`'s checker, so a wrong formula in it agreed with itself and
passed every payroll suite at 60 seeds (`test/scenarios.md`, the "не по-малко от"
incident). This is not a rule against all shared code — `scripts/audit.py`'s
composition-solving method is ported verbatim from `test/structural_test.py` on
purpose, because that algorithm is the thing both sides already agree should behave
identically, and `audit_test.py` cross-checks the port against the original directly
rather than trusting a copy to have survived intact. The line: never let two things
meant to catch each other's mistakes get their numbers from one formula; sharing an
algorithm both sides already agree is correct, and proving the copy is faithful, is a
different thing. Do not "simplify" this duplication away.

**Fail closed.** An ambiguous rate (`for_period()` on two disagreeing rows), an
unmapped column, an unconfirmed reference status, a legal reading with more than one
defensible answer, a test that only counts findings instead of pinning their
figures — every one of these refuses or downgrades rather than resolves the
ambiguity for you. If a change makes one of these "smarter" by picking an answer
silently, that is the wrong direction for this project.

## Commands

```sh
python test/rates_test.py     # rates vs. the reference file. No dependencies. Run on any skill edit.
python test/skill_test.py     # packaging: frontmatter, references, manifests, licences, dates
python test/checks_test.py    # suite 1: static payroll against the key in expected_findings.md
python test/eval_skill.py --selftest      # free: checks the refusal grading itself
python test/preflight_test.py # scripts/preflight.py: clean is silent, each shape defect found once
python test/k_checker_test.py # scripts/k_checker.py: K5/K6 vs. generate_wide.py's manifest, 60 seeds by default
python test/audit_test.py     # scripts/audit.py: I1/B4/F5 vs. the manifest, B1/I5/B5 vs. hand-built and suite-1 fixtures
python test/komplekt_test.py  # suite 5: ведомост -> обр. 1 -> обр. 6 -> внесено -> счетоводство, one link at a time
python test/lifecycle_test.py # suite 6: five months of the same people, one timeline break at a time
python test/run_tests.py      # all five, 50 seeds
python test/run_tests.py --seeds 300      # what CI runs
```

**Never run `test/eval_skill.py` unprompted.** It starts real Claude sessions and
costs about USD 5 per seed on Claude Fable 5.1 (the default), about USD 2 on Claude
Sonnet 5 (`--model claude-sonnet-5`) — see `test/scenarios.md` for the comparison.
It is the only test that exercises the *guidance* in
`SKILL.md` rather than the rules, so mention it when that guidance changes — and let
the user decide. Free modes: `--dry` shows what would be sent, `--selftest` proves the
grader discriminates, `--covering "id,id"` picks the cheapest seeds that inject the
scenarios you want measured. `--komplekt` sends a whole month's document set — ведомост,
договори, обр. 1, обр. 6, платежен файл — and is the only mode that exercises I9, I10 and
the cross-document half of A9; its keyword universe has never been calibrated against a
paid transcript, so triage every miss before believing it.
`--pair` runs the two-month fixture (the чл. 177/чл. 18
material no single sheet can hold); `--lifecycle` runs the five-month timeline fixture
(I11 - a raise with no annex, pay after termination, and the rest), graded by person
and month rather than by row (see CLAUDE.md's "Suite 6 is wired into the live-model
eval" note), and its keyword universe is equally uncalibrated against a paid
transcript; `--seeds-list "6,7,32"` runs exactly those seeds.
More than 10 seeds in one run is refused without `--allow-expensive`. Every graded seed
is saved to `/tmp/trz-eval/results/`; `--regrade` re-scores those files against the
current keywords for free, and a seed directory that holds a paid transcript is not
rebuilt without `--overwrite`.

Suites pass only when every injected defect is found and **nothing else is raised**.
A false positive fails exactly like a miss.

## Things that break quietly

- **Three manifests and a mirror.** `version` lives in
  `skills/trz-expert/.claude-plugin/plugin.json` (Claude Code),
  `skills/trz-expert/plugin.json` (Agent Plugins 1.0 — GitHub Copilot and the
  awesome-copilot gate) and `.claude-plugin/marketplace.json`, and all three must
  match. `.github/plugin/marketplace.json` is a byte-identical copy of the marketplace
  for VS Code and Copilot CLI, which look there first. The Agent Plugins manifest has a
  closed field set — no `metadata`, no `userConfig`, ASCII kebab-case keywords only.
  Both plugin manifests sit *inside* the skill directory on purpose: installing copies
  the source directory whole and honours no ignore file, so a `source` of `.` would
  ship `test/`, the fixtures and any local `.venv` to deliver one SKILL.md.
  `skill_test.py` fails if `source` stops being `./skills/trz-expert`, if the versions
  drift, or if the mirror does.
- **Two READMEs.** `README.md` and `README.bg.md` are the same document. A change to
  one that skips the other is a defect; the figures in them must agree.
- **The verification date is in the source plus seven copies** (stavki.md is the
  source; SKILL.md/plugin.json `metadata.rates_verified`, a badge plus a sentence in
  each README, and `.github/social-preview.html` are the copies). `skill_test.py`
  checks all of them — let it, rather than updating by hand and hoping.
  `compatibility` used to carry an eighth, prose copy; trimmed (2.19.3) because the
  field is meant to state environment requirements, and the date was already
  machine-readable in `metadata` — do not put it back there.
- **`stavki.md` is an index too, since 2.14.4** — statuses, the per-section
  verification-date table (now with a file column) and the changelog, plus a one-line
  "Ставки по теми" bullet per topic. The rate tables themselves are in
  `references/stavki/<topic>.md`. `test/rates_test.py`'s `TEXT`, `skills/trz-expert/scripts/preflight.py`'s
  `regime_boundaries()` and `test/findings.py`'s citation grounding all read the index
  plus every topic file concatenated, not the index alone - a rate or a citation moving
  into a topic file must not go blind to any of the three. `skill_test.py` pins the
  exact set of files under `references/stavki/` against the index's own linking bullets,
  the same way it does for `references/proverki/`.
- **The suite-1 fixture is generated.** If `test/generate_narrow.py` changes, rerun it
  to rebuild `test/vedomost_05_2026.xlsx` — `checks_test.py` rebuilds the fixture and
  fails on a stale file — and keep the machine-readable key in
  `test/expected_findings.md` in step: `checks_test.py` parses that table and asserts
  row, check, severity, stated and due to the cent.
- **Adding a check or a scenario** has a checklist in `CONTRIBUTING.md`. Prove a new
  check has teeth: break something on purpose, confirm the suite goes red, revert.
- **`proverki.md` is an index, not the checklist.** Since 2.14.4 it carries only every
  check's title, grouped A–K; the full text — basis, arithmetic, example — is in
  `references/proverki/<letter>.md`, loaded only for groups SKILL.md's step 3a leaves
  open. `skill_test.py`'s bullet-count regex still runs against the index (the title
  lines it needs are still there, just trimmed), but the set of files under
  `references/proverki/` is pinned separately, against the letters the index's check ids
  actually use — a stale or missing group file fails on its own, not just as a broken
  link. `test/findings.py`'s citation grounding reads every file under
  `references/proverki/` too, not only the index, since a citation can now live in either
  one. Edit the group file's content; keep the index's title line in step only if the
  title itself changed.
- **`skills/trz-expert/scripts/` ships with the plugin, since 2.16.0.** It used to be
  `tools/` at the repo root, outside `skills/trz-expert`, because installing a plugin
  copies the skill directory whole and `SKILL.md` once promised prose only. That promise
  cost every installed user the two scripts entirely — they could only ever be reached
  from a cloned checkout, never from `/plugin install`. `scripts/preflight.py` checks
  whether a real payroll workbook can be audited at all — header row, formulas, period,
  missing columns, and the two values no file carries (КИД and ТЗПБ). It never writes to
  the workbook — the file is evidence — and never guesses a period, because guessing the
  period picks the thresholds. Its column vocabulary is pinned against `trz_model.COLUMNS`
  by `preflight_test.py`. Two shapes added 2026-09 close a real gap between the 15
  `generate_shapes.py` scenarios already covered and a document-ingestion review that
  found it: `data_range()` used to stop at the FIRST row matching a totals label, so a
  department subtotal earlier in the block silently truncated every real employee row
  after it out of the audited range with no signal at all - now blocking
  (`MULTIPLE_TOTALS_CANDIDATES`, S16), on the same "ambiguous → refuse, never guess"
  principle as everywhere else here. A wholly blank row inside the data block (a spacer,
  or an inserted employee never filled in) was invisible to every formula/cached-value
  counter, since there is nothing in an empty row for either to count - now reported
  (`BLANK_DATA_ROW`, S17). Two other reviewed gaps turned out not to be gaps: multiple
  header rows already score by concept match rather than assume row 1, and Excel-serial
  vs. text dates are moot since `sheet_period()` only reads string cells.
  `scripts/k_checker.py` sits beside it, same reasoning, and
  computes only K5 (a hand-typed total) and K6 (rounding) from a real workbook — the two
  group-K checks that ask nothing about any column but the one being checked. It walks
  every header on the sheet, not only `preflight.py`'s known concepts: limiting it to
  those once meant 0 of 28 injected K5 defects were found, because a real file's benefit
  and deduction columns are not all in that closed vocabulary. `test/k_checker_test.py`
  checks it against `generate_wide.py`'s manifest, not only a hand-built fixture, for
  exactly that reason. Moving the directory took `sys.path` edits in both test files,
  `preflight.py`'s own `SKILL_DIR`-relative path to `stavki.md`, and the pre-commit
  hook's trigger regex - a change under `scripts/` that stops matching that regex would
  go untested locally again, the exact failure mode the move was meant to close.
- **`audit.py`'s per-sheet work is the class `Sheet`**: `run()` calls the first pass (one row by
  itself) and then the composition, and what both need is read once in `__init__`. Findings that
  the second pass corrects are kept by index (`at_cap_b4`) and withdrawn by `None`, never deleted:
  a deletion would move the indexes of the others.
- **`scripts/audit.py` (2.18.0, extended 2.19.0 and 2.19.5) covers I1, I5 (narrow),
  I8, K2, B1, B4, B5, F5, and F1/F9/F10's insurable-income-side composition - not the
  rest of B/F/I/K.**
  Each is mechanical (a row's own numbers, or a rate read fresh from
  `references/stavki/` via `scripts/rates.py`, never typed into either file) and safe
  for a generic tool - B2/B3/B6 need a company-specific number `mapping.yaml` doesn't
  carry, F2/F3/F4 need a birth date or labour-category classification no payroll
  column carries, F6/F7/F9's remaining (taxable-base) piece needs the same
  composition method PLUS every placement of the чл. 19, ал. 2 relief enumerated
  against it - a future increment, not attempted yet because
  `test/structural_test.py` needed several seed-specific bug fixes to get that
  combination right even against the synthetic model - F8 needs the annual
  reconciliation one workbook can't hold, and K1/K3/K4/K7/K8 are `k_checker.py`'s
  same closed-vocabulary risk.
  Building it against `generate_wide.py` at scale (not just a hand-built fixture)
  found a real, pre-existing `preflight.py` vocabulary bug before it ever shipped:
  "НЕТО преди удръжки"/"НЕТО за изплащане" and "Вноски работодател ДОО+ТЗПБ"/"Вноски
  работодател общо" both collapsed into one concept each, raising the blocking
  `DUPLICATE_CONCEPT` signal on every realistic fixture and stopping every check cold -
  split now, the same way "Клас %"/"Клас сума" already were. B1/B5 have now gone
  through three rounds of false positives from partial attendance, all the same root
  cause - this script has no public-holiday calendar, so "full time for the whole
  month" has to be read off the sheet itself. Part-time hours came first (the suite-1
  fixture's own Стефка Ангелова caught it), then a partial month from leave/sick days.
  The third round is the one worth remembering: "the highest **отработени дни** on the
  sheet" is only the month's norm if somebody had no leave and no sick day at all, and
  on eleven of `generate_wide.py`'s 3000 seeds nobody did - the sheet's own maximum was
  itself short of the norm and every row sitting on it was compared against the full
  МРЗ with its pay legitimately prorated below it. The norm is now the largest
  **отработени + отпуск + болничен + майчинство** any row declares, which is right as
  soon as ONE row was employed all month, and a fractional value (K2's own signal that
  an amount was typed into a day column) adds nothing to that sum. A sum is never below
  its own first term, so the estimate can only silence a comparison, never open one.
  Both halves are pinned by a shape in `audit_test.py` part 3
  (`s_b1_norm_only_visible_in_the_day_sum`, `s_k2_amount_does_not_inflate_the_norm`);
  the day columns in that hand-built fixture exist for no other reason. Note that this
  class of bug is invisible to the 300-seed CI push job and only ever showed up in the
  Monday `deep-suites` run, which had been red since 2026-09-07 before anyone looked.
  The insurable-composition pass (ported from `test/structural_test.py`'s "solve the
  composition" method) is gated on the sheet having zero unrecognised columns - a real
  company's mapping.yaml has to declare every administrative/breakdown column as
  `ignore` for it to run at all, same reasoning, and
  `F10_in_kind_asymmetry`/`F10_excess_asymmetry` are only
  half-covered (the taxable-base side of the same two ids is the deferred piece) -
  verified directly against `test/structural_test.py`'s own reference implementation,
  not only the manifest, because the two share ids with a check this file doesn't do.
- **The 2027 rules added five places where `audit.py`/`preflight.py` must not guess.**
  *Voucher tax in I1:* the final tax of чл. 38, ал. 16 ЗДДФЛ has no prescribed column
  position, so `sheet_voucher_layouts()` learns it (before the net subtotal, after it, or
  inside ДДФЛ) from the rows of the same sheet that already close; when no row proves a
  layout the finding carries both figures and `due=None`. Do not hardcode the layout the
  fixture happens to use - that raised I1 on every correct sheet of the other two.
  A net short of exactly nothing for a voucher tax the row states is not a wrong net
  either - the tax is due by the end of the NEXT month - so it carries no due figure where
  other rows withhold it, and goes to `voucher_tax_unwithheld` in the coverage where none
  does. The amount may be negative (a refund), so test it with `abs()`.
  A header that fits the tax and something beside it alike („Данък ваучери за сметка на
  работодателя“) is claimed by no concept: `may_be_voucher_tax()` marks it and
  `voucher_tax_column()` asks the nets of the same rows. So is a bare tax at a rate that is
  not the income tax's („ДДФЛ 7%“); the rate comes from `rates.py`, never from the pattern.
  „ДДФЛ 10%“ is the other way round: `may_be_income_tax()` is asked of the sheet, after
  every column is read, and only where none of them is the tax and one alone may be. As a
  spelling in `CONCEPTS` it would stop every file that prints it beside a plain „ДДФЛ“.
  A header that names both taxes („ДДФЛ 10% и ваучери 7%“) comes last: only where no other
  unread column speaks of a tax (`names_both_taxes()`, `names_another_tax()`), because beside
  one it is their total. `required_beside_unpaid_leave()` asks the same of the sheet for
  „Отработени дни (в т.ч. неплатен отпуск)“ and the other required concepts. Days that hold the
  unpaid leave do not say how long anybody worked, so B1/B5 are not compared on that sheet and
  `min_wage_gate` says so.
  A rate is never the tax: „% ДДФЛ“ taken for it put a wrong net on every row. `_rate_alone()`
  is the one place that tells „Ставка данък ваучери“ from „Данък ваучери (ставка от 7%)“, whose
  number leaves it to the nets.
  In `voucher_tax_column()` the nets vote, one row one vote. Two thirds make the column the
  tax; only a sheet that closes without it on EVERY row makes it something else. Anything
  between leaves it open and names the rows (`voucher_tax_open`): the tax may have been
  withheld from one person this month and be due from the others next month, and a majority
  that outvoted that person accused the one row that was right. So does a second column that
  some row closes with.
  **A header that is not clear stops the file or stays unread, and `mapping.yaml` answers it.
  Do not add a rule that reads one more way of writing a tax.** „Окончателен ДДФЛ“ is the final
  tax of чл. 38, as its name says. One round made it „either tax“, to spare a recalculated
  income tax a line in the coverage; the next found that change stopping correct files with
  „ДДФЛ 10%“ beside it and accusing every row of a file with „ДДФЛ авансово“.
  *The stale cap in B4:* `stale_cap_finding()` runs on recognised columns alone, with no
  zero-unknown-columns gate, because a copied December file is exactly the one nobody has
  mapped yet; the price is that below the new cap its due is "at least" until the
  composition pass runs, and `stale_cap_check` in the coverage says which of the two
  happened. It compares income that carries contributions, never the gross - чл. 224 pay sits
  outside - and its sentence is built from `due`, never beside it.
  **One rule decides which rows it may judge** (`row_income()`): the recognised accruals are
  БРУТО to the cent, with the чл. 224 pay in, with or without the benefits, and with at most two
  payments in columns nobody has named. Contributions, taxes, rates and counts prove no БРУТО
  (`NOT_PAY`): the 5% for the pension fund is one day's pay in a month of 20 working days, and
  the row's own „№“ beside a night pay once closed a БРУТО. That is all `NOT_PAY` decides:
  „Нощен труд 25%“ and „Труд в почивни дни“ are pay, and a column it matches is still counted
  wherever counting it can only leave the row to a person. The чл. 224 pay is never left out to
  make the accruals close: a leaver paid for as many days as the leave taken has the two in one
  amount.
  Such a row is reported or it is right, with one exception, `stale_cap_either`: where БРУТО
  closes with the declared income too, and amounts nobody has named, those amounts are named and
  a person decides. A month of notice paid after a month of leave is a right row with a wrong
  one's figures. The same payment on a row that is over the old cap either way withholds only the
  due figure (`leave_open`): the smallest income the amounts allow is given as „поне“.
  Where two readings disagree on a figure, say the least of them and never pick. Every other row
  at the old cap goes to `stale_cap_unsettled` - or to `stale_cap_unread`, with the columns that
  decide it - and a person works it out. **Do not add a rule that infers the income of a row
  that does not close**, however sure it looks; what settles one is `payments` in the mapping
  (below), which is a statement and no inference, and a row it covers goes by that. „Основна“ is the contract salary in some
  files; a deduction, a missing accrual and a payment in no column all move БРУТО the same
  way. Four rounds of review added such rules - from the days worked, from the tax and the
  net, from the other rows, from ignored columns - and each next round found correct rows
  accused and wrong ones passed over by the rules before it. The price is accepted: more rows
  are named, some of them plainly wrong to a reader (a БРУТО over the old cap by itself).
  `run_known_income()` in `audit_test.py` draws the true income first and writes the columns
  from it; when anything here changes, raise its `cases` to 3000 once. It fails on none of the
  first 3000 today and on 2 of the first 9000 (3243 and 5221): wrong rows given the new cap as
  the due figure for a little less, because the deduction for absence happens to make БРУТО
  close. Withholding the figure for every payment that could do this was measured: it
  removed 2 of 4 such figures and 66 of 1237 right ones. What the test does not draw it cannot
  see: three times it looked settled, and the same commit then failed once it drew leavers and
  the pension fund, a notice pay as large as the leave, and a whole month of leave.
  *What a column holds is settled by the figures, not by its name.* The second and
  the third review of these rules each found headers the word lists of the fix before had
  misread, in both directions, and 3000 seeds agreed both times because the generator
  writes one name per column. So the mapping wins, then an unmistakable name, then БРУТО or the net
  (`amounts_by_gross()`, `voucher_tax_column()`), and what none of them settles is left out
  and named in the coverage. Before adding a word to a pattern in `preflight.py` or
  `audit.py`, add the header to the lists in `preflight_test.py` and to `OTHER_NAMES` in
  `audit_test.py`, which reruns generated payrolls under other names and requires the same
  findings.
  *No cap, no composition:* a period without a maximum insurable income in `stavki.md`
  (2025 in leva, any year not yet added) skips the pass with its reason in the coverage.
  *Child relief headers:* `EXACT_ONLY` in `preflight.py` holds the two чл. 22в/22г concepts
  that only match in full: no script computes with them, so a guess could only claim a
  neighbour („Брой деца за облекчение“) and block a correct sheet with `DUPLICATE_CONCEPT`; „данък“ against „данък ваучери“ is told apart by `final_tax_concept()`.
- **Suite 2 and `audit_test.py` run once per year that has rates** (`REGIMES` in
  `run_tests.py`), so every count quoted in the READMEs and the social card is a sum over
  years. 2027 draws all twelve months; 2026 keeps June-November, because those seeds are
  what every paid eval transcript was graded against and a longer list would move them all
  (`months_for()` in `generate_wide.py`).
- **`scripts/finding.py` is the one place `audit.py` and `k_checker.py` build a
  finding.** Before it, the two scripts built findings as ad hoc dicts with different
  field names for the same idea, and neither carried a `basis` field at all - a real
  gap against the "a finding needs a basis" rule above. `make_finding()` refuses to
  build a finding whose id has no entry in its `BASIS` table and no basis passed
  explicitly, so the rule is enforced at construction, not left to whoever renders the
  report afterward. `test/findings.py` imports this table for the ids `audit.py`/
  `k_checker.py` raise instead of keeping a second, driftable copy - the same
  single-owner principle CLAUDE.md states for rates, applied to citations. `severity`
  defaults to `дефект` when the basis is arithmetic (otchet.md's own hard rule for
  group K and internal-contradiction findings) and stays `None` for a citation basis -
  `scripts/rates.py` deliberately does not read a stavki.md row's status, so which
  severity a statutory finding earns under otchet.md's status-caps-severity rule stays
  the model's to apply, unchanged from before this module existed. `confidence`
  defaults to `изчислено` on every finding either script raises - provenance, not a
  second severity; otchet.md's `Увереност` field asks the model to keep it when a
  script's finding is repeated in prose.
- **`test/eval_skill.py`'s `grade()` checks a live model's own `nachisleno`/`dalzhimo`
  against ground truth, for the wide fixture only.** `structural_test.py`'s checker
  already computes both figures for nearly every scenario it detects (`Findings.add()`'s
  two numeric arguments) - `_generate()` now also runs that checker against the fixture
  it just built and stores the result as `man["expected_amounts"]`, so grading a live
  session's own stated/due numbers needs no second, driftable copy of "the right
  answer" taught to every one of `generate_wide.py`'s 28 mutations. A mismatch is
  reported in `amount_mismatches`, never folded into the identified/located/missed
  score: inventing a tolerance that decides pass/fail would be exactly the kind of
  silent resolution CLAUDE.md's "fail closed" rule forbids. Pair and komplekt have no
  equivalent oracle yet - `expected_amounts` is absent there, and `_amount_mismatch()`
  is a no-op with nothing to compare against.
- **`scripts/audit.py`'s `check()` returns `(findings, coverage)`, not findings alone.**
  A finding says what is wrong; nothing said what was actually looked at, and a clean
  sheet reads identically to one the composition pass never ran on at all. Coverage is
  one dict per sheet: rows found, and - for the insurable-income composition pass
  specifically, the one check here gated on the whole sheet having zero unrecognised
  columns - whether it ran, why not when it didn't, and how many of its rows were
  evaluated versus skipped at the cap or with no accruals for work. `coverage_report()`
  renders it under its own "Обхват" heading; `otchet.md`'s new "Удостоверение за одита"
  asks the model's own report to state the same kind of thing for the checks it does in
  prose - counts, never a percentage, same reasoning as "Без процент на покритие"
  already gave the coverage table above it. Four call sites needed the tuple
  (`audit.py`'s own `main()`, three in `audit_test.py`); nothing else calls `check()`.
- **A real audit also writes `findings.json`, not only prose - `otchet.md`'s
  "Машинночетим отчет" section.** The same seven-plus-confidence fields the prose
  report already carries, one JSON object per finding, so the result can be read by a
  dashboard or compared month to month without re-parsing Bulgarian text. `id` is the
  check's catalogue number from `proverki.md` (`B1`, `C2`, `I1`…) for a finding the
  model wrote itself; a finding carried over from `scripts/audit.py`/`k_checker.py`
  keeps that script's own longer id unchanged, since it is already machine-readable.
  This is distinct from the `findings.json` `eval_skill.py`'s paid-eval prompts ask
  for - that one exists purely to grade a session against a synthetic fixture's
  manifest and is never seen by a real user; this one is a real audit's own
  deliverable, specified once in `otchet.md` rather than reinventing the shape.
- **Suite 6 may only compare a month with another month.** Every sheet in
  `test/generate_lifecycle.py` is internally correct on purpose — the arithmetic
  reconciles, the bases are right, each month would pass suites 1–4 alone. The only thing
  that disagrees is the sequence. A check in `lifecycle_test.py` that could be written
  inside one sheet belongs in another suite, and a break that stops corresponding to a
  bullet of I11 in `proverki/i.md` should be deleted rather than kept.
- **Suite 6 is wired into the live-model eval as `--lifecycle`, with its own grading
  pair.** A lifecycle finding is about a PERSON ACROSS MONTHS, not a spreadsheet row -
  the same row number is a different person in each of the five monthly sheets - so
  `grade()`'s row-number `location()` does not apply here. `location_lifecycle()`
  parses a person identifier (`СЛ-\d{3}`) and a month out of the model's own "kade"
  text instead, and `grade_lifecycle()` is `grade()`'s counterpart keyed by that
  instead of by row. Ground truth is `lifecycle_test.py`'s own `reconcile()` - the
  same "reuse the existing checker as the oracle" pattern the wide fixture's amount
  grading already established, not a second copy of where a break lands.
  `I11_salary_change_without_annex` is the one exception: `reconcile()`'s own `where`
  for it is a two-month transition (`"ИДЕНТ ПП->ММ"`), because that check compares a
  month against the one before it - `prepare_lifecycle()` rewrites it to the later
  month alone before grading, since a live model has no reason to report a range.
  `LIFECYCLE_KEYWORDS` (`test/eval_scenarios.py`) has never been calibrated against a
  paid transcript, the same limitation `KOMPLEKT_KEYWORDS` already states for itself -
  `lifecycle_test.py`'s own embedded check proves only that each entry matches the
  sentence `reconcile()` itself would write.
- **The комплект chain is built forward, and that is what makes it testable.** In
  `test/generate_komplekt.py` обр. 1 comes from the payroll, обр. 6 from обр. 1 and the
  payments from обр. 6 — so a break stops the copying at one link and the other three
  still agree. Break that ordering and one mutation lights up three checks, which is
  exactly what a real filing compiled from wrong data does NOT do. `ORDER` and `GROUPS`
  encode it; `komplekt_test.py` asserts that one break from each group at once stays
  separable. `breaks_for_seed()` is the single answer to "which links does this seed
  break" — the eval and `--covering` both call it rather than each keeping a copy.
- **Pre-flight reports signals, not prose.** Every check emits a stable id
  (`NO_PERIOD`, `DUPLICATE_CONCEPT`, …) and the Bulgarian report is rendered from
  them. Assert on ids: `test/generate_shapes.py` plants one shape defect per fixture
  and the suite requires a clean file to raise **nothing** and each defect to raise
  its own signal and nothing else — a false positive fails like a miss, as everywhere
  else here. Adding a shape means a mutation in `generate_shapes.py`, its signal in
  `SHAPES`, and proving it: break the detection, watch it go red, revert.
- **A company's layout is declared once** in a `mapping.yaml`, templated by
  `scripts/mapping.example.yaml`, not re-guessed monthly. A typo in a concept key
  blocks rather than doing nothing quietly, and a mapping pointing at a column that is
  no longer there is reported as stale. The file holds headers and КИД only — no
  personal data — so it belongs in version control.
- **`payments` in the mapping is the company's word, and with it a row has one income or none.**
  `settled_income()` is the one place that decides: the columns where „Основна“ is what was
  earned, БРУТО less what owes nothing where it is the contract salary, else a person, with the
  reason in `by_hand`. **Never let the declared figure choose between two readings.** The first
  version called a row right when any reading of БРУТО matched it, and the review found 45 of 118
  wrong rows called right and correct rows with an insured card accused. So the section is
  read whole or not at all: without `base_salary`, `without_contributions`, `insured_whole` or
  `insured_over_threshold` it stops the file (`PF.payment_problems()`, which `audit.py` asks
  too), and the template ships with every key empty. An empty key is no answer; `[]` says „none“.
  What the mapping leaves open goes to a person: чл. 224 pay or a benefit placed neither in
  `in_gross` nor in `beside_gross`, a cell that is no number, a net that does not follow from
  БРУТО, an income that is exact without an amount in `ignore` (`missed_payment()`: it may be a
  payment in БРУТО), a listed column whose name says otherwise (`_doubt()`). A person's row is
  not „проверен“, and the report opens with it.
  An income taken from БРУТО carries no due figure, but for the cap where the declared income is
  over it: a missing accrual makes it too small and money in no column too large, and neither
  shows. A payment under `with_contributions` that alone takes a row over the old cap gets the
  same caution as a bonus (`late_in()`).
  With `payments` a row declared at the cap and a row of somebody who did not work a day are asked
  about like any other. Without it both are passed over, and the findings of a file without it
  must stay what they were before the section existed. A row at the cap is judged only if it stays
  under with every benefit that the file is not known to leave out (`reaches_cap()`). **One whose
  income is open is always a person's.** For one version it was passed over where „the least it
  may have earned“ got to the cap, and no such least exists: БРУТО may hold the leave twice, a
  payment left in `ignore` or money in no column, and 1,059 of 2,285 such rows were silent. The rule
  costs a few correct rows more, measured at 4 and 22 of about 7,950. A declared cap says „at
  least“: whatever is compared with it is compared as `>=`, never as the sum that equals it.
  чл. 222, ал. 1 КТ has a list of its own (`pension_only`) and its rows are a person's: some
  contributions are due on one income there and the rest on another.
  Pay and benefits written as text are read. БРУТО, the net and what is between them are not, and
  such a row is a person's (`not_a_number()`), because `net_confirms()` works on numbers.
  **The other benefits that are insured are the company's word too** (`insured_whole`,
  `insured_over_threshold`), and `insured_benefits()` puts them in every income and every due
  figure. What is in `ignore` excuses nobody as a benefit. One version worked it out from the
  name, the amount and the other rows, and the next review found four holes in it: „Допълнително
  здравно осигуряване“ was no benefit and „МОД“ was one, three benefits were one too many, and
  three wrong rows proved that a file insures none. **Do not bring the guess back.** What a
  finding does say is which other answer the declared figure fits (`fits_if()`), over the
  threshold, at the cap and beside a card too.
  A wrong answer is as likely as a wrong row, and `question()` is the one place for it: a row
  under the cap that is not right by the mapping, and is exact to the cent by ONE other answer
  about a benefit (its list, where it stands, or both), is a person's, with its income by the
  mapping in the coverage. It never makes a row right, and it must not: that would be the guess
  again. **Do not count the rows for an answer and against it.** Two rounds did ("three rows, and
  at most half as many against"), with limits on who votes, and each next review found correct
  rows accused or a wrong one excused by the count: rows over the cap outvoted the others, and two
  amounts of one size kept each other from being asked about. The price is measured: of the wrong
  rows that were findings under a right mapping about one in ten is a question now.
  One answer stays a finding, by decision: an amount in `without_contributions` that is insured
  whole is what wrongly insured notice pay looks like, so the row keeps its due figure and the
  text says that it may be a benefit (`COUNTED_IN`). Insured over the threshold, or beside БРУТО,
  it is no payment, and is asked about like the rest.
  What the other answers do to the rest of the file is `open_answers`, those that some row
  contradicts, on any sheet of the workbook: the mapping is one (`judge_together()`). **A finding
  whose due figure depends on one has none** (`depends()`), and says the income by the other. An
  answer about two benefits is one for a row that has both; of a row with one of them it says what
  that one is. What the file does with its cards is learned before anything is judged, and a row
  that shows the opposite by an answer in question teaches nothing (`learn_practice()`). A row
  that would be a person's by one of them is a person's (the second half of `doubt()`), and a row
  that is right by the mapping while the income depends on one is listed in the coverage
  (`by_open_answer`): changed the mapping, it may be wrong.
  At the cap any amount that is large enough fits, „МОД“ in `ignore` too, so there a row is asked
  about only by an answer that another row contradicts; alone it is a finding with a hint
  (`fits_if()`). So is a contract salary declared as it stands, which any amount as large as the
  pay for the days off would explain. Nor does a figure at or over a cap contradict anything. No
  column is named where the declared income is less by what is left of the threshold
  (`by_threshold()`), unless one alone does it: any amount over the threshold fits, so the question
  is about БРУТО.
  **Nothing on a sheet says that a contract salary was all earned.** Nobody having more days says
  it only where somebody worked the whole month, and one version accused everybody who had left on
  the same day, each with twice the income as due. So an amount in `ignore` that explains such a
  row sends it to a person, and the reason says what has to be true of the days.
  Known, and left: two wrong answers for one row accuse it, and so do a wrong answer and a payment
  left in `ignore` where no other row shows the answer. Each more thing that may be wrong at
  once excuses more rows that are, so neither was added.
  The threshold is one for the person (`stavki/socialni-razhodi.md`), the health premium included.
  A row that is right only with a threshold for each benefit is a person's (`OWN_THRESHOLD`), and
  so is one insured on a benefit without a day worked (`BENEFIT_ALONE`).
  `premium_parts()` has the arithmetic of a premium beside such benefits. Left out by the file, it
  may have used the threshold up before them or not, and both incomes are right. Where it is all
  under the threshold, that and an insured premium are one amount, so the row shows nothing of what
  the file does (`tells`); any other row with both votes and is judged. One version let no such row
  do either, and every wrong one passed. The card and the premium themselves stay out of the two
  lists: rows show what the file does with them, and F10 is about the rows that differ.
  Known and left as they are, by decision (review round 3): with a column nobody has named, B4 at
  another cap of the year keeps the cap as due though the income is known; a blank or text
  „Осигурителен доход“ is only counted. `proverki/b.md` and `f.md` tell the reader. A row at the
  cap of a contract salary with days off takes its income from БРУТО, and a БРУТО that is too
  large (the leave twice, money in no column) reaches the cap with it: about half of such rows pass.
  The coverage lists every row at the cap that was read this way. And two mistakes in one row can
  hide each other: the leave twice in БРУТО, and a deduction for absence as large that is in
  `ignore`, close to the cent.
  `accrued` is not trusted blindly: where most rows with leave do not close, nobody is accused on
  the strength of it (`denied`). Files that show a deduction for absence in a column of its own
  are neither of the two, and their rows stay with a person.
  Never fill the lists from the headers: чл. 222, ал. 1 and ал. 3 КТ have one name in most files
  and owe different contributions. `run_known_income()` writes every sheet a second time for a
  company that answers, with the card in БРУТО or beside it, insured or not, and one more row
  declared wrong in one of the ways of `MISTAKES`; add a new way there before anything else.
  `run_payments_known()` draws what that one does not: both years, one answer about a benefit that
  is wrong, a premium that one row treats against the others, a month without a day worked,
  figures declared at a cap and just under it, text and blank cells, an empty subtotal, up to
  three benefits under several names and in several places beside a health premium, columns in
  `ignore` that are no benefit, чл. 222, ал. 1 pay, чл. 224 pay that nobody has placed, a wrong
  БРУТО at the cap, columns that the file does not have, one mistake made with several people,
  software that applies no cap, benefits of one amount, and the people of one file on two sheets.
  Each review so far found its holes in what this did not draw: one benefit, of 60.00, under one
  name; one wrong row per file; one sheet. A card or a premium treated in one way on three rows is
  what the file does, so such a mistake is never repeated in it. Of a wrong answer it lets no row
  that is right be accused, but for one that the right mapping leaves to a person too, without a
  due figure, one at the cap, with the answer in the finding, and a benefit said to owe nothing
  that is insured whole, as above; and each other row that shows the answer has to be asked about.
  `run_answers_in_question()` has the smallest file for each of these rules. Run the random one
  with 3000 `cases` after a change.
- **Hooks are opt-in:** `git config core.hooksPath .githooks` once.
- **A fourth channel with no manifest.** `.agents/skills/trz-expert/SKILL.md` is what
  Codex CLI's repository-skill discovery finds — no plugin, no marketplace, just that
  path. It is a pointer, not a copy: its body names the five canonical files by exact
  path and tells Codex to go read them, and its frontmatter `description` must equal
  `skills/trz-expert/SKILL.md`'s. `skill_test.py` checks both; a rename on one side
  without the other breaks it.

## Language

Code, comments and documentation under `test/` are English. Two things stay
Bulgarian because they are *data*: the spreadsheet column headers the checkers look
up by exact text, and the prompt and keyword patterns in `eval_scenarios.py` (split
out of `eval_skill.py` in 2026-09). The skill
itself — `SKILL.md` and `references/*.md` — is Bulgarian throughout, because it
speaks to Bulgarian payroll staff and quotes Bulgarian statute.

## Branching

`main` is protected. Work on a branch and open a pull request; CI must be green.
