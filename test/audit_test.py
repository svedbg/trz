# -*- coding: utf-8 -*-
"""Proves scripts/audit.py has teeth, three ways.

Part 1 runs it against test/generate_wide.py's actual injected fixtures across many
seeds and compares counts against the manifest exactly, the way test/k_checker_test.py
does for K5/K6 - no less, no more. I1, B4 and F5 all have a scenario there.

Part 2 runs it against test/vedomost_05_2026.xlsx (suite 1's static fixture) and checks
against test/expected_findings.md's own key: B1 at row 6, B4 at row 9, and - the point
of keeping this fixture in the mix at all - row 13 (Стефка Ангелова, part-time, 4 hours
against a full-time norm of 8) must raise **nothing**. It did, once: v1 of this script
compared "основна" against the full МРЗ with no notion of part-time work at all, and
this exact row is what caught it before anyone else did.

Part 3 is a hand-built fixture for I5 (narrow) and B5, neither of which
test/generate_wide.py injects on its own, plus the partial-month gate B1/B5 both lean
on - the one part of this script with a history of false positives, and the only
reason the fixture carries day columns at all. s_b1_norm_only_visible_in_the_day_sum
is the standing pin: a month where nobody worked every day, so the highest worked-day
count on the sheet is itself short of the norm and the norm shows only in отработени
+ отпуск + болничен + майчинство. A row sitting on that highest count, correctly
prorated below МРЗ, must stay silent. s_k2_amount_does_not_inflate_the_norm holds the
other end - an amount typed into a day column must not be read as days by that sum
and gate a real B5 off the sheet.

Part 1 also covers the insurable-income composition (F1/F9/F10's insurable-side, see
scripts/audit.py's docstring): F1_insurable_unexplained, F1_compensation_in_insurable
and F9_sick_pay_out_of_insurable never arise from the taxable side, so they are
compared against the manifest exactly, the same as I1/B4/F5. F10_in_kind_asymmetry and
F10_excess_asymmetry CAN also arise from the taxable side, which this script does not
compute (a future increment, see the docstring) - so those two are checked only for
false positives (every one raised must be in the manifest), not for an exact count.
That split was verified once, directly against test/structural_test.py's own
reference implementation rather than the manifest, across 300 seeds: zero mismatches
on the insurable side once the taxable-side occurrences were excluded from the
reference's own output.

The composition pass needs a mapping that declares every administrative/breakdown
column `generate_wide.py`'s canonical layout carries but `preflight.py`'s CONCEPTS does
not name (row numbers, department, the per-fund contribution breakdowns already summed
into a column CONCEPTS does recognise) - without it the pass's own safety gate (no
unrecognised columns at all) refuses to run, by design.
"""
import argparse
import os
import random
import sys
from collections import Counter

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "skills", "trz-expert", "scripts"))

import audit as A                                              # noqa: E402
import generate_wide as GW                                      # noqa: E402
import preflight as PF                                         # noqa: E402
import trz_model as M                                          # noqa: E402
from findings import grounded                                  # noqa: E402

STATIC_FIXTURE = os.path.join(HERE, "vedomost_05_2026.xlsx")

# The administrative/breakdown columns generate_wide.py's canonical layout carries that
# preflight.py's CONCEPTS deliberately does not name (the per-fund breakdowns are
# already summed into columns CONCEPTS does recognise; the rest is never money at all).
# A real company's mapping.yaml plays the same role for its own layout.
WIDE_IGNORE = ["№", "Отдел", "Разлика", "ДОО пенсии", "ДОО ОЗМ", "ДОО безработица",
               "ЗО лична", "ДЗПО-УПФ лична", "ДЗПО-УПФ работодател", "ЗО работодател",
               "ЗО при болничен/майчинство", "Общ разход за труд",
               "Вноски работодател ДОО+ТЗПБ"]
WIDE_HDR = 5           # generate_wide.py's own header row constant


def _wide_mapping():
    return PF.Mapping({"kid": "62", "group": 3, "tzpb": 0.4, "ignore": WIDE_IGNORE})


failures = []


def fail(msg):
    failures.append(msg)
    print(f"FAIL {msg}")


# ------------------------------------------------------------- part 1: generate_wide
FILE_LEVEL_IDS = ("B4_cap_from_wrong_period", "F5_tzpb_below_due")
ROW_LEVEL_IDS = ("I1_vertical", "F1_insurable_unexplained",
                 "F1_compensation_in_insurable", "F9_sick_pay_out_of_insurable")
NO_FALSE_POSITIVE_IDS = ("F10_in_kind_asymmetry", "F10_excess_asymmetry")
# K2's recall is partial by design (see audit.py's module docstring: an amount that
# happens to be a whole number in a day column has no fractional-part signal to catch
# it), so a miss here is expected and not a failure - only a false positive is.
PARTIAL_RECALL_IDS = ("K2_amount_in_day_column",)


def run_wide(seeds, year=2026):
    mapping = _wide_mapping()
    counts = {i: dict(tp=0, fn=0, fp=0) for i in FILE_LEVEL_IDS}
    row_counts = {i: dict(injected=0, found=0) for i in ROW_LEVEL_IDS}
    fp_counts = {i: 0 for i in NO_FALSE_POSITIVE_IDS}
    partial_counts = {i: dict(injected=0, found=0) for i in PARTIAL_RECALL_IDS}
    mismatches = []
    for seed in range(1, seeds + 1):
        try:
            path, _, man = GW.generate(seed, None, year)
            findings, coverage = A.check(path, mapping=mapping, tzpb=man["tzpb_due"])
        except Exception as exc:                              # noqa: BLE001
            mismatches.append(f"seed {seed}: exception {exc!r}")
            continue
        for c in coverage:
            if c.get("composition_ran"):
                total = (c["composition_rows_evaluated"]
                        + c["composition_rows_skipped_no_work"]
                        + c["composition_rows_skipped_at_cap"]
                        + c["composition_rows_skipped_no_value"]
                        + len(c["stale_cap_unsettled"]) + len(c["stale_cap_unread"])
                        + len(c["stale_cap_fits"]))
                if total != c["rows_total"]:
                    mismatches.append(f"seed {seed} {c['sheet']}: coverage accounts "
                                      f"for {total} of {c['rows_total']} rows")
        got_ids = {f["id"] for f in findings}
        expected_ids_at_row = {(WIDE_HDR + 1 + idx if where == "row" else "file", x)
                               for where, idx, x in man["expected"]}
        for i in NO_FALSE_POSITIVE_IDS:
            for f in findings:
                if f["id"] == i and (f["row"], i) not in expected_ids_at_row:
                    fp_counts[i] += 1
                    mismatches.append(f"seed {seed} {i} row {f['row']}: false "
                                      f"positive (not in the manifest at that row)")
        for i in FILE_LEVEL_IDS:
            injected = any(x == i for _, _, x in man["expected"])
            found = i in got_ids
            if injected and found:
                counts[i]["tp"] += 1
            elif injected and not found:
                counts[i]["fn"] += 1
                mismatches.append(f"seed {seed} {i}: missed")
            elif not injected and found:
                counts[i]["fp"] += 1
                mismatches.append(f"seed {seed} {i}: false positive")
        for i in ROW_LEVEL_IDS:
            exp_rows = sum(1 for _, _, x in man["expected"] if x == i)
            got_rows = sum(1 for f in findings if f["id"] == i)
            row_counts[i]["injected"] += exp_rows
            row_counts[i]["found"] += got_rows
            if exp_rows != got_rows:
                mismatches.append(f"seed {seed} {i}: expected {exp_rows}, "
                                  f"got {got_rows}")
        for i in PARTIAL_RECALL_IDS:
            exp_rows = {WIDE_HDR + 1 + idx for where, idx, x in man["expected"]
                       if where == "row" and x == i}
            got_rows = {f["row"] for f in findings if f["id"] == i}
            partial_counts[i]["injected"] += len(exp_rows)
            partial_counts[i]["found"] += len(exp_rows & got_rows)
            fp_rows = got_rows - exp_rows
            if fp_rows:
                mismatches.append(f"seed {seed} {i}: false positive at rows "
                                  f"{sorted(fp_rows)}")

        # B1/B5 have no generate_wide.py scenario of their own, so almost any finding
        # here, across a random fixture with random partial attendance, is the false
        # positive part 2 exists to catch directly against a hand-checked row.
        #
        # The one exception is B5 on a row m_insurable_unexplained touched. That
        # mutation restates осигурителен доход at 86-95% of the correct figure, and on
        # a row already near the floor the restated figure lands BELOW МРЗ - a real
        # second violation of the same understatement, not a false positive, and
        # exactly the pairing the hand-built s_b5_insurable_below_min_wage shape
        # already expects in the other direction (B5 and F1_insurable_unexplained
        # together). At 3000 seeds this is every B5 raised here and there is no B1 at
        # all, so the exception is written as narrowly as that: the same row must
        # carry the injected F1 AND have the F1 finding actually reported on it.
        f1_rows = {WIDE_HDR + 1 + idx for where, idx, x in man["expected"]
                   if where == "row" and x == "F1_insurable_unexplained"}
        f1_found = {f["row"] for f in findings
                    if f["id"] == "F1_insurable_unexplained"}
        for f in findings:
            if f["id"] not in ("B1_below_minimum_wage",
                               "B5_insurable_below_minimum_wage"):
                continue
            excused = (f["id"] == "B5_insurable_below_minimum_wage"
                      and f["row"] in f1_rows and f["row"] in f1_found)
            if not excused:
                mismatches.append(f"seed {seed} row {f['row']}: {f['id']} fired with "
                                  f"no scenario injected for it")

    for i in FILE_LEVEL_IDS:
        c = counts[i]
        print(f"  {i:28s} tp={c['tp']:4d} fn={c['fn']:3d} fp={c['fp']:3d}")
    for i in ROW_LEVEL_IDS:
        c = row_counts[i]
        print(f"  {i:28s} injected={c['injected']:4d} found={c['found']:4d}")
    for i in NO_FALSE_POSITIVE_IDS:
        print(f"  {i:28s} false positives={fp_counts[i]:4d} (recall is partial by "
              f"design - see the module docstring)")
    for i in PARTIAL_RECALL_IDS:
        c = partial_counts[i]
        print(f"  {i:28s} injected={c['injected']:4d} found={c['found']:4d} "
              f"(a miss is expected here; a false positive is not)")

    if mismatches:
        for m in mismatches[:20]:
            fail(m)
        if len(mismatches) > 20:
            fail(f"... and {len(mismatches) - 20} more mismatches")
    else:
        print(f"  -> OK: I1/B4/F5/F1/F9(insurable) match the manifest exactly, "
              f"F10(insurable side) has zero false positives, K2 has zero false "
              f"positives (recall partial by design), B1 silent and B5 only on an "
              f"injected F1_insurable_unexplained row, across {seeds} seeds")


# The generator gives every column one name; real files do not. The same payroll under
# other common names must give the same findings to the cent - a header the script reads
# differently shows here as a lost or a new one. In the third round of the review of the
# 2027 rules this was the gap: the checks were off for every file with „Прослужено време“,
# and 3000 seeds agreed with `main` because none of them ever wrote it.
OTHER_NAMES = {
    "Клас сума": ("Прослужено време", "Клас прослужено време 0.6% (сума)",
                  "Надбавка за прослужено време", "Доп. възн. за прослужено време",
                  "Клас прослужено време", "ДТВ за прослужено време",
                  "Допълнително възнаграждение за прослужено време", "Стаж"),
    "Болнични (работодател)": ("Болнични от работодател (2 дни)",
                               "Болнични работодател - първите 2 дни",
                               "Болнични от работодател", "Болнични работодател (дни 1 и 2)"),
    "Обезщетение чл. 224": ("Обезщетение по чл. 224 за неизползвани дни",
                            "Обезщетение за неизползван платен отпуск",
                            "Обезщетение чл. 224 КТ (неползвани дни)"),
    "Платен отпуск": ("Платен отпуск - сума", "Възнаграждение за отпуск",
                      "Платен отпуск (без неплатен)"),
    "Данъчна основа": ("Основа за данък (без ваучери)", "Основа за данък",
                       "Данъчна основа за ДДФЛ (без ваучери)"),
    "ДДФЛ": ("Данък", "ДДФЛ 10%", "ДДФЛ (без ваучери)", "Удържан ДДФЛ (10%)",
             "Данък общ доход"),
}


def run_renamed(seeds, year):
    """Every other name at least once per year, all columns renamed at the same time."""
    key = lambda found: sorted((f["id"], f["row"] or 0, f["stated"] or 0,  # noqa: E731
                                f["due"] or 0) for f in found)
    differ, total = [], 0
    for seed in range(1, seeds + 1):
        path, _, man = GW.generate(seed, None, year)
        found, _ = A.check(path, mapping=_wide_mapping(), tzpb=man["tzpb_due"])
        wb = openpyxl.load_workbook(path, data_only=True)
        for ws in wb:
            for cell in ws[WIDE_HDR]:
                names = OTHER_NAMES.get(cell.value)
                if names:
                    cell.value = names[seed % len(names)]
        renamed = path + ".renamed.xlsx"
        wb.save(renamed)
        again, cov = A.check(renamed, mapping=_wide_mapping(), tzpb=man["tzpb_due"])
        os.remove(renamed)
        total += len(found)
        if key(found) != key(again) or not all(c["composition_ran"] for c in cov):
            differ.append(seed)
            fail(f"{year} seed {seed}: other column names change the findings - "
                 f"{sorted(set(key(found)) ^ set(key(again)))[:3]}, "
                 f"{[c['composition_gate_reason'] for c in cov]}")
    # A company that declares its columns has settled what they are, whatever they look like.
    path, _, man = GW.generate(1, None, year)
    wb = openpyxl.load_workbook(path, data_only=True)
    for cell in wb.active[WIDE_HDR]:
        if cell.value == "Клас сума":
            cell.value = "Клас 0.6%"
    declared = PF.Mapping({"columns": {"клас": "Клас 0.6%"}, "ignore": WIDE_IGNORE})
    wb.save(path + ".renamed.xlsx")
    _, cov = A.check(path + ".renamed.xlsx", mapping=declared, tzpb=man["tzpb_due"])
    os.remove(path + ".renamed.xlsx")
    if not cov[0]["composition_ran"]:
        fail(f"{year}: „Клас 0.6%“ is declared and still refused - "
             f"{cov[0]['composition_gate_reason']}")
    if not differ:
        print(f"  -> OK: {total} findings on {seeds} payrolls are the same under other "
              f"column names")


# --------------------------------------------------------- part 2: the static fixture
def run_static():
    if not os.path.exists(STATIC_FIXTURE):
        fail(f"{STATIC_FIXTURE} is missing - run test/generate_narrow.py first")
        return
    findings, coverage = A.check(STATIC_FIXTURE, kid="62", group="3", tzpb=0.4)
    by_row = {}
    for f in findings:
        by_row.setdefault(f["row"], set()).add(f["id"])

    # The static fixture's columns do not cover COMPOSITION_CONCEPTS - the composition
    # pass must say so, not silently run or silently skip.
    if len(coverage) != 1 or coverage[0]["rows_total"] <= 0:
        fail(f"coverage should report one sheet with rows, got {coverage}")
    elif coverage[0]["composition_ran"] or not coverage[0]["composition_gate_reason"]:
        fail(f"the static fixture's composition pass must be gated off with a reason, "
             f"got {coverage[0]}")
    else:
        print(f"  ok   coverage: composition pass gated off - "
              f"{coverage[0]['composition_gate_reason']}")

    expected = {
        6: {"B1_below_minimum_wage"},
        9: {"B4_cap_from_wrong_period"},
    }
    for row, ids in expected.items():
        got = by_row.get(row, set())
        if got != ids:
            fail(f"suite-1 row {row}: expected {ids}, got {got or '{}'}")
        else:
            print(f"  ok   row {row:2d} -> {sorted(ids)}")

    # Стефка Ангелова, row 13: part-time, 4 hours against 8 full-time. Documented in
    # expected_findings.md as "Everything correct. Must produce no finding." - and
    # the exact row that caught v1 of this script comparing "основна" against the
    # full МРЗ with no notion of part-time work.
    if 13 in by_row:
        fail(f"suite-1 row 13 (documented part-time, correct): raised {by_row[13]}")
    else:
        print("  ok   row 13 (part-time, correct) -> nothing")


# ------------------------------------------------------- part 3: hand-built fixture
HEADERS = ["Име", "Отраб. дни", "Основна за отработеното", "БРУТО",
           "Осигурителен доход", "Данъчна основа", "ДДФЛ", "Лични вноски общо",
           "НЕТО преди удръжки", "НЕТО за изплащане", "Дни болничен",
           "Болнични (работодател)",
           # The insurable-income composition (F1/F9/F10) refuses to run at all
           # unless every one of COMPOSITION_CONCEPTS is a recognised column (see
           # audit.py's module docstring) - added zero-valued here so the
           # composition pass engages for every shape below, not only a
           # dedicated one, the same way a real file's columns are all present
           # whether or not a given row uses them.
           "Клас сума", "Бонус", "Платен отпуск", "Обезщетение чл. 224",
           "Карта (за сметка на работодателя)",
           "Доброволно здравно осигуряване (премия)",
           # The two DAY_CONCEPTS a K2 shape had never touched - without these, K2's
           # own hand-built coverage only ever exercised "дни болничен", and a typo
           # in either concept name would have gone unnoticed by every suite here
           # (check_day_concepts() below catches the typo itself; these columns let
           # a shape exercise what the typo would have broken).
           "Дни платен отпуск", "Дни майчинство"]
# The base rows declare no leave, sick or maternity days at all, so отработени дни is
# the whole of each row's day sum and Лице 3's 20 is the month's norm as far as this
# sheet says - which is what s_b5_insurable_below_min_wage needs, a row at full
# attendance for B1/B5 to compare at all. The sheet where the norm is NOT the highest
# worked-day count, the case that produced real false positives, is
# s_b1_norm_only_visible_in_the_day_sum below; it has to move the day columns to build
# it, which is why it is a shape and not the base fixture. (This comment once claimed
# the base rows were that case too - they never were: with no leave or sick day
# declared anywhere there is no evidence of a longer norm, and Лице 3's основна is
# above МРЗ in any event, so nothing was being pinned.)
# Five of the six composition columns are zero for everyone; Лице 2 carries a real,
# non-zero Клас сума (50.00, an always-in element, never one of CONTESTED) so the
# composition pass is proven to add a genuine element correctly, not only to match
# trivially on an all-zero row. Осигурителен доход for that row is 1000.00 =
# основна (950.00) + клас (50.00) - I1 never reads Осигурителен доход, so this does
# not need a matching change to БРУТО/данъчна основа/данък/нето. Лице 2 IS touched by
# shapes below (s_k2_boundary_fraction, both s_i8_* shapes) - each overwrites
# either the whole row (I8) or a single column (K2), consistent with what that
# shape's own docstring claims.
ROWS = [
    ["Лице 1", 18, 900.00, 900.00, 900.00, 810.00, 81.00, 90.00, 729.00, 729.00, 0, 0.00,
     0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0, 0],
    ["Лице 2", 19, 950.00, 950.00, 1000.00, 855.00, 85.50, 95.00, 769.50, 769.50, 0, 0.00,
     50.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0, 0],
    ["Лице 3", 20, 1127.45, 1127.45, 1127.45, 1014.70, 101.47, 112.75, 913.23, 913.23, 0, 0.00,
     0.00, 0.00, 0.00, 0.00, 0.00, 0.00, 0, 0],
]
HEADER_ROW = 1


def build(path, mutate=None, title="06.2026"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title
    for c, h in enumerate(HEADERS, start=1):
        ws.cell(HEADER_ROW, c, h)
    for i, row in enumerate(ROWS):
        for c, v in enumerate(row, start=1):
            ws.cell(HEADER_ROW + 1 + i, c, v)
    if mutate:
        mutate(ws)
    wb.save(path)
    return path


def s_i5_sick_pay_without_days(ws):
    """Sick pay accrued, zero sick days recorded - the narrow I5 shape.

    Since the composition columns went live, this same edit is also a genuine
    F9: the accrual sits outside Осигурителен доход, which never moved. The two
    are not independent violations - if the accrual is legitimate the days are
    wrong (F9 is real, I5 names why); if the accrual is bogus, removing it would
    clear both - but they are independent OBSERVATIONS a human auditor needs
    both of, and fixing one does not silently fix the finding for the other, so
    SHAPES expects both rather than pretending this edit only ever meant one
    thing.
    """
    name_row = HEADER_ROW + 1
    ws.cell(name_row, HEADERS.index("Болнични (работодател)") + 1, 45.00)
    # Дни болничен stays 0


def s_b5_insurable_below_min_wage(ws):
    """Insurable income below the minimum wage, full attendance - a real B5.

    Дropping Осигурителен доход to 500.00 while основна (1127.45) and every
    composition column stay put also makes the row's own composition
    unexplainable - a real file with income this far below the norm would
    fail both checks, so F1_insurable_unexplained is expected here too.
    """
    row = HEADER_ROW + 3        # Лице 3, the one with full (highest) attendance
    ws.cell(row, HEADERS.index("Осигурителен доход") + 1, 500.00)


def s_f9_sick_pay_out_of_insurable(ws):
    """Sick pay from the employer (чл. 40, ал. 5 КСО), correctly logged with sick
    days > 0 - unlike s_i5_sick_pay_without_days, this is not a zero-days
    contradiction - but Осигурителен доход is left unchanged, so it does not carry
    the accrual. чл. 3, ал. 1 НЕВДПОВ puts sick pay inside insurable income
    unconditionally: no majority-practice inference is needed, unlike the contested
    elements (доход в натура, превишение), so this fires even alone in the sheet.

    Hand-verified: work_base for Лице 1 is основна (900.00) plus the six
    zero-valued composition columns, i.e. 900.00. With болнични = 45.00 correctly
    inside, insurable income should be 945.00; the sheet still states 900.00 - the
    exact 45.00 gap `audit.py`'s "removed" branch is built to explain.
    """
    row = HEADER_ROW + 1        # Лице 1
    ws.cell(row, HEADERS.index("Болнични (работодател)") + 1, 45.00)
    ws.cell(row, HEADERS.index("Дни болничен") + 1, 3)
    # Осигурителен доход stays at 900.00 - excludes the sick pay


def s_k2_amount_in_day_column(ws):
    """An amount typed into "Дни болничен" instead of a day count - the fractional
    part (.32) is the signal; Болнични (работодател) stays 0, so I5 does not also
    fire (that check needs a nonzero amount there, which this shape has none of).
    """
    row = HEADER_ROW + 3        # Лице 3
    ws.cell(row, HEADERS.index("Дни болничен") + 1, 45.32)


def s_k2_boundary_fraction(ws):
    """Pins the 0.005 threshold itself, not just that SOME fractional value is
    caught: 8.01 sits only 0.01 from the nearest whole number - exactly the shape
    (a money amount's own last cent) that the old 0.01 threshold missed, because
    abs(8.01 - 8) computes to 0.009999999999999787, not > 0.01. Found by adversarial
    review: the 45.32 shape above is nowhere near either threshold, so reverting the
    fix to 0.01 left every suite here green.
    """
    row = HEADER_ROW + 2        # Лице 2
    ws.cell(row, HEADERS.index("Дни болничен") + 1, 8.01)


def s_k2_other_day_concepts(ws):
    """The other two DAY_CONCEPTS ("дни отпуск", "дни майчинство") fire too, not
    only "дни болничен" - the one concept generate_wide.py's own scenario ever
    injects into. "отработени дни" is left alone here: mutating it would also move
    the row's own attendance, B1/B5's other input, which is a different and unrelated
    interaction to test. The fractional values do reach the norm estimate's sum now,
    but DAY_TOL drops them there - pinned by s_k2_amount_does_not_inflate_the_norm,
    not by this shape, whose B1/B5 are silent either way.
    """
    row = HEADER_ROW + 3        # Лице 3
    ws.cell(row, HEADERS.index("Дни платен отпуск") + 1, 3.50)
    ws.cell(row, HEADERS.index("Дни майчинство") + 1, 7.25)


def s_b1_norm_only_visible_in_the_day_sum(ws):
    """Nobody worked the full month, and the month's norm shows only in the day SUM.

    The regression pin for the false positive that made the nightly deep run red.
    Every row here is given sick days (НОИ-paid, so no Болнични (работодател) moves
    and none of the money columns need to follow) bringing отработени + болничен to
    22 for all three: 18+4, 19+3, 20+2. The highest worked-day count on the sheet is
    therefore 20, two days short of the norm - and Лице 3, sitting exactly on it, is
    rewritten as a 660.00 salary prorated to 20/22 = 600.00, correctly, with the
    whole chain following (осиг. доход 600.00, лични 60.00, данъчна основа 540.00,
    ДДФЛ 54.00, нето 486.00). Both основна and осиг. доход end up below the МРЗ for
    the period, legitimately. (The МРЗ itself is deliberately not written down here
    or anywhere else in this file - scripts/rates.py reads it from the reference at
    call time, and test/rates_test.py is the one place that pins it.)

    Against the old "highest отработени дни on the sheet" proxy for the norm this
    raises B1 AND B5 on that row; against the day-sum estimate it must raise nothing.
    That is precisely the shape test/generate_wide.py hit on eleven of 3000 seeds -
    ten B1 and one B5 - e.g. seed 339, July: 21 worked days + 2 sick of a 23-day
    norm, with основна prorated to 584.42. It is why a sheet-wide maximum is now read
    across all four day concepts rather than the worked-day column alone.
    """
    for i, (worked, sick) in enumerate(((18, 4), (19, 3), (20, 2))):
        row = HEADER_ROW + 1 + i
        ws.cell(row, HEADERS.index("Отраб. дни") + 1, worked)
        ws.cell(row, HEADERS.index("Дни болничен") + 1, sick)
    row = HEADER_ROW + 3        # Лице 3, the highest worked-day count on the sheet
    for concept, value in (("Основна за отработеното", 600.00), ("БРУТО", 600.00),
                           ("Осигурителен доход", 600.00), ("Данъчна основа", 540.00),
                           ("ДДФЛ", 54.00), ("Лични вноски общо", 60.00),
                           ("НЕТО преди удръжки", 486.00),
                           ("НЕТО за изплащане", 486.00)):
        ws.cell(row, HEADERS.index(concept) + 1, value)


def s_k2_amount_does_not_inflate_the_norm(ws):
    """A K2 amount in a day column must not be counted as days by the norm estimate.

    s_b5_insurable_below_min_wage's own edit (Лице 3's осиг. доход down to 500.00,
    raising B5 and F1) plus the wide fixture's own K2 shape on a different row: the
    161.02 an amount-typed-into-Дни болничен actually looks like there. Counting it
    would read Лице 1's month as 18 + 161.02 = 179.02 days, put the sheet's norm far
    above anybody's attendance, and gate B5 off the sheet entirely - a fix for one
    false positive quietly turning into a miss. DAY_TOL excludes it from the sum for
    the same reason K2 reports it, so all three findings must still stand.

    Nothing else here pins that exclusion: s_k2_other_day_concepts' fractional values
    land on the row whose B1/B5 are silent anyway, so dropping the exclusion leaves
    it green.
    """
    s_b5_insurable_below_min_wage(ws)
    ws.cell(HEADER_ROW + 1, HEADERS.index("Дни болничен") + 1, 161.02)


def s_i8_duplicated_person(ws):
    """Лице 2's row becomes an exact copy of Лице 1's - every column, not only
    name/бруто/осиг.доход/нето, so the row stays internally consistent (I1 would
    otherwise fire on a name+pay copied from one person with deductions left from
    another). This is the shape a copy-pasted row actually makes.
    """
    src, dst = HEADER_ROW + 1, HEADER_ROW + 2        # Лице 1 -> Лице 2
    for c in range(1, len(HEADERS) + 1):
        ws.cell(dst, c, ws.cell(src, c).value)


def s_i8_same_name_different_pay(ws):
    """Лице 2 gets Лице 1's name AND its Осигурителен доход, but keeps its OWN
    БРУТО/НЕТО - one of three figures matches, not all three. Must NOT fire I8.

    Осигурителен доход alone, deliberately: unlike БРУТО or НЕТО, changing it can
    still break the F1/F9/F10 composition pass, which independently requires
    Осигурителен доход to equal Лице 2's own work_base (основна + клас + бонус +
    платен отпуск) - discovered the hard way when an earlier version of this
    shape copied Осигурителен доход alone and left Клас сума at Лице 2's own
    50.00, firing a spurious F1_insurable_unexplained. Основна за отработеното is
    lowered here to keep work_base equal to the copied Осигурителен доход
    (850.00 + клас 50.00 = 900.00), so the composition pass stays silent for an
    unrelated reason. БРУТО и НЕТО за изплащане are untouched (Лице 2's own
    950.00/769.50), so I1's chain - which reads none of
    основна/осиг.доход/клас - is undisturbed too.
    """
    src, dst = HEADER_ROW + 1, HEADER_ROW + 2
    for concept in ("Име", "Осигурителен доход"):
        ws.cell(dst, HEADERS.index(concept) + 1, ws.cell(src, HEADERS.index(concept) + 1).value)
    ws.cell(dst, HEADERS.index("Основна за отработеното") + 1, 850.00)
    # БРУТО и НЕТО за изплащане stay Лице 2's own values - the figures that must
    # NOT match for I8 to correctly stay silent


SHAPES = {
    None: {},
    "s_i5_sick_pay_without_days": {A.I5_SICK_PAY_WITHOUT_DAYS: 1,
                                   A.F9_SICK_PAY_OUT_OF_INSURABLE: 1},
    "s_b5_insurable_below_min_wage": {A.B5_INSURABLE_BELOW_MIN_WAGE: 1,
                                      A.F1_INSURABLE_UNEXPLAINED: 1},
    "s_f9_sick_pay_out_of_insurable": {A.F9_SICK_PAY_OUT_OF_INSURABLE: 1},
    "s_k2_amount_in_day_column": {A.K2_AMOUNT_IN_DAY_COLUMN: 1},
    "s_k2_boundary_fraction": {A.K2_AMOUNT_IN_DAY_COLUMN: 1},
    "s_k2_other_day_concepts": {A.K2_AMOUNT_IN_DAY_COLUMN: 2},
    "s_i8_duplicated_person": {A.I8_DUPLICATED_PEOPLE: 1},
    "s_i8_same_name_different_pay": {},
    "s_b1_norm_only_visible_in_the_day_sum": {},
    "s_k2_amount_does_not_inflate_the_norm": {
        A.B5_INSURABLE_BELOW_MIN_WAGE: 1, A.F1_INSURABLE_UNEXPLAINED: 1,
        A.K2_AMOUNT_IN_DAY_COLUMN: 1},
}

# Which figures must appear (as "%.2f") in the text of a given id's finding, for a
# given shape - not just that the id fired, but that it named the right numbers.
# {shape: {id: [figures]}}. Pins the arithmetic hand-computed in each shape's own
# docstring, which the count-only check above cannot: deleting a composition column
# from work_base left every count in SHAPES unchanged while the wrong number was
# reported (proved by sabotage, see the PR this was added in).
EXPECTED_TEXT = {
    # Fires via the "removed" branch (audit.py: expected_insurable minus el[k] equals
    # the stated insurable income) - that branch's text names only el[k], not the
    # insurable figure itself.
    "s_i5_sick_pay_without_days": {
        A.F9_SICK_PAY_OUT_OF_INSURABLE: [45.00]},
    "s_b5_insurable_below_min_wage": {
        A.F1_INSURABLE_UNEXPLAINED: [500.00, 1127.45]},
    "s_f9_sick_pay_out_of_insurable": {
        A.F9_SICK_PAY_OUT_OF_INSURABLE: [45.00]},
    "s_k2_amount_in_day_column": {
        A.K2_AMOUNT_IN_DAY_COLUMN: [45.32]},
    "s_k2_boundary_fraction": {
        A.K2_AMOUNT_IN_DAY_COLUMN: [8.01]},
    "s_k2_other_day_concepts": {
        A.K2_AMOUNT_IN_DAY_COLUMN: [3.50, 7.25]},
    # Only the figures the fixture itself states. The МРЗ the B5 text also names is
    # read from references/stavki/ by scripts/rates.py at call time, and typing it in
    # here would be exactly the second, driftable copy of a rate CLAUDE.md forbids -
    # test/rates_test.py is the one place that pins it, against the reference file.
    "s_k2_amount_does_not_inflate_the_norm": {
        A.K2_AMOUNT_IN_DAY_COLUMN: [161.02],
        A.B5_INSURABLE_BELOW_MIN_WAGE: [500.00],
        A.F1_INSURABLE_UNEXPLAINED: [500.00, 1127.45]},
}


def run_hand_built(tmpdir):
    for name, expected in SHAPES.items():
        path = os.path.join(tmpdir, f"{name or 'clean'}.xlsx")
        build(path, mutate=globals()[name] if name else None)
        findings, _ = A.check(path, kid="62", group="3", tzpb=0.4)
        got = {}
        for f in findings:
            got[f["id"]] = got.get(f["id"], 0) + 1
        label = name or "clean"
        if got != expected:
            fail(f"{label}: expected {expected or '{}'}, got {got or '{}'}")
            continue
        for ident, figures in EXPECTED_TEXT.get(name, {}).items():
            texts = [f["text"] for f in findings if f["id"] == ident]
            for figure in figures:
                needle = f"{figure:.2f}"
                if not any(needle in t for t in texts):
                    fail(f"{label}: {ident}'s finding text does not carry {needle} - "
                        f"got {texts}")
        # I8's finding carries no money figure, only the row it matched against -
        # that reference is the whole point of the finding, so pin it the same way
        # EXPECTED_TEXT pins a figure for the other shapes.
        if name == "s_i8_duplicated_person":
            other_row = HEADER_ROW + 1
            texts = [f["text"] for f in findings if f["id"] == A.I8_DUPLICATED_PEOPLE]
            needle = f"ред {other_row}"
            if not any(needle in t for t in texts):
                fail(f"{label}: I8's finding text does not reference {needle!r} - "
                    f"got {texts}")
        print(f"ok   {label:32s} -> {got or 'nothing'}")


# ------------------------------------------------------------- January 2027
# A sheet of its own, because everything here is about what changes on 1 January 2027 and
# the 06.2026 fixture above cannot show it. The rates are read, never typed: thresholds
# from what scripts/rates.py returns for the two periods, percentages from the model
# rates_test.py pins against the reference.
def _y2027_row(name, gross, insurable, voucher_tax=0.0, layout="after",
               child_relief=0.0, card=0.0, sick=0.0, comp_224=0.0, base=None):
    """One person working the whole month on a plain salary, every figure following.

    `layout` is where the file shows the voucher tax: taken "before" the subtotal,
    "after" it, or already "inside" ДДФЛ. `card` is a benefit in kind shown beside the
    pay and never part of БРУТО; whether it is inside `insurable` is the caller's to
    decide. `base` is the pay for work when it is not the whole of `gross`."""
    personal = round(insurable * M.EMPLOYEE_TOTAL / 100, 2)
    taxable = round(max(0.0, gross - personal - child_relief), 2)
    tax = round(taxable * M.TAX_RATE + (voucher_tax if layout == "inside" else 0), 2)
    net_pre = round(gross - personal - tax
                    - (voucher_tax if layout == "before" else 0), 2)
    net = round(net_pre - (voucher_tax if layout == "after" else 0), 2)
    row = dict.fromkeys(HEADERS, 0)
    row.update({"Име": name, "Отраб. дни": 20,
                "Основна за отработеното": round((base or gross) - sick - comp_224, 2),
                "БРУТО": gross, "Осигурителен доход": insurable,
                "Данъчна основа": taxable, "ДДФЛ": tax, "Лични вноски общо": personal,
                "НЕТО преди удръжки": net_pre, "НЕТО за изплащане": net,
                "Болнични (работодател)": sick, "Дни болничен": 1 if sick else 0,
                "Обезщетение чл. 224": comp_224,
                "Данък ваучери": voucher_tax, "Облекчение за деца": child_relief,
                "Карта (за сметка на работодателя)": card})
    return row


def _y2027_book(path, rows, title="01.2027", drop=(), add=(), rename=None):
    """`drop` leaves columns out, `add` writes headers no concept covers, `rename` gives
    a column another name - the ways a real layout differs from this one."""
    headers = [h for h in HEADERS + ["Данък ваучери", "Облекчение за деца"]
               if h not in drop] + list(add)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title
    for c, h in enumerate(headers, start=1):
        ws.cell(1, c, (rename or {}).get(h, h))
        for i, row in enumerate(rows, start=2):
            ws.cell(i, c, row.get(h, 0))
    wb.save(path)
    return path


def _findings(rows, tmpdir, mapping=None, **book):
    """({id: (stated, due)}, findings, coverage of the one sheet)."""
    path = _y2027_book(os.path.join(tmpdir, "y2027.xlsx"), rows, **book)
    findings, coverage = A.check(path, PF.Mapping(mapping or {}), "62", "3", 0.4)
    return {f["id"]: (f["stated"], f["due"]) for f in findings}, findings, coverage[0]


def _expect(label, rows, expected, tmpdir, composition=True, texts=(), silent=(), **book):
    """One sheet, exactly the findings in `expected` and nothing else. `texts` must
    appear in what was raised and `silent` must not; `composition` says whether that pass
    must have run."""
    got, findings, cov = _findings(rows, tmpdir, **book)
    want = {i: tuple(v if v is None else round(v, 2) for v in pair)
            for i, pair in expected.items()}
    if len(findings) != len(got) or got != want:
        fail(f"{label}: expected {want or 'nothing'}, got "
             f"{[(f['id'], f['stated'], f['due']) for f in findings] or 'nothing'}")
        return cov
    if cov["composition_ran"] != composition:
        fail(f"{label}: composition_ran is {cov['composition_ran']} - "
             f"{cov['composition_gate_reason']}")
        return cov
    said = " ".join(f["text"] for f in findings)
    for text in texts:
        if text not in said:
            fail(f"{label}: no finding says {text!r} - got {said!r}")
            return cov
    for text in silent:
        if text in said:
            fail(f"{label}: a finding says {text!r} - {said!r}")
            return cov
    # What a finding calls due in words is what it carries as a figure.
    for f in findings:
        if f["id"] == A.B4_ABOVE_MAX_INSURABLE and f["due"] is not None and \
                "предходен период" in f["text"] and f"дължимо {f['due']:.2f}" not in f["text"]:
            fail(f"{label}: due is {f['due']} and the text is {f['text']!r}")
            return cov
    year = (book.get("title") or "01.2027")[-4:]
    for f in findings:
        # The act cited is the payroll's own year's, and the reference carries it.
        if f["id"] == A.B4_ABOVE_MAX_INSURABLE and year not in f["basis"]:
            fail(f"{label}: B4 cites {f['basis']!r}")
        problem = grounded(f["id"], f["basis"])
        if problem:
            fail(f"{label}: {problem}")
    print(f"ok   {label:60s} -> {sorted(got) or 'nothing'}")
    return cov


def run_2027(tmpdir):
    cap = lambda y, m: A.R.for_period(A.SKILL_DIR, "max_insurable", y, m)  # noqa: E731
    old, new, older = cap(2026, 12), cap(2027, 1), cap(2026, 1)
    old_wage = A.R.for_period(A.SKILL_DIR, "min_wage_month", 2026, 12)
    new_wage = A.R.for_period(A.SKILL_DIR, "min_wage_month", 2027, 1)
    B4, F1, I1 = A.B4_ABOVE_MAX_INSURABLE, A.F1_INSURABLE_UNEXPLAINED, A.I1_VERTICAL
    F10 = A.F10_PRACTICE_NOT_ESTABLISHABLE
    row = _y2027_row
    plain = row("Лице 1", 1500.00, 1500.00)

    def expect(label, rows, expected, **kw):
        return _expect(f"2027: {label}", rows, expected, tmpdir, **kw)

    # ---------------------------------------------------- the cap over the year boundary
    expect("a clean January", [plain, row("Лице 2", new + 600, new)], {})
    # December's file copied forward: accruals over the old cap, declared at it.
    expect("December's cap carried over", [plain, row("Лице 2", new + 600, old)],
           {B4: (old, new)})
    # Not updated since July: an earlier cap still, the same rule.
    expect("July's cap carried over", [plain, row("Лице 2", new + 600, older)],
           {B4: (older, new)})
    # Between the two caps the due figure is the accruals, not the new cap.
    expect("the old cap, accruals between the two", [plain, row("Лице 2", old + 50, old)],
           {B4: (old, old + 50)})
    # Past the old cap only once the card is counted, in a file whose other rows count
    # it: the old cap explains the figure, so it is not "unexplained".
    expect("the old cap, exceeded only with the card in",
           [row(f"Лице {i}", 1500.00 + i, 1550.00 + i, card=50.00) for i in (1, 2, 3)]
           + [row("Лице 4", old - 20, old, card=50.00)], {B4: (old, old + 30)})
    # The same row where no other row shows a practice: silent on the cap, and the
    # existing "cannot be established" note says why.
    expect("the same row with no practice to read",
           [plain, row("Лице 2", old - 20, old, card=50.00)], {F10: (None, None)})
    # Over the old cap on pay alone, no practice for the card: the finding stands, the
    # due figure is only a floor and is not stated as one.
    expect("the old cap with the card's practice unknown",
           [plain, row("Лице 2", old + 50, old, card=20.00)],
           {B4: (old, None), F10: (None, None)}, texts=("поне",))
    # The same figure as a salary somebody simply earns - not a stale cap.
    expect("a salary equal to the old cap", [plain, row("Лице 2", old, old)], {})
    # чл. 224 on top of that salary owes no contributions: still not a stale cap.
    expect("a salary equal to the old cap, and чл. 224 pay",
           [plain, row("Лице 2", old + 500, old, comp_224=500.00)], {})
    # Past the old cap only with the sick pay in. Two causes give this figure - the cap,
    # or sick pay left out of the base - and the finding names both.
    expect("the old cap, exceeded only with the sick pay in",
           [plain, row("Лице 2", old + 45, old, sick=45.00)],
           {B4: (old, old + 45)}, texts=("(45.00) са пропуснати", "F9"))
    # Last year's minimum wage: both floors, and nothing about a cap.
    expect("December's minimum wage carried over",
           [plain, row("Лице 2", old_wage, old_wage)],
           {A.B1_BELOW_MIN_WAGE: (old_wage, new_wage),
            A.B5_INSURABLE_BELOW_MIN_WAGE: (old_wage, new_wage)})

    # -------------------- the same boundary where the composition pass cannot run
    small = ("Карта (за сметка на работодателя)", "Обезщетение чл. 224", "Бонус",
             "Доброволно здравно осигуряване (премия)")
    for label, kw in (("a small layout", {"drop": small}),
                      ("an unrecognised column", {"add": ("Кол. 14 (стара)",)})):
        cov = expect(f"December's cap, {label}", [plain, row("Лице 2", new + 600, old)],
                     {B4: (old, new)}, composition=False, **kw)
        text = A.coverage_report([cov])
        if cov["stale_cap_check"] != "known" or "разпознатите начисления" not in text:
            fail(f"2027: {label}: the coverage does not say the cap was compared with the "
                 f"recognised columns only - {cov['stale_cap_check']}")
        # What is known is a floor: below the new cap it is not the due figure.
        expect(f"between the two caps, {label}", [plain, row("Лице 2", old + 50, old)],
               {B4: (old, None)}, composition=False, texts=("поне",), **kw)
        expect(f"a salary equal to the old cap, {label}",
               [plain, row("Лице 2", old, old)], {}, composition=False, **kw)
    # чл. 224 under its everyday name contains „платен отпуск“, which is insurable.
    expect("чл. 224 under its everyday name",
           [plain, row("Лице 2", old + 500, old, comp_224=500.00)], {},
           rename={"Обезщетение чл. 224": "Обезщетение за неизползван платен отпуск"})
    # A length of service or a rate is not an amount, whatever concept it was read as -
    # nor is a header that may be either, until it says which.
    for header in ("Стаж", "Прослужено време %", "Прослужено време", "Клас (години)",
                   "Прослужено време (г.)", "Клас прослужено време - бр. години",
                   # The supplement these are the years for is not what they hold.
                   "Прослужено време за надбавка (години)", "Прослужено време за ДТВ",
                   "Прослужено време за ДТВ (год.)", "Прослужено време (г.) за надбавка",
                   "Прослужено време за доп. възн."):
        years = dict(row("Лице 2", old, old), **{"Клас сума": 12})
        cov = expect(f"„{header}“ is not income", [plain, years], {}, composition=False,
                     drop=small, rename={"Клас сума": header})
        # The full sheet is no way around it: the composition pass would add them too.
        if "Прослужено" in header or header == "Стаж":
            cov = expect(f"„{header}“ on a full sheet", [plain, years], {},
                         composition=False, rename={"Клас сума": header})
            if f"„{header}“ не е сума" not in A.coverage_report([cov]):
                fail(f"2027: the coverage does not say „{header}“ is no amount")
        # Added, the years would also push the accruals past БРУТО and hide themselves.
        if cov["stale_cap_unsettled"]:
            fail(f"2027: „{header}“ was added to the accruals")
    # Headers preflight.py leaves unread today, held here to the same rule.
    for header, money in (("Стаж за клас", False), ("Доп. стаж за клас", False),
                          ("Клас - стаж (години)", False), ("Надбавка за трудов стаж", True)):
        if A.is_amount("клас", header) != money:
            fail(f"2027: „{header}“ says it is {'no ' if money else ''}money")
    # The same column where it is money: it takes the row past the old cap.
    for header in ("Клас сума", "Клас прослужено време", "Прослужено време - сума",
                   "Доплащане за прослужено време"):
        paid = dict(row("Лице 2", old + 50, old, base=old), **{"Клас сума": 50.00})
        expect(f"„{header}“ is income", [plain, paid], {B4: (old, None)},
               composition=False, drop=small, rename={"Клас сума": header})
    # A header that says neither, where БРУТО does: it adds up only with the column in, so it
    # is money, on the small sheet and on the full one.
    for header in ("Прослужено време", "Стаж", "Клас прослужено време 0.6%",
                   "Прослужено време за надбавка", "Прослужено време за ДТВ",
                   "Надбавка за прослужено време", "Доп. възн. за прослужено време"):
        paid = dict(row("Лице 2", old + 50, old, base=old), **{"Клас сума": 50.00})
        expect(f"„{header}“ is income by БРУТО, small", [plain, paid], {B4: (old, None)},
               composition=False, drop=small, rename={"Клас сума": header}, texts=("поне",))
        expect(f"„{header}“ is income by БРУТО, full", [plain, paid],
               {B4: (old, old + 50)}, rename={"Клас сума": header})
    # БРУТО that does not add up either way settles nothing: not added, and named.
    loose = dict(row("Лице 2", new + 600, old, base=new + 300), **{"Клас сума": 50.00})
    for kw in ({}, {"drop": small}):
        cov = expect("БРУТО does not settle „Прослужено време“", [plain, loose],
                     {B4: (old, None)}, composition=False,
                     rename={"Клас сума": "Прослужено време"}, **kw)
        text = A.coverage_report([cov])
        if "не се вижда дали „Прослужено време“ е сума" not in text or \
                "„Прослужено време“ не е добавена" not in text:
            fail(f"2027: the coverage does not name the column left out - {text!r}")
    # The same row where the name does say it, or the company has: added, and nothing to ask.
    for header, mapping in (("Клас прослужено време", None),
                            ("Надбавка за прослужено време", None),
                            ("Доп. възн. за прослужено време", None),
                            ("Доплащане за прослужено време и стаж", None),
                            ("Клас за стаж (сума)", None),
                            ("Прослужено време (г.) - сума", None),
                            ("Клас 0.6%", {"columns": {"клас": "Клас 0.6%"}})):
        expect(f"„{header}“ needs no БРУТО to be money", [plain, loose], {B4: (old, None)},
               rename={"Клас сума": header}, texts=(f"поне {new + 350:.2f}",),
               mapping=mapping)
    sick = dict(row("Лице 2", new + 600, old, base=new + 300), **{"Болнични (работодател)": 50.0,
                                                                  "Дни болничен": 2})
    for header in ("Болнични от работодател (2 дни)", "Болнични работодател - първите два дни"):
        expect(f"„{header}“ needs no БРУТО to be money", [plain, sick], {B4: (old, None)},
               rename={"Болнични (работодател)": header}, texts=(f"поне {new + 350:.2f}",))
    # Nothing in the column at all: nothing to ask about, and no check to give up.
    expect("an empty „Прослужено време“", [plain, row("Лице 2", 1600.00, 1600.00)], {},
           rename={"Клас сума": "Прослужено време"})
    # БРУТО adds up with either of two equal amounts: it has not said which one is in it.
    twin = dict(row("Лице 2", 1650.00, 1650.00, base=1600.00, card=50.00), **{"Клас сума": 50.00})
    cov = expect("БРУТО closes with the card or with „Прослужено време“", [plain, twin], {},
                 composition=False, rename={"Клас сума": "Прослужено време"})
    if "не се вижда дали „Прослужено време“" not in A.coverage_report([cov]):
        fail("2027: a БРУТО that closes two ways is read as an answer")
    # Rows that contradict each other settle nothing either.
    split = [paid, dict(row("Лице 3", 1700.00, 1700.00), **{"Клас сума": 12})]
    expect("rows that disagree on „Прослужено време“", [plain] + split, {},
           composition=False, rename={"Клас сума": "Прослужено време"})
    # The days in the name of an amount say what it is paid for, not what it counts.
    for header in ("Болнични от работодател (2 дни)", "Болнични работодател - първите 2 дни",
                   "Болнични работодател - първите два дни"):
        for pay, due in ((old + 90, None), (new + 690, new)):
            expect(f"„{header}“ is income, {pay:.2f}",
                   [plain, row("Лице 2", pay, old, sick=90.00)], {B4: (old, due)},
                   composition=False, drop=small,
                   rename={"Болнични (работодател)": header})
    # Declared by the company, the same header is what the company says it is.
    declared = PF.Mapping({"columns": {"клас": "Прослужено време"}})
    paid = dict(row("Лице 2", old + 50, old, base=old), **{"Клас сума": 50.00})
    book = _y2027_book(os.path.join(tmpdir, "declared.xlsx"), [plain, paid],
                       rename={"Клас сума": "Прослужено време"})
    found, cov = A.check(book, mapping=declared, kid="62", group="3", tzpb=0.4)
    if [(f["id"], f["due"]) for f in found] != [(B4, round(old + 50, 2))] or \
            not cov[0]["composition_ran"]:
        fail(f"2027: a declared „Прослужено време“ is not read as pay - {found}")
    # „Основна“ is the contract salary beside the prorated pay. The accruals then add up to
    # more than БРУТО, and the row is right: insured on all of it, which is the old cap.
    # БРУТО that forgot the leave pay gives the same figures, so the row is named in the
    # coverage and not accused.
    for kw in ({}, {"composition": False, "drop": small},
               {"composition": False, "add": ("Начислено за отработеното",)}):
        name = "small" if "drop" in kw else "unmapped" if "add" in kw else "full"
        for base, leave in ((old, 460.00), (2 * old, 0)):
            contract = dict(row("Лице 2", old, old, base=base), **{"Платен отпуск": leave})
            cov = expect(f"a contract salary of {base:.2f} on a {name} sheet",
                         [plain, contract], {}, **kw)
            if cov["stale_cap_unsettled"] != [3] or \
                    "неустановено за редове 3" not in A.coverage_report([cov]):
                fail(f"2027: the coverage does not name the unsettled row on a {name} "
                     f"sheet - {cov['stale_cap_unsettled']}")
    # The same sum over БРУТО, and БРУТО alone is past the old cap: whichever of the two it
    # is, the row is wrong. What is due is the new cap where БРУТО reaches it, and nothing is
    # called due where it does not.
    for kw in ({}, {"composition": False, "drop": small},
               {"composition": False, "add": ("Отдел",)}):
        for name, part in (("a contract salary and leave", {"Платен отпуск": 750.00}),
                           ("sick pay БРУТО forgot", {"Болнични (работодател)": 90.00,
                                                      "Дни болничен": 2})):
            for gross, due in ((new + 600, new), (old + 50, None)):
                over = dict(row("Лице 2", gross, old), **part)
                expect(f"{name}, БРУТО {gross:.2f}, {'full' if not kw else 'other'} sheet",
                       [plain, over], {B4: (old, due)},
                       texts=("надхвърлят БРУТО", f"поне {gross:.2f}"), **kw)
    # Accruals over БРУТО that do not reach the old cap: no question about the cap.
    cov = expect("accruals over БРУТО, under the old cap",
                 [plain, row("Лице 2", old - 300, old, base=old - 100)], {},
                 composition=False, drop=small)
    if cov["stale_cap_unsettled"]:
        fail(f"2027: a row under the old cap is unsettled - {cov['stale_cap_unsettled']}")
    # Less what may owe nothing. With money in БРУТО that another column explains - and that
    # may be stored as text - БРУТО is no longer all income, and the row can be right.
    for unread in (700.00, "700,00", "700.00 лв.", "1 700.00", "1,700", "1.700,00 EUR"):
        right = dict(row("Лице 2", new + 600, old), **{"Платен отпуск": 700.00,
                                                       "Обезщетение чл. 220": unread})
        cov = expect(f"other pay in БРУТО, {unread!r}", [plain, right], {},
                     composition=False, add=("Обезщетение чл. 220",))
        if cov["stale_cap_unsettled"] != [3]:
            fail(f"2027: other pay in БРУТО: unsettled is {cov['stale_cap_unsettled']}")
    for part in ({"Обезщетение чл. 224": 700.00}, {"Карта (за сметка на работодателя)": 700.00}):
        right = dict(row("Лице 2", new + 600, old), **{"Платен отпуск": 700.00}, **part)
        cov = expect(f"{sorted(part)[0]} in БРУТО beside a contract salary", [plain, right],
                     {A.F10_PRACTICE_NOT_ESTABLISHABLE: (None, None)}
                     if "Карта" in str(part) else {})
        if cov["stale_cap_unsettled"] != [3]:
            fail(f"2027: {part}: unsettled is {cov['stale_cap_unsettled']}")
    # A deduction for absence shown with a minus does not make the contract salary earned.
    absent = dict(row("Лице 2", old, old, base=old + 460), **{"Отсъствия": -460.00})
    expect("a negative column does not close БРУТО", [plain, absent], {}, composition=False,
           add=("Отсъствия",))
    # An unmapped night pay closes БРУТО to the cent: the accruals are accruals.
    for extra in ({"Нощен труд": 100.00}, {"Нощен труд": 60.00, "Дежурства": 40.00}):
        night = dict(row("Лице 2", new + 700, old, base=new + 600), **extra)
        expect(f"{len(extra)} unmapped accruals beside the pay", [plain, night],
               {B4: (old, new)}, composition=False, add=tuple(extra))
    # Another row with leave pay adds up to БРУТО, so this file states accrued pay, and the
    # row whose accruals exceed it has a БРУТО that forgot something. Without such a row, or
    # with one that says the opposite, the question stays open.
    leave = dict(row("Лице 3", 1600.00, 1600.00, base=1400.00), **{"Платен отпуск": 200.00})
    contract = dict(row("Лице 4", 1600.00, 1600.00), **{"Платен отпуск": 200.00})
    short = dict(row("Лице 2", old, old), **{"Платен отпуск": 200.00})
    for kw in ({}, {"composition": False, "drop": small}):
        expect("БРУТО short of the leave, a file of accrued pay", [plain, short, leave],
               {B4: (old, new)}, **kw)
    for others in ([], [contract], [leave, contract]):
        cov = _expect("2027: БРУТО short of the leave, nothing says which file it is",
                      [plain, short] + others, {}, tmpdir, composition=False, drop=small)
        if cov["stale_cap_unsettled"] != [3]:
            fail(f"2027: with {len(others)} other rows unsettled is "
                 f"{cov['stale_cap_unsettled']}")
    # The row's own days settle it: the salary for the days worked, with the leave, is БРУТО
    # to the cent. So „Основна“ is the contract salary and the row is right, whatever the
    # other rows show - and nobody has to compare it by hand.
    def on_salary(gross, days, stated=old, salary=None, **parts):
        """Paid by the day on a contract salary, which is what „Основна“ prints."""
        salary = salary or round(gross * 20 / (20 - (0 if parts else days)), 2)
        return dict(row("Лице 2", gross, stated, base=salary),
                    **{"Отраб. дни": 20 - days, "Дни платен отпуск": days if parts else 0},
                    **parts)

    layouts = ({}, {"composition": False, "drop": small},
               {"composition": False, "add": ("Отдел",)})
    pay = round(old * 4 / 20, 2)
    for kw in layouts:
        for label, person in (
                ("four days of leave", on_salary(old, 4, salary=old, **{"Платен отпуск": pay})),
                ("hired in the middle of the month", on_salary(old, 10)),
                ("four days of leave, length of service for the month",
                 dict(on_salary(old, 4, salary=round(old - 100, 2), **{
                     "Платен отпуск": round((old - 100) * 4 / 20, 2)}), **{"Клас сума": 100.0})),
                ("four days of leave, length of service by the day",
                 dict(on_salary(old, 4, salary=round(old - 100, 2), **{
                     "Платен отпуск": round((old - 100) * 4 / 20 + 20, 2)}),
                      **{"Клас сума": 100.0}))):
            for others in ([], [leave]):
                cov = expect(f"a contract salary, {label}", [plain, person] + others, {}, **kw)
                if cov["stale_cap_unsettled"]:
                    fail(f"2027: a contract salary, {label}: the days settle it and it is "
                         f"still {cov['stale_cap_unsettled']}")
        # On more than the old cap the same row is wrong, by an income that is now exact.
        for gross in (old + 50, new + 600):
            person = on_salary(gross, 4, salary=gross, **{
                "Платен отпуск": round(gross - round(gross * 16 / 20, 2), 2)})
            due = min(gross, new) if gross > new or not kw else None
            expect(f"a contract salary of {gross:.2f}, four days of leave", [plain, person],
                   {B4: (old, due)}, texts=("„Основна“ е договорената заплата", "16 от 20"),
                   silent=("надхвърлят БРУТО",), **kw)
    # The day's rate rounded first and multiplied after gives other cents.
    expect("a contract salary, by a rounded day's rate",
           [dict(plain, **{"Отраб. дни": 21}),
            dict(row("Лице 2", round(round(old / 21, 2) * 17 + 440, 2), old, base=old),
                 **{"Отраб. дни": 17, "Дни платен отпуск": 4, "Платен отпуск": 440.0})],
           {B4: (old, None)}, texts=("„Основна“ е договорената заплата", "17 от 21"),
           composition=False, drop=small)
    # Other pay that БРУТО may hold is not known to be income: with the days it is known to be
    # inside, and not whether it owes contributions. The row is named with the column to ask
    # about. The accruals fit in a БРУТО of 700 more, exceed one of 100 more, it is one row.
    for other in (700.00, 100.00):
        unread = dict(on_salary(old + other, 4, salary=old, **{"Платен отпуск": pay}),
                      **{"Обезщетение чл. 220": other})
        cov = expect(f"a contract salary, and {other:.2f} of other pay in БРУТО",
                     [plain, unread], {}, composition=False, add=("Обезщетение чл. 220",))
        if cov["stale_cap_unsettled"] or \
                cov["stale_cap_unread"] != {3: ["Обезщетение чл. 220"]} or \
                "с „Обезщетение чл. 220“ го надхвърлят" not in A.coverage_report([cov]):
            fail(f"2027: a contract salary beside {other:.2f} of other pay: "
                 f"{cov['stale_cap_unread']}")
    # Length of service for the month, or by the day with the card in: two incomes, no answer.
    twice = dict(on_salary(old + 12.5, 4, salary=old - 50,
                           **{"Платен отпуск": round((old - 50) / 5, 2)}),
                 **{"Клас сума": 62.5, "Карта (за сметка на работодателя)": 12.5})
    cov = expect("the days fit with two incomes", [plain, twice], {F10: (None, None)})
    if cov["stale_cap_unsettled"] != [3]:
        fail(f"2027: two incomes by the days, unsettled is {cov['stale_cap_unsettled']}")
    # Days that do not give БРУТО prove nothing, and neither does an amount in their column.
    for days in ({"Отраб. дни": 17, "Дни платен отпуск": 3}, {"Отраб. дни": 16.5},
                 {"Отраб. дни": 20, "Дни платен отпуск": 4}):
        # Sixteen and a half days would fit to the cent, and is still no count of days.
        due_leave = round(old * 3.5 / 20, 2) if days["Отраб. дни"] == 16.5 else pay
        off = dict(on_salary(old, 4, salary=old, **{"Платен отпуск": due_leave}), **days)
        k2 = {A.K2_AMOUNT_IN_DAY_COLUMN: (None, None)} if days["Отраб. дни"] == 16.5 else {}
        cov = expect(f"days that do not settle it, {days}", [plain, off], k2,
                     composition=False, drop=small)
        if cov["stale_cap_unsettled"] != [3]:
            fail(f"2027: {days}: unsettled is {cov['stale_cap_unsettled']}")

    # Or its tax and its net do: both worked out from the accruals, so it is БРУТО that leaves
    # the leave out. Two figures against one cell.
    def paid_in_full(**kw):
        whole = row("Лице 2", old + 200, old, base=old, **kw)
        return dict(whole, **{"БРУТО": old, "Платен отпуск": 200.00})

    def off(person):
        """What I1 says of it: the net against the wrong БРУТО."""
        return {I1: (person["НЕТО преди удръжки"], round(person["НЕТО преди удръжки"] - 200, 2))}

    for kw in layouts:
        for label, extra in (("plain", {}), ("child relief", {"child_relief": 100.00})):
            person = paid_in_full(**extra)
            cov = expect(f"tax and net from the accruals, {label}", [plain, person],
                         {B4: (old, new), **off(person)}, texts=("сгрешено е БРУТО",), **kw)
            if cov["stale_cap_unsettled"]:
                fail(f"2027: tax and net from the accruals, {label}: still unsettled")
        # Without the subtotal the final net says the same.
        person = paid_in_full()
        expect("tax and net from the accruals, no subtotal", [plain, person], {B4: (old, new)},
               composition=not kw, **dict({k: v for k, v in kw.items() if k != "composition"},
                                          drop=kw.get("drop", ()) + ("НЕТО преди удръжки",)))
        # One of the two alone may be the wrong figure itself.
        person, base = paid_in_full(), row("Лице 2", old, old)
        for key in ("Данъчна основа", "НЕТО преди удръжки"):
            half = dict(person, **{key: base[key]})
            if key == "НЕТО преди удръжки":
                half["ДДФЛ"], half["НЕТО за изплащане"] = base["ДДФЛ"], base["НЕТО за изплащане"]
            cov = expect(f"„{key}“ from БРУТО, the other from the accruals", [plain, half],
                         {} if key == "НЕТО преди удръжки" else off(person), **kw)
            if cov["stale_cap_unsettled"] != [3]:
                fail(f"2027: „{key}“ from БРУТО: unsettled is {cov['stale_cap_unsettled']}")
        # Nor does one that closes with neither leave the other to answer alone.
        for key in ("Данъчна основа", "НЕТО преди удръжки"):
            stray = dict(person, **{key: round(person[key] - 5, 2)})
            if key == "НЕТО преди удръжки":
                stray["НЕТО за изплащане"] = stray[key]
            cov = expect(f"„{key}“ from neither, the other from the accruals", [plain, stray],
                         {I1: (stray["НЕТО преди удръжки"], off(person)[I1][1])}, **kw)
            if cov["stale_cap_unsettled"] != [3]:
                fail(f"2027: „{key}“ from neither: unsettled is {cov['stale_cap_unsettled']}")
        # Sick pay is not taxed, so a base without it fits БРУТО that forgot it and the
        # accruals alike, and shows nothing.
        ill = row("Лице 2", old, old)
        ill.update({"Болнични (работодател)": 90.0, "Дни болничен": 2, "Отраб. дни": 18,
                    "НЕТО преди удръжки": round(ill["НЕТО преди удръжки"] + 90, 2),
                    "НЕТО за изплащане": round(ill["НЕТО за изплащане"] + 90, 2)})
        cov = expect("a base that fits БРУТО and the accruals", [plain, ill],
                     {I1: (ill["НЕТО преди удръжки"], round(ill["НЕТО преди удръжки"] - 90, 2))},
                     **kw)
        if cov["stale_cap_unsettled"] != [3]:
            fail(f"2027: a base that fits both: unsettled is {cov['stale_cap_unsettled']}")
    # Days that say one thing and a net that says the other: no answer.
    both = dict(row("Лице 2", old + pay, old, base=old),
                **{"БРУТО": old, "Платен отпуск": pay, "Отраб. дни": 16, "Дни платен отпуск": 4})
    for others in ([], [leave]):         # and the other rows do not break the tie
        cov = expect("days and net that contradict each other", [plain, both] + others,
                     {I1: (both["НЕТО преди удръжки"],
                           round(both["НЕТО преди удръжки"] - pay, 2))})
        if cov["stale_cap_unsettled"] != [3] or \
                "Нито дните" not in A.coverage_report([cov]):
            fail(f"2027: days against net: unsettled is {cov['stale_cap_unsettled']}")

    # -------------------- what may explain the same figures otherwise blocks the finding
    # The other rows state accrued pay, and still this one is right: what its accruals exceed
    # БРУТО by is a deduction that is on the sheet, whatever its sign and whoever reads it.
    def asked(label, rows, columns=(), unsettled=False, expected=None, **kw):
        cov = expect(label, rows, expected or {}, **kw)
        got = (cov["stale_cap_unsettled"], cov["stale_cap_unread"])
        if got != ([3] if unsettled else [], {3: list(columns)} if columns else {}):
            fail(f"2027: {label}: the coverage names {got}")
        return cov

    for header, amount in (("Удръжка за отсъствия", 100.00), ("Удръжка за отсъствия", -100.00),
                           ("Удръжка от заплата за неплатен отпуск", 100.00)):
        # The last is a supplement of exactly as much: БРУТО may leave out the one or take
        # off the other, and the same figures come of both.
        for salary, klas in ((old + 100, 0), (old + 42.5, 57.5), (old, 100.00)):
            cut = dict(row("Лице 2", old, old, base=salary),
                       **{"Клас сума": klas, header: amount})
            for kw in ({"composition": False}, {"mapping": {"ignore": [header]}}):
                asked(f"„{header}“ {amount:.0f}, accrued pay elsewhere, "
                      f"{'ignored' if 'mapping' in kw else 'unread'}", [plain, cut, leave],
                      unsettled=True, add=(header,), **kw)
    # Nor is it a deduction where nothing on the sheet says so: named, no figure.
    asked("a gap in БРУТО that no accrual is", [plain, row("Лице 2", old, old, base=old + 100),
                                                leave], unsettled=True)
    # A deduction beside a payment that owes nothing: БРУТО is above the accruals by the
    # difference, and they are not all earned.
    for sign in (1, -1):
        off_and_on = dict(row("Лице 2", old + 272.10, old, base=old + 118.70),
                          **{"Отсъствия": sign * 118.70, "Обезщетение чл. 222": 272.10})
        asked(f"a deduction and other pay, neither read, {sign}", [plain, off_and_on, leave],
              columns=["Отсъствия", "Обезщетение чл. 222"][sign < 0:], composition=False,
              add=("Отсъствия", "Обезщетение чл. 222"))
        # With night pay as well, one taken off and two added; and with a few cents nothing
        # explains, where the one with a minus is still taken off.
        for night_pay, stray in ((60.00, 0), (0, 5.55)):
            if stray and sign > 0:
                continue
            three = dict(row("Лице 2", old + 272.10 + stray, old, base=old + 118.70 - night_pay),
                         **{"Отсъствия": sign * 118.70, "Обезщетение чл. 222": 272.10,
                            "Нощен труд": night_pay})
            names = [h for h in ("Отсъствия", "Обезщетение чл. 222", "Нощен труд")
                     if three[h] > 0]
            asked(f"the same, night pay {night_pay:.0f}, unexplained {stray}, {sign}",
                  [plain, three, leave], columns=names, composition=False,
                  add=("Отсъствия", "Обезщетение чл. 222", "Нощен труд"))
    # Night pay nobody has named takes the days worked past the old cap: not silently right.
    night = dict(row("Лице 2", 2400.00, old, base=2500.00),
                 **{"Отраб. дни": 18, "Нощен труд": 150.00})
    said = asked("the days give БРУТО only with an unread column", [plain, night],
                 columns=["Нощен труд"], composition=False, add=("Нощен труд",))
    if "Ако върху тази сума се дължат вноски, таванът е стар" not in A.coverage_report([said]):
        fail("2027: the coverage does not say what the unread column decides")
    # Seven such columns are not read out one by one.
    seven = [f"Плащане {n}" for n in range(1, 8)]
    said = asked("accrued pay and seven unread columns",
                 [plain, dict(row("Лице 2", old + 100, old, base=old - 40),
                              **{h: 20.00 for h in seven})],
                 columns=seven, composition=False, add=tuple(seven))
    text = A.coverage_report([said])
    if "„Плащане 5“ и още 2 колони го надхвърлят" not in text or "„Плащане 6“ и" in text:
        fail("2027: the coverage reads out every unread column")
    # The same of accrued pay: with the column in, БРУТО closes and is past the old cap. The
    # composition pass has the same question and does not answer it with another figure.
    # A card that БРУТО leaves out takes nothing off it.
    for card, gross in ((0, old + 100), (30.00, old + 10)):
        late = dict(row("Лице 2", gross, old, base=gross - 150, card=card),
                    **{"Нощен труд": 150.00})
        for kw in ({"composition": False}, {"mapping": {"ignore": ["Нощен труд"]}}):
            asked(f"accrued pay and {'ignored' if 'mapping' in kw else 'unread'} night pay, "
                  f"card {card:.0f}", [plain, late], columns=["Нощен труд"],
                  add=("Нощен труд",),
                  expected={F10: (None, None)} if card and "mapping" in kw else None, **kw)
    # Two of them: the accruals fit in БРУТО although „Основна“ is the contract salary, and
    # what is earned is the least that the row can mean.
    two = dict(row("Лице 2", old + 150, old, base=2000.00),
               **{"Отраб. дни": 16, "Дни платен отпуск": 4, "Платен отпуск": 400.00,
                  "Нощен труд": 300.00, "Обезщетение чл. 220": 150.00})
    extra = ("Нощен труд", "Обезщетение чл. 220")
    for kw in ({"composition": False}, {"mapping": {"ignore": list(extra)}}):
        asked("a contract salary under a БРУТО with two unnamed payments", [plain, two],
              columns=extra, add=extra, **kw)
    # So does one the company told the script to leave aside: it is left aside, and БРУТО
    # still holds it. No finding for the company that ignores a payment owing nothing.
    aid = dict(row("Лице 2", 2500.00, old, base=2300.00),
               **{"Отраб. дни": 16, "Дни платен отпуск": 4, "Платен отпуск": 460.00,
                  "Помощ по КТД": 200.00})
    asked("other pay in an ignored column", [plain, aid], columns=["Помощ по КТД"],
          mapping={"ignore": ["Помощ по КТД"]}, add=("Помощ по КТД",))
    asked("other pay in an unread column", [plain, aid], columns=["Помощ по КТД"],
          composition=False, add=("Помощ по КТД",))
    # An ignored column that is no part of БРУТО, as other rows show, changes nothing.
    cost = "Общ разход за фирмата"
    for gross in (new + 600, old + 50):
        dear = dict(row("Лице 2", gross, old, base=gross - 30), **{"Клас сума": 30.00,
                                                                   cost: 440.00})
        asked(f"an employer's cost is no part of БРУТО {gross:.2f}",
              [dict(plain, **{cost: 285.00}), dear], mapping={"ignore": [cost]}, add=(cost,),
              expected={B4: (old, min(gross, new))})
        # Taken for a part of БРУТО it would leave too little of it to pass the old cap.
        over = dict(row("Лице 2", gross, old), **{"Платен отпуск": 200.00, cost: 440.00})
        asked(f"accruals over a БРУТО of {gross:.2f}, an employer's cost beside it",
              [dict(plain, **{cost: 285.00}), over], mapping={"ignore": [cost]}, add=(cost,),
              expected={B4: (old, new if gross > new else None)})
        # And by its name, where no other row has shown it: contributions are never pay.
        for header in ("Вноски работодател ДОО+ТЗПБ", "Осигуровки за сметка на работодателя",
                       "Доход ДЗПО-УПФ"):
            by_name = dict(over, **{cost: 0, header: 440.00})
            asked(f"„{header[:28]}“ beside a БРУТО of {gross:.2f}", [plain, by_name],
                  composition=False, add=(header,),
                  expected={B4: (old, new if gross > new else None)})
    # A voluntary fund paid by the employer is a benefit, and БРУТО may hold it.
    fund = "Вноски за доброволно пенсионно осигуряване от работодателя"
    asked("a voluntary fund may be in БРУТО",
          [plain, dict(row("Лице 2", old + 50, old), **{"Платен отпуск": 200.00, fund: 60.00})],
          composition=False, add=(fund,), unsettled=True)
    # Rows that exceed БРУТО by a deduction on the sheet are no contract salaries, and a row
    # whose own columns add up is not overruled by the others: here it is exactly right.
    cuts = [dict(row(f"Лице {n}", 1600.00, 1600.00, base=1500.00 + n),
                 **{"Платен отпуск": 200.00, "Отсъствия": -100.00 - n}) for n in (3, 4)]
    sums = dict(row("Лице 2", old, old, base=old - 350),
                **{"Отраб. дни": 18, "Дни платен отпуск": 2, "Платен отпуск": 200.00,
                   "Нощен труд": 150.00})
    odd = dict(row("Лице 5", 1500.00, 1500.00, base=1500.00), **{"Платен отпуск": 150.00})
    for others in (cuts, [odd]):
        left = ("Нощен труд", "Отсъствия")
        _, findings, cov = _findings([plain, sums] + others, tmpdir, add=left,
                                     mapping={"ignore": list(left)})
        # The other rows get an F1 each: the composition pass cannot see the ignored column.
        if [f for f in findings if f["row"] == 3] or cov["stale_cap_unsettled"]:
            fail(f"2027: the row's own sum against {len(others)} other rows: "
                 f"{[f['text'] for f in findings if f['row'] == 3]}")
    # Nor do they make a contract salary of it where its own sum does not close: the accruals
    # are the floor they always were. (Paid for leave of another month, so no day is missing.)
    floor = dict(row("Лице 2", old + 233.33, old, base=old), **{"Платен отпуск": 200.00,
                                                                 "Обезщетение чл. 222": 400.00})
    asked("rows with a deduction say nothing of the others", [plain, floor] + cuts,
          composition=False, add=("Отсъствия", "Обезщетение чл. 222"),
          expected={B4: (old, None)})
    # Where they do show a contract salary, this row's is one too: with two payments and a
    # deduction nobody has named, and no row that worked the whole month, only БРУТО is left.
    paid_by_month = dict(row("Лице 2", 2677.67, old, base=2396.27), **{
        "Отраб. дни": 17, "Дни платен отпуск": 1, "Платен отпуск": 119.81, "Клас сума": 65.72,
        "Нощен труд": 77.64, "Обезщетение чл. 222": 377.67, "Отсъствия": 239.63})
    asked("a contract salary, as the other rows show", [
        dict(contract, **{"Отраб. дни": 16, "Дни платен отпуск": 2}), paid_by_month],
        unsettled=True, composition=False,
        add=("Нощен труд", "Обезщетение чл. 222", "Отсъствия"))
    # Declared to the cent with the ignored night pay in: nothing to ask, nothing to accuse.
    exact = dict(row("Лице 2", old, old, base=old - 150), **{"Нощен труд": 150.00})
    asked("the old cap is the row's own sum with an ignored column", [plain, exact],
          mapping={"ignore": ["Нощен труд"]}, add=("Нощен труд",))
    # чл. 224 pay inside БРУТО, as it usually is: accounted for, so the due is exact.
    expect("чл. 224 pay inside БРУТО", [plain, row("Лице 2", new + 1100, old, comp_224=500.00)],
           {B4: (old, new)})
    # чл. 224 pay that БРУТО leaves out, by mistake or by layout: the accruals are БРУТО to
    # the cent, so they are accruals, and the old cap is still the old cap.
    for kw in ({}, {"composition": False, "add": ("Кол. 14 (стара)",)}):
        apart = dict(row("Лице 2", new + 600, old), **{"Обезщетение чл. 224": 500.00})
        expect("чл. 224 pay outside БРУТО, " + ("unmapped" if kw else "full") + " sheet",
               [plain, apart], {B4: (old, new)}, **kw)
    # Money in БРУТО that no recognised column explains: the finding, no due figure.
    expect("accruals short of БРУТО", [plain, row("Лице 2", new + 600, old, base=new + 300)],
           {B4: (old, None)}, texts=("не се затварят с БРУТО",), silent=("дължимо",))
    # Only a bonus takes it past the old cap, and a bonus can belong to earlier months.
    bonus = lambda pay: dict(row("Лице 2", pay + 300, old, base=pay),  # noqa: E731
                             **{"Бонус": 300.00})
    expect("the old cap, exceeded only with the bonus in", [plain, bonus(old - 100)],
           {B4: (old, None)}, texts=("само бонусът (300.00)", "чл. 6, ал. 2 КСО"),
           silent=("дължимо",))
    expect("the old cap, exceeded without the bonus too", [plain, bonus(new + 100)],
           {B4: (old, new)})
    # Nothing to compare the cap with: said, not passed over.
    cov = expect("no accruals column", [plain], {}, composition=False,
                 drop=("Основна за отработеното",))
    if cov["stale_cap_check"] != "none" or \
            "не е проверен — няма колона" not in A.coverage_report([cov]):
        fail(f"2027: the coverage does not say the old cap was not checked - "
             f"{cov['stale_cap_check']}")
    # Inside 2026 there is no year boundary to report on.
    cov = expect("June 2026 says nothing about it", [row("Лице 1", 1500.00, 1500.00)], {},
                 composition=False, drop=small, title="06.2026")
    if "предходна година" in A.coverage_report([cov]):
        fail("2026: the coverage names the year-boundary check on a 2026 sheet")

    # ------------------------------------------- the cap as the limit of what F1 asks for
    for title, limit in (("01.2027", new), ("09.2026", old)):
        # Declared low on an income over the cap: what is due is the cap.
        expect(f"{title}: under-declared over the cap",
               [plain, row("Лице 2", limit + 1100, 2000.00)], {F1: (2000.00, limit)},
               title=title, texts=("ограничено до максималния",))
        # Exactly the cap: correct, and nothing to report.
        expect(f"{title}: at the cap", [plain, row("Лице 2", limit + 1100, limit)], {},
               title=title)
        # Over the cap: one finding, not B4 for the cap beside F1 for the accruals.
        expect(f"{title}: declared over the cap",
               [plain, row("Лице 2", limit + 1100, limit + 100)],
               {B4: (limit + 100, limit)}, title=title)
        # Over the cap on an income that never reaches it: due is the income.
        expect(f"{title}: declared over the cap, income under it",
               [plain, row("Лице 2", 1900.00, limit + 100)],
               {B4: (limit + 100, 1900.00)}, title=title)
    # Inside a split year the other half's cap is enough on its own.
    expect("09.2026: the first half's cap", [plain, row("Лице 2", old + 100, older)],
           {B4: (older, old)}, title="09.2026")
    # A cap that did not change with the year: the row at it is right, not stale.
    real = A.R.earlier_periods
    A.R.earlier_periods = lambda *a: [new]
    try:
        for kw in ({}, {"composition": False, "drop": small}):
            expect("the same cap two years running, " + ("small" if kw else "full")
                   + " layout", [plain, row("Лице 2", new + 600, new)], {}, **kw)
    finally:
        A.R.earlier_periods = real
    # No cap for the period: a capped row and an understated one are the same figure.
    for title in ("12.2025", "01.2028"):
        cov = expect(f"{title}: no cap on record, a row at some cap",
                     [plain, row("Лице 2", 5130.00, 4130.00)], {}, composition=False,
                     title=title)
        if "няма максимален осигурителен доход" not in A.coverage_report([cov]):
            fail(f"{title}: the coverage does not say why the composition was not checked")

    # ------------------------------------------------ where the file shows the voucher tax
    tax = 3.34
    for layout in ("before", "after", "inside"):
        person = lambda n, pay=1600.00, **kw: row(  # noqa: E731
            f"Лице {n}", pay, pay, voucher_tax=tax, layout=layout, **kw)
        expect(f"voucher tax {layout} the subtotal/ДДФЛ, alone", [plain, person(2)], {})
        # The other rows say where this sheet puts it, so a row with a wrong subtotal is
        # one wrong cell and the due figure is this layout's.
        good = person(3)
        wrong = dict(good, **{"НЕТО преди удръжки":
                              round(good["НЕТО преди удръжки"] - 10, 2)})
        pre = good["НЕТО преди удръжки"]
        expect(f"voucher tax {layout}: one wrong subtotal", [plain, person(2, 1700.0), wrong],
               {I1: (round(pre - 10, 2), pre)},
               texts=("данък ваучери 3.34",) if layout == "before" else ())
        # An empty ДДФЛ cell: the chain from the subtotal on is still this layout's.
        blank = dict(person(3), **{"ДДФЛ": None})
        expect(f"voucher tax {layout}: an empty ДДФЛ cell", [person(2, 1700.0), blank], {})
        # Taken once more than it is owed.
        twice = person(3)
        net = twice["НЕТО за изплащане"]
        twice["НЕТО за изплащане"] = round(net - tax, 2)
        expect(f"voucher tax {layout}: withheld twice", [person(2, 1700.0), twice],
               {I1: (round(net - tax, 2), net)})
    # Alone on the sheet the row still shows it: before the subtotal and again after it.
    twice = row("Лице 2", 1600.00, 1600.00, voucher_tax=tax, layout="before")
    net = twice["НЕТО за изплащане"]
    twice["НЕТО за изплащане"] = round(net - tax, 2)
    expect("voucher tax withheld twice, no other row to read", [plain, twice],
           {I1: (round(net - tax, 2), net)})
    # Shown in its own column and not withheld: ДДФЛ is 10% of the base and no more, so it
    # is not in there either. The law gives until the end of the next month, so with no
    # other row to show the file withholds it, the coverage names the row - not a finding.
    unwithheld = dict(row("Лице 2", 1600.00, 1600.00), **{"Данък ваучери": tax})
    net = unwithheld["НЕТО за изплащане"]

    def named(label, rows, want, expected=None, **kw):
        cov = expect(label, rows, expected or {}, **kw)
        said = "ваучери, който не се вижда в нетото" in A.coverage_report([cov])
        if cov["voucher_tax_unwithheld"] != want or said != bool(want):
            fail(f"2027: {label}: the coverage names {cov['voucher_tax_unwithheld']} as not "
                 f"withheld, expected {want}")

    named("voucher tax shown but not withheld", [plain, unwithheld], [3])
    named("no voucher tax anywhere", [plain], [])
    # No taxable base in the file: inside ДДФЛ or not withheld, and nothing says which.
    named("voucher tax shown, no taxable base to compare with",
          [plain, dict(unwithheld, **{"Данъчна основа": None})], [3])
    # Others on the sheet do withhold it: a finding, and still no due figure.
    for layout in ("before", "after"):
        named(f"voucher tax {layout}, one row not withheld",
              [row("Лице 1", 1500.00, 1500.00, voucher_tax=tax, layout=layout), unwithheld],
              [], {I1: (net, None)}, texts=("чл. 65, ал. 18", "данъкът върху ваучерите 3.34"))
    # The base stated before the child relief, ДДФЛ after it: 10% of the difference is
    # still 10%, with the tax withheld or not.
    relief = lambda **kw: (lambda r: dict(  # noqa: E731
        r, **{"Данъчна основа": round(r["Данъчна основа"] + 416.66, 2)}))(
            row("Лице 2", 1600.00, 1600.00, child_relief=416.66, **kw))
    named("not withheld, base before the relief",
          [plain, dict(relief(), **{"Данък ваучери": tax})], [3])
    for layout in ("before", "after", "inside"):
        named(f"voucher tax {layout}, base before the relief",
              [plain, relief(voucher_tax=tax, layout=layout)], [])
    # A refund of what was withheld in excess is the same column with a minus.
    for layout in ("before", "after", "inside"):
        back = row("Лице 2", 1600.00, 1600.00, voucher_tax=-7.16, layout=layout)
        named(f"a refund of voucher tax, {layout}", [plain, back], [])
        wrong = dict(back, **{"НЕТО за изплащане": round(back["НЕТО за изплащане"] - 5, 2)})
        due = back["НЕТО за изплащане"]
        named(f"a refund of voucher tax, {layout}, wrong net", [plain, back, wrong], [],
              {I1: (round(due - 5, 2), due)})
        # The refund row is what shows where this file puts the tax.
        pre = back["НЕТО преди удръжки"]
        wrong = dict(back, **{"Име": "Лице 3", "НЕТО преди удръжки": round(pre - 10, 2)})
        named(f"a refund of voucher tax, {layout}, wrong subtotal", [plain, back, wrong], [],
              {I1: (round(pre - 10, 2), pre)})
    # The refund missing from the net: the person is owed it, nobody is late withholding.
    back = dict(row("Лице 2", 1600.00, 1600.00), **{"Данък ваучери": -7.16})
    named("a refund missing from the net", [plain, back], [3])
    for layout in ("before", "after"):
        named(f"a refund missing from the net, tax {layout}",
              [row("Лице 1", 1500.00, 1500.00, voucher_tax=tax, layout=layout), back], [],
              {I1: (net, None)},
              texts=("без да е добавен възстановеният данък върху ваучерите 7.16",),
              silent=("-7.16", "чл. 65", "удържан"))

    # -------------------- a column that may be the voucher tax or something beside it
    maybe = ("Данък върху ваучери за сметка на работодателя", "Данък ваучери (работодател)",
             "Окончателен данък - социални разходи (ваучери)", "Ваучери над 102.26 (за данък)",
             "Данък върху разходите (ваучери)")
    for header in maybe + ("Ваучери над 102.26 - данък 7%",):
        for layout in ("before", "after", "inside"):
            # The nets close only with it: it is the tax, and a wrong net is one figure.
            taxed = [row(f"Лице {n}", 1500.00 + n, 1500.00 + n, voucher_tax=6.84,
                         layout=layout) for n in (1, 2)]
            pre = taxed[1]["НЕТО за изплащане"]
            wrong = dict(taxed[1], **{"Име": "Лице 3", "НЕТО за изплащане": round(pre - 5, 2)})
            for rows, want in ((taxed, {}), (taxed + [wrong],
                                             {I1: (round(pre - 5, 2), pre)})):
                cov = expect(f"„{header[:32]}“ withheld {layout}", rows, want,
                             rename={"Данък ваучери": header})
                if (cov["voucher_tax_read"] == header) != (header in maybe) or \
                        cov["voucher_tax_open"]:
                    fail(f"2027: „{header}“ {layout}: read as {cov['voucher_tax_read']}, "
                         f"open {cov['voucher_tax_open']}")
                if header in maybe and f"„{header}“ е четена като удържания" \
                        not in A.coverage_report([cov]):
                    fail(f"2027: the coverage does not say „{header}“ was read as the tax")
    # The income tax and the final tax told apart by their rates alone.
    for first, second in (("ДДФЛ 10%", "ДДФЛ 7%"), ("ДДФЛ", "Данък 7%"),
                          ("Данък 10%", "Данък 7%"), ("Удържан ДДФЛ", "ДДФЛ (7%)")):
        for layout in ("before", "after", "inside"):
            taxed = [row(f"Лице {n}", 1500.00 + n, 1500.00 + n, voucher_tax=6.84,
                         layout=layout) for n in (1, 2)]
            cov = expect(f"„{first}“ and „{second}“, {layout}", taxed, {},
                         rename={"ДДФЛ": first, "Данък ваучери": second})
            if cov["voucher_tax_read"] != second:
                fail(f"2027: „{second}“ {layout}: read as {cov['voucher_tax_read']}")
    for header in maybe:
        # The nets close without it: not withheld here, whatever it is, and no error.
        beside = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n), **{"Данък ваучери": 97.74})
                  for n in (1, 2)]
        pre = beside[1]["НЕТО за изплащане"]
        wrong = dict(beside[1], **{"Име": "Лице 3", "НЕТО за изплащане": round(pre - 5, 2)})
        for rows, want in ((beside, {}), (beside + [wrong], {I1: (round(pre - 5, 2), pre)}),
                           # Alone, the wrong net says nothing about the column either.
                           ([plain, wrong], {I1: (round(pre - 5, 2), None)})):
            cov = expect(f"„{header[:32]}“ not in the net, {len(want)} wrong", rows, want,
                         composition=False, rename={"Данък ваучери": header})
            if cov["voucher_tax_open"] != [header] or cov["voucher_tax_unwithheld"] or \
                    f"не се вижда дали „{header}“" not in A.coverage_report([cov]):
                fail(f"2027: „{header}“ is not named as open - {cov['voucher_tax_open']}")
    # A column the nets have settled is not unread, so it stops no other check.
    for names in [{"Данък ваучери": h} for h in maybe + ("Удръжка за данък ваучери",)] + [
            {"ДДФЛ": "ДДФЛ 10%", "Данък ваучери": "ДДФЛ 7%"}]:
        taxed = [row(f"Лице {n}", 1500.00 + n, 1500.00 + n, voucher_tax=6.84) for n in (1, 2)]
        expect(f"insurable income short under {sorted(names.values())}"[:58],
               taxed + [row("Лице 3", 1900.00, 1700.00, voucher_tax=6.84)],
               {F1: (1700.00, 1900.00)}, rename=names)
    # One row short by the same amount for another reason does not outvote the others: it
    # is the one that is wrong, and the rows that close without the column are right.
    for header, amount, many in (("Ваучери над 102.26 (за данък)", 97.74, 6),
                                 ("Данък върху разходите (ваучери)", 5.00, 10)):
        rows = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n), **{header: amount})
                for n in range(many)]
        net = rows[-1]["НЕТО за изплащане"]
        rows[-1].update({"НЕТО за изплащане": round(net - amount, 2), "Такса": amount})
        cov = expect(f"one row against {many - 1} about „{header[:24]}“", rows,
                     {I1: (round(net - amount, 2), net)}, composition=False,
                     add=(header, "Такса"), drop=("Данък ваучери",))
        if cov["voucher_tax_read"] or cov["voucher_tax_open"] != [header]:
            fail(f"2027: one row made „{header}“ the tax")
    # Two against two: neither, and no figure is called due over the column.
    rows = [row(f"Лице {n}", 1500.00 + n, 1500.00 + n, voucher_tax=6.84) for n in (1, 2)] + [
        dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n), **{"Данък ваучери": 6.84})
        for n in (3, 4)]
    cov = expect("the nets are split over a column", rows, {}, composition=False,
                 rename={"Данък ваучери": "Данък ваучери (работодател)"})
    if cov["voucher_tax_read"] or not cov["voucher_tax_open"]:
        fail("2027: a split vote is read as an answer")
    # No subtotal in the file: the final net alone shows the tax.
    for header in ("Удръжка за данък ваучери", "Данък ваучери (работодател)"):
        for layout in ("after", "inside"):
            taxed = [row(f"Лице {n}", 1500.00 + n, 1500.00 + n, voucher_tax=6.84,
                         layout=layout) for n in (1, 2)]
            cov = expect(f"„{header}“ {layout}, no subtotal", taxed, {},
                         rename={"Данък ваучери": header}, drop=("НЕТО преди удръжки",))
            if cov["voucher_tax_read"] != header:
                fail(f"2027: „{header}“ {layout}, no subtotal: not read as the tax")
    # The company's own tax beside the person's: no second one, and the file is audited.
    for header in ("Данък върху разходите за карти и ваучери", "Данък карти и ваучери",
                   "Социални разходи (ваучери) - данък 10%",
                   "Ваучери за сметка на работодателя - данък"):
        person = dict(row("Лице 2", 1600.00, 1600.00, voucher_tax=6.84), **{header: 5.00})
        path = _y2027_book(os.path.join(tmpdir, "own.xlsx"), [plain, person], add=(header,))
        blocking = PF.all_signals(PF.analyse(path, None, "62", "3", 0.4)) & PF.BLOCKING
        expect(f"„{header}“ beside the person's tax", [plain, person], {}, composition=False,
               add=(header,))
        if blocking:
            fail(f"2027: „{header}“ beside the person's tax blocks the file: {blocking}")
    # Beside a column that is the tax by name, such a column is the other thing.
    both = dict(row("Лице 2", 1600.00, 1600.00, voucher_tax=tax),
                **{"Данък върху разходите (ваучери)": 5.00})
    cov = expect("the tax beside the company's own", [plain, both], {}, composition=False,
                 add=("Данък върху разходите (ваучери)",))
    if cov["voucher_tax_open"] or cov["voucher_tax_read"]:
        fail("2027: the company's own tax is asked about beside the person's")

    # A wrong subtotal and nothing on the sheet to say which side it is on: a finding,
    # both figures named and neither called the due one.
    wrong = row("Лице 2", 1600.00, 1600.00, voucher_tax=tax)
    pre = wrong["НЕТО преди удръжки"]
    wrong.update({"НЕТО преди удръжки": round(pre - 10, 2),
                  "НЕТО за изплащане": round(pre - 10, 2)})
    expect("wrong subtotal, placement unknown", [plain, wrong],
           {I1: (round(pre - 10, 2), None)},
           texts=(f"{pre:.2f}", f"{pre - tax:.2f}", "не се вижда"))
    # The same with no taxable base in the file: the other row's net is short of nothing,
    # which is a tax inside ДДФЛ or one never withheld - no proof of where this file puts
    # it, so the wrong row still has two possible figures. And that other row is silent.
    closed = dict(row("Лице 3", 1700.00, 1700.00, voucher_tax=tax, layout="inside"),
                  **{"Данъчна основа": None})
    expect("placement unknown, no taxable base in the file",
           [closed, dict(wrong, **{"Данъчна основа": None})],
           {I1: (round(pre - 10, 2), None)}, texts=("не се вижда",))
    # And with no voucher tax anywhere: one wrong cell is one finding here too.
    wrong = dict(plain, **{"НЕТО преди удръжки": round(plain["НЕТО преди удръжки"] - 10, 2)})
    expect("wrong subtotal, no voucher tax", [wrong],
           {I1: (wrong["НЕТО преди удръжки"], plain["НЕТО преди удръжки"])})
    expect("child relief in the monthly base",
           [plain, row("Лице 2", 1600.00, 1600.00, child_relief=100.00)], {})


def run_known_income(tmpdir, cases=200):
    """January sheets with one person declared at exactly December's cap, whose true income
    is drawn first and the columns written from it: a contract or an accrued salary, leave,
    a deduction for absence with either sign, night pay and a payment that owes nothing,
    each unread or ignored by the mapping. The hand-built rows above hold one or two of these
    at a time, and it was other combinations of them that accused a correct row.

    F1 on the other rows is not asked about: pay in a column the mapping ignores, and a
    contract salary for part of a month, are what the composition pass cannot see.
    """
    old = A.R.for_period(A.SKILL_DIR, "max_insurable", 2026, 12)
    new = A.R.for_period(A.SKILL_DIR, "max_insurable", 2027, 1)
    night, aid, cut, cost = extra = ("Нощен труд", "Обезщетение чл. 222",
                                     "Удръжка за отсъствия", "Вноски работодател ДОО+ТЗПБ")
    said, wrong_rows = Counter(), 0

    def person(rng, name, contract, sign, income, stated):
        leave_days, absent = rng.choice((0, 1, 2, 3, 4)), rng.choice((0, 0, 1, 2))
        paid = {night: rng.choice((0, round(rng.uniform(20, 220), 2))),
                aid: rng.choice((0, round(rng.uniform(50, 400), 2)))}
        klas = rng.choice((0, round(rng.uniform(20, 150), 2)))
        card = rng.choice((0, 30.00))
        by_days = round(income - paid[night] - klas, 2)      # the work and the leave
        salary = round(by_days * 20 / (20 - absent), 2)
        leave = round(salary * leave_days / 20, 2)
        off = round(salary - by_days, 2)
        shown = salary if contract else round(by_days - leave + off, 2)
        out = _y2027_row(name, round(income + paid[aid], 2), stated, base=shown, card=card)
        out.update({"Отраб. дни": 20 - leave_days - absent, "Дни платен отпуск": leave_days,
                    "Платен отпуск": leave, "Клас сума": klas, cut: sign * off,
                    cost: round(stated * 0.19, 2), **paid})
        return out

    for seed in range(cases):
        rng = random.Random(f"known income {seed}")
        contract, sign, wrong = rng.random() < 0.5, rng.choice((1, -1)), rng.random() < 0.5
        income = round(old + rng.choice((rng.uniform(3, 95), rng.uniform(100, 900))), 2) \
            if wrong else old
        rows = [person(rng, f"Лице {n}", contract, sign, pay, pay) for n, pay in enumerate(
            round(rng.uniform(900, 2200), 2) for _ in range(rng.choice((1, 2, 4))))]
        rows.append(person(rng, "Лице X", contract, sign, income, old))
        rng.shuffle(rows)
        at = 2 + [r["Име"] for r in rows].index("Лице X")
        mapped = rng.random() < 0.5
        path = _y2027_book(os.path.join(tmpdir, "known.xlsx"), rows, add=extra)
        findings, coverage = A.check(
            path, PF.Mapping({"ignore": list(extra)} if mapped else {}), "62", "3", 0.4)
        about = [f for f in findings if f["id"] == A.B4_ABOVE_MAX_INSURABLE or (
            f["id"] == A.F1_INSURABLE_UNEXPLAINED and f["row"] == at)]
        named = at in coverage[0]["stale_cap_unsettled"] or at in coverage[0]["stale_cap_unread"]
        where = f"2027 known income, case {seed}: {income:.2f} declared as {old:.2f}"
        if [f for f in about if f["row"] != at or not wrong]:
            fail(f"{where}: a correct row is accused - {about[0]['text']}")
        due = [f["due"] for f in about if f["due"] is not None]
        if wrong and due and abs(due[0] - min(income, new)) > 0.02:
            fail(f"{where}: due is said to be {due[0]:.2f}")
        if wrong and not about and not named:
            fail(f"{where}: neither found nor named")
        wrong_rows += wrong
        said["a finding with the due figure" if due else "a finding" if about else
             "named" if named else "silent"] += 1
    # Naming every row would pass all of the above.
    if said["silent"] < (cases - wrong_rows) / 3 or \
            said["a finding with the due figure"] < wrong_rows / 4:
        fail(f"2027 known income: too little is settled - {dict(said)}")
    print(f"ok   2027: {cases} sheets with a known income, {wrong_rows} wrong -> {dict(said)}")


def check_day_concepts():
    """audit.py's DAY_CONCEPTS must be real preflight.CONCEPTS keys - a typo here
    would silently drop that concept from K2 forever, with every suite staying
    green, since a K2 shape only ever exercises "дни болничен" (the one concept
    generate_wide.py's scenario injects into). Found by adversarial review: three
    of the four names could be misspelled with nothing here to notice.
    """
    unknown = sorted(c for c in A.DAY_CONCEPTS if c not in PF.CONCEPTS)
    if unknown:
        fail(f"audit.py's DAY_CONCEPTS names {unknown}, which preflight.CONCEPTS "
             f"does not recognise - a typo would silently drop that concept from K2")
    else:
        print("ok   every name in audit.py's DAY_CONCEPTS is a real "
              "preflight.CONCEPTS key")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=60)
    a = ap.parse_args()

    check_day_concepts()
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        run_hand_built(tmp)
        run_2027(tmp)
        run_known_income(tmp)
    print()
    run_static()
    print()
    for year in sorted(M.RATES_KNOWN_YEARS):
        print(f"generate_wide.py, payrolls dated {year}")
        run_wide(a.seeds, year)
        run_renamed(min(a.seeds, 24), year)

    print("=" * 78)
    if failures:
        print(f"FAILED: {len(failures)} check(s)")
        sys.exit(1)
    print("OK: I1/B4/F5 match generate_wide.py's manifest exactly, the suite-1 "
          "fixture matches expected_findings.md including the part-time row that "
          "must stay silent, and the hand-built shapes for I5/B5/F9/K2/I8 each "
          "fire once with the right figures")
