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
import faulthandler
import contextlib
import io
import json
import os
import random
import re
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


def _rows_at_stale_cap(path, year):
    """The rows declared at exactly the cap of the December before."""
    old = A.R.for_period(A.SKILL_DIR, "max_insurable", year - 1, 12)
    ws = openpyxl.load_workbook(path, data_only=True).active
    col, = [c.column for c in ws[WIDE_HDR] if c.value == "Осигурителен доход"]
    return {r for r in range(WIDE_HDR + 1, ws.max_row + 1)
            if isinstance(ws.cell(r, col).value, (int, float))
            and abs(ws.cell(r, col).value - old) < 0.005}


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
                        + sum(len(c[key]) for key in A.STALE_CAP_BY_HAND))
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
            # A cap of last year on the row whose БРУТО the same payroll leaves its чл. 224
            # pay out of: that row reads like a right one of a leaver with as many unused
            # days as days of leave, so it is named for a manual check and not judged. Only
            # there, only where it is named, and only if no other row is at that cap.
            named = {r for c in coverage for r in c["stale_cap_unsettled"]}
            if (i == "B4_cap_from_wrong_period" and injected and not found and named
                    and named >= _rows_at_stale_cap(path, year)
                    and all((r, "K1_sum_omits_column") in expected_ids_at_row
                            for r in named)):
                counts[i]["named"] = counts[i].get("named", 0) + 1
                continue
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
        print(f"  {i:28s} tp={c['tp']:4d} fn={c['fn']:3d} fp={c['fp']:3d}"
              + (f" named for a manual check={c['named']:3d}" if c.get("named") else ""))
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
    return _y2027_sheets(path, {title: rows}, {title: add}, drop, rename)


def _y2027_sheets(path, sheets, add, drop=(), rename=None):
    """The same for a workbook of several sheets, {title: rows}, each with its own `add`."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        headers = [h for h in HEADERS + ["Данък ваучери", "Облекчение за деца"]
                   if h not in drop] + list(add[title])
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

    def either_way(label, rows, income, ways, at=3, **kw):
        """The row at the old cap whose БРУТО closes with its declared income too, and an
        amount nobody has named: a question that names the amount, and no finding."""
        cov = expect(label, rows, {}, **kw)
        text = (f"дават {income:.2f}. БРУТО обаче се затваря и с декларирания доход, заедно с "
                + " или с ".join(" и ".join(f"„{h}“" for h in way) for way in ways) + ". Ако")
        if cov["stale_cap_either"] != {at: (round(income, 2), [list(w) for w in ways])} or \
                any(cov[key] for key in A.STALE_CAP_BY_HAND if key != "stale_cap_either") or \
                text not in A.coverage_report([cov]):
            fail(f"2027: {label}: the amount that explains the row is not named - "
                 f"{cov['stale_cap_either']}, {A.coverage_report([cov])}")
        return cov

    def by_hand(label, rows, expected=None, **kw):
        """The third row is at the old cap and its accruals are not its БРУТО: named for a
        manual check, and neither accused nor passed over."""
        cov = expect(label, rows, expected or {}, **kw)
        if cov["stale_cap_unsettled"] != [3] or cov["stale_cap_unread"] or \
                "неустановено за редове 3" not in A.coverage_report([cov]):
            fail(f"2027: {label}: the row is not named for a manual check - "
                 f"{cov['stale_cap_unsettled']}, {cov['stale_cap_unread']}")
        return cov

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

    # Unpaid leave counted in with the days worked: twenty of them do not say that the person
    # worked twenty, so pay under the minimum may be right. Said to be left out, they do.
    part = row("Лице 2", round(new_wage * 15 / 20, 2), round(new_wage * 15 / 20, 2))
    floors = {A.B1_BELOW_MIN_WAGE: (part["БРУТО"], new_wage),
              A.B5_INSURABLE_BELOW_MIN_WAGE: (part["БРУТО"], new_wage)}
    for header, counted in (("Отработени дни (в т.ч. неплатен отпуск)", True),
                            ("Брой отработени дни (вкл. неплатен отпуск)", True),
                            ("Общо отработени дни с неплатен отпуск", True),
                            ("Отработени дни (без неплатен отпуск)", False),
                            ("Отработени дни (в които е неплатен отпуск)", True),
                            ("Отработени дни (неплатен отпуск вкл.)", True),
                            ("Отработени дни (неплатен отпуск не се включва)", False),
                            ("Отработени дни (освен неплатен отпуск)", False),
                            ("Отработени дни (неплатен отпуск не се брои)", False),
                            ("Отработени дни (неплатен отпуск не участва)", False),
                            ("Отработени дни (неплатен отпуск изкл.)", False),
                            ("Отработени дни (неплатен отпуск не вкл.)", False),
                            ("Отработени дни (неплатен отпуск не е отчетен)", False),
                            ("Отработени дни (неплатен отпуск се приспада)", False),
                            ("Отработени дни (неплатен отпуск удържан)", False),
                            ("Отработени дни (неплатен отпуск - отделно)", False)):
        cov = expect(f"„{header}“", [plain, part], {} if counted else floors,
                     rename={"Отраб. дни": header})
        if (f"„{header}“ брои и неплатения отпуск" in A.coverage_report([cov])) != counted:
            fail(f"2027: „{header}“: the coverage is wrong about B1/B5")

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
        text = A.coverage_report([by_hand(
            "БРУТО does not settle „Прослужено време“", [plain, loose], composition=False,
            rename={"Клас сума": "Прослужено време"}, **kw)])
        if "не се вижда дали „Прослужено време“ е сума" not in text or \
                "„Прослужено време“ не е добавена" not in text:
            fail(f"2027: the coverage does not name the column left out - {text!r}")
    # The same row where the name does say it, or the company has: nothing to ask.
    sick = dict(row("Лице 2", new + 600, old, base=new + 300), **{"Болнични (работодател)": 50.0,
                                                                  "Дни болничен": 2})
    for person, column, header, mapping in (
            (loose, "Клас сума", "Клас прослужено време", None),
            (loose, "Клас сума", "Надбавка за прослужено време", None),
            (loose, "Клас сума", "Доп. възн. за прослужено време", None),
            (loose, "Клас сума", "Доплащане за прослужено време и стаж", None),
            (loose, "Клас сума", "Клас за стаж (сума)", None),
            (loose, "Клас сума", "Прослужено време (г.) - сума", None),
            (loose, "Клас сума", "Клас 0.6%", {"columns": {"клас": "Клас 0.6%"}}),
            (sick, "Болнични (работодател)", "Болнични от работодател (2 дни)", None),
            (sick, "Болнични (работодател)", "Болнични работодател - първите два дни", None)):
        cov = by_hand(f"„{header}“ needs no БРУТО to be money", [plain, person],
                      rename={column: header}, mapping=mapping)
        if cov["left_out"]:
            fail(f"2027: „{header}“ is left out of the accruals")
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
    # ------------------------ a row whose accruals are not its БРУТО is named, not judged
    layouts = ({}, {"composition": False, "drop": small},
               {"composition": False, "add": ("Отдел",)})
    pay = round(old * 4 / 20, 2)
    leave = dict(row("Лице 3", 1600.00, 1600.00, base=1400.00), **{"Платен отпуск": 200.00})
    contract = dict(row("Лице 4", 1600.00, 1600.00), **{"Платен отпуск": 200.00})
    four_days = {"Отраб. дни": 16, "Дни платен отпуск": 4}
    for kw in layouts:
        for label, person in (
                # „Основна“ is the contract salary beside the prorated pay, and the row is
                # right; or the leave is missing from БРУТО, and it is not. One set of figures.
                ("a contract salary and leave", dict(row("Лице 2", old, old), **four_days,
                                                     **{"Платен отпуск": pay})),
                ("a contract salary, half a month",
                 dict(row("Лице 2", old, old, base=2 * old), **{"Отраб. дни": 10})),
                ("a contract salary, leave and length of service",
                 dict(row("Лице 2", old, old, base=old - 100), **four_days,
                      **{"Платен отпуск": pay - 20, "Клас сума": 100.00})),
                # Wrong under either reading, and still not by a figure this script can name.
                ("a contract salary over the old cap",
                 dict(row("Лице 2", new + 600, old), **four_days, **{"Платен отпуск": 750.00})),
                ("sick pay БРУТО forgot",
                 dict(row("Лице 2", old + 50, old), **{"Болнични (работодател)": 90.00,
                                                       "Дни болничен": 2})),
                ("a gap that no accrual is", row("Лице 2", old, old, base=old + 100)),
                ("money in БРУТО that is in no column",
                 row("Лице 2", new + 600, old, base=new + 300)),
                ("the same, with accruals under the old cap",
                 row("Лице 2", new + 600, old, base=old - 100)),
                ("no БРУТО on the row", dict(row("Лице 2", new + 600, old), **{"БРУТО": None}))):
            # What the other rows look like changes nothing. (A contract salary among them gets
            # an F1 of its own where the composition pass runs, so it stays out of that sheet.)
            for others in ([], [leave]) + (([contract], [leave, contract]) if kw else ()):
                by_hand(f"{label}, {len(others)} other rows", [plain, person] + others,
                        **dict(kw, composition=kw.get("composition", True)))
    # The tax and the net worked out from the accruals, and БРУТО short of the leave: I1 says
    # that the net does not follow from БРУТО, and the cap is for the same manual check.
    whole = dict(row("Лице 2", old + 200, old, base=old), **{"БРУТО": old, "Платен отпуск": 200.0})
    by_hand("tax and net from the accruals", [plain, whole],
            {I1: (whole["НЕТО преди удръжки"], round(whole["НЕТО преди удръжки"] - 200, 2))})
    # Other pay in БРУТО, which may owe no contributions: under any name, unread or ignored,
    # as a number or as text, beside a contract salary or beside accrued pay.
    aid = "Обезщетение чл. 220"
    for unread in (700.00, "700,00", "700.00 лв.", "1 700.00", "1,700", "1.700,00 EUR"):
        by_hand(f"other pay in БРУТО, {unread!r}",
                [plain, dict(row("Лице 2", new + 600, old), **{"Платен отпуск": 700.00,
                                                               aid: unread})],
                composition=False, add=(aid,))
    for header in (aid, "Помощ по КТД", "Обезщетение без осиг. вноски", "Суми без осигуровки",
                   "Начисления, върху които не се дължат осигуровки"):
        for kw in ({"composition": False}, {"mapping": {"ignore": [header]}}):
            for other in (100.00, 300.00, 700.00):
                by_hand(f"„{header}“ of {other:.0f} beside a contract salary",
                        [plain, dict(row("Лице 2", old + other, old, base=old), **four_days,
                                     **{"Платен отпуск": pay, header: other})],
                        add=(header,), **kw)
    for part in ({"Обезщетение чл. 224": 700.00}, {"Карта (за сметка на работодателя)": 700.00}):
        by_hand(f"{sorted(part)[0]} in БРУТО beside a contract salary",
                [plain, dict(row("Лице 2", new + 600, old), **{"Платен отпуск": 700.00}, **part)],
                {F10: (None, None)} if "Карта" in str(part) else {})
    # A deduction for absence: with either sign, in one column or split over two, unread or
    # ignored, and beside a payment that owes nothing. The row is right in all of them.
    late, absent = "Удръжка за закъснения", "Удръжка за отсъствия"
    for sign in (1, -1):
        for kw in ({"composition": False}, {"mapping": {"ignore": [late, absent, aid]}}):
            for name, gross, parts in (
                    ("one column", old, {"Основна за отработеното": old + 100, absent: 100}),
                    ("one column, as much as the length of service", old, {
                        "Основна за отработеното": old, "Клас сума": 100, absent: 100}),
                    ("two columns", old, {"Основна за отработеното": old, "Платен отпуск": 300,
                                          absent: 200, late: 100}),
                    ("and other pay", old + 272.10, {
                        "Основна за отработеното": old + 118.70, absent: 118.70, aid: 272.10})):
                person = dict(row("Лице 2", gross, old), **parts)
                person.update({h: sign * person[h] for h in (absent, late) if h in person})
                by_hand(f"a deduction with sign {sign} in {name}", [plain, person, leave],
                        add=(late, absent, aid), **kw)
    # Over the old cap only with a payment nobody has named, and БРУТО itself is not.
    by_hand("БРУТО at the old cap, more than that in the columns",
            [plain, dict(row("Лице 2", old, old, base=old - 50), **{"Нощен труд": 100.00})],
            composition=False, add=("Нощен труд",))
    # An advance is taken off the net, and printed with a minus or without it. It hides
    # nothing: where БРУТО is the accruals the row is judged, where it is not it is named.
    for advance in (-500.00, 500.00):
        for kw in ({"composition": False}, {"mapping": {"ignore": ["Аванс", "Нощен труд"]}}):
            paid = dict(row("Лице 2", new + 300, old), **{"Аванс": advance})
            expect(f"an advance of {advance:.0f}, БРУТО closes", [
                dict(plain, **{"Аванс": advance}), paid], {B4: (old, new)},
                add=("Аванс", "Нощен труд"), **kw)
            by_hand(f"an advance of {advance:.0f}, БРУТО does not close", [
                dict(plain, **{"Аванс": advance}),
                dict(paid, **{"Основна за отработеното": new + 230, "Нощен труд": 60})],
                add=("Аванс", "Нощен труд"), **kw)
    # Nothing on the sheet that would take the income past the old cap: no question about it.
    # A number of the person and the whole cost to the company are not in БРУТО, which is less.
    small_pay = dict(row("Лице 2", old - 100, old, base=old - 200),
                     **{"Служебен №": 900001, "Общ разход за фирмата": 2610.00})
    cov = expect("БРУТО and accruals under the old cap", [plain, small_pay], {},
                 composition=False, add=("Служебен №", "Общ разход за фирмата"))
    if cov["stale_cap_unsettled"] or cov["stale_cap_unread"]:
        fail("2027: a row that cannot be over the old cap is named")
    # Declared to the cent with the ignored night pay in: nothing to ask, and nothing for the
    # composition pass to accuse, which cannot see the column.
    exact = dict(row("Лице 2", old, old, base=old - 150), **{"Нощен труд": 150.00})
    for kw in ({"composition": False}, {"mapping": {"ignore": ["Нощен труд"]}}):
        cov = expect("the old cap is the row's own sum with the night pay in", [plain, exact],
                     {}, add=("Нощен труд",), **kw)
        if cov["stale_cap_unsettled"] or cov["stale_cap_unread"]:
            fail("2027: a row right to the cent is named")

    # --------------------------------------- a column nobody has named that closes БРУТО
    # An unmapped night pay closes it to the cent: the accruals are accruals.
    for extra in ({"Нощен труд": 100.00}, {"Нощен труд": "100,00 лв."},
                  {"Нощен труд": 60.00, "Дежурства": 40.00}):
        night = dict(row("Лице 2", new + 700, old, base=new + 600), **extra)
        expect(f"{len(extra)} unmapped accruals beside the pay", [plain, night],
               {B4: (old, new)}, composition=False, add=tuple(extra))
    three = {"Нощен труд": 50.00, "Дежурства": 30.00, "Извънреден труд": 20.00}
    by_hand("three of them", [plain, dict(row("Лице 2", new + 700, old, base=new + 600), **three)],
            composition=False, add=tuple(three))
    # Past the old cap only with it: the sheet does not say whether it owes contributions.
    # A card of the same amount explains the same БРУТО, and does not answer for it.
    for card, names in ((0, ("Нощен труд",)), (0, ("Нощен труд", "Дежурства")),
                        (150.00, ("Нощен труд",))):
        part = dict(zip(names, (100.00, 50.00) if len(names) == 2 else (150.00,)))
        over = dict(row("Лице 2", old + 100, old, base=old - 50, card=card), **part)
        cov = expect(f"over the old cap with {len(names)} unread columns, card {card:.0f}",
                     [plain, over], {}, composition=False, add=names)
        said = " и ".join(f"„{h}“" for h in names)
        if cov["stale_cap_unsettled"] or cov["stale_cap_unread"] != {3: [list(names)]} or \
                f"с {said} го надхвърлят. Ако върху тази сума се дължат вноски, таванът е " \
                f"стар" not in A.coverage_report([cov]):
            fail(f"2027: the unread columns that decide are not named - "
                 f"{cov['stale_cap_unread']}")
        # Left aside by the mapping it proves no income: not even that БРУТО closes.
        aside = dict(add=names, mapping={"ignore": list(names)})
        if not card:
            by_hand("the same column, left aside by the mapping", [plain, over], **aside)
        elif expect("the same beside a card that closes БРУТО", [plain, over],
                    {F10: (None, None)}, **aside)["stale_cap_unread"] != {3: [list(names)]}:
            fail("2027: an ignored payment as large as the card is passed over")
    # Where the file's practice with the card is clear, the composition pass cannot see the
    # ignored payment either, and may not call the row wrong without it.
    cards = [row(f"Лице {n}", 1500.00 + n, 1500.00 + n, card=30.00) for n in range(4)]
    over = dict(row("Лице 5", old + 100, old, base=old - 50, card=150.00),
                **{"Нощен труд": 150.00})
    if expect("the same in a file with a practice", cards + [over], {}, add=("Нощен труд",),
              mapping={"ignore": ["Нощен труд"]})["stale_cap_unread"] != {6: [["Нощен труд"]]}:
        fail("2027: an ignored payment that decides is passed over in a file with a practice")
    # Two columns of the same amount: each closes БРУТО, one may be insurable and the other
    # not, and which is written first is no reason to ask about it alone.
    for names in (("Аванс", "Нощен труд"), ("Нощен труд", "Аванс")):
        same = dict(row("Лице 2", old + 100, old, base=old), **dict.fromkeys(names, 100.00))
        same["НЕТО за изплащане"] = round(same["НЕТО преди удръжки"], 2)
        cov = expect(f"„{names[0]}“ and „{names[1]}“ of one amount", [plain, same], {},
                     composition=False, add=names)
        if cov["stale_cap_unread"] != {3: [[names[0]], [names[1]]]} or \
                f"с „{names[0]}“ или с „{names[1]}“ го надхвърлят" not in A.coverage_report([cov]):
            fail(f"2027: not both columns are named - {cov['stale_cap_unread']}")
    # To the cent: half a euro is something nobody has explained.
    for off in (-0.50, 0.50):
        by_hand(f"БРУТО off by {off:.2f}", [plain, row("Лице 2", new + 600 + off, old,
                                                       base=new + 600)])
    # БРУТО that is not a number, or not there, is not what the accruals can be held against.
    for gross in (None, "2 900,00"):
        cov = by_hand(f"БРУТО is {gross!r}", [plain, dict(row("Лице 2", new + 600, old),
                                                          **{"БРУТО": gross})])
        if "не е записано като число" not in A.coverage_report([cov]):
            fail("2027: the coverage does not say that БРУТО may be no number")
    # Declared at the old cap by somebody who earned less: no question about the cap, and on a
    # full sheet still a wrong insurable income.
    expect("under the old cap, БРУТО short of an accrual", [
        plain, row("Лице 2", old - 300, old, base=old - 400)], {F1: (old, old - 400)})
    # „поне“ where a contested amount may still be added, and only there.
    said = ("доход за осигуряване поне ", "дължимо поне ")
    expect("under the new cap", [plain, row("Лице 2", old + 50, old)], {B4: (old, old + 50)},
           silent=said)
    expect("under the new cap, a column nobody has named", [plain, row("Лице 2", old + 50, old)],
           {B4: (old, None)}, composition=False, add=("Отдел",), texts=said)
    # An ignored column that is no part of БРУТО changes nothing where БРУТО closes without it.
    cost = "Общ разход за фирмата"
    for gross in (new + 600, old + 50):
        dear = dict(row("Лице 2", gross, old, base=gross - 30), **{"Клас сума": 30.00,
                                                                   cost: 440.00})
        expect(f"an employer's cost is no part of БРУТО {gross:.2f}",
               [dict(plain, **{cost: 285.00}), dear], {B4: (old, min(gross, new))},
               mapping={"ignore": [cost]}, add=(cost,))
    # A month of leave alone is pay like any other.
    away = dict(row("Лице 2", new + 100, old), **{
        "Основна за отработеното": 0, "Платен отпуск": new + 100, "Отраб. дни": 0,
        "Дни платен отпуск": 20})
    expect("a whole month of leave", [plain, away], {B4: (old, new)})

    day = round(old / 20, 2)
    # чл. 224 pay inside БРУТО, as it usually is: accounted for, so the due is exact.
    expect("чл. 224 pay inside БРУТО", [plain, row("Лице 2", new + 1100, old, comp_224=500.00)],
           {B4: (old, new)})
    # чл. 224 pay that БРУТО leaves out, by mistake or by layout. The accruals are БРУТО to the
    # cent, and so they are for a leaver on a contract salary at the old cap who is paid for as
    # many unused days as the days of leave taken - and that row is right. Neither is judged.
    unmapped = {"composition": False, "add": ("Кол. 14 (стара)",)}
    for kw in ({}, unmapped):
        kind = "unmapped" if kw else "full"
        apart = dict(row("Лице 2", new + 600, old), **{"Обезщетение чл. 224": 500.00})
        by_hand(f"чл. 224 pay outside БРУТО, {kind} sheet", [plain, apart], **kw)
        leaver = lambda taken, unused: dict(  # noqa: E731
            row("Лице 2", old + day * unused, old, base=old), **{
                "Отраб. дни": 20 - taken, "Дни платен отпуск": taken,
                "Платен отпуск": day * taken, "Обезщетение чл. 224": day * unused})
        by_hand(f"a leaver with as many unused days as taken, {kind} sheet",
                [plain, leaver(4, 4)], **kw)
    # The supplementary pension fund takes 5% of the income, one day's pay in a month of 20
    # days. A contribution is not what makes a БРУТО close, unread or ignored; nor is a rate.
    fund = {"ДЗПО - лице": round(old * M.EMPLOYEE["upf"] / 100, 2),
            "ДЗПО - работодател": round(old * M.EMPLOYER_UPF / 100, 2)}
    for part in (fund, dict(zip(("УПФ лице", "УПФ работодател"), fund.values())),
                 dict(zip(("ДЗПО-УПФ лична вноска", "Вноски работодател ДЗПО-УПФ"),
                          fund.values())),
                 {"Дневна ставка": day}, {"Осиг. за ДЗПО": day}):
        if len(part) == 2 and abs(sum(part.values()) - day) > 0.005:
            fail(f"2027: the pension fund's part is {sum(part.values()):.2f}, a day is {day:.2f}")
        for kw in ({"composition": False}, {"mapping": {"ignore": list(part)}}):
            by_hand(f"a leaver with a day more than taken, „{list(part)[0]}“",
                    [plain, dict(leaver(4, 5), **part)], add=tuple(part), **kw)
            cov = expect(f"a day paid under чл. 224 beside „{list(part)[0]}“",
                         [plain, dict(leaver(0, 1), **part)], {}, add=tuple(part), **kw)
            if cov["stale_cap_unsettled"] or cov["stale_cap_unread"]:
                fail(f"2027: a right row is named over „{list(part)[0]}“")
        # A day of leave on a contract salary, and two days' pay on which nothing is due in a
        # column nobody has named: БРУТО is over the read accruals by exactly one day's pay.
        by_hand(f"what is missing equals „{list(part)[0]}“",
                [plain, dict(leaver(1, 2), **part, **{
                    "Обезщетение чл. 224": 0, "Обезщетение чл. 222": 2 * day})],
                composition=False, add=("Обезщетение чл. 222", *part))
    # Its pay is its БРУТО, and it is a right row: a leaver on a contract salary paid, in a
    # column nobody has named, as much as the days of leave taken - a month of notice after a
    # month of leave. A row whose salary was all earned has the same figures and is wrong, so
    # the amount is named and a person decides.
    for header in ("Обезщетение чл. 220", "Обезщетение чл. 222", "Обезщетение без осиг. вноски",
                   "Помощ (5 дни)"):
        for taken in (5, 20):
            for parts in ({header: day * taken}, {header: day * taken - 40, "Помощ": 40.00}):
                for kw in ({"composition": False}, {"mapping": {"ignore": list(parts)}}):
                    either_way(f"„{header}“ of {taken} days' pay in {len(parts)}, "
                               f"{'ignored' if 'mapping' in kw else 'unread'}",
                               [plain, dict(leaver(taken, taken), **{
                                   "Обезщетение чл. 224": 0}, **parts)],
                               old + day * taken, [tuple(parts)], add=tuple(parts), **kw)
        # Another amount says nothing about the row, and it is last year's cap.
        expect(f"„{header}“ of another amount", [plain, dict(
            row("Лице 2", old + 75, old, base=old), **{"Платен отпуск": 75.00, header: 60.00})],
            {B4: (old, None)}, composition=False, add=(header,),
            texts=(f"дължимо поне {old + 75:.2f}",))
    # чл. 224 pay beside it stays out of the income, so it does not have to be explained.
    both = dict(row("Лице 2", old + day * 13, old, base=old), **{
        "Отраб. дни": 16, "Дни платен отпуск": 4, "Платен отпуск": day * 4,
        "Обезщетение чл. 224": day * 9, "Обезщетение чл. 222": day * 4})
    either_way("чл. 222 pay as large as the leave, and чл. 224 pay beside it", [plain, both],
               old + day * 4, [("Обезщетение чл. 222",)], composition=False,
               add=("Обезщетение чл. 222",))
    # чл. 224 pay beside the БРУТО, and чл. 222 pay as large as it and the leave together.
    for kw in ({"composition": False}, {"mapping": {"ignore": ["Обезщетение чл. 222"]}}):
        either_way("чл. 222 pay as large as the leave and the чл. 224 pay", [plain, dict(
            row("Лице 2", old + day * 5, old, base=old), **{
                "Отраб. дни": 18, "Дни платен отпуск": 2, "Платен отпуск": day * 2,
                "Обезщетение чл. 224": day * 3, "Обезщетение чл. 222": day * 5})],
            old + day * 2, [("Обезщетение чл. 222",)], add=("Обезщетение чл. 222",), **kw)
    # The accruals close with an advance that is no part of them, by chance; the declared income
    # closes with the payment that is.
    either_way("an advance that makes the accruals close", [plain, dict(
        row("Лице 2", old + 350, old, base=old), **{
            "Платен отпуск": 100.00, "Обезщетение чл. 224": 50.00, "Обезщетение чл. 222": 300.00,
            "Аванс": 200.00})],
        old + 100, [("Обезщетение чл. 222",)], composition=False,
        add=("Обезщетение чл. 222", "Аванс"))
    # Two payments make its accruals close, and a third is as large as the leave: the three
    # and the declared income are БРУТО too. This one was accused after round 7.
    third = "Обезщетение чл. 220"
    for kw in ({}, {"mapping": {"ignore": [third]}}):
        either_way("a third payment as large as the leave", [plain, dict(
            row("Лице 2", old + 300 + day * 7, old, base=old), **{
                "Отраб. дни": 19, "Дни платен отпуск": 1, "Платен отпуск": day,
                "Обезщетение чл. 224": day, "Помощ": 300.00, "Обезщетение чл. 222": day * 5,
                third: day})],
            old + day, [("Помощ", "Обезщетение чл. 222", third)], composition=False,
            add=("Помощ", "Обезщетение чл. 222", third), **kw)
    either_way("two payments as large as the leave together, beside a third", [plain, dict(
        row("Лице 2", old + 300 + day * 5, old, base=old), **{
            "Отраб. дни": 15, "Дни платен отпуск": 5, "Платен отпуск": day * 5, "Помощ": 300.00,
            "Обезщетение чл. 222": day * 2 + 7, third: day * 3 - 7})],
        old + day * 5, [("Помощ", "Обезщетение чл. 222", third)], composition=False,
        add=("Помощ", "Обезщетение чл. 222", third))
    # Two columns of that amount: both are named.
    either_way("two columns as large as the leave", [plain, dict(leaver(4, 4), **{
        "Обезщетение чл. 224": 0, "Обезщетение чл. 222": day * 4, "Аванс": day * 4})],
        old + day * 4, [("Обезщетение чл. 222",), ("Аванс",)], composition=False,
        add=("Обезщетение чл. 222", "Аванс"))
    # A card is no such amount: every reading of it leaves the row over the old cap.
    expect("a card as large as what is over the old cap",
           [plain, row("Лице 2", old + 50, old, card=50.00)],
           {B4: (old, None), F10: (None, None)}, texts=(f"поне {old + 50:.2f}",))
    expect("a card as large as the leave", [plain, dict(
        row("Лице 2", old + 520, old, base=old + 60, card=460.00), **{"Платен отпуск": 460.00})],
        {B4: (old, new)}, composition=False, add=("Отдел",))
    # Without the leave the pay is under the cap that is declared, which only the whole of it
    # explains.
    expect("a salary under the old cap that may hold the leave", [plain, dict(
        row("Лице 2", old + 250, old, base=old - 50), **{
            "Платен отпуск": 300.00, "Обезщетение чл. 222": 300.00})],
        {B4: (old, new)}, composition=False, add=("Обезщетение чл. 222",))
    # The same payment on a contract salary over the old cap: the cap is an old one whether or
    # not the salary holds the leave, and the smaller income is all that is certain.
    for salary, leave_pay, due in ((old + 60, 460.00, None), (old + 60, 500.00, None),
                                   (new + 100, 500.00, new)):
        for kw in ({"composition": False}, {"mapping": {"ignore": ["Обезщетение чл. 222"]}}):
            twice = dict(row("Лице 2", salary + leave_pay, old, base=salary), **{
                "Платен отпуск": leave_pay, "Обезщетение чл. 222": leave_pay})
            expect(f"a salary of {salary:.2f} that may hold the leave of {leave_pay:.2f}",
                   [plain, twice], {B4: (old, due)}, add=("Обезщетение чл. 222",),
                   texts=(f"дължимо поне {salary:.2f}",) if due is None else (), **kw)
    # A whole month of leave on a contract salary under the old cap, and night pay that nobody
    # has named: over the cap only with it, and not by as much as the two salaries together.
    aid, night = "Обезщетение чл. 222", "Нощен труд"
    for salary, extra, due in ((old - 100, 160.00, None), (old - 100, 250.00, new),
                               (old + 20, 30.00, None)):
        for kw in ({}, {"mapping": {"ignore": [aid]}}):
            month = dict(row("Лице 2", 2 * salary + extra, old, base=salary), **{
                "Отраб. дни": 0, "Дни платен отпуск": 20, "Платен отпуск": salary, aid: salary,
                night: extra})
            least = salary if salary > old else salary + extra
            expect(f"a month of leave on {salary:.2f}, {extra:.2f} of night pay", [plain, month],
                   {B4: (old, due)}, composition=False, add=(aid, night),
                   texts=(f"поне {least:.2f}", f"дължимо поне {least:.2f}") if due is None else (),
                   **kw)
    # Pay named after its rate, its days or its hours is pay. It proves no БРУТО, and it is
    # not passed over: over the old cap only with it, or right to the cent with it.
    for header in ("Нощен труд 25%", "Извънреден труд 50%", "Труд в почивни дни",
                   "Възнаграждение за нощни часове"):
        with_it = dict(row("Лице 2", old + 100, old, base=old - 50, card=150.00),
                       **{header: 150.00})
        cov = expect(f"over the old cap with „{header}“, a card of the same amount",
                     [plain, with_it], {}, composition=False, add=(header,))
        if cov["stale_cap_unread"] != {3: [[header]]}:
            fail(f"2027: „{header}“ decides and is not named - {cov['stale_cap_unread']}")
        fits = dict(row("Лице 2", old, old, base=old - 150), **{header: 150.00})
        for kw in ({"composition": False}, {"mapping": {"ignore": [header]}}):
            cov = expect(f"the old cap is the row's own sum with „{header}“", [plain, fits], {},
                         add=(header,), **kw)
            if cov["stale_cap_fits"] != [3] or cov["stale_cap_unsettled"] or \
                    cov["stale_cap_unread"]:
                fail(f"2027: a row right to the cent with „{header}“ is named")
        if "2 от 3" in A.coverage_report([cov]) or \
                "1 на стария таван, чиито съставки сами не показват дохода" not in \
                A.coverage_report([cov]):
            fail("2027: the coverage does not count the row the pass leaves out")
    # A day's pay under any other name than „ставка“ closes nothing by itself either.
    for header in ("Дневно възнаграждение", "Среднодневно възнаграждение", "Надница",
                   "Универсален фонд", "Втори стълб"):
        either_way(f"what is missing equals „{header}“",
                   [plain, dict(leaver(1, 2), **{
                       "Обезщетение чл. 224": 0, "Обезщетение чл. 222": 2 * day, header: day})],
                   old + day, [("Обезщетение чл. 222",)], composition=False,
                   add=("Обезщетение чл. 222", header))
    # Every word of NOT_PAY by itself, and the pay that carries none of them.
    for header in ("Лични вноски", "Осиг. работодател", "ТЗПБ", "ДЗПО", "Пенсионен фонд",
                   "Фонд Безработица", "ДОО", "УПФ", "ППФ", "ЗО", "ОЗМ", "Данък общ доход", "ДДФЛ",
                   "Часова ставка", "Коеф. СИРВ", "Клас %", "№", "Служебен номер", "Код",
                   "Раб. дни", "Час", "Нощни часове", "Навършени години"):
        if not A.NOT_PAY.search(header):
            fail(f"2027: „{header}“ may prove a БРУТО")
    for header in ("Нощен труд", "Извънреден труд", "Дежурства", "Доплащане замест.", "Помощ",
                   "Обезщетение чл. 220", "Еднократна премия", "Празничен труд", "Зона А",
                   "Прослужено", "Частично възнаграждение", "Кодирана надбавка"):
        if A.NOT_PAY.search(header):
            fail(f"2027: „{header}“ is pay, and proves no БРУТО")
    # Nor does a count: the row's own number and an unread payment closed it by chance.
    for count in ("№", "Служебен номер", "Код", "Раб. дни за месеца", "Нощни часове",
                  "Навършени години"):
        by_hand(f"what is missing is a payment and „{count}“",
                [plain, dict(leaver(1, 2), **{
                    "Обезщетение чл. 224": 0, "Обезщетение чл. 222": day - 6, "Помощ": day + 6,
                    count: 6})],
                composition=False, add=("Обезщетение чл. 222", "Помощ", count))
    # Only a bonus takes it past the old cap, and a bonus can belong to earlier months.
    bonus = lambda pay: dict(row("Лице 2", pay + 300, old, base=pay),  # noqa: E731
                             **{"Бонус": 300.00})
    expect("the old cap, exceeded only with the bonus in", [plain, bonus(old - 100)],
           {B4: (old, None)}, texts=("само бонусът (300.00)", "чл. 6, ал. 2 КСО"),
           silent=("дължимо",))
    expect("the old cap, exceeded without the bonus too", [plain, bonus(new + 100)],
           {B4: (old, new)})
    # Both on a sheet with a column nobody has named, where no second pass speaks for the row.
    expect("a whole month of leave, unmapped", [plain, away], {B4: (old, new)}, **unmapped)
    expect("exceeded only with the bonus in, unmapped", [plain, bonus(old - 100)],
           {B4: (old, None)}, texts=("само бонусът (300.00)",), silent=("дължимо",), **unmapped)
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
            if [x[:2] for x in cov["voucher_tax_open"]] != [(header, [])] or \
                    cov["voucher_tax_unwithheld"] or \
                    f"не се вижда дали „{header}“ е данък върху ваучери за сметка на лицето: " \
                    f"нетата на листа не показват" not in A.coverage_report([cov]):
                fail(f"2027: „{header}“ is not named as open - {cov['voucher_tax_open']}")
    # A column the nets have settled is not unread, so it stops no other check.
    for names in [{"Данък ваучери": h} for h in maybe + ("Удръжка за данък ваучери",)] + [
            {"ДДФЛ": "ДДФЛ 10%", "Данък ваучери": "ДДФЛ 7%"}]:
        taxed = [row(f"Лице {n}", 1500.00 + n, 1500.00 + n, voucher_tax=6.84) for n in (1, 2)]
        expect(f"insurable income short under {sorted(names.values())}"[:58],
               taxed + [row("Лице 3", 1900.00, 1700.00, voucher_tax=6.84)],
               {F1: (1700.00, 1900.00)}, rename=names)
    # A minority that closes only with the column: the tax was withheld from them this month
    # and may be withheld from the others until the end of the next, or they are short by the
    # same amount for another reason. Nobody is accused, and the coverage names the rows.
    for header, amount in (("ДДФЛ 7%", 3.50), ("Данък ваучери за сметка на работодателя", 3.50),
                           ("Ваучери над 102.26 (за данък)", 97.74),
                           ("Данък върху разходите (ваучери)", 5.00)):
        for many in (3, 4, 5, 10):
            rows = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n), **{header: amount + n})
                    for n in range(many)]
            rows[1]["НЕТО за изплащане"] = round(rows[1]["НЕТО за изплащане"] - amount - 1, 2)
            cov = expect(f"one row in {many} closes with „{header[:24]}“", rows, {},
                         composition=False, add=(header,), drop=("Данък ваучери",))
            without = [n for n in range(2, many + 2) if n != 3]
            if cov["voucher_tax_read"] or \
                    cov["voucher_tax_open"] != [(header, [3], without)] or \
                    f"само с тази колона на редове 3, а на редове " \
                    f"{', '.join(map(str, without))} без нея" not in A.coverage_report([cov]):
                fail(f"2027: one row in {many} about „{header}“: "
                     f"{cov['voucher_tax_read']}, {cov['voucher_tax_open']}")
        # Where no row closes with it, a wrong net is a wrong net, and its figure is known.
        net = rows[1]["НЕТО преди удръжки"]
        rows[1]["НЕТО за изплащане"] = round(net - 50, 2)
        expect(f"no row closes with „{header[:24]}“", rows, {I1: (round(net - 50, 2), net)},
               composition=False, add=(header,), drop=("Данък ваучери",))
    # Two against two: neither, and no figure is called due over the column.
    rows = [row(f"Лице {n}", 1500.00 + n, 1500.00 + n, voucher_tax=6.84) for n in (1, 2)] + [
        dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n), **{"Данък ваучери": 6.84})
        for n in (3, 4)]
    cov = expect("the nets are split over a column", rows, {}, composition=False,
                 rename={"Данък ваучери": "Данък ваучери (работодател)"})
    if cov["voucher_tax_read"] or not cov["voucher_tax_open"]:
        fail("2027: a split vote is read as an answer")
    # Several such columns, in either order: each has its own line, which says what the nets
    # say of it and no more, and a row right with one of them is right.
    excess, own = "Ваучери над 102.26 (за данък)", "Данък ваучери за сметка на работодателя"
    third = "Данък ваучери (работодател)"
    people = [row(f"Лице {n}", 1500.00 + n, 1500.00 + n) for n in range(4)]
    less = lambda r, v, **kw: dict(r, **kw, **{  # noqa: E731
        "НЕТО за изплащане": round(r["НЕТО за изплащане"] - v, 2)})
    for label, rows, columns, want in (
            ("the excess and the tax, withheld from one",
             [less(r, 3.50 if n == 1 else 0, **{excess: 50.00, own: 3.50})
              for n, r in enumerate(people)], (excess, own),
             {excess: ([], [2, 4, 5]), own: ([3], [2, 4, 5])}),
            # Both explain the same nets, so neither is „the only one“ that does.
            ("one tax in two columns, withheld from all",
             [less(r, 3.50 + n, **{third: 3.50 + n, own: 3.50 + n})
              for n, r in enumerate(people)], (third, own),
             {third: ([2, 3, 4, 5], [], own), own: ([2, 3, 4, 5], [], third)}),
            ("two columns, each withheld from another person",
             [less(people[0], 3.50, **{third: 3.50}), less(people[1], 4.50, **{own: 4.50}),
              dict(people[2], **{third: 5.50}), dict(people[3], **{own: 6.50})], (third, own),
             {third: ([2], [4]), own: ([3], [5])})):
        for order in (columns, columns[::-1]):
            cov = expect(f"{label}, „{order[0][:12]}“ first", rows, {}, composition=False,
                         add=order, drop=("Данък ваучери",))
            lines = A.coverage_report([cov])
            # Asked about once: a column left open is not also „not withheld“.
            if cov["voucher_tax_open"] != [(h, *want[h][:2]) for h in order] or \
                    cov["voucher_tax_unwithheld"] or any(
                    (f"„{h}“ е данък върху ваучери за сметка на лицето: нетото се затваря само "
                     f"с тази колона" + "".join(f" или с „{o}“" for o in other)
                     + f" на редове {', '.join(map(str, only))}"
                     + (f", а на редове {', '.join(map(str, rest))} без нея" if rest else ". Ако")
                     if only else f"„{h}“ е данък върху ваучери за сметка на лицето: нетата")
                    not in lines for h, (only, rest, *other) in want.items()):
                fail(f"2027: {label}: {cov['voucher_tax_open']}")
        # And a net wrong for another reason is wrong, with no figure called due over a column
        # that may be the tax.
        rows[3] = less(rows[3], 47)
        for order in (columns, columns[::-1]):
            expect(f"{label}, one wrong net", rows,
                   {I1: (rows[3]["НЕТО за изплащане"], None)}, composition=False, add=order,
                   drop=("Данък ваучери",))
    # A row that closes with none of them is read with the one that explains the most of it:
    # here the subtotal is right with the tax, so the net under it is wrong by one figure.
    taxed = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n, voucher_tax=3.50, layout="before"),
                  **{excess: 50.00, own: 3.50, third: 3.50}) for n in (1, 2)]
    net = taxed[1]["НЕТО за изплащане"]
    taxed[1] = less(taxed[1], 10)
    for order in ((excess, own, third), (own, third, excess), (third, excess, own)):
        expect(f"right to the subtotal, „{order[0][:12]}“ first", taxed,
               {I1: (round(net - 10, 2), net)}, composition=False, add=order,
               drop=("Данък ваучери",))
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


def run_payments(tmpdir):
    """The `payments` of the mapping: what „Основна“ shows and what БРУТО holds. Every row has
    one income then - its columns, or БРУТО where „Основна“ is the contract salary - or it is
    left to a person with the reason. The declared figure never gets to choose between two."""
    older, old, new = (A.R.for_period(A.SKILL_DIR, "max_insurable", *period)
                       for period in ((2026, 6), (2026, 12), (2027, 1)))
    free = A.R.load_flat(A.SKILL_DIR)["social_expense_threshold_eur"]
    B4, F1, I1 = A.B4_ABOVE_MAX_INSURABLE, A.F1_INSURABLE_UNEXPLAINED, A.I1_VERTICAL
    OPEN = {A.F10_PRACTICE_NOT_ESTABLISHABLE: (None, None)}
    notice, aid, night, comp, card = (
        "Обезщетение чл. 220", "Помощ", "Нощен труд", "Обезщетение чл. 224",
        "Карта (за сметка на работодателя)")
    row, plain = _y2027_row, _y2027_row("Лице 1", 1500.00, 1500.00)
    dzo = next(h for h in HEADERS if PF.classify(h) == "доброволно здравно осиг. премия")

    def contract(salary, days, gross=None, stated=old, off=0, **more):
        """„Основна“ is the whole contract salary: the leave of `days` is in it, and so is
        what was not earned in `off` days of absence."""
        more = {k.replace("_", " "): v for k, v in more.items()}
        whole = round(salary * (20 - off) / 20, 2)
        return dict(row("Лице 2", gross or whole, stated, base=salary), **{
            "Отраб. дни": 20 - days - off, "Дни платен отпуск": days,
            "Платен отпуск": round(salary * days / 20, 2)}, **more)

    def lists(without=(), with_=(), ignore=(), base="contract", in_=(), beside=(card, dzo),
              pension=(), whole=(), over=()):
        return {"payments": {"base_salary": base, "without_contributions": list(without),
                             "with_contributions": list(with_), "pension_only": list(pension),
                             "in_gross": list(in_), "beside_gross": list(beside),
                             "insured_whole": list(whole), "insured_over_threshold": list(over)},
                "ignore": list(ignore)}

    def away(gross, stated, days=0, sick=0, **more):
        """A contract salary of 2000 and nobody at work: ill all month, or on unpaid leave."""
        return dict(row("Лице 2", gross, stated, base=2000.00), **{
            "Отраб. дни": 0, "Дни болничен": days, "Болнични (работодател)": sick}, **more)

    ANY = object()          # the figures of these rows are wrong in other ways too

    def expect(label, rows, expected, right=(), why=None, unsettled=(), **kw):
        """The findings; the rows whose income is taken from БРУТО; the rows still for a
        person, with the reason; and that a sheet with such a row is not called a clean one."""
        if expected is ANY:
            got, _, _ = _findings(rows, tmpdir, **kw)
            expected = {i: v for i, v in got.items() if i in (I1, A.F5_TZPB_BELOW_DUE)}
        cov = _expect(f"payments: {label}", rows, expected, tmpdir, **kw)
        said = A.coverage_report([cov])
        if cov["from_gross"] != list(right) or cov["stale_cap_unsettled"] != list(unsettled) or \
                any(cov[k] for k in ("stale_cap_unread", "stale_cap_either", "stale_cap_fits")):
            fail(f"payments: {label}: from БРУТО {cov['from_gross']}, for a person "
                 f"{cov['stale_cap_unsettled']}, {cov['stale_cap_either']}, "
                 f"{cov['stale_cap_unread']}")
        reasons = [w for w, held in cov["by_hand"].items() if len(rows) + 1 in held]
        if (why is None) != (not reasons) or why and not (why in reasons[0] and why in said):
            fail(f"payments: {label}: the reason is {reasons}, not {why!r}")
        if bool(right) != ("е взет от БРУТО" in said):
            fail(f"payments: {label}: the coverage says {said!r}")
        top = A.report("x.xlsx", [], [cov])
        if ("За ръчна проверка" in top) != bool(why or unsettled) or (
                "Нищо не е намерено" in top) == bool(why or unsettled):
            fail(f"payments: {label}: the report begins with {top!r}")
        if any(len(held) != len(set(held)) for held in cov["by_hand"].values()):
            fail(f"payments: {label}: a row is named twice, {cov['by_hand']}")
        if cov["composition_ran"]:
            left = {r for held in cov["by_hand"].values() for r in held} | set(
                cov["stale_cap_unsettled"])
            judged = cov["composition_rows_evaluated"]
            if judged + len(left) + cov["composition_rows_skipped_at_cap"] \
                    + cov["composition_rows_skipped_no_work"] != len(rows):
                fail(f"payments: {label}: {judged} rows judged and {sorted(left)} left, "
                     f"of {len(rows)}")
            left -= set(cov["stale_cap_unsettled"])
            if bool(left) != (f"; {len(left)} за ръчна проверка" in said):
                fail(f"payments: {label}: {sorted(left)} are not counted in {said!r}")
        return said

    # ------------------------------------------------------- what the mapping settles
    day = round(old / 20, 2)
    from_gross = "„Основна“ според описа е договорената заплата, затова доходът е БРУТО"
    if_whole = "Таванът се дължи, ако всяка сума в БРУТО е в някоя колона"
    expect("a contract salary at the old cap, and leave", [plain, contract(old, 4)], {}, [3],
           mapping=lists())
    # A column nobody has named, empty on every row: the full check needs none of them.
    unnamed = {"composition": False, "add": ("Служебна",)}
    expect("the same without the full check", [plain, contract(old, 4)], {}, [3],
           mapping=lists(), **unnamed)
    for layout in ("before", "after", "inside"):
        taxed = dict(contract(old, 4), **{k: v for k, v in row(
            "Лице 2", old, old, voucher_tax=3.34, layout=layout).items()
            if k.startswith("НЕТО") or k in ("ДДФЛ", "Данък ваучери")})
        expect(f"the same with the voucher tax {layout}", [plain, taxed], {}, [3],
               mapping=lists())
    expect("over both caps", [plain, contract(new + 200, 4)], {B4: (old, None)}, [3],
           mapping=lists(), texts=(from_gross, if_whole), silent=("таван го качва само",))
    expect("between the caps", [plain, contract(old + 50, 4)], {B4: (old, None)}, [3],
           mapping=lists(), texts=(f"дължимо поне {old + 50:.2f}", if_whole))
    expect("the same without the full check", [plain, contract(old + 50, 4)],
           {B4: (old, None)}, [3], mapping=lists(), **unnamed,
           texts=(f"дължимо поне {old + 50:.2f}", from_gross))
    # 500 in БРУТО and in no column: the row may be right, and is told so and no due figure.
    expect("money in no column, less than was not earned", [plain, contract(
        3000.00, 0, 2800.00, off=5)], {B4: (old, None)}, [3], mapping=lists(),
        texts=(if_whole,), silent=("дължимо",))
    for figure in (day * 4, f"{day * 4:.2f}".replace(".", ","), f"{day * 4:.2f} EUR"):
        expect(f"a notice paid as much as the leave, {figure!r}", [
            plain, dict(contract(old, 4, old + day * 4), **{notice: figure})], {}, [3],
            mapping=lists([notice]), add=(notice,))
    for blank in (None, "", "-", " – "):
        expect(f"no notice paid, {blank!r}", [plain, dict(contract(old, 4), **{notice: blank})],
               {}, [3], mapping=lists([notice]), add=(notice,))
    leaver = contract(old, 4, old + day * 4, **{comp: day * 4})
    for where in (lists([comp]), lists(in_=[comp])):
        expect("a leaver, чл. 224 pay in БРУТО", [plain, leaver], {}, [3], mapping=where)
    expect("the same under the company's name for it", [plain, leaver], {}, [3],
           rename={comp: "Комп. отпуск"}, mapping=dict(
               lists(["Комп. отпуск"]), columns={"обезщетение чл. 224": "Комп. отпуск"}))
    expect("no subtotal in the file", [plain, contract(old, 4)], {}, [3], mapping=lists(),
           drop=("НЕТО преди удръжки",))
    expect("the whole month is leave", [plain, contract(old, 20)], {}, [3], mapping=lists())

    # ------------------------------------------------------------ чл. 224 pay beside БРУТО
    # One amount, and three answers of the company: in БРУТО, beside it, none.
    for stated, where, wanted, more in (
            (1800.00, lists(beside=[comp]), {}, {}),
            (1440.00, lists(beside=[comp]), {F1: (1440.00, 1800.00)}, {}),
            (1440.00, lists(), {}, {"why": "описът не казва дали обезщетението по чл. 224"})):
        expect(f"чл. 224 pay beside, {stated:.2f} declared", [plain, contract(
            1800.00, 0, stated=stated, **{comp: 360.00})], wanted, mapping=where, **more)
    ten = dict(row("Лице 2", 1300.00, 1300.00, base=2000.00), **{"Отраб. дни": 10, comp: 300.00})
    expect("чл. 224 pay in the declared income", [plain, ten],
           {A.F1_COMPENSATION_IN_INSURABLE: (None, None)}, [3], mapping=lists(in_=[comp]))
    expect("nobody says where it is", [plain, ten], {}, mapping=lists(),
           why="описът не казва дали обезщетението по чл. 224")
    expect("чл. 224 pay not placed, at the old cap", [plain, leaver], {}, unsettled=[3],
           mapping=lists(), why="описът не казва дали обезщетението по чл. 224")

    # ------------------------------------------------------- a benefit the file insures or not
    for header, amount, insured in ((card, 30.00, 30.00), (dzo, 100.00, round(100 - free, 2))):
        for inside in (False, True):
            where = lists(in_=[header]) if inside else lists()
            if inside:
                where["payments"]["beside_gross"].remove(header)
            put = amount if inside else 0
            others = [dict(row(f"Лице {n}", 1500.00 + n + put, 1500.00 + n + insured,
                               base=1500.00 + n), **{header: amount}) for n in range(3, 7)]
            asym = (A.F10_IN_KIND_ASYMMETRY if header == card else A.F10_EXCESS_ASYMMETRY)
            for label, salary, stated, wanted, kw in (
                    ("right", 1800.00, 1800.00 + insured, {}, {}),
                    ("left out", 1800.00, 1800.00, {asym: (None, None)}, {}),
                    ("over the old cap with it", old, old, {asym: (None, None)}, {}),
                    ("the cap with it", old - insured, old, {}, {})):
                last = contract(salary, 4, round(salary + put, 2), stated=round(stated, 2),
                                **{header: amount})
                expect(f"{header} {'in' if inside else 'beside'} БРУТО, {label}",
                       others + [last], wanted, [6], mapping=where, **kw)
    expect("a card in БРУТО that nobody insures", [
        dict(row(f"Лице {n}", 1530.00 + n, 1500.00 + n, base=1500.00 + n), **{card: 30.00})
        for n in range(3, 7)] + [contract(1800.00, 4, 1830.00, stated=1800.00, **{card: 30.00})],
        {}, [6], mapping=lists(in_=[card], beside=[]))
    expect("a card beside it, of one row alone", [plain, contract(old, 4, **{card: 30.00})],
           OPEN, [3], mapping=lists())
    expect("wrong with the card and without it", [plain, contract(
        1800.00, 4, stated=1750.00, **{card: 30.00})], OPEN, mapping=lists(),
        why=f"нито с „{card}“, нито без нея")
    expect("a card that is not placed", [plain, contract(old, 4, **{card: 30.00})],
           OPEN, unsettled=[3], mapping=lists(beside=[]), why="или придобивката на реда")

    # --------------------------------------------------------- where it settles nothing
    hint = "под `payments`, какво показва „Основна“"
    for label, mapping in (("no payments in the mapping", {}),
                           ("the template as it is shipped", {"payments": {
                               "base_salary": None, "without_contributions": None}})):
        if hint not in expect(label, [plain, contract(old, 4)], {}, unsettled=[3],
                              mapping=mapping):
            fail(f"payments: {label}: the coverage does not say what would settle the row")
    for label, last, wanted, hinted in (
            ("a contract salary", contract(1800.00, 4, stated=1800.00), (1800.00, 2160.00), True),
            ("a row that closes", row("Лице 2", 1800.00, 1700.00), (1700.00, 1800.00), False)):
        said = expect(f"accused without the mapping, {label}", [plain, last], {F1: wanted})
        if (hint in said) != hinted or ("тогава редът може да е верен" in said) != hinted:
            fail(f"payments: accused without the mapping, {label}: {said!r}")
    if hint in expect("БРУТО holds money that is in no column", [
            plain, contract(old, 1, new + 600)], {}, unsettled=[3], mapping=lists(),
            why="в БРУТО има сума, която не е в описана колона"):
        fail("payments: asks for the lists that are there")
    expect("an amount nobody has named", [plain, dict(contract(new + 200, 4), **{aid: 60.00})],
           {}, unsettled=[3], mapping=lists(), add=(aid,), composition=False,
           why=f"не са описани „{aid}“")
    expect("the same column, empty on this row", [plain, dict(contract(new + 200, 4), **{
        aid: 0})], {B4: (old, None)}, [3], mapping=lists(), add=(aid,), composition=False)
    off = contract(new + 200, 4)
    off["НЕТО преди удръжки"] = off["НЕТО за изплащане"] = round(off["НЕТО за изплащане"] - 90, 2)
    expect("a net that does not follow from БРУТО", [plain, off],
           {I1: (off["НЕТО преди удръжки"], round(off["НЕТО преди удръжки"] + 90, 2))},
           unsettled=[3], mapping=lists(), why="нетото не следва от БРУТО")
    # The same reasons under the cap, where the columns used to accuse the row instead.
    advance = contract(1800.00, 4, stated=1800.00, **{"Аванс": 300.00})
    advance["НЕТО за изплащане"] = round(advance["НЕТО за изплащане"] - 300, 2)
    expect("no subtotal, and an advance in `ignore`", [plain, advance], {},
        mapping=lists(ignore=["Аванс"]), add=("Аванс",), drop=("НЕТО преди удръжки",),
        why="нетото не следва от БРУТО")
    for text in ("виж чл. 220", "няма", "x", "н/п"):
        for salary, kw in ((old, {"unsettled": [3]}), (1800.00, {})):
            expect(f"a payment that is no amount, {text!r}", [plain, dict(contract(
                salary, 4, stated=salary), **{notice: text})], {}, mapping=lists([notice]),
                add=(notice,), why="не е записано като число", **kw)
    for salary, kw in ((old, {"unsettled": [3]}), (1800.00, {})):
        for amount, why in ((300.00, f"точно без „{aid}“, което описът оставя в `ignore`"),
                            (salary / 5, "сума, която описът не брои в него")):
            # The second is as large as the leave, and БРУТО is the columns to the cent.
            expect(f"a payment left in `ignore`, {amount:.2f}", [plain, dict(contract(
                salary, 4, salary + amount, stated=salary), **{aid: amount})], {}, **kw,
                mapping=lists(ignore=[aid]), add=(aid,), why=why)
    expect("two of them", [plain, dict(contract(1800.00, 4, 1950.00, stated=1800.00), **{
        aid: 100.00, notice: 50.00})], {}, mapping=lists(ignore=[aid, notice]),
        add=(aid, notice), why=f"точно без „{aid}“ и „{notice}“")
    # A day not worked, and in `ignore` a payment as large as it: БРУТО is the salary again.
    for salary, short in ((1800.00, 90.00), (round(old / 0.95, 2), round(old / 0.95 - old, 2))):
        rows = [plain, dict(contract(salary, 0, salary, stated=round(salary - short, 2)), **{
            aid: short, "Отраб. дни": 19})]
        if salary < old:
            expect("a payment as large as the day not worked", rows, {},
                   mapping=lists(ignore=[aid]), add=(aid,), why=f"точно без „{aid}“")
        else:
            cov = _expect("payments: the same at the old cap", rows, {}, tmpdir,
                          mapping=lists(ignore=[aid]), add=(aid,))
            if cov["stale_cap_either"] != {3: (salary, [[aid]])}:
                fail(f"payments: the same at the old cap: {cov['stale_cap_either']}")
    # Of another amount it leaves the row over the old cap, and how far over is not known.
    expect("a payment in `ignore` on a row over the cap", [plain, dict(
        contract(old + 50, 4, old + 350), **{aid: 300.00})], {B4: (old, None)}, [3],
        mapping=lists(ignore=[aid]), add=(aid,), texts=(
            f"дължимо поне {old + 50:.2f}", "и без сума от `ignore`"))
    expect("an advance in `ignore`, more than the row is over by", [plain, dict(
        contract(old + 50, 4), **{"Аванс": 200.00})], {B4: (old, None)}, [3],
        mapping=lists(ignore=["Аванс"]), add=("Аванс",),
        texts=(f"дължимо поне {old + 50:.2f}",), silent=("`ignore`",))
    expect("a contribution in `ignore` is no payment", [plain, dict(
        contract(new + 50, 4), **{"ДЗПО - лице": 60.00})], {B4: (old, None)}, [3],
        mapping=lists(ignore=["ДЗПО - лице"]), add=("ДЗПО - лице",), silent=("`ignore`",))

    # ------------------------------------------- БРУТО against the declared, on any other row
    said = "не съвпада с дохода по БРУТО, който с допустимото по практиката на файла е 1800.00"
    expect("a contract salary under the cap", [plain, contract(1800.00, 4, stated=1800.00)],
           {}, [3], mapping=lists())
    expect("declared too low", [plain, contract(1800.00, 4, stated=1700.00)],
           {F1: (1700.00, None)}, [3], mapping=lists(), texts=(said, "колоните дават 2160.00"))
    expect("declared as the columns", [plain, contract(1800.00, 4, stated=2160.00)],
           {F1: (2160.00, None)}, [3], mapping=lists(), texts=(said,))
    expect("days not worked, and the whole salary declared", [plain, contract(
        1800.00, 0, stated=1800.00, off=4)], {F1: (1800.00, None)}, [3], mapping=lists(),
        texts=("е 1440.00",))
    expect("the same at the old cap", [plain, contract(old, 0, off=4)], {F1: (old, None)}, [3],
           mapping=lists(), texts=(f"е {old * 0.8:.2f}",))
    expect("the same over the new one", [plain, contract(2800.00, 0, stated=2800.00, off=8)],
           {B4: (2800.00, None)}, [3], mapping=lists(), texts=("по БРУТО е 1680.00",))
    expect("over the new one, and nobody knows by how much", [plain, contract(
        2800.00, 0, stated=2800.00, off=8, **{comp: 100.00})], {B4: (2800.00, None)},
        mapping=lists(), why="описът не казва дали")
    expect("without the mapping", [plain, contract(1800.00, 4, stated=1700.00)],
           {F1: (1700.00, 2160.00)}, silent=("БРУТО",))
    expect("over the cap in both", [plain, contract(new + 100, 4, stated=new + 100)],
           {B4: (new + 100, new)}, [3], mapping=lists())
    # БРУТО that a contract salary does not explain is short of an accrual.
    expect("the whole month worked, and БРУТО is less", [plain, dict(row(
        "Лице 2", 1800.00, 1800.00, base=1800.00), **{"Бонус": 200.00})], {}, mapping=lists(),
        why="или в БРУТО липсва начисление (K1), или никой не е работил целия месец")
    # Nobody was there all month, and nothing is missing from БРУТО.
    expect("a firm of one, two days not worked", [contract(2000.00, 0, stated=1800.00, off=2)],
           {}, mapping=lists(), why="повече дни от този ред няма никой на листа")
    # Days that count the leave in say nothing of who worked them, and neither do days that
    # hold the unpaid leave: the row's income is its БРУТО either way.
    expect("the leave is counted in the days worked", [plain, dict(contract(
        1800.00, 4, stated=2160.00), **{"Отраб. дни": 20, "Дни платен отпуск": 0})],
        {F1: (2160.00, None)}, [3], mapping=lists())
    expect("the unpaid leave is counted in the days worked", [plain, dict(contract(
        1800.00, 0, stated=1800.00, off=4), **{"Отраб. дни": 20})], {F1: (1800.00, None)}, [3],
        mapping=lists(), rename={"Отраб. дни": "Отработени дни (вкл. неплатен отпуск)"})
    expect("less than a contract salary explains", [plain, dict(contract(
        1800.00, 4, 1300.00, stated=1300.00), **{"Бонус": 1000.00})], {}, mapping=lists(),
        why="в БРУТО липсва начисление (K1)")
    sick = {"Болнични (работодател)": 150.00, "Дни болничен": 2}
    for stated, wanted in ((1770.00, {}), (1620.00, {A.F9_SICK_PAY_OUT_OF_INSURABLE: (
            None, None)})):
        expect(f"sick pay, {stated:.2f} declared", [plain, contract(
            1800.00, 0, 1770.00, stated=stated, off=2, **sick)], wanted, [3], mapping=lists())
    # ---------------------------------------------------------- nothing earned for work
    F9 = A.F9_SICK_PAY_OUT_OF_INSURABLE
    for stated, wanted in ((140.00, {}), (0, {F9: (None, None)}), (2000.00, {
            F1: (2000.00, None)}), (2140.00, {F1: (2140.00, None)}), (new, {F1: (new, None)})):
        expect(f"ill the whole month, {stated:.2f} declared", [plain, away(
            140.00, stated, 20, 140.00)], wanted, [3], mapping=lists())
    for stated, wanted in ((0, {}), (2000.00, {F1: (2000.00, None)})):
        for blank in (0, None):
            gone = away(0, stated)
            gone = {k: blank if v == 0 and k not in ("Отраб. дни", "Осигурителен доход") else v
                    for k, v in gone.items()}
            expect(f"unpaid leave all month, {stated:.2f} declared, zeros are {blank}",
                   [plain, gone], wanted, [3], mapping=lists())
    ill = dict(row("Лице 2", 140.00, 140.00, sick=140.00), **{"Отраб. дни": 0, "Дни болничен": 20})
    expect("ill the whole month, and it is accrued", [plain, ill], {},
           mapping=lists(base="accrued"))
    expect("and nothing declared", [plain, dict(row("Лице 2", 140.00, 0, sick=140.00), **{
        "Отраб. дни": 0, "Дни болничен": 20})], {F9: (None, None)}, mapping=lists(base="accrued"))
    # A benefit makes no income by itself. A file that insures it then is not accused of that.
    for stated, kw in ((0, {}), (30.00, {}), (1000.00, {
            "why": f"не е болничните от работодателя, нито те заедно с „{card}“"})):
        cards = [dict(row(f"Лице {n}", 1500.00 + n, 1530.00 + n), **{card: 30.00})
                 for n in range(4)]
        expect(f"away with a card, {stated:.2f} declared", cards + [away(
            0, stated, **{card: 30.00})], {}, () if kw else [6], mapping=lists(), **kw)

    expect("ill the whole month, without the mapping", [plain, dict(row(
        "Лице 2", 140.00, 500.00, sick=140.00), **{"Отраб. дни": 0, "Дни болничен": 20})], {})

    # ------------------------------------------------------------- declared at this year's cap
    said_in = [dict(row(f"Лице {n}", 1500.00 + n, 1530.00 + n), **{card: 30.00}) for n in range(4)]
    said_out = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n), **{card: 30.00})
                for n in range(4)]
    for salary, off, wanted, right in ((3000.00, 10, {F1: (new, None)}, [3]),
                                       (3600.00, 5, {}, [3])):
        expect(f"the cap declared for {salary * (20 - off) / 20:.2f}", [plain, contract(
            salary, 0, stated=new, off=off)], wanted, right, mapping=lists())
    expect("the cap declared for a БРУТО nobody can read", [plain, contract(
        3000.00, 0, stated=new, off=10, **{comp: 100.00})], {}, mapping=lists(),
        why="описът не казва дали обезщетението по чл. 224")
    expect("the same, and БРУТО reaches it", [plain, contract(
        3600.00, 0, stated=new, off=5, **{comp: 100.00})], {}, mapping=lists(),
        why="описът не казва дали обезщетението по чл. 224")
    expect("accrued pay that is БРУТО at the cap, and чл. 224 pay in neither list", [plain, dict(
        row("Лице 2", new + 50, new), **{comp: 100.00})], {}, mapping=lists(base="accrued"))
    expect("a card may take it there", [plain, contract(
        new - 20, 4, stated=new, **{card: 30.00})], OPEN, [3], mapping=lists())
    expect("the cap declared, and earned is less", [plain, row("Лице 2", 1950.00, new)],
           {F1: (new, 1950.00)}, mapping=lists(base="accrued"))
    expect("the same without the mapping", [plain, row("Лице 2", 1950.00, new)], {})
    # Accrued pay, and what was taken off for absence in a column of its own: БРУТО is under it.
    for taken, why in ((150.00, "или има сума извън колоните (K1)"), (50.00, None)):
        expect(f"the cap declared, and {taken:.2f} taken off the columns", [plain, row(
            "Лице 2", new + 100 - taken, new, base=new + 100)], {},
            mapping=lists(base="accrued"), why=why)
    # 2026 has two caps, and the other one is no income of this row.
    june, year = A.R.for_period(A.SKILL_DIR, "max_insurable", 2026, 6), {"title": "09.2026"}
    for label, last, wanted, right, more in (
            ("half the month not worked", contract(3000.00, 0, stated=june, off=10),
             {B4: (june, None)}, [3], {"texts": ("за друг период", "а по БРУТО е 1500.00")}),
            ("less than the cap", row("Лице 2", 2200.00, june), {B4: (june, 2200.00)}, (),
             {"texts": ("а по съставките на реда е 2200.00",)}),
            ("more than the cap", row("Лице 2", 3000.00, june), {B4: (june, old)}, (), {}),
            ("exactly that", row("Лице 2", june, june), {}, (), {}),
            ("nobody knows what", contract(3000.00, 0, stated=june, off=10, **{comp: 100.00}),
             {B4: (june, None)}, (), {"why": "описът не казва дали"}),
            ("this period's cap for half a month", contract(3000.00, 0, stated=old, off=10),
             {F1: (old, None)}, [3], {}),
            ("over both", contract(3000.00, 0, stated=3000.00, off=10), {B4: (3000.00, None)},
             [3], {"texts": ("а по БРУТО е 1500.00",)}),
            ("a contract salary", contract(1800.00, 4, stated=1800.00), {}, [3], {})):
        expect(f"2026, the other cap for {label}", [plain, last], wanted, right, mapping=lists(),
               **year, **more)
    expect("2026, without the mapping", [plain, row("Лице 2", june, june)], {B4: (june, old)},
           **year)
    expect("over the cap, and the practice is not known", [plain, contract(
        2800.00, 0, stated=2800.00, off=8, **{card: 30.00})], {**OPEN, B4: (2800.00, None)}, [3],
        mapping=lists())

    expect("over the cap with the insured card", said_in + [contract(
        new - 20, 4, stated=2600.00, **{card: 30.00})], {B4: (2600.00, new)}, [6],
        mapping=lists())
    expect("over the cap, and the practice is not known", [plain, dict(row(
        "Лице 2", 1500.00, 2600.00), **{card: 30.00})], {**OPEN, B4: (2600.00, None)},
        mapping=lists(base="accrued"), silent=("а по съставките",))
    expect("the same without the mapping", [plain, dict(row("Лице 2", 1500.00, 2600.00), **{
        card: 30.00})], {**OPEN, B4: (2600.00, new)})
    expect("over the cap, accrued, and БРУТО is less", [plain, row(
        "Лице 2", 2200.00, 2600.00, base=2300.00)], {B4: (2600.00, None)},
        mapping=lists(base="accrued"), texts=("а по съставките на реда е 2300.00",))
    # What the other rows do with the card decides whether it can take the row to the cap.
    for others, stated, wanted in ((said_in, new, {}), (said_out, new, {F1: (new, None)})):
        expect(f"the cap declared {30 - 20:.2f} over, card {'in' if wanted == {} else 'out'}",
               others + [contract(new - 20, 4, stated=stated, **{card: 30.00})], wanted,
               [6], mapping=lists())
    # A card that lifts БРУТО over the old cap, and the income is not from the columns.
    expect("the insured card takes it over the old cap", said_in + [contract(
        old - 10, 4, stated=old, **{card: 30.00})], {B4: (old, None)}, [6], mapping=lists(),
        texts=(from_gross, if_whole))
    expect("the same accrued, and БРУТО is less", said_in + [dict(row(
        "Лице 2", old - 60, old, base=old - 10), **{card: 30.00})], {B4: (old, None)},
        mapping=lists(base="accrued"), texts=("защо не се събират (K1)",), silent=(from_gross,))
    expect("the card counted twice", said_in + [dict(row(
        "Лице 2", 1500.00, 1560.00), **{card: 30.00})], {F1: (1560.00, 1530.00)},
        mapping=lists(base="accrued"))
    # A row at the cap is no example: many sums end there.
    expect("two cards and one at the cap", said_in[:2] + [dict(row(
        "Лице 2", new - 30, new), **{card: 30.00})], OPEN, mapping=lists(base="accrued"))
    # An amount in `ignore` explains nothing with a card that the file does not insure.
    expect("the card and an ignored amount together", said_out + [contract(
        2000.00, 4, stated=1930.00, **{card: 30.00, aid: 100.00})], {F1: (1930.00, None)}, [6],
        mapping=lists(ignore=[aid]), add=(aid,))
    # Somebody away with an insured card is no third example of what the file does.
    expect("two cards and one away", said_in[:2] + [away(0, 30.00, **{card: 30.00})], OPEN,
           [4], mapping=lists())
    expect("sick pay left out next to a card", [plain, dict(row(
        "Лице 2", 1640.00, 1500.00, sick=140.00), **{card: 30.00})], {**OPEN, F9: (None, None)},
        mapping=lists(base="accrued"))

    # ------------------------------------------------------------- numbers written as text
    said_text = [dict(row(f"Лице {n}", 1530.00 + n, 1530.00 + n, base=1500.00 + n), **{
        card: 30.00}) for n in range(4)]
    for figure in ("30,00", "30.00 EUR"):
        where = lists(in_=[card], beside=[])
        expect(f"an insured card of {figure!r}", said_text + [contract(
            2000.00, 4, 2030.00, stated=2030.00, **{card: figure})], {}, [6], mapping=where)
        expect(f"every card {figure!r}", [dict(x, **{card: figure}) for x in said_text],
               {}, mapping=where)
    for name, cell in (("Основна за отработеното", "2 000,00"), ("Платен отпуск", "400,00")):
        for stated, wanted in ((2000.00, {}), (1900.00, {F1: (1900.00, None)})):
            expect(f"„{name}“ is {cell!r}, {stated:.2f} declared", [plain, dict(contract(
                2000.00, 4, stated=stated), **{name: cell})], wanted, [3], mapping=lists())
    # Without the mapping such a cell counts for nothing, as it always has.
    expect("leave pay as text, without the mapping", [plain, dict(row(
        "Лице 2", 2000.00, 2000.00, base=1600.00), **{"Платен отпуск": "400,00"})],
        {F1: (2000.00, 1600.00)})
    for cell, number in ((7, 7), (7.5, 7.5), (True, None), ("1 700,00 лв.", 1700), ("-5", -5),
                         ("1.234,50 EUR", 1234.5), ("1,234.50", 1234.5), ("1.234", 1234),
                         ("1234", 1234), ("12,5", 12.5), (None, 0), ("", 0), (" – ", 0),
                         ("няма", None), ("5 дни", None)):
        if A._figure(cell, None) != number:
            fail(f"payments: {cell!r} is read as {A._figure(cell, None)}, not {number}")
    for name in ("БРУТО", "ДДФЛ", "Лични вноски общо", "НЕТО преди удръжки", card):
        cell = "няма" if name == card else "1 234,00"
        got, found, cov = _findings([plain, dict(contract(1800.00, 4, stated=1800.00), **{
            name: cell})], tmpdir, mapping=lists())
        if set(got) - {I1} or [w for w, held in cov["by_hand"].items() if held == [3]] != [
                f"„{name}“ не е записано като число"]:
            fail(f"payments: „{name}“ is {cell!r}: {got} {cov['by_hand']}")
    # No tax is due, and the cell is left empty.
    low = contract(900.00, 4, stated=900.00)
    low.update({"ДДФЛ": None, "Данъчна основа": None, "НЕТО преди удръжки": round(
        900.00 - low["Лични вноски общо"], 2)})
    low["НЕТО за изплащане"] = low["НЕТО преди удръжки"]
    for drop in ((), ("НЕТО преди удръжки",)):
        expect("no tax and an empty cell", [plain, low], {}, [3], mapping=lists(), drop=drop)

    # The net alone, where the file has no subtotal: read as text it confirms nothing.
    for cell, why in (("1 234,00", "„НЕТО за изплащане“ не е записано като число"),
                      (1.00, "нетото не следва от БРУТО")):
        expect(f"no subtotal, and the net is {cell!r}", [plain, dict(contract(
            1800.00, 4, stated=1800.00), **{"НЕТО за изплащане": cell})], ANY,
            mapping=lists(), why=why, drop=("НЕТО преди удръжки",))
    # Without the contributions the net cannot follow, and accrued pay does not need it to.
    few_nets = ("Лични вноски общо",)
    expect("no column for the contributions", [plain, contract(1800.00, 4, stated=1800.00)], {},
           mapping=lists(), drop=few_nets, why="нетото не следва от БРУТО")
    expect("the same, accrued", [plain, row("Лице 2", 1800.00, 1800.00)], {},
           mapping=lists(base="accrued"), drop=few_nets)
    # No БРУТО: the column is not there, or the cell is empty for somebody who has worked.
    nothing = contract(1800.00, 4, stated=1800.00, **{"БРУТО": None})
    for label, last, kw in (("cell", nothing, {}), ("column", away(0, 0), {"drop": ("БРУТО",)})):
        expect(f"no {label} for БРУТО", [plain, last], ANY, mapping=lists(), why="редът няма БРУТО",
               **kw)
    expect("no БРУТО at the old cap", [plain, dict(nothing, **{"Осигурителен доход": old})], ANY,
           mapping=lists(), why="редът няма БРУТО")
    expect("the same over it", [plain, contract(old + 200, 4, **{"БРУТО": None})], ANY,
           unsettled=[3], mapping=lists(), why="редът няма БРУТО")
    expect("the days are not filled in", [plain, dict(contract(
        2000.00, 0, stated=1800.00, off=2), **{"Отраб. дни": None})], {}, [3], mapping=lists())
    # What is wrong after the subtotal says nothing of БРУТО.
    expect("a wrong net after a right subtotal", [plain, dict(contract(
        1800.00, 4, stated=1800.00), **{"НЕТО за изплащане": 1.00})], ANY, [3], mapping=lists())

    # ------------------------------------------------ a benefit whose place nobody has given
    # As large as the day not worked: in БРУТО with 950 earned, or beside it with the whole 1000.
    nobody = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n), **{card: 30.00}) for n in range(4)]
    for stated in (950.00, 1000.00):
        expect(f"a card as large as the day not worked, {stated:.2f}", nobody + [contract(
            1000.00, 0, 1000.00, stated=stated, off=1, **{card: 50.00})], {},
            mapping=lists(beside=[]), why="или придобивката на реда")
    inside = [dict(row(f"Лице {n}", 1530.00 + n, 1500.00 + n, base=1500.00 + n), **{card: 30.00})
              for n in range(4)]
    for stated, wanted in ((950.00, {}), (980.00, {F1: (980.00, None)})):
        expect(f"the same with the place given, {stated:.2f}", inside + [contract(
            1000.00, 0, 1000.00, stated=stated, off=1, **{card: 50.00})], wanted, [6],
            mapping=lists(in_=[card], beside=[]))

    # ------------------------------------------------- the fault is not in the declared income
    over = row("Лице 2", 1700.00, 1700.00, base=1500.00)
    for base, why in (("accrued", "или има сума извън колоните (K1)"),
                      ("contract", "в БРУТО има сума, която не е в описана колона")):
        expect(f"overtime in БРУТО and in no column, {base}", [plain, over], {},
               mapping=lists(base=base), why=why)
    if "тогава редът може да е верен" in expect("and another figure declared", [plain, row(
            "Лице 2", 1700.00, 1600.00, base=1500.00)], {F1: (1600.00, None)},
            mapping=lists(base="accrued"), silent=("ограничено до максималния",)):
        fail("payments: the coverage asks for the mapping of a company that has filled it in")
    expect("and чл. 224 pay in it, not placed", [plain, dict(row(
        "Лице 2", 1800.00, 1700.00, base=1500.00), **{comp: 100.00})], {},
        mapping=lists(base="accrued"), why="или има сума извън колоните (K1)")
    expect("a bonus, and another figure declared", [plain, contract(
        1700.00, 2, stated=1600.00, **{"Бонус": 200.00})], {F1: (1600.00, None)}, [3],
        mapping=lists())
    # Under the old cap by the columns, over it by БРУТО, and declared at it: wrong either way.
    expect("the old cap for accrued pay under it", [plain, row(
        "Лице 2", old + 200, old, base=1500.00)], {F1: (old, None)}, mapping=lists(base="accrued"),
        texts=("„Основна“ според описа е начислената, но колоните не дават БРУТО",))
    short_by = contract(1500.00, 2, stated=1700.00, **{"Бонус": 200.00})
    expect("БРУТО is short of the bonus that is declared", [plain, short_by], {}, mapping=lists(),
           why="е точно БРУТО и още веднъж бонусът")

    # ------------------------------------------------------ the other benefits that are insured
    life, dpo, pack = ("Застраховка Живот за сметка на работодателя",
                       "ДПО за сметка на работодателя", "Здравен пакет")

    def stated(names, whole=True, **kw):
        """The mapping of a company that insures these benefits, which stand beside БРУТО."""
        return lists(beside=(card, dzo, *names), **{"whole" if whole else "over": names}, **kw)

    def both_ways(income, declared, given, **more):
        """The same income as accrued pay, and as a contract salary with four days off."""
        yield "accrued", dict(row("Лице 2", income, declared), **given, **more)
        yield "contract", dict(contract(round(income / 0.8, 2), 0, stated=declared, off=4),
                               **given, **more)

    three = {life: 40.00, dpo: 50.00, pack: 60.00}
    for label, given, over in (
            ("one benefit", {life: 60.00}, 60 - free),
            ("two", {life: 60.00, dpo: 50.00}, 110 - free),
            ("two, each under the threshold", {life: 20.00, dpo: 20.00}, 40 - free),
            ("three", three, 150 - free), ("one under it", {life: 20.00}, 0),
            ("one beside a premium under it", {life: 60.00, dzo: 20.00}, 80 - free)):
        names, whole = [h for h in given if h != dzo], sum(v for h, v in given.items() if h != dzo)
        for insured, part in ((True, whole), (False, over)):
            if insured and dzo in given:
                continue
            for base, last in both_ways(1600.00, 1600.00 + part, given):
                about = dict(mapping=stated(names, insured, base=base), add=names)
                # What the file does with the premium does not show from a row that shares one
                # threshold with the benefits, and it is right with the premium in and out.
                premium = OPEN if dzo in given else {}
                expect(f"{label}, insured by {part:.2f}, {base}", [plain, last], premium,
                       [3] if base == "contract" else [], **about)
                if part and dzo not in given and label != "two, each under the threshold":
                    # Declared without it: either it is owed, or the answer is wrong.
                    said = expect(f"{label}, left out, {base}", [plain, *[v for b, v in both_ways(
                        1600.00, 1600.00, given) if b == base]], {},
                        [3] if base == "contract" else [], **about,
                        why="Декларираният е точно без „" + "“ и „".join(names).replace(
                            "“ и „", "“, „", len(names) - 2))
                    if f"По описа доходът е {1600 + part:.2f} на ред 3" not in said:
                        fail(f"payments: {label}, left out, {base}: {said}")
    # Declared by something else, the finding does not say that the benefits are what it lacks.
    expect("insured, and the row is wrong by another amount", [plain, dict(row(
        "Лице 2", 1600.00, 1500.00), **{life: 60.00})], {F1: (1500.00, 1660.00)},
        mapping=stated([life], base="accrued"), add=(life,), silent=(
            "точно без", "друг отговор", "Разликата е остатъкът"))
    # In БРУТО, over the threshold and in `ignore`: the row has too much by what is left of it.
    for used, amount in ((0, 1660.00 - free), (20.00, 1660.00 - (free - 20.00))):
        said = expect(f"over the threshold and in БРУТО, {used:.2f} of it used", [plain, dict(
            contract(2000.00, 0, 1660.00, off=4, stated=amount), **{
                life: 60.00, "Заем": 75.00, dpo: used})], {}, [3], add=(life, "Заем", dpo),
            mapping=lists(over=[dpo], beside=(card, dzo, dpo), ignore=[life, "Заем"]),
            why=f"остатъкът за лицето от необлагаемия праг от {free:.2f}")
        if f"„{life}“ в `" in said or "„Заем“ в `" in said:
            fail(f"payments: over the threshold and in БРУТО: a column is named in {said}")
    said = expect("two in the list, and the row has one of them", [plain, dict(row(
        "Лице 2", 1600.00, 1600.00), **{life: 60.00, dpo: 0})], {}, mapping=stated(
            [life, dpo], base="accrued"), add=(life, dpo), why=f"точно без „{life}“")
    if f"без „{life}“ и" in said or f"без „{dpo}“" in said:
        fail(f"payments: a benefit that the row does not have is named in {said}")

    # The threshold is one for the person. A company that has taken it off each benefit is no
    # correct row and no wrong one for this script to call: a person looks at it.
    for label, given, over in (
            ("two", {life: 60.00, dpo: 50.00}, 110 - 2 * free), ("three", three, 150 - 3 * free),
            ("two under it", {life: 20.00, dpo: 20.00}, 0),
            ("one beside a premium", {life: 60.00, dzo: 50.00}, 110 - 2 * free),
            ("one beside a premium that is out", {life: 60.00, dzo: 50.00, pack: 40.00},
             100 - 2 * free)):
        names = [h for h in given if h != dzo]
        for base, last in both_ways(1600.00, 1600.00 + over, given):
            expect(f"{label}, a threshold for each, {base}", [plain, last],
                   OPEN if dzo in given else {}, mapping=stated(names, False, base=base),
                   add=names, why="а той е един за лицето")
    # The same beside a deduction for absence that the mapping leaves in `ignore`.
    expect("a threshold for each, and a deduction in `ignore`", [plain, dict(row(
        "Лице 2", 1500.00, 1610.00 - 2 * free, base=1600.00), **{
            CUT: 100.00, life: 60.00, dpo: 50.00})], {}, add=(CUT, life, dpo),
        mapping=stated([life, dpo], False, base="accrued", ignore=[CUT]),
        why=f"без „{CUT}“")
    # Three rows with nothing but a premium say that the file insures what is over in it.
    premiums = [dict(row(f"Лице {n}", 1500.00 + n, 1550.00 + n - free), **{dzo: 50.00})
                for n in range(3, 6)]
    shares = dict(mapping=stated([life], False, base="accrued"), add=(life,))
    with_both = {life: 60.00, dzo: 50.00}
    expect("the premium is insured, one threshold for both", premiums + [dict(row(
        "Лице 2", 1600.00, 1710.00 - free), **with_both)], {}, **shares)
    expect("the same, and the premium is left out", premiums + [dict(row(
        "Лице 2", 1600.00, 1660.00 - free), **with_both)], {A.F10_EXCESS_ASYMMETRY: (None, None)},
        **shares)
    # Where they say that it is not, it may have used the threshold up before the life insurance
    # all the same, or not: 60 or what is over it. More than that is the premium itself.
    left = [dict(x, **{"Осигурителен доход": x["БРУТО"]}) for x in premiums]
    neither = "нито ако го изчерпва „Доброволно здравно осигуряване (премия)“"
    for part, wanted, why in ((60 - free, {}, None), (60.00, {}, None),
                              (110 - free, {A.F10_EXCESS_ASYMMETRY: (None, None)}, None),
                              (5.00, {}, neither), (0, {}, f"точно без „{life}“"),
                              (110.00, {}, neither)):
        expect(f"the premium is not insured, and {part:.2f} is", left + [dict(row(
            "Лице 2", 1600.00, 1600.00 + part), **with_both)], wanted, **shares, why=why)
    for less, why in ((45, None), (60, None), (61, neither), (79, neither)):
        expect(f"the same at the cap, {less} under it", left + [dict(row(
            "Лице 2", new - less, new), **with_both)], {}, **shares, why=why)
    for less, due in ((20, new), (50, None)):
        expect(f"and over the cap, {less} under it", left + [dict(row(
            "Лице 2", new - less, new + 100), **with_both)], {B4: (new + 100, due)}, **shares)
    # On a row that holds the employer's sick pay out of the income, by either of them too.
    for part in (60 - free, 60.00):
        expect(f"sick pay left out, and {part:.2f} insured", left + [dict(row(
            "Лице 2", 1600.00, 1500.00 + part, sick=100.00), **with_both)],
            {A.F9_SICK_PAY_OUT_OF_INSURABLE: (None, None)}, **shares)
    # And next to a card that nobody knows the file insures.
    expect("sick pay left out beside a card, and 60.00 insured", left + [dict(row(
        "Лице 2", 1600.00, 1560.00, sick=100.00), **{card: 30.00}, **with_both)],
        {**OPEN, A.F9_SICK_PAY_OUT_OF_INSURABLE: (None, None)}, **shares)
    expect("and the card with it", left + [dict(row(
        "Лице 2", 1600.00, 1590.00, sick=100.00), **{card: 30.00}, **with_both)],
        {**OPEN, A.F9_SICK_PAY_OUT_OF_INSURABLE: (None, None)}, **shares)
    # Two mistakes in one row: the premium is counted in against the others as well. What the law
    # has settled is named, and no due figure is given: two incomes are right here.
    expect("sick pay left out, and the premium counted in", left + [dict(row(
        "Лице 2", 1600.00, 1610.00 - free, sick=100.00), **with_both)],
        {A.F9_SICK_PAY_OUT_OF_INSURABLE: (None, None)}, **shares)
    for where in (dict(in_=[comp]), dict(beside=(card, dzo, life, comp))):
        where = {"beside": (card, dzo, life), **where}
        expect(f"чл. 224 pay and the premium counted in, {list(where)}", left + [dict(row(
            "Лице 2", 1690.00 if "in_" in where else 1600.00, 1800.00 - free, base=1600.00),
            **{comp: 90.00}, **with_both)], {A.F1_COMPENSATION_IN_INSURABLE: (None, None)},
            add=(life,), mapping=lists(base="accrued", over=[life], **where))
    # What the law has settled is wrong whatever the file does with its card, and only that.
    beside_card = {card: 30.00}
    for mapped in (lists(in_=[comp], base="accrued"), {}):
        said = "with the mapping" if mapped else "without it"
        for label, last, wanted, why in (
                ("чл. 224 pay counted in", dict(row("Лице 2", 1690.00, 1690.00, base=1600.00), **{
                    comp: 90.00}), {A.F1_COMPENSATION_IN_INSURABLE: (None, None)}, None),
                ("чл. 224 pay left out", dict(row("Лице 2", 1690.00, 1600.00, base=1600.00), **{
                    comp: 90.00}), {}, None),
                ("sick pay counted in", row("Лице 2", 1700.00, 1700.00, sick=100.00), {}, None),
                ("sick pay, and another amount", row("Лице 2", 1700.00, 1234.00, sick=100.00), {},
                 "не се получава нито с"), ("no sick pay, and another amount", row(
                     "Лице 2", 1700.00, 1234.00), {}, "не се получава нито с")):
            expect(f"{label} beside a card, {said}", [plain, dict(last, **beside_card)],
                   {**OPEN, **wanted}, mapping=mapped, why=why if mapped else None)
    # A premium shown with a minus, for one taken back, uses nothing up.
    for part, wanted in ((60 - free, {}), (60.00, None), (0, None)):
        got = _findings(left + [dict(row("Лице 2", 1600.00, 1600.00 + part), **{
            life: 60.00, dzo: -50.00})], tmpdir, **shares)
        if (not got[0] and not got[2]["by_hand"]) != (wanted == {}):
            fail(f"payments: a premium taken back, {part:.2f} insured: {got[0]}, "
                 f"{got[2]['by_hand']}")
    # A card on such a row is judged with either.
    for others, own in ((0, 30.00), (30.00, 0)):
        carded = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n + others), **{card: 30.00})
                  for n in range(6, 9)]
        for part in (60 - free, 60.00):
            expect(f"a card, {own:.2f} of it insured, {others:.2f} on the others, {part:.2f}",
                   left + carded + [dict(row("Лице 2", 1600.00, 1600.00 + own + part), **{
                       card: 30.00}, **with_both)], {A.F10_IN_KIND_ASYMMETRY: (None, None)},
                   **shares)
    # Over the cap whatever the premium does, and it is in.
    expect("a premium insured, over the cap", left + [dict(row(
        "Лице 2", new - 20, new + 90 - free), **with_both)],
        {B4: (round(new + 90 - free, 2), new), A.F10_EXCESS_ASYMMETRY: (None, None)}, **shares)
    # Neither the card nor the premium shows, and of one amount for the two neither does.
    for label, rows, why in (
            ("nobody knows of either", [plain, dict(row(
                "Лице 2", 1600.00, 1700.00), **{card: 30.00, dzo: 50.00})],
             f"нито с „{card}“ и „{dzo}“, нито без тях, а дали файлът ги осигурява"),
            ("of one amount", [dict(row(f"Лице {n}", 1500.00 + n, 1530.00 + n), **{
                card: 30.00, dzo: 30.00 + free}) for n in range(4)], "")):
        got, found, cov = _findings(rows, tmpdir, mapping=lists(base="accrued"))
        if [f["id"] for f in found] != [next(iter(OPEN))] * 2 or (
                why not in "".join(cov["by_hand"]) or bool(cov["by_hand"]) != bool(why)):
            fail(f"payments: a card and a premium, {label}: {found}, {cov['by_hand']}")
    # Rows with both show it as well, where the premium by itself is over the threshold.
    for ins, other in ((110 - free, 60 - free), (110 - free, 60.00), (60 - free, 110 - free),
                       (60.00, 110 - free)):
        everybody = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n + ins), **with_both)
                     for n in range(3, 9)]
        expect(f"everybody has both, {ins:.2f} of it insured, {other:.2f} of one",
               everybody + [dict(row("Лице 2", 1600.00, 1600.00 + other), **with_both)],
               {A.F10_EXCESS_ASYMMETRY: (None, None)}, **shares)
    # But of a card they show it, and a card that the file leaves out takes nobody to the cap.
    shared = {life: 60.00, dzo: 20.00, card: 30.00}
    for counted in (0, 30.00):
        cards = [dict(row(f"Лице {n}", 1500.00 + n, 1580.00 + n - free + counted), **shared)
                 for n in range(3, 6)]
        expect(f"the card on rows with both, {counted:.2f} of it insured", cards + [dict(row(
            "Лице 2", 1600.00, 1630.00 - counted), **{card: 30.00})],
            {**OPEN, A.F10_IN_KIND_ASYMMETRY: (None, None)}, **shares)
        short = round(new - 90 + free, 2)       # under the cap by 10 with all but the card
        expect(f"the same at the cap, {counted:.2f}", cards + [dict(row(
            "Лице 2", short, new), **shared)], OPEN, **shares,
            why=None if counted else f"не се получава нито с „{dzo}“, нито без нея")
    expect("a premium alone is another matter", left + [dict(row(
        "Лице 2", 1600.00, 1650.00 - free), **{dzo: 50.00})],
        {A.F10_EXCESS_ASYMMETRY: (None, None)}, **shares)
    expect("nor does it take a row to the cap, left out as it is", left + [dict(row(
        "Лице 2", new - 10, new), **{dzo: 50.00})], {F1: (new, new - 10)}, **shares)
    everybody = [dict(row(f"Лице {n}", 1500.00 + n, 1610.00 + n - free), **with_both)
                 for n in range(3, 9)]
    expect("everybody has both insured, and one without a threshold", everybody + [dict(row(
        "Лице 2", 1600.00, 1710.00), **with_both)], {F1: (1710.00, 1710.00 - free)}, **shares)
    # Under the threshold the two are one amount: the rows show nothing of the premium.
    unsure = [dict(row(f"Лице {n}", 1500.00 + n, 1560.00 + n - free), **{life: 60.00, dzo: 20.00})
              for n in range(3, 6)]
    expect("three rows with both say nothing of a premium", unsure + [dict(row(
        "Лице 2", 1600.00, 1650.00 - free), **{dzo: 50.00})], OPEN, **shares)

    # A benefit in БРУТО is in its place there, and one that nobody has placed is an open row
    # only where БРУТО does not close with it or without it.
    inside = dict(mapping=lists(in_=[life], whole=[life]), add=(life,))
    expect("a benefit in БРУТО, insured", [plain, dict(contract(
        2000.00, 0, 1660.00, stated=1660.00, off=4), **{life: 60.00})], {}, [3], **inside)
    expect("a benefit beside БРУТО, counted twice", [plain, dict(contract(
        2000.00, 0, stated=1720.00, off=4), **{life: 60.00})], {F1: (1720.00, None)}, [3],
        mapping=stated([life]), add=(life,), silent=("друг отговор",))
    expect("the same and left out", [plain, dict(contract(
        2000.00, 0, 1660.00, stated=1600.00, off=4), **{life: 60.00})], {}, [3],
        why=f"точно без „{life}“", **inside)
    nowhere = dict(mapping=lists(whole=[life]), add=(life,))
    for label, last, why in (
            ("beside a whole month", dict(row("Лице 2", 1600.00, 1660.00), **{life: 60.00}), None),
            ("in a whole month", dict(row("Лице 2", 1660.00, 1660.00, base=1600.00), **{
                life: 60.00}), None),
            ("beside four days off", dict(contract(2000.00, 0, stated=1660.00, off=4), **{
                life: 60.00}), "или придобивката на реда")):
        expect(f"a benefit that nobody has placed, {label}", [plain, last], {}, why=why, **nowhere)

    # Whatever the mapping leaves in `ignore` makes no row right, by any name. One that is exact
    # to the cent with it is a person's, who is told where the answer would be; at the cap, where
    # any amount that is large enough ends, the row is wrong and the finding says the same.
    for other in (life, dpo, "Доброволен пенсионен фонд", "Допълнително здравно осигуряване",
                  "Медицинско осигуряване", "Лична вноска ДПФ", "Заем", "ЧСИ", "МОД",
                  "Облагаем доход", "ДЗПО - лице", "Аванс", "Удръжка застраховка"):
        for income, declared in ((1600.00, 1660.00), (new - 20, new)):
            hint = f"е точен при друг отговор в описа: „{other}“ в `insured_whole`"
            at_cap = declared == new
            expect(f"„{other}“ in `ignore`, {declared:.2f}", [plain, dict(row(
                "Лице 2", income, declared), **{other: 60.00})],
                {F1: (declared, income)} if at_cap else {}, mapping=lists(
                    base="accrued", ignore=[other]), add=(other,), silent=("са придобивки",),
                **(dict(texts=("Таванът " + hint, "попитай дружеството")) if at_cap else dict(
                    why="Декларираният " + hint)))
    # Where the benefit is insured over the threshold, in two columns, or beside a card of which
    # the file does not show what it does, the answer is named as well.
    over_it = "`insured_over_threshold` (осигурена само над необлагаемия праг)"
    for label, given, declared, hint in (
            ("over the threshold", {life: 60.00}, 1660.00 - free, f"„{life}“ в {over_it}"),
            ("two of them", {life: 60.00, dpo: 50.00}, 1710.00,
             f"„{life}“ и „{dpo}“ в `insured_whole`"),
            ("two, over the threshold", {life: 60.00, dpo: 50.00}, 1710.00 - free,
             f"„{life}“ и „{dpo}“ в {over_it}")):
        expect(f"left in `ignore`, {label}", [plain, dict(row(
            "Лице 2", 1600.00, declared), **given)], {}, add=list(given),
            mapping=lists(base="accrued", ignore=given), why=hint)
        expect(f"left in `ignore` beside a card, {label}", [plain, dict(row(
            "Лице 2", 1600.00, declared), **given, **{card: 30.00})], OPEN, add=list(given),
            mapping=lists(base="accrued", ignore=given), why=hint)
    # What lifts an income to the cap is any amount that is large enough: three are named, the
    # smallest first, and one that does not is none of them.
    sums = {"МОД": 900.00, "Заем": 60.00, "ЧСИ": 400.00, life: 50.00, dpo: 10.00}
    expect("many amounts in `ignore` lift it to the cap", [plain, dict(row(
        "Лице 2", new - 20, new), **sums)], {F1: (new, new - 20)}, add=list(sums),
        mapping=lists(base="accrued", ignore=sums), silent=("МОД", dpo), texts=(
            f"„{life}“ в `insured_whole` (осигурена с цялата сума) или „Заем“ в `insured_whole` "
            f"(осигурена с цялата сума) или в {over_it} или „ЧСИ“ в `insured_whole`",))
    expect("two of them together do", [plain, dict(row("Лице 2", new - 100, new), **{
        k: v for k, v in sums.items() if v < 100})], {F1: (new, new - 100)}, add=list(sums),
        mapping=lists(base="accrued", ignore=sums), texts=(f"„Заем“ и „{life}“ в `insured_whole`",))

    # ---------- one answer that makes the declared income exact is a question, and accuses nobody
    def people(count, part, given, first=3, pay=1600.00):
        return [dict(row(f"Лице {n}", pay + n, round(pay + n + part, 2)), **given)
                for n in range(first, first + count)]

    def asked(label, rows, held, answer="", findings=(), by_answer=(), by_mapping=None,
              open_=(), **kw):
        """`held` are the rows that the report asks about, and each reason says `answer`;
        `findings` [(row, id, due)] are all that is found, `open_` beside them;
        `by_answer` the rows that are right by an answer in question, and `by_mapping`
        {row: what the report says of its income}. Returns the texts of the findings."""
        _, found, cov = _findings(rows, tmpdir, **kw)
        label, said = f"payments: {label}", A.coverage_report([cov])
        got = sorted((f["row"], f["id"], f["due"]) for f in found if f["id"] not in open_)
        if got != sorted(findings):
            fail(f"{label}: found {got}, not {findings}")
        if sorted(r for rows_ in cov["by_hand"].values() for r in rows_) != sorted(held) or any(
                not why.startswith(A.QUESTION) or answer not in why or why not in said
                for why in cov["by_hand"]):
            fail(f"{label}: for a person {cov['by_hand']}, not {held} with {answer!r}")
        line = f"- редове {A._listed(list(by_answer))} са верни по описа, а друг ред от файла"
        if sorted(r for rows_ in cov["by_open_answer"].values() for r in rows_) != list(
                by_answer) or (line in said) != bool(by_answer):
            fail(f"{label}: right by the answer in question {cov['by_open_answer']}")
        for r, income in (by_mapping or {}).items():
            if f"{income} на ред {r}" not in said.partition(A.QUESTION)[2]:
                fail(f"{label}: the income of row {r} by the mapping is not said to be {income}")
        print(f"ok   {label:60s} -> {held or 'nobody'} asked about")
        return {f["row"]: f["text"] for f in found}

    said_whole, said_over = stated([life], base="accrued"), stated([life], False, base="accrued")
    in_ignore = lists(base="accrued", ignore=[life])
    place = {"insured_whole": "осигурена с цялата сума", "ignore": "не се осигурява",
             "insured_over_threshold": "осигурена само над необлагаемия праг",
             "in_gross": "вътре в БРУТО", "beside_gross": "извън БРУТО"}
    gift = {life: 60.00}
    for mapping, listed, part, better in (
            (said_whole, "insured_whole", 60 - free, "insured_over_threshold"),
            (said_over, "insured_over_threshold", 60.00, "insured_whole"),
            (said_whole, "insured_whole", 0, "ignore"),
            (said_over, "insured_over_threshold", 0, "ignore"),
            (in_ignore, "ignore", 60.00, "insured_whole"),
            (in_ignore, "ignore", 60 - free, "insured_over_threshold")):
        due = {"insured_whole": 60.00, "ignore": 0}.get(listed, 60 - free)
        about = dict(mapping=mapping, add=(life,), answer=(
            f"Декларираният е точно без „{life}“" if better == "ignore" else
            f"„{life}“ в `{better}` ({place[better]})"))
        name = f"„{life}“ in `{listed}`, and `{better}` it is"
        # One row is enough, and the rows that agree with the mapping take nothing from it: they
        # are right by an answer that is asked about, and the report says which they are.
        for count, agree in ((1, 0), (3, 0), (1, 4), (3, 3)):
            asked(f"{name}, {count} against {agree}", [plain] + people(count, part, gift)
                  + people(agree, due, gift, 20), list(range(3, 3 + count)), by_answer=range(
                      3 + count, 3 + count + agree),
                  by_mapping={3: f"{1603 + due:.2f}"}, **about)
        # A row that is wrong by both keeps its finding. Alone it has the figure; beside a row
        # that is asked about it has none, and says what its income is by the other answer.
        wrong = people(1, -40.00, gift, 9)
        text = asked(f"{name}, wrong by both", [plain] + wrong, [], findings=[
            (3, F1, 1609.00 + due)], **about)[3]
        if "Колко се дължи, зависи" in text:
            fail(f"payments: {name}: nobody asks, and the finding says {text!r}")
        text = asked(f"{name}, wrong by both beside one", [plain] + wrong + people(1, part, gift),
                     [4], findings=[(3, F1, None)], **about)[3]
        if f"({1609 + due:.2f})" not in text or not text.endswith(
                f"{A.DEPENDS}{1609 + part:.2f}, ако „{life}“ е в `{better}` ({place[better]})"):
            fail(f"payments: {name}, wrong by both beside one: {text!r}")
        # Without the benefit, nothing in the row depends on the answer.
        asked(f"{name}, and a wrong row without the benefit", people(1, part, gift) + [
            row("Лице 2", 1600.00, 1500.00)], [2], findings=[(3, F1, 1600.00)], **about)
        # At the cap any amount that is large enough will do: there it is a question only where
        # another row asks it.
        if part > due:
            top = dict(row("Лице 30", round(new - part + 0.5, 2), new), **gift)
            income = round(new - part + 0.5 + due, 2)
            text = asked(f"{name}, at the cap", [plain, top], [], findings=[(3, F1, income)],
                         **about)[3]
            if f"`{better}` ({place[better]})" not in text or \
                    "Таванът е точен при друг отговор" not in text:
                fail(f"payments: {name}, at the cap: {text!r}")
            asked(f"{name}, at the cap beside one", [plain, top] + people(1, part, gift), [3, 4],
                  by_mapping={3: f"{income:.2f}"}, **about)
        else:                   # right by the mapping, and by the other answer less
            top = dict(row("Лице 30", round(new - due + 0.5, 2), new), **gift)
            asked(f"{name}, right at the cap", [plain, top], [], **about)
            asked(f"{name}, right at the cap beside one", [plain, top] + people(1, part, gift),
                  [4], by_answer=[3], **about)
        # Over it by pay the cap is due whatever the answer is, and nobody is asked. That is so
        # for any number of rows, in a file whose software applies no cap.
        asked(f"{name}, over the cap by pay", people(1, part, gift) + [dict(row(
            f"Лице {n}", new + 100 + n, new + 100 + n + part), **gift) for n in range(3)], [2],
            findings=[(r, B4, new) for r in (3, 4, 5)], **about)
    # Declared over the cap, and over it by one of the two answers alone: what is due depends.
    over = dict(row("Лице 30", new - 30, new + 30), **gift)
    for mapping, least in ((in_ignore, f"а по съставките на реда е {new - 30:.2f}"),
                           (said_whole, "за периода")):
        text = asked("over the cap by one answer", [plain, over], [], findings=[
            (3, B4, None if mapping is in_ignore else new)], mapping=mapping, add=(life,))[3]
        if least not in text or ("Декларираният е точен при друг отговор" in text) != (
                mapping is in_ignore):
            fail(f"payments: over the cap by one answer: {text!r}")
    text = asked("the same, and another row asks", [plain, over] + people(1, 0, gift), [4],
                 findings=[(3, B4, None)], mapping=said_whole, add=(life,))[3]
    if f"а по описа доходът е {new + 30:.2f}. Колко се дължи" not in text or \
            f"{new - 30:.2f}, ако „{life}“ е в `ignore`" not in text:
        fail(f"payments: over the cap by the answer in question: {text!r}")
    # Nobody knows whether the file insures the card: then it is two incomes by each answer.
    text = asked("the same beside a card", [plain, dict(row("Лице 30", new - 50, new + 77), **{
        life: 60.00, card: 30.00})] + people(1, 0, gift), [4], findings=[(3, B4, None)],
        open_=OPEN, mapping=said_whole, add=(life,))[3]
    if "а по описа" in text or f"{new - 50:.2f} или {new - 20:.2f}, ако „{life}“" not in text:
        fail(f"payments: over the cap by one answer, beside a card: {text!r}")
    # At last year's cap the finding stays as well, whatever other rows ask: the income is over
    # it by both answers. What is due is said only where nobody asks.
    stale = [dict(row(f"Лице {n}", old + 30 + n, old), **gift) for n in range(4)]
    asked("the old cap", [plain] + stale, [], findings=[
        (r, B4, old + 87 + r) for r in range(3, 7)], mapping=said_whole, add=(life,))
    for columns in ((life,), (life, "Служебна")):   # and with a column that nobody has named
        about = dict(mapping=said_whole, add=columns)
        ask = people(3, 0, gift) if len(columns) == 1 else []
        text = asked(f"the old cap beside three who ask, {len(columns)}", [plain] + stale + ask,
                     [7, 8, 9][:len(ask)], findings=[
                         (r, B4, None) for r in range(3, 7)], **about)[3]
        if ask and (f"{old + 30:.2f}, ако „{life}“" not in text or "дължимо" in text):
            fail(f"payments: the old cap beside three who ask: {text!r}")
        # Unless the other answer makes it the income of the row to the cent.
        for pay, mapping in ((old, said_whole), (old - 60, in_ignore)):
            last = dict(row("Лице 30", pay, old), **gift)
            if pay == old or len(columns) == 1:
                asked(f"the old cap is the income by the other answer, {pay:.2f}", [plain, last],
                      [3], mapping=mapping, add=columns)
    # Nor is the other cap of the year an income: 2026 has two.
    early = A.R.for_period(A.SKILL_DIR, "max_insurable", 2026, 6)
    asked("the other cap of 2026", [dict(row("Лице 2", early - 60, early), **gift)], [], findings=[
        (2, B4, None)], mapping=in_ignore, add=(life,), title="09.2026")
    asked("the same, and the benefit is not enough", [dict(row(
        "Лице 2", early - 70, early), **gift)], [], findings=[(2, B4, round(early - 70, 2))],
        mapping=in_ignore, add=(life,), title="09.2026")

    # Rows that were declared over the cap, or that agree with the mapping, once took the question
    # from rows that are right by the other answer. And two amounts of one size once did.
    asked("two under the cap and one over it", people(2, 60.00, gift, pay=1700.00) + [dict(row(
        "Лице 9", 2500.00, 2560.00), **gift)], [2, 3], findings=[(4, B4, new)],
        mapping=in_ignore, add=(life,))
    for base, other in (("contract", 60.00), ("contract", 55.00), ("accrued", 60.00)):
        asked(f"the insurance and an amount of {other:.2f} in `ignore`, {base}", people(
            8, 0, {life: 60.00, "Спорт": other}) + people(2, 0, gift, 20), list(range(2, 12)),
            f"точно без „{life}“", mapping=stated([life], base=base, ignore=["Спорт"]),
            add=(life, "Спорт"))
    # БРУТО is the columns, and a payment in `ignore` may be as large as what was not earned. The
    # days say nothing against it: the others may have left on the same day.
    for days in (0, 4):
        last = dict(contract(1600.00, 0, 1600.00, stated=1540.00, off=days), **{CUT: 60.00})
        expect(f"60.00 less, as much in `ignore`, {days} days off", [plain, last], {},
               mapping=lists(ignore=[CUT]), add=(CUT,), why=(
                   f"точно без „{CUT}“, което описът оставя в `ignore`. Ако е плащане в БРУТО, "
                   f"мястото му е в `payments`{A.NOT_ALL_EARNED}"))

    # The answer may be about two benefits, about one of two, or there are two questions.
    some = people(2, 60 - free, gift) + people(2, 50 - free, {dpo: 50.00}, 5) + people(
        2, 110 - free, {life: 60.00, dpo: 50.00}, 7)
    asked("two benefits in the wrong list", some, [*range(2, 8)], over_it, add=(life, dpo),
          mapping=stated([life, dpo], base="accrued"))
    both = {life: 60.00, dpo: 50.00}
    for label, mapping, part, answer in (
            ("in two lists, and none is insured", lists(base="accrued", whole=[life], over=[dpo],
             beside=(card, dzo, life, dpo)), 0, f"точно без „{life}“ и „{dpo}“"),
            ("in `ignore`", lists(base="accrued", ignore=[life, dpo]), 110.00,
             f"„{life}“ и „{dpo}“ в `insured_whole`")):
        asked(f"two benefits {label}", people(1, part, both), [2], answer, mapping=mapping,
              add=(life, dpo))
    two = lists(base="accrued", ignore=[dpo], whole=[life], beside=(card, dzo, life))
    asked("two questions", people(1, 60 - free, gift) + people(1, 50.00, {dpo: 50.00}, 7), [2, 3],
          "в `insured_", add=(life, dpo), mapping=two)
    text = asked("two questions, and a row with both is wrong", people(1, 60 - free, gift) + people(
        1, 50.00, {dpo: 50.00}, 7) + people(1, -300.00, both, 9), [2, 3], findings=[
            (4, F1, None)], add=(life, dpo), mapping=two)[4]
    if not text.endswith(f"доходът е {1669 - free:.2f}, ако „{life}“ е в {over_it}; "
                         f"{1719:.2f}, ако „{dpo}“ е в `insured_whole` "
                         f"({place['insured_whole']}){A.ONE_BY_ONE}"):
        fail(f"payments: two questions for one row: {text!r}")
    # Not by two answers at once: a figure that needs two is a wrong one.
    asked("two wrong answers for one person", people(1, 60.00, both), [], findings=[
        (2, F1, 1653.00)], add=(life, dpo), mapping=lists(
            base="accrued", ignore=[life], whole=[dpo], beside=(card, dzo, dpo)))
    # A file that insures the card: a row without it is not exact by an answer about a benefit.
    expect("an answer that is not enough", [dict(row(
        f"Лице {n}", 1500.00 + n, 1530.00 + n), **{card: 30.00}) for n in range(3)] + [dict(row(
            "Лице 9", 1600.00, 1645.00), **{card: 30.00, life: 45.00})],
        {F1: (1645.00, 1630.00)}, [], add=(life,), mapping=in_ignore, silent=("друг отговор",))
    # Another mistake that is as large as the benefit: the night pay counted twice, sick pay.
    night = "Нощен труд"
    asked("the night pay twice", [dict(row("Лице 30", 1700.00, 1800.00, base=1600.00), **{
        life: 60.00, night: 100.00})] + people(1, 0, gift), [3], findings=[(2, F1, None)],
        add=(life, night), mapping=stated([life], with_=[night], base="accrued"))
    F9 = A.F9_SICK_PAY_OUT_OF_INSURABLE
    text = asked("sick pay left out, and another row asks", [dict(row(
        "Лице 30", 1700.00, 1660.00, sick=100.00), **gift)] + people(1, 0, gift), [3],
        findings=[(2, F9, None)], mapping=said_whole, add=(life,))[2]
    if f"{1700:.2f}, ако „{life}“ е в `ignore`" not in text:
        fail(f"payments: sick pay left out, and another row asks: {text!r}")
    text = asked("чл. 224 pay counted in, and another row asks", [dict(row(
        "Лице 30", 1600.00, 1750.00), **gift, **{comp: 90.00})] + people(1, 0, gift), [3],
        findings=[(2, A.F1_COMPENSATION_IN_INSURABLE, None)], mapping=stated(
            [life], base="accrued"), add=(life,))[2]
    if f"{1600:.2f}, ако „{life}“ е в `ignore`" not in text:
        fail(f"payments: чл. 224 pay counted in, and another row asks: {text!r}")
    # A payment that the mapping leaves in `ignore` and БРУТО may hold is a reason of its own, and
    # so is a threshold for each benefit. The answer is said next to it.
    for label, rows, mapping in (
            ("a payment in БРУТО", [dict(contract(2000.00, 0, 1660.00, off=4, stated=1660.00), **{
                life: 60.00, CUT: 60.00})], stated([life], ignore=[CUT])),
            ("a deduction, and БРУТО is less", [dict(row(
                "Лице 2", 1540.00, 1600.00, base=1600.00), **{life: 60.00, CUT: 60.00})],
             stated([life], base="accrued", ignore=[CUT]))):
        expect(f"{label}, and as much is insured", [plain] + rows, {}, mapping=mapping,
               add=(life, CUT), why=f"точно без „{CUT}“, което описът оставя")
    for count in (1, 3):
        expect(f"a threshold for each, and a small benefit, {count} rows", people(
            count, 60 - free, {life: 60.00, dpo: 30.00}), {}, add=(life, dpo),
            mapping=stated([life, dpo], False, base="accrued"),
            why=f"{A.OWN_THRESHOLD}. Декларираният е точно без „{dpo}“")
    # A row that would be a person's by the other answer is one as soon as another row asks about
    # it: for an amount in `ignore`, and for money in БРУТО that is in no column. Alone such a row
    # has two things wrong, and is a finding.
    mapping, by_it = stated([life], base="accrued", ignore=[CUT]), f"1600.00, ако „{life}“ е в"
    for label, gross, paid, why in (
            ("an amount in `ignore`", 1540.00, {life: 60.00, CUT: 60.00}, f"точно без „{CUT}“"),
            ("money in no column", 1700.00, gift, A.NOT_CLOSED)):
        last = dict(row("Лице 2", gross, gross, base=1600.00), **paid)
        asked(f"{label}, and the wrong answer", [plain, last], [], findings=[(3, F1, None)],
              mapping=mapping, add=(life, CUT))
        _, found, cov = _findings([plain, last] + people(1, 0, gift), tmpdir, mapping=mapping,
                                  add=(life, CUT))
        reason = [w for w, held in cov["by_hand"].items() if 3 in held]
        if found or len(reason) != 1 or why not in reason[0] or by_it not in reason[0]:
            fail(f"payments: {label}, and another row asks: {found}, {cov['by_hand']}")
    # And of a contract salary whose columns are its БРУТО.
    _, found, cov = _findings([plain, dict(contract(1600.00, 0, 1600.00, stated=1540.00), **{
        life: 60.00, CUT: 60.00})] + people(1, 0, gift), tmpdir, mapping=stated(
            [life], ignore=[CUT]), add=(life, CUT))
    reason = [w for w, held in cov["by_hand"].items() if 3 in held]
    if found or len(reason) != 1 or f"{A.NOT_ALL_EARNED}{A.DEPENDS}1600.00, ако „{life}“" not in \
            reason[0]:
        fail(f"payments: a contract salary, and the wrong answer: {found}, {cov['by_hand']}")
    # Nothing else is in accrued pay that is its БРУТО, in a month with days off as in any other.
    last = dict(row("Лице 2", 1600.00, 1540.00), **{CUT: 60.00, "Отраб. дни": 16})
    expect("accrued pay, and as much less as is in `ignore`", [plain, last],
           {F1: (1540.00, 1600.00)}, mapping=lists(base="accrued", ignore=[CUT]), add=(CUT,))
    # The counts at the end of the coverage: each kind of row that is not compared, and no other.
    counts = {"1 без начисления за труд": dict(row("Лице 3", 0, 0), **{"Отраб. дни": 0}),
              "1 на тавана": row("Лице 4", new + 100.00, new),
              "1 без стойност": dict(row("Лице 5", 1600.00, 1600.00),
                                     **{"Осигурителен доход": None})}
    for left_out in (None, *counts):
        rows = [plain] + [x for k, x in counts.items() if k != left_out]
        said = A.coverage_report([_findings(rows, tmpdir)[2]])
        head, _, tail = said.partition("съставът на осигурителния доход: ")
        if f"### Лист „01.2027“\n\n- редове с данни: {len(rows)}\n" not in head or not \
                tail.startswith(f"1 от {len(rows)} реда проверени") or any(
                    (k in tail) != (k != left_out) for k in counts) or "0 " in tail or \
                "за ръчна" in tail or "стария" in tail:
            fail(f"payments: the counts without {left_out!r}: {said}")
    # What a row contradicts is only what makes it right and the mapping does not. So a benefit
    # under the threshold asks nothing about a list, nor an amount that may be a payment about
    # the threshold, and the findings next to them have their due figures and texts.
    text = asked("a benefit under the threshold, and a wrong row", people(1, 0, {life: 20.00})
                 + people(1, -40.00, gift, 9), [], findings=[(3, F1, round(1669.00 - free, 2))],
                 mapping=said_over, add=(life,))[3]
    _, found, _ = _findings([plain, dict(contract(2000.00, 0, 1660.00, off=4, stated=1640.00), **{
        CUT: 20.00}), dict(contract(2000.00, 0, 1660.00, off=4, stated=1500.00), **{CUT: 60.00})],
        tmpdir, mapping=lists(ignore=[CUT]), add=(CUT,))
    if "зависи" in text or [f["row"] for f in found] != [4] or "зависи" in found[0]["text"]:
        fail(f"payments: a row that asks nothing: {text!r}, {found}")
    # Nobody at work: a benefit makes no income, whatever list it is in.
    nobody = dict(row("Лице 30", 100.00, 350.00, base=0, sick=100.00), **gift, **{"Отраб. дни": 0})
    for label, more in (("", []), (", and another row asks", people(1, 0, gift))):
        _, found, _ = _findings([plain, nobody] + more, tmpdir, mapping=said_whole, add=(life,))
        if [(f["row"], f["id"], f["due"]) for f in found] != [(3, F1, 100.00)] or \
                "зависи" in found[0]["text"]:
            fail(f"payments: nobody at work{label}: {found}")
    # A row over the old cap is wrong whatever the file does with its card: nobody is asked.
    asked("the old cap, beside a card that nobody knows of", [plain, dict(
        row("Лице 30", old + 60.00, old), **{card: 30.00})], [], findings=[(3, B4, None)],
        open_=OPEN, mapping=said_whole, add=(life,))
    # The law's own mistakes beside a card that nobody knows the file insures.
    text = asked("sick pay left out beside a card, and another row asks", [dict(row(
        "Лице 30", 1700.00, 1690.00, sick=100.00), **gift, **{card: 30.00})] + people(1, 0, gift),
        [3], findings=[(2, F9, None)], open_=OPEN, mapping=said_whole, add=(life,))[2]
    if f"ако „{life}“ е в `ignore`" not in text:
        fail(f"payments: sick pay left out beside a card, and another row asks: {text!r}")
    # In БРУТО it would give the same figure, and that is no reason to ask about its place.
    got, found, cov = _findings([plain, dict(contract(2000.00, 0, off=4, stated=1660.00 - free), **{
        life: 60.00, dpo: 30.00})], tmpdir, add=(life, dpo), mapping=stated([life, dpo], False))
    if found or list(cov["by_hand"]) != [
            f"{A.OWN_THRESHOLD}. Декларираният е точно без „{dpo}“"]:
        fail(f"payments: a threshold for each, from БРУТО: {found}, {cov['by_hand']}")
    # Without a cap on record nothing is compared, and so nothing is asked about either.
    expect("no cap for the year", people(4, 60.00, gift), {}, title="01.2028",
           composition=False, add=(life,), mapping=in_ignore)
    # What the rows do with a card or a premium is their own, and does not hide the answer.
    asked("the wrong list, and a card that is insured", people(
        4, 90 - free, {life: 60.00, card: 30.00}), [2, 3, 4, 5], over_it, open_=OPEN,
        mapping=said_whole, add=(life,))
    # A benefit among the payments that owe nothing is a payment wrongly insured, far more often
    # than an answer that is wrong: the finding stays, and says what else it may be.
    for base, top in (("accrued", 1660.00), ("contract", 1660.00), ("accrued", new)):
        pay = 1600.00 if top != new else new - 20
        gross = row("Лице 2", pay + 60, top, base=pay)
        expect(f"{top:.2f} with a benefit from `without_contributions`, {base}", [plain, dict(
            gross, **gift)], {F1: (top, pay)}, mapping=lists([life], base=base), add=(life,),
            texts=(f"ако доходът включва „{life}“, а описът казва, че върху това не се дължат",
                   "Ако е плащане, осигурено е погрешно", "мястото ѝ е в `insured_whole`"))
    expect("the same, and it is not that", [plain, dict(row(
        "Лице 2", 1660.00, 1650.00, base=1600.00), **gift)], {F1: (1650.00, 1600.00)},
        mapping=lists([life], base="accrued"), add=(life,), silent=("`without_contributions`",))

    # In or out of БРУТО matters where the income is read from it.
    for where, part, gross, better in (
            (stated([life]), 0, 1660.00, "in_gross"),
            (lists(in_=[life], whole=[life]), 0, 1600.00, "beside_gross")):
        off = [dict(contract(2000.00 + n, 0, round(gross + 0.8 * n, 2), off=4, stated=round(
            1660.00 + 0.8 * n, 2)), **{life: 60.00, "Име": f"Лице {n}"}) for n in range(3)]
        for count in (1, 3):
            said = expect(f"the benefit is `{better}` on {count} rows", [plain] + off[:count], {},
                          [3, 4, 5][:count], mapping=where, add=(life,),
                          why=f"„{life}“ в `{better}` ({place[better]})")
            if (f"точно без „{life}“" in said) != (better == "in_gross"):
                fail(f"payments: the benefit is `{better}` on {count} rows: {said}")
    # Both the list and the place are wrong, and either of them alone explains nothing.
    for mapping, income, declared, answer in (
            (stated([life]), 1660.00, 1660.00 - free, f"{over_it} и `in_gross` (вътре в БРУТО)"),
            (lists(in_=[life], over=[life]), 1660.00, 1720.00,
             f"`insured_whole` ({place['insured_whole']}) и `beside_gross` (извън БРУТО)"),
            (stated([life]), 1660.00, 1600.00,
             "`without_contributions` (в БРУТО, не се осигурява)"),
            (lists(in_=[life], over=[life]), 1660.00, 1660.00, f"`insured_whole` ("
             f"{place['insured_whole']}) или в `ignore` (извън БРУТО, не се осигурява)")):
        expect(f"the list and the place are wrong, {declared:.2f}", [plain, dict(contract(
            2000.00, 0, income, off=4, stated=declared), **gift)], {}, [3], mapping=mapping,
            add=(life,), why=f"„{life}“ в {answer}")
    # Left in `ignore` it may be both: insured over the threshold, and in БРУТО.
    off = [dict(contract(2000.00 + n, 0, round(1660.00 + 0.8 * n, 2), off=4, stated=round(
        1660.00 - free + 0.8 * n, 2)), **{life: 60.00, "Име": f"Лице {n}"}) for n in range(3)]
    both_answers = f"{over_it} и `in_gross` (вътре в БРУТО)"
    # The difference is the threshold then, whatever the amount, and every column that is as
    # large would do. So none of several is named, and a person is asked about БРУТО.
    the_rest = (f"Разликата е остатъкът за лицето от необлагаемия праг от {free:.2f}. Провери дали "
                f"в БРУТО няма придобивка, осигурена само над прага, която описът не поставя там")
    for count in (1, 3):
        expect(f"in БРУТО, insured over the threshold, and in `ignore`, {count}", [plain]
               + off[:count], {}, [3, 4, 5][:count], mapping=lists(ignore=[life]), add=(life,),
               why=f"„{life}“ в {both_answers}")
    # A premium beside it uses a part of the threshold up, or all of it.
    for amount, premium in ((20.00, 20.00), (60.00, 20.00), (20.00, 50.00), (60.00, 50.00)):
        gross = 1600.00 + amount
        declared = round(1600.00 + max(0, amount + premium - free), 2)
        expect(f"the same beside a premium, {amount:.2f} and {premium:.2f}", [plain, dict(contract(
            2000.00, 0, gross, off=4, stated=declared), **{life: amount, dzo: premium})],
            OPEN if premium > free else {}, [3], mapping=lists(ignore=[life]), add=(life,),
            why=None if premium > free else f"„{life}“ в {both_answers}")
    over = [dict(contract(4000.00 + n, 0, round(3260.00 + 0.8 * n, 2), off=4, stated=round(
        3260.00 - free + 0.8 * n, 2)), **{life: 60.00, "Име": f"Лице {n}"}) for n in range(3)]
    got, found, cov = _findings([plain] + over, tmpdir, mapping=lists(ignore=[life]), add=(life,))
    if [(f["id"], f["due"]) for f in found] != [(B4, new)] * 3 or cov["by_hand"]:
        fail(f"payments: in БРУТО, and over the cap: {found}, {cov['by_hand']}")
    asked("in БРУТО, less by another amount", [plain] + [dict(
        x, **{"Осигурителен доход": x["БРУТО"] - 5}) for x in off], [], findings=[
            (r, F1, None) for r in (3, 4, 5)], mapping=lists(ignore=[life]), add=(life,))
    many = {"Абонамент": 10.00, "Аванс": 100.00, "Отдел": 401, "ЧСИ": 50.00, "Заем": 80.00}
    about = dict(mapping=lists(ignore=[*many, life]), add=(*many, life))
    said = expect("the same beside many other amounts", [plain, dict(off[0], **many)], {}, [3],
                  **about, why=the_rest)
    if "е точен при друг отговор" in said:
        fail(f"payments: one of many amounts is named: {said}")
    plains = [dict(contract(1500.00 + n, 0, off=2, stated=1350.00 + 0.9 * n), **{
        **many, life: 0, "Име": f"Лице {n + 30}"}) for n in range(2)]
    expect("on three, and two without the benefit", [plain] + plains + [
        dict(x, **many) for x in off], {}, [3, 4, 5, 6, 7], **about, why=the_rest)
    # Nor is a column named that has nothing to do with it: here it is the premium, which is in
    # БРУТО and which the mapping has beside it.
    others = {"Ваучери за храна": 102.26, "Код отдел": 401}
    expect("a premium in БРУТО, listed beside it", [dict(row("Лице 1", 1500.00, 1500.00), **others)]
           + [dict(contract(2000.00 + n, 0, round(1650.00 + 0.8 * n, 2), off=4, stated=round(
               1650.00 - free + 0.8 * n, 2)), **{dzo: 50.00, "Име": f"Лице {n + 3}"}, **others)
              for n in range(4)], OPEN, [3, 4, 5, 6], mapping=lists(ignore=list(others)),
           add=tuple(others), why=the_rest)
    # A payment that was left in `ignore` is that, on however many rows.
    for count in (2, 4):
        expect(f"a payment in `ignore` on {count} rows", [plain] + [dict(contract(
            2000.00 + n, 0, round(1620.00 + 0.8 * n, 2), off=4, stated=round(
                1600.00 + 0.8 * n, 2)), **{"Компенсация": 20.00, "Име": f"Лице {n + 3}"})
            for n in range(count)], {}, mapping=lists(ignore=["Компенсация"]), add=("Компенсация",),
            why="точно без „Компенсация“, което описът оставя в `ignore`. Ако е плащане в БРУТО")
    # Nothing of a БРУТО that is its columns is a benefit: the other answer is not that one.
    for pay, declared, count in ((new - 20, new, 1), (1600.00, 1660 - free, 1),
                                 (1600.00, 1660 - free, 3)):
        whole_month = [dict(row(f"Лице {n + 2}", pay + n, declared + n), **{life: 60.00})
                       for n in range(count)]
        label = f"БРУТО is the columns, {declared:.2f} on {count} rows"
        if declared != new:
            said = expect(label, [plain] + whole_month, {}, mapping=lists(ignore=[life]),
                          add=(life,), why=f"„{life}“ в {over_it}")
            if "in_gross" in said or "необлагаемия праг от" in said:
                fail(f"payments: {label}: {said}")
            continue
        expect(label, [plain] + whole_month, {F1: (declared, pay)}, mapping=lists(ignore=[life]),
               add=(life,), silent=("in_gross", "вътре в БРУТО", "необлагаемия праг от"), texts=(
                   f"„{life}“ в `insured_whole` ({place['insured_whole']}) или в {over_it} — ",))
    expect("the same, and nobody knows what it is", [plain, dict(row("Лице 2", new - 20, new), **{
        "Аванс": 200.00, "Ваучери за храна": 102.26})], {F1: (new, new - 20)}, mapping=lists(
            ignore=["Аванс", "Ваучери за храна"]), add=("Аванс", "Ваучери за храна"),
        silent=("in_gross", "необлагаемия праг от"))
    # A salary insured as it stands in the contract is wrong, on however many rows, and what was
    # taken off for absence is no benefit.
    unearned = [dict(contract(2000.00 + n, 0, off=1, stated=2000.00 + n), **{
        "Отсъствия": round(100 + n / 20, 2), "Име": f"Лице {n}"}) for n in range(4)]
    got, found, cov = _findings([plain] + unearned, tmpdir, add=("Отсъствия",),
                                mapping=lists(ignore=["Отсъствия"]))
    if [f["id"] for f in found] != [F1] * 4 or cov["by_hand"] or "Отсъствия" in found[0]["text"]:
        fail(f"payments: the salary insured whole on four rows: {found}, {cov['by_hand']}")

    # -------------------------------------------------- what a finding says of the benefits
    for label, last, wanted, mapping, texts, more in (
            ("the cap, from БРУТО", dict(contract(2500.00, 0, stated=new + 50, off=4), **{
                life: 60.00}), {B4: (new + 50, None)}, stated([life]),
             ("а по БРУТО е 2060.00. От този доход 60.00 са придобивки",), {}),
            ("the old cap", dict(contract(old + 20, 0, off=0, stated=old), **{life: 60.00}),
             {B4: (old, old + 80)}, said_whole, ("От този доход 60.00 са придобивки",), {}),
            ("the old cap, and БРУТО is less", dict(row("Лице 2", old + 20, old, base=old + 30), **{
                life: 60.00}), {B4: (old, None)}, said_whole,
             (f"дължимо поне {old + 80:.2f}", "60.00 са придобивки"), {})):
        expect(f"the benefit is named, {label}", [plain, last], wanted,
               [3] if "от БРУТО" in label or "from" in label else [], mapping=mapping, add=(life,),
               texts=texts, **more)
    # The card and the life insurance are as large, and either may be what is missing.
    expect("a card as large as the benefit", carded + [dict(row(
        "Лице 2", 1600.00, 1630.00), **{card: 30.00, life: 30.00})], {}, mapping=said_whole,
        add=(life,), why=f"Декларираният е точно без „{life}“")
    # Over the cap by one threshold and by two: the cap is due. Under it by one of them: nobody
    # knows.
    for pay, due, why in ((old - 10, old, None), (old - 60, None, "а той е един за лицето")):
        declared = round(pay + 110 - 2 * free, 2)
        expect(f"a threshold for each, {declared:.2f} declared", [plain, dict(row(
            "Лице 2", pay, declared), **{life: 60.00, dpo: 50.00})],
            {B4: (declared, due)} if declared > old else {}, title="09.2026", why=why,
            mapping=stated([life, dpo], False, base="accrued"), add=(life, dpo))
    # A threshold for each of a benefit and a premium, over the cap, and one threshold without
    # the premium is not: what is due depends on the premium.
    expect("a threshold for each, with a premium", [plain, dict(row(
        "Лице 2", old - 40, round(old + 70 - 2 * free, 2)), **with_both)],
        {**OPEN, B4: (round(old + 70 - 2 * free, 2), None)}, title="09.2026",
        why="а той е един за лицето", **shares)
    # Accrued pay over the cap with the benefit, and БРУТО under it even so.
    for less, due in ((40, new), (80, None)):
        expect(f"over the cap, and БРУТО is {less} under it", [plain, dict(row(
            "Лице 2", new - less, new + 90, base=new - 20), **{life: 60.00})],
            {B4: (new + 90, due)}, mapping=said_whole, add=(life,))
    # The hints are not for somebody who did not work: no answer makes that income right.
    expect("ill all month, and a benefit in `ignore`", [plain, dict(away(
        140.00, 200.00, 20, 140.00), **{life: 60.00})], {F1: (200.00, None)}, [3],
        mapping=lists(ignore=[life]), add=(life,), silent=("друг отговор",))
    expect("a benefit that is no number", [plain, dict(row("Лице 2", 1600.00, 1600.00), **{
        life: "виж бел."})], {}, mapping=said_whole, add=(life,), why="не е записано като число")
    expect("ill all month, insured on what is over the threshold", [plain, dict(away(
        140.00, 200.00 - free, 20, 140.00), **{life: 60.00})], {}, mapping=stated([life], False),
        add=(life,), why="няма начисления за труд")
    # The old cap, with a payment that nobody has named beside the benefit.
    cov = _expect("payments: at the old cap БРУТО closes two ways, with a benefit", [plain, dict(
        row("Лице 2", old + 100, old + 0.0), **{"Служебна": 160.00, life: 60.00})], {}, tmpdir,
        mapping=said_whole, composition=False, add=("Служебна", life))
    if cov["stale_cap_either"] != {3: (old + 160, [["Служебна"]])}:
        fail(f"payments: a benefit and a payment nobody has named: {cov['stale_cap_either']}")

    # At the cap the report names a row whose income is from БРУТО: nothing there says whether
    # БРУТО holds money that it should not, the leave a second time for one.
    said = expect("the leave twice and days off, at the cap", [plain, contract(
        2200.00, 5, 2530.00, stated=new, off=2)], {}, [3], mapping=lists())
    if "На тавана не личи и сума, която е в БРУТО в повече" not in said:
        fail(f"payments: the coverage says nothing of БРУТО at the cap: {said!r}")
    expect("an insured benefit in `ignore`, without the mapping of payments", [plain, dict(row(
        "Лице 2", 1600.00, 1660.00), **{life: 60.00})], {F1: (1660.00, 1600.00)},
        mapping={"ignore": [life]}, add=(life,), silent=("insured_whole",))
    # The contract salary insured whole is over the income by what was taken off for absence.
    for other in ("Отсъствия", "Удръжка за отсъствия", "Самоотлъчка"):
        expect(f"the salary insured whole, „{other}“ in `ignore`", [plain, dict(contract(
            2000.00, 0, stated=2000.00, off=1), **{other: 100.00})], {F1: (2000.00, None)}, [3],
            mapping=lists(ignore=[other]), add=(other,))

    # A benefit makes no income of its own (чл. 6, ал. 2 КСО): whoever did not work has the sick
    # pay alone, and a file that insures it all the same is not for this script to judge.
    for declared, found, why in ((140.00, {}, None), (200.00, {}, "няма начисления за труд"),
                                 (170.00, {F1: (170.00, None)}, None)):
        expect(f"ill all month with an insured benefit, {declared:.2f}", [plain, dict(away(
            140.00, declared, 20, 140.00), **{life: 60.00})], found, [] if why else [3], why,
            mapping=stated([life]), add=(life,))
    # The name says that it is something else.
    for name, why in (("Обезщетение чл. 220 (пакет)", "не се дължат вноски (чл. 1, ал. 8"),
                      ("Обезщетение чл. 222, ал. 1", "само вноските за „Пенсии“ и ДЗПО"),
                      ("Бонуси 2027", "прилича на „бонус“"),
                      # Read as the card, and the company says that it insures it whole.
                      ("Карта спорт за сметка на работодателя", None)):
        expect(f"„{name}“ among the insured benefits", [plain, dict(row(
            "Лице 2", 1600.00, 1660.00), **{name: 60.00})], {},
            mapping=stated([name], base="accrued"), add=(name,), why=why)

    # ------------------------------------------------------------ the caps, with a benefit
    for base, last in both_ways(new - 20, new, {life: 60.00}):
        expect(f"an insured benefit takes it to the cap, {base}", [plain, last], {},
               [3] if base == "contract" else [], mapping=stated([life], base=base), add=(life,))
    expect("two benefits together do", [plain, dict(row("Лице 2", new - 90, new), **{
        life: 60.00, dpo: 50.00})], {}, mapping=stated([life, dpo], base="accrued"),
        add=(life, dpo))
    expect("what is over the threshold does not", [plain, dict(row(
        "Лице 2", new - 40, new), **{life: 60.00})], {F1: (new, round(new + 20 - free, 2))},
        mapping=stated([life], False, base="accrued"), add=(life,))
    expect("the benefit is not enough", [plain, dict(row(
        "Лице 2", new - 80, new), **{life: 60.00})], {F1: (new, new - 20)},
        mapping=stated([life], base="accrued"), add=(life,))
    expect("over the cap, and the benefit takes it there", [plain, dict(row(
        "Лице 2", new - 20, new + 40), **{life: 60.00})], {B4: (new + 40, new)},
        mapping=stated([life], base="accrued"), add=(life,))
    expect("over the cap, and it does not", [plain, dict(row(
        "Лице 2", new - 80, new + 40), **{life: 60.00})], {B4: (new + 40, new - 20)},
        mapping=stated([life], base="accrued"), add=(life,))
    # Whether a card takes it there is not known, so nor is it that the cap is due.
    for income, due in ((new - 20, None), (new, new)):
        expect(f"over the cap, a card of 30 beside {income:.2f}", [plain, dict(row(
            "Лице 2", income, new + 40), **{card: 30.00})], {**OPEN, B4: (new + 40, due)},
            mapping=lists(base="accrued"))
    for income, due in ((older - 20, None), (older, older)):
        expect(f"September's cap in June, a card of 30 beside {income:.2f}", [plain, dict(row(
            "Лице 2", income, old), **{card: 30.00})], {**OPEN, B4: (old, due)},
            mapping=lists(base="accrued"), title="06.2026")
    # Without the threshold nobody knows what is over it, and the benefits insured whole are
    # still insured.
    load = A.R.load_flat
    A.R.load_flat = lambda where: {k: v for k, v in load(where).items()
                                   if k != "social_expense_threshold_eur"}
    try:
        for insured, why in ((False, "няма необлагаем праг"), (True, None)):
            expect(f"no threshold in the reference, insured whole: {insured}", [plain, dict(row(
                "Лице 2", 1600.00, 1660.00), **{life: 60.00, dzo: 0 if why else 50.00})], {},
                mapping=stated([life], insured, base="accrued"), add=(life,), why=why)
        expect("no threshold in the reference, and benefits in `ignore`", [plain, dict(contract(
            2000.00, 0, stated=1650.00, off=4), **{life: 60.00, dpo: 40.00})],
            {F1: (1650.00, None)}, [3], mapping=lists(ignore=[life, dpo]), add=(life, dpo),
            silent=("друг отговор",))
    finally:
        A.R.load_flat = load
    # The old cap: with the benefit the income is over it, and it is a part of what is due.
    for base, due in (("accrued", old + 40), ("contract", None)):
        for columns in ({"add": (life,)}, {"composition": False, "add": (life, "Служебна")}):
            last = dict(both_ways(old - 20, old, {life: 60.00}))[base]
            exact = due if len(columns) == 1 else None
            expect(f"a benefit takes it over the old cap, {base}, {len(columns)}", [plain, last],
                   {B4: (old, exact)}, [3] if base == "contract" else [],
                   mapping=stated([life], base=base), texts=(f"{old + 40:.2f}",), **columns)
    whole_month = dict(row("Лице 2", old - 20, old), **{life: 60.00})
    expect("the same on a contract salary that is whole", [plain, whole_month],
           {B4: (old, None)}, mapping=stated([life]), composition=False, add=(life, "Служебна"),
           texts=(f"дължимо поне {old + 40:.2f}",))
    expect("the old cap is the income with the benefit", [plain, dict(row(
        "Лице 2", old - 60, old), **{life: 60.00})], {}, mapping=stated([life]), add=(life,))

    # At the cap in force a row whose income is open is a person's, however much БРУТО and the
    # columns show: either may hold what is no income of this person's.
    for label, last, mapping, extra, why in (
            ("the leave twice in БРУТО", contract(2000.00, 5, 2500.00, stated=new), lists(), (),
             "колоните дават точно БРУТО"),
            ("a payment left in `ignore`", dict(contract(
                2000.00, 0, 1600.00 + 1200.00, stated=new, off=4), **{"Еднократна помощ": 1200.00}),
             lists(ignore=["Еднократна помощ"]), ("Еднократна помощ",),
             "сума, която не е в описана колона"),
            ("money in no column", contract(2450.00, 0, 2760.00, stated=new, off=4), lists(), (),
             "сума, която не е в описана колона")):
        for declared in (new, new - 1):
            expect(f"{label}, declared {declared:.2f}", [plain, dict(
                last, **{"Осигурителен доход": declared})], {}, mapping=mapping, add=extra,
                why=why)
    # БРУТО is short of a payment that takes the income there.
    expect("БРУТО is short of the bonus, at the cap", [plain, contract(
        2300.00, 0, stated=new, off=2, **{"Бонус": 400.00})], {}, mapping=lists(),
        why="БРУТО стига тавана само ако в него липсва бонусът (K1)")
    expect("short of it, and with it still under the cap", [plain, contract(
        2300.00, 0, stated=new, off=2, **{"Бонус": 200.00})], {F1: (new, None)}, [3],
        mapping=lists())

    # ------------------------------------------------------------ чл. 222, ал. 1 КТ
    jobless = "Обезщетение чл. 222, ал. 1"
    where = lists(pension=[jobless])
    said = expect("чл. 222, ал. 1, and nobody has it", [plain, dict(contract(
        1800.00, 4, stated=2160.00), **{jobless: None})], {F1: (2160.00, None)}, [3],
        mapping=where, add=(jobless,))
    if f"само с вноски за „Пенсии“ и ДЗПО според описа: „{jobless}“" not in said:
        fail(f"payments: the coverage does not name „{jobless}“: {said!r}")
    for salary, kw in ((1800.00, {}), (old, {"unsettled": [3]})):
        expect(f"чл. 222, ал. 1 on a salary of {salary:.2f}", [plain, dict(contract(
            salary, 4, salary + 500, stated=salary), **{jobless: 500.00})], {}, mapping=where,
            add=(jobless,), why="само вноските за „Пенсии“ и ДЗПО (чл. 9, ал. 3, т. 5", **kw)

    # At the cap in force a row whose income is open is a person's like any other: how little it
    # may be depends on what is not known of it.
    pension_only = "само вноските за „Пенсии“ и ДЗПО"
    for label, last, mapping, why, extra in (
            ("чл. 222, ал. 1", dict(row(
                "Лице 2", 4000.00, new, base=2000.00), **{jobless: 2000.00}),
             where, pension_only, jobless),
            ("чл. 220 where contributions are due", dict(row(
                "Лице 2", 4000.00, new, base=2000.00), **{notice: 2000.00}),
             lists(with_=[notice]), "не се дължат вноски (чл. 1, ал. 8", notice),
            ("an amount in no column", row("Лице 2", 2500.00, new, base=2000.00), lists(),
             "в БРУТО има сума, която не е в описана колона", None),
            ("a card of which nobody says where it is", dict(contract(
                2500.00, 0, 2420.00, stated=new, off=1), **{card: 50.00}), lists(beside=[]),
             "или придобивката на реда", None)):
        expect(f"at the cap with {label}", [plain, last], OPEN if last[card] else {},
               mapping=mapping, add=(extra,) if extra else (), why=why)
    expect("at the cap without чл. 222, ал. 1 too", [plain, dict(row(
        "Лице 2", new + 2100, new, base=new + 100), **{jobless: 2000.00})], {}, mapping=where,
        add=(jobless,), why=pension_only)
    expect("over the cap without the night pay", [plain, dict(row(
        "Лице 2", new + 300, new, base=new + 100), **{night: 200.00})], {}, mapping=lists([night]),
        add=(night,), why="върху възнаграждението за труд")
    # A card that nobody has placed opens nothing on a whole month: the salary was earned.
    expect("over the cap without the card", [plain, dict(row(
        "Лице 2", new + 10, new), **{card: 30.00})], OPEN, mapping=lists(beside=[]))
    expect("no БРУТО at the cap", [plain, contract(new + 100, 4, stated=new, **{"БРУТО": None})],
           ANY, mapping=lists(), why="редът няма БРУТО")
    # чл. 224 pay owes nothing wherever it stands, so there the income is known.
    nowhere = lists(beside=[card, dzo])
    for base in ("contract", "accrued"):
        nowhere["payments"]["base_salary"] = base
        expect(f"at the cap with чл. 224 pay, not placed, {base}", [plain, dict(row(
            "Лице 2", 2500.00, new, base=2000.00), **{comp: 500.00})], {F1: (new, 2000.00)},
            mapping=nowhere)
    # Beside a deduction for absence of as many days it closes the columns of accrued pay as if it
    # stood beside БРУТО: 100 less was earned, or it was not.
    for stated, last, why in ((1900.00, 2000.00, "`beside_gross`"),
                              (2000.00, 2000.00, "`beside_gross`"),
                              (new, new + 20, "`beside_gross`"), (new, new + 100, None)):
        expect(f"чл. 224 pay as large as a deduction, {stated:.2f} for {last:.2f}", [plain, dict(
            row("Лице 2", last, stated, base=last), **{comp: 100.00, "Отсъствия": 100.00})], {},
            mapping=lists(base="accrued", ignore=["Отсъствия"]), add=("Отсъствия",), why=why)
    # In БРУТО beyond doubt, whatever else is as large.
    for stated, wanted in ((2000.00, {}), (1900.00, {F1: (1900.00, 2000.00)})):
        expect(f"чл. 224 pay in БРУТО, and an advance as large, {stated:.2f}", [plain, dict(row(
            "Лице 2", 2100.00, stated, base=2000.00), **{comp: 100.00, "Аванс": 100.00})], wanted,
            mapping=lists(base="accrued", ignore=["Аванс"]), add=("Аванс",))
    # With a deduction for absence of other days nothing closes, and чл. 224 pay that may be in
    # БРУТО does not take anybody to a cap: 2350 was earned, and declared is this one or the last.
    cut = dict(row("Лице 2", 2350.00 + 300, new, base=2450.00), **{comp: 300.00, "Отсъствия": 100})
    for kw, wanted, more in (
            ({"stated": new}, {}, {"why": "колоните не дават БРУТО"}),
            ({"stated": old}, {B4: (old, None)}, {"texts": ("поне 2350.00",)})):
        expect(f"such pay next to a deduction, {kw['stated']:.2f}", [plain, dict(cut, **{
            k: v for k, v in row("Лице 2", 2650.00, kw["stated"]).items() if k in (
                "Осигурителен доход", "Данъчна основа", "ДДФЛ", "Лични вноски общо",
                "НЕТО преди удръжки", "НЕТО за изплащане")})], wanted,
            mapping=lists(base="accrued", ignore=["Отсъствия"]), add=("Отсъствия",), **more)
    same = dict(row("Лице 2", old + 60, old, base=old + 60), **{comp: 100.00, "Отсъствия": 100.00})
    expect("the last cap, and чл. 224 pay as large as a deduction", [plain, same], {},
           unsettled=[3], mapping=lists(base="accrued", ignore=["Отсъствия"]),
           add=("Отсъствия",), why="`beside_gross`")
    # June: over the cap of the period with the figure of September's.
    june = A.R.for_period(A.SKILL_DIR, "max_insurable", 2026, 6)
    autumn = A.R.for_period(A.SKILL_DIR, "max_insurable", 2026, 9)
    for salary, wanted, why in ((1300.00, {B4: (autumn, None)}, pension_only),
                                (june + 50, {B4: (autumn, None)}, pension_only)):
        expect(f"September's cap in June, and чл. 222, ал. 1 beside {salary:.2f}", [plain, dict(row(
            "Лице 2", salary + autumn, autumn, base=salary), **{jobless: autumn})], wanted,
            mapping=where, add=(jobless,), title="06.2026", why=why)

    # ----------------------------------------------------- a subtotal that not every row has
    bare = {"НЕТО преди удръжки": None}
    for salary, stated, wanted in ((1500.00, 1500.00, {}), (2000.00, 2300.50, {
            F1: (2300.50, None)})):
        expect(f"an empty subtotal, {stated:.2f} declared", [plain, dict(contract(
            salary, 4, stated=stated), **bare)], wanted, [3], mapping=lists())
    expect("an empty subtotal, and a net that does not follow", [plain, dict(contract(
        1500.00, 4, stated=1500.00), **bare, **{"НЕТО за изплащане": 1000.00})], ANY,
        mapping=lists(), why="нетото не следва от БРУТО")
    expect("an empty subtotal, and the net is text", [plain, dict(contract(
        1500.00, 4, stated=1500.00), **bare, **{"НЕТО за изплащане": "1 163,00"})], ANY,
        mapping=lists(), why="„НЕТО за изплащане“ не е записано като число")

    # -------------------------------------------------- columns that the file does not have
    few = (card, dzo, "Бонус", "Клас сума", comp)
    placed = lists(beside=[])
    for stated, wanted in ((1800.00, {}), (2160.00, {F1: (2160.00, None)})):
        expect(f"no card, premium or bonus column, {stated:.2f}", [plain, contract(
            1800.00, 4, stated=stated)], wanted, [3], mapping=placed, drop=few)
    half = lists()
    del half["payments"]["beside_gross"]
    for label, mapping, hinted in (("one place not answered", half, True),
                                   ("no `payments`", {}, False)):
        cov = _expect(f"payments: the same, {label}", [plain, contract(1800.00, 4, stated=1800.00)],
                      {}, tmpdir, composition=False, mapping=mapping, drop=few)
        if ("отговори и на `in_gross`" in cov["composition_gate_reason"]) != hinted:
            fail(f"payments: {label}: {cov['composition_gate_reason']!r}")
    for drop, concept in (("Осигурителен доход", "осиг. доход"),
                          ("Основна за отработеното", "основна")):
        cov = _expect(f"payments: no „{drop}“", [plain], {}, tmpdir, composition=False,
                      mapping=placed, drop=(drop,))
        if (cov["composition_gate_reason"], cov["stale_cap_check"]) != (
                f"липсващи понятия: {concept}", "none"):
            fail(f"payments: no „{drop}“: {cov['composition_gate_reason']!r}, "
                 f"{cov['stale_cap_check']}")
    cov = _expect("payments: no declared income", [plain, dict(contract(1800.00, 4), **{
        "Осигурителен доход": None})], {}, tmpdir, mapping=lists())
    if (cov["composition_rows_skipped_no_value"], cov["stale_cap_check"]) != (1, "full"):
        fail(f"payments: no declared income: {cov}")

    # The same without a word on the places: every column has to be there, but for one that the
    # mapping lists as something else than its name says.
    gift = "Бонуси 2027"
    unplaced = lists([gift])
    for place in ("in_gross", "beside_gross"):
        del unplaced["payments"][place]
    expect("a doubtful payment that nobody has", [plain, contract(1800.00, 4, stated=1800.00)],
           {}, [3], mapping=unplaced, rename={"Бонус": gift})

    # The full check has not been run, and what the first pass knows is said all the same.
    expect("accrued pay over both caps, without the full check", [plain, row(
        "Лице 2", new + 100, old)], {B4: (old, new)}, mapping=lists(base="accrued"), **unnamed)
    cov = _expect("payments: a rate of 10 beside the bonus is no bonus", [
        dict(plain, **{"Бонус": 10}), dict(row("Лице 2", old + 5, old), **{"Бонус": 10})],
        {B4: (old, None)}, tmpdir, composition=False, rename={"Бонус": "Бонус %"},
        mapping=lists(base="accrued"), silent=("таван го качва само",))
    if [h for h, _ in cov["left_out"]] != ["Бонус %"]:
        fail(f"payments: a rate beside the bonus: {cov['left_out']}")
    expect("under the old cap, without the full check", [plain, contract(1800.00, 4)], {},
           mapping=lists(), **unnamed)
    expect("unknown, and nothing is over the old cap", [plain, contract(
        1500.00, 0, off=2, **{comp: 100.00})], {}, mapping=lists(),
        why="описът не казва дали обезщетението по чл. 224")

    expect("unknown, and БРУТО is over it", [plain, contract(
        1500.00, 0, new + 200, off=2, **{comp: 100.00})], {}, unsettled=[3], mapping=lists(),
        why="описът не казва дали обезщетението по чл. 224")
    # An amount in a column that nobody has named: the first pass says which one decides it.
    for mapping in (lists(), {}):
        cov = _expect("payments: БРУТО closes with a payment nobody has named", [plain, dict(
            row("Лице 2", old + 100, old), **{"Служебна": 100.00})], {}, tmpdir, mapping=mapping,
            **unnamed)
        if cov["stale_cap_either"] != {3: (old + 100, [["Служебна"]])}:
            fail(f"payments: a payment nobody has named: {cov['stale_cap_either']}")
        if cov["composition_gate_reason"] != "1 неразпознати колони":
            fail(f"payments: a column nobody has named: {cov['composition_gate_reason']!r}")
    cov = _expect("payments: no БРУТО at the old cap, without the mapping", [plain, dict(row(
        "Лице 2", old + 100, old), **{"БРУТО": None})], {}, tmpdir)
    if cov["stale_cap_unsettled"] != [3]:
        fail(f"payments: no БРУТО at the old cap: {cov}")

    # The rows left to a person do not say what the file does with its cards.
    carded = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n), **{card: 30.00, notice: 0})
              for n in range(3)]
    unread = [dict(row(f"Лице {n}", 1500.00 + n, 1530.00 + n), **{card: 30.00, notice: "няма"})
              for n in range(3, 6)]
    expect("cards on rows nobody has settled", carded + unread, {}, mapping=lists([notice]),
           add=(notice,), why="не е записано като число")
    expect("a contract salary, and the columns are БРУТО with leave in it", [plain, dict(
        contract(1500.00, 4, 1800.00, stated=1800.00))], {}, mapping=lists(),
        why="колоните дават точно БРУТО")

    # ------------------------------------------------------------- „Основна“ is what was earned
    earned = [dict(row(f"Лице {n}", 1500.00 + n, 1500.00 + n, base=1200.00 + n), **{
        "Отраб. дни": 16, "Дни платен отпуск": 4, "Платен отпуск": 300.00}) for n in range(3, 8)]
    accrued = lists(base="accrued")
    short = dict(row("Лице 2", 1500.00, 1500.00), **{
        "Отраб. дни": 15, "Дни платен отпуск": 5, "Платен отпуск": 500.00})
    expect("leave pay missing from БРУТО and from the declared", earned + [short],
           {F1: (1500.00, None)}, mapping=accrued, texts=("2000.00", "K1"))
    whole = row("Лице 2", 1500.00, 2000.00)
    expect("missing from БРУТО alone", earned + [dict(short, **{k: whole[k] for k in (
        "Осигурителен доход", "Данъчна основа", "ДДФЛ", "Лични вноски общо",
        "НЕТО преди удръжки", "НЕТО за изплащане")})], {}, mapping=accrued,
        why="колоните не дават БРУТО")
    over = dict(short, **{"Основна за отработеното": old - 100, "БРУТО": old - 100})
    over = dict(over, **{k: v for k, v in row("Лице 2", old - 100, old).items() if k in (
        "Осигурителен доход", "Данъчна основа", "ДДФЛ", "Лични вноски общо",
        "НЕТО преди удръжки", "НЕТО за изплащане")})
    expect("over the old cap by the columns alone", earned + [over], {}, unsettled=[7],
           mapping=accrued, why="колоните не дават БРУТО")
    expect("over the new cap by the columns alone", earned + [dict(over, **{
        "Основна за отработеното": 2200.00, "БРУТО": 2200.00, "Осигурителен доход": 2650.00})],
        {B4: (2650.00, None)}, mapping=accrued)
    both = dict(row("Лице 2", old + 60, old, base=old - 200), **{
        "Отраб. дни": 15, "Дни платен отпуск": 5, "Платен отпуск": 300.00})
    expect("over it by both", earned + [both], {B4: (old, None)}, mapping=accrued,
           texts=(f"дължимо поне {old + 60:.2f}", "K1"))
    expect("over it, and БРУТО closes", earned + [dict(row(
        "Лице 2", old + 60, old, base=old - 240), **{"Платен отпуск": 300.00})],
        {B4: (old, old + 60)}, mapping=accrued)
    # БРУТО is what was earned, so an amount in `ignore` explains nothing.
    expect("declared less by an amount in `ignore`", [plain, dict(row(
        "Лице 2", 1800.00, 1700.00), **{aid: 100.00})], {F1: (1700.00, 1800.00)},
        mapping=lists(base="accrued", ignore=[aid]), add=(aid,))
    # чл. 224 pay beside БРУТО or in it changes nothing about what was earned.
    for gross in (1800.00, 1890.00):
        expect("чл. 224 pay, wherever it is", [plain, dict(row(
            "Лице 2", gross, 1800.00, base=1800.00), **{comp: 90.00})], {}, mapping=accrued)
    # The word is wrong: the rows with leave say so, and nobody is accused on the strength of it.
    wrong = [contract(1500.00 + 100 * n, 4, stated=1500.00 + 100 * n) for n in range(4)]
    for n, w in enumerate(wrong):
        w["Име"] = f"Лице {n + 3}"
    expect("a contract salary called accrued", wrong, {}, mapping=accrued,
           why="провери дали не е договорената заплата")
    expect("the same with one at the old cap", wrong + [contract(old, 4)], {}, unsettled=[6],
           mapping=accrued, why="провери дали не е договорената заплата")
    _expect("payments: a row that closes among them, declared wrong", wrong + [row(
        "Лице 8", 1500.00, 1400.00)], {F1: (1400.00, 1500.00)}, tmpdir, mapping=accrued)
    expect("the same under the old cap", wrong + [contract(1500.00, 4)], {}, mapping=accrued,
           why="провери дали не е договорената заплата")
    # Rows with no salary close whatever „Основна“ is, and do not speak for the word.
    no_salary = [dict(row(f"Лице {n}", 140.00, 140.00, sick=140.00), **{
        "Отраб. дни": 0, "Дни болничен": 20}) for n in range(10, 16)]
    expect("and people ill all month beside them", no_salary + wrong, {}, mapping=accrued,
           why="провери дали не е договорената заплата")
    expect("ill all month, and no salary shown", [plain, no_salary[0]], {}, mapping=lists())

    # ------------------------------------------------------ payments that owe contributions
    worked = lambda gross, stated, part, pay=0: dict(  # noqa: E731
        row("Лице 2", gross, stated, base=gross - part), **{night: part, "Платен отпуск": pay})
    kw = dict(mapping=lists(with_=[night]), add=(night,))
    expect("night pay in the declared income", [plain, worked(1700.00, 1700.00, 80.00)], {}, **kw)
    expect("night pay left out of it", [plain, worked(1700.00, 1620.00, 80.00)],
           {F1: (1620.00, 1700.00)}, **kw)
    # The night work may have been in December, and paid in January.
    expect("over the old cap with it alone", [plain, worked(old + 50, old, 80.00)],
           {B4: (old, None)}, texts=("само „Нощен труд“ (80.00)", "редът може да е верен"),
           silent=("дължимо",), **kw)
    expect("over the old cap without it too", [plain, worked(old + 90, old, 80.00)],
           {B4: (old, old + 90)}, **kw)
    # With it БРУТО closes, and so says that „Прослужено време“ is money and not years.
    years = {"Клас сума": "Прослужено време"}
    expect("night pay beside a column that may be years", [plain, dict(
        worked(1700.00, 1700.00, 80.00), **{"Основна за отработеното": 1500.00,
                                            "Клас сума": 120.00})], {}, rename=years, **kw)
    # Beside a payment that owes nothing it is БРУТО without that payment that closes with it.
    expect("the same, and a notice in БРУТО", [plain, dict(row(
        "Лице 2", 1820.00, 1620.00, base=1500.00), **{"Клас сума": 120.00, notice: 200.00})], {},
        rename=years, mapping=lists([notice]), add=(notice,))
    # And so does the company, by listing it: БРУТО of a contract salary closes on no row.
    listed = [dict(contract(1500.00 + n, 4, stated=1600.00 + n, gross=1600.00 + n), **{
        "Име": f"Лице {n}", "Клас сума": 100.00}) for n in range(3)]
    expect("listed as pay itself", listed, {}, [2, 3, 4], rename=years,
           mapping=lists(with_=["Прослужено време"]))
    for name in ("Годишен бонус", "Премия", "Тринадесета заплата", "13-та заплата", "ДМС",
                 "Коледни"):
        for columns in ({"add": (name,)}, {"composition": False, "add": (name, "Служебна")}):
            expect(f"„{name}“ takes it over the old cap", [plain, dict(
                row("Лице 2", old + 200, old, base=old - 200), **{"Бонус": 100.00, name: 300.00})],
                {B4: (old, None)}, mapping=lists(with_=[name]),
                texts=(f"само бонусът и „{name}“ (400.00)",), silent=("дължимо",), **columns)

    # ---------------------------------------- a list that the name of the column contradicts
    extra = lambda name, amount, stated: dict(row(  # noqa: E731
        "Лице 2", 1800.00 + amount, stated, base=1800.00), **{name: amount})
    for name, where, drop, why in (
            ("Бонуси 2027", lists(["Бонуси 2027"]), ("Бонус",), "прилича на „бонус“"),
            ("Обезщетение по чл. 224 КТ", lists(with_=["Обезщетение по чл. 224 КТ"]), (comp,),
             "прилича на „обезщетение чл. 224“"),
            ("Болнични от работодателя", lists(["Болнични от работодателя"]),
             (), "болничните от работодателя вноски се дължат винаги"),
            ("Болнични от работодател", lists(["Болнични от работодател"]),
             ("Болнични (работодател)",), "прилича на „болнични“"),
            (night, lists([night]), (), "върху възнаграждението за труд"),
            (notice, lists(with_=[notice]), (), "не се дължат вноски (чл. 1, ал. 8"),
            ("Обезщетение чл. 222, ал. 1", lists(with_=["Обезщетение чл. 222, ал. 1"]), (),
             "само вноските за „Пенсии“ и ДЗПО"),
            ("Обезщетение чл. 222, ал. 1", lists(["Обезщетение чл. 222, ал. 1"]), (),
             "само вноските за „Пенсии“ и ДЗПО")):
        expect(f"„{name}“ in the wrong list", [
            plain, extra(name, 0, 1700.00), dict(extra(name, 100.00, 1800.00), **{
                "Име": "Лице 3"})], {F1: (1700.00, 1800.00)}, mapping=where, add=(name,),
            drop=drop, why=why)

    # ------------------------------------------------ a mapping that no figure may rest on
    path = _y2027_book(os.path.join(tmpdir, "stop.xlsx"), [plain, contract(old, 4)],
                       add=(notice,))
    for label, payments in (
            ("one payment in both lists", lists([notice], [notice])["payments"]),
            ("the same, the other way round", dict(reversed(
                lists([notice], [notice])["payments"].items()))),
            ("a bonus that owes nothing", lists(["Бонус"])["payments"]),
            ("nothing about „Основна“", {k: v for k, v in lists()["payments"].items()
                                         if k != "base_salary"}),
            ("no list of what owes nothing", {k: v for k, v in lists()["payments"].items()
                                              if k != "without_contributions"}),
            ("no word on the insured benefits", {k: v for k, v in lists()["payments"].items()
                                                 if k != "insured_whole"}),
            ("nor on those over the threshold", {k: v for k, v in lists()["payments"].items()
                                                 if k != "insured_over_threshold"}),
            ("a word that is not one of the two", lists(base="договорена")["payments"]),
            ("a misspelt list", dict(lists()["payments"], without=[]))):
        try:
            A.check(path, PF.Mapping({"payments": payments}), "62", "3", 0.4)
            fail(f"payments: {label}: figures are worked out over it")
        except PF.MappingError as stop:
            written = os.path.join(tmpdir, "stop.yaml")
            with open(written, "w", encoding="utf8") as f:
                json.dump({"payments": payments}, f, ensure_ascii=False)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = A.main([path, "--mapping", written])
            if code != 2 or f"не може да се ползва: {stop}" not in err.getvalue():
                fail(f"payments: {label}: exits {code} and says {err.getvalue()!r}")


CARD, COMP = "Карта (за сметка на работодателя)", "Обезщетение чл. 224"
CUT, LATE, COST, ADVANCE, DAY_RATE = (
    "Удръжка за отсъствия", "Удръжка за закъснения", "Вноски работодател ДОО+ТЗПБ", "Аванс",
    "Дневно възнаграждение")
FUND = {"ДЗПО - лице": M.EMPLOYEE["upf"], "ДЗПО - работодател": M.EMPLOYER_UPF}
JOBLESS = "Обезщетение чл. 222, ал. 1"
DZO = next(h for h in HEADERS if PF.classify(h) == "доброволно здравно осиг. премия")
# Benefits under the names that files give them, and columns that are none and hold a figure.
GIFTS = ("Застраховка Живот за сметка на работодателя", "ДПО за сметка на работодателя",
         "Доброволен пенсионен фонд (работодател)", "Допълнително здравно осигуряване",
         "Медицинско осигуряване", "Пенсионен план", "Вноска ДЗОФ", "Дневни над норматива",
         "Здравен пакет")
NOTES = {"МОД": 900.00, "Заем": 60.00, "ЧСИ": 400.00, "Облагаем доход": 1808.00, "Отдел": 401,
         "Договорена заплата": 2000.00}
LISTS = {"whole": "insured_whole", "over": "insured_over_threshold", "out": "ignore"}
MISTAKES = {        # what the declared income is instead of the true one
    "none": lambda x, night, aid, insured: 0,
    "the payment counted in": lambda x, night, aid, insured: x[aid],
    "чл. 224 pay counted in": lambda x, night, aid, insured: x[COMP],
    "night pay left out": lambda x, night, aid, insured: -x[night],
    "the card, against the others": lambda x, night, aid, insured:
        -x[CARD] if insured else x[CARD],
    "the columns": lambda x, night, aid, insured: round(
        x["Основна за отработеното"] + x["Клас сума"] + x["Платен отпуск"] + x[night]
        + insured * x[CARD] - x["income"], 2),
    "БРУТО": lambda x, night, aid, insured: round(x["БРУТО"] - x["income"], 2)}


def run_answers_in_question(tmpdir):
    """Which rows an answer in question concerns, and what the report says of it. Every case is
    one that a review found wrong: a right row accused, a due figure lost or given for an answer
    that is open, a sentence that was not so."""
    new = A.R.for_period(A.SKILL_DIR, "max_insurable", 2027, 1)
    old = A.R.for_period(A.SKILL_DIR, "max_insurable", 2026, 12)
    free = A.R.load_flat(A.SKILL_DIR)["social_expense_threshold_eur"]
    F1, B4, IN_KIND = A.F1_INSURABLE_UNEXPLAINED, A.B4_ABOVE_MAX_INSURABLE, A.F10_IN_KIND_ASYMMETRY
    OPEN = A.F10_PRACTICE_NOT_ESTABLISHABLE
    life, dpo, fund = GIFTS[:3]
    notice, leaver, sheet = "Обезщетение чл. 220", "Обезщетение чл. 222, ал. 3", "01.2027"

    def row(pay, stated, gross=None, days=20, leave=0, **more):
        return dict(_y2027_row(f"Лице {pay} {stated}", round(gross or pay, 2), round(stated, 2),
                               base=pay), **{"Отраб. дни": days, "Платен отпуск": leave,
                                             "Дни платен отпуск": 1 if leave else 0}, **more)

    def lists(base="accrued", ignore=(), without=(), whole=(), over=(), in_=(), beside=()):
        return {"ignore": list(ignore), "payments": {
            "base_salary": base, "without_contributions": list(without),
            "insured_whole": list(whole), "insured_over_threshold": list(over),
            "in_gross": list(in_), "beside_gross": [CARD, DZO, COMP, *beside]}}

    def judged(label, sheets, mapping, add, found=(), held=(), listed=()):
        """`sheets` is {title: rows}, or the rows of one. `found` is every finding, (row, id,
        due), `held` the rows that a person is asked about and `listed` those that are right by
        an answer in question, with (title, row) for a row where there are several sheets.
        Returns {row: what is said of it}."""
        several = isinstance(sheets, dict)
        add = add if several else {sheet: add}
        findings, coverage = A.check(_y2027_sheets(
            os.path.join(tmpdir, "answers.xlsx"), sheets if several else {sheet: sheets}, add),
            PF.Mapping(mapping), "62", "3", 0.4)

        def at(title, r):
            return (title, r) if several else r
        got = [(at(f["sheet"], f["row"]), f["id"], f["due"]) for f in findings]
        asks = {at(c["sheet"], r): why for c in coverage for why, rows in c["by_hand"].items()
                for r in rows}
        rests = {at(c["sheet"], r): answer for c in coverage
                 for answer, rows in c["by_open_answer"].items() for r in rows}
        if sorted(got, key=str) != sorted(found, key=str) or sorted(asks) != sorted(held) or \
                sorted(rests) != sorted(listed):
            fail(f"answers: {label}: found {got}, for a person {asks}, right by an answer {rests}")
        said = A.coverage_report(coverage)
        for answer in rests.values():
            if f"противоречи: точен е, ако {answer}." not in said:
                fail(f"answers: {label}: the coverage does not name {answer!r}")
        print(f"ok   {label:60s} -> {sorted(asks) or 'nobody'} asked about")
        return {**rests, **asks, **{at(f["sheet"], f["row"]): f["text"] for f in findings},
                "coverage": said}

    def says(label, text, *wanted, silent=()):
        for part in wanted:
            if part not in text:
                fail(f"answers: {label}: {part!r} is not said in {text!r}")
        for part in silent:
            if part in text:
                fail(f"answers: {label}: {part!r} is said in {text!r}")

    gift, plain = {life: 60.00}, row(1500.00, 1500.00)
    ask = [row(1603.00 + n, 1663.00 + n, **gift) for n in range(3)]
    at_whole = f"„{life}“ е в `insured_whole` (осигурена с цялата сума)"

    # A benefit as large as the pay for the day off: the right figure is the sum of the columns,
    # which is also what a contract salary insured as it stands looks like.
    in_ignore = lists("contract", ignore=[life])
    for label, last in (
            ("a day of leave", row(1200.00, 1260.00, 1200.00, days=19, leave=60.00, **gift)),
            ("a day of absence", row(1200.00, 1200.00, 1140.00, days=19, **gift))):
        text = judged(f"{label}, as large as the benefit", [plain, last, *ask], in_ignore, [life],
                      held=[3, 4, 5, 6])
        says(label, text[3], A.QUESTION, f"„{life}“ в `insured_whole`")
        # Nobody else asks: the salary is insured as it stands, for all that the sheet shows.
        judged(f"{label}, and nobody else asks", [plain, last], in_ignore, [life],
               found=[(3, F1, None)])
    judged("a salary insured as it stands, beside three who ask", [plain, row(
        1400.00, 1470.00, 1400.00, days=19, leave=70.00, **gift), *ask], in_ignore, [life],
        found=[(3, F1, None)], held=[4, 5, 6])

    # A row that is right by the mapping with the card left out, and by the other answer with the
    # card in, shows nothing of what the file does with its cards.
    said_whole = lists(whole=[life], beside=[life])
    for other, more, used in ((CARD, 30.00, 30.00), (DZO, 50.00, 50.00 - free)):
        what = {life: used, other: more}
        rows = [plain] + [row(1602.00 + n, 1602.00 + n, **{life: used}) for n in range(3)] + [
            row(1705.00 + n, 1705.00 + n + used, **what) for n in range(3)] + [
                row(1800.00, 1800.00 + used, **{other: more})]
        judged(f"what the file does is not learned from them, {other}", rows, said_whole, [life],
               found=[(None, OPEN, None)], held=[3, 4, 5], listed=[6, 7, 8])
    # One that is right by the mapping alone does show it, also where its benefit is asked about.
    rows = [plain, row(1602.00, 1602.00, **gift)] + [
        row(1705.00 + n, 1795.00 + n, **gift, **{CARD: 30.00}) for n in range(3)] + [
            row(1800.00, 1800.00, **{CARD: 30.00})]
    judged("and it is, from the rows that only the mapping makes right", rows, said_whole, [life],
           found=[(7, IN_KIND, None)], held=[3], listed=[4, 5, 6])
    # What is learned so counts in what is said of an answer, and in the question at the cap.
    insured = [row(1705.00 + n, 1735.00 + n, **{CARD: 30.00}) for n in range(3)]
    text = judged("the answer is given with the card of a file that insures it", [
        plain, *insured, ask[0], row(1600.00, 1500.00, **gift, **{CARD: 30.00})],
        lists(ignore=[life]), [life], found=[(7, F1, None)], held=[6])[7]
    says("with the card", text, f"{A.DEPENDS}1690.00, ако {at_whole}")
    beside = [row(1705.00 + n, 1705.00 + n, **{CARD: 30.00}) for n in range(3)]
    judged("a card that the file leaves out lifts nobody to the cap", [
        plain, *beside, ask[0], row(new - 80, new, **gift, **{CARD: 30.00})],
        lists(ignore=[life]), [life], found=[(7, F1, None)], held=[6])

    # Nobody on the sheet has more days than somebody who has left with all the others.
    left = [row(pay, pay / 2, pay, days=10, **{notice: pay / 2})
            for pay in (2000.00, 1500.00, 1800.00)]
    for rows in (left[:1], left):
        text = judged(f"{len(rows)} who left on one day, and the notice pay is in `ignore`", rows,
                      lists("contract", ignore=[notice]), [notice],
                      held=range(2, 2 + len(rows)))[2]
        says("left on one day", text, f"точно без „{notice}“", A.NOT_ALL_EARNED)
        if not text.startswith("доходът се получава точно"):
            fail(f"answers: left on one day: {text!r}")
    # As large as a benefit that the same row may be right by, both are said.
    text = judged("the same, and a benefit that is as large", [plain, row(
        1200.00, 1140.00, 1200.00, days=19, **{notice: 60.00, life: 60.00})], lists(
            "contract", ignore=[notice], whole=[life], in_=[life]), [notice, life], held=[3])
    says("two possibilities", text[3], f"без „{notice}“", "`payments`")
    text = judged("a payment, or another answer", [plain, row(
        1200.00, 1200.00, 1200.00, days=19, **{notice: 60.00, life: 60.00})], lists(
            "contract", ignore=[notice], whole=[life], beside=[life]), [notice, life], held=[3])
    says("a payment, or another answer", text[3], A.QUESTION, f"точно без „{life}“",
         f"Друга възможност: доходът се получава точно без „{notice}“", A.NOT_ALL_EARNED)
    says("its income", text["coverage"], "По описа доходът е 1260.00 на ред 3")
    # Where the columns are not the БРУТО, the benefit that the row is without is said as well.
    text = judged("a payment, or a benefit, in a БРУТО that does not close", [plain, row(
        1200.00, 1200.00, 1300.00, **{notice: 60.00, life: 60.00})], lists(
            ignore=[notice], whole=[life], beside=[life]), [notice, life], held=[3])[3]
    says("in a БРУТО that does not close", text, f"точно без „{notice}“",
         f"Декларираният е точно без „{life}“")
    # Accrued pay that is its БРУТО holds nothing else, by an answer in question neither.
    for base in ("accrued", "contract"):
        held = [3] + [4] * (base == "contract")
        text = judged(f"wrong by both answers, and an amount in `ignore`, {base}", [
            plain, row(1600.00, 1600.00, **gift), row(1700.00, 1640.00, **gift, **{notice: 60.00})],
            lists(base, ignore=[notice], whole=[life], beside=[life]), [notice, life],
            found=[(4, F1, None)] * (base == "accrued"), held=held)
        says("wrong by both", text[4], f"{A.DEPENDS}1700.00, ако „{life}“ е в `ignore`")

    # The mapping is right, and one person's insurance was treated in another way. That says
    # nothing of those who have only the pension.
    over_both = lists(over=[life, dpo], beside=[life, dpo])
    rest = [row(2360.00, new, **{dpo: 50.00}), row(1700.00, 1600.00, **{dpo: 50.00}),
            row(1800.00, 1850.00 - free, **{dpo: 50.00})]
    due = [(4, F1, round(2410.00 - free, 2)), (5, F1, round(1750.00 - free, 2))]
    for stated, held in ((1660.00, [3]), (1660.00 - free, [])):
        judged(f"{len(held)} row asks about one benefit, others have another", [plain, row(
            1600.00, stated, **gift), *rest], over_both, [life, dpo], found=due, held=held)
    # A row with both says it of both, and of each of them in the rows that have one.
    text = judged("a row with both asks, and others have one of them", [plain, row(
        1600.00, 1710.00, **gift, **{dpo: 50.00}), *rest, row(1900.00, 1500.00, **gift, **{
            dpo: 50.00})], over_both, [life, dpo],
        found=[(5, F1, None), (7, F1, None)], held=[3, 4], listed=[6])
    says("of both", text[3], f"„{life}“ и „{dpo}“ в `insured_whole`")
    says("of both", text[7], f"2010.00, ако „{life}“ и „{dpo}“ са в `insured_whole`")
    says("of one of them, at the cap", text[4], f"„{dpo}“ в `insured_whole`", silent=(life,))
    for r in (5, 6):
        says("of one of them", text[r], f"„{dpo}“ е в `insured_whole`",
             silent=(life, A.ONE_BY_ONE))
    # Of three in the mapping a row may have two.
    text = judged("two of the three", [plain, row(1600.00, 1710.00, **gift, **{dpo: 50.00})],
                  lists(over=[life, dpo, fund], beside=[life, dpo, fund]), [life, dpo, fund],
                  held=[3])[3]
    says("two of the three", text, f"„{life}“ и „{dpo}“ в `insured_whole`", silent=(fund,))

    # A benefit among the payments that owe nothing. That it is insured whole is the mistake made
    # with payments, and stays a finding; what nobody does with a payment is a question.
    over_it = "`insured_over_threshold` (осигурена само над необлагаемия праг)"
    for base, gross, part, answer in (
            ("accrued", 1660.00, 60 - free, f"{over_it} и `in_gross` (вътре в БРУТО)"),
            ("contract", 1660.00, 60 - free, f"{over_it} и `in_gross` (вътре в БРУТО)"),
            ("contract", 1600.00, 60 - free, f"{over_it} и `beside_gross` (извън БРУТО)"),
            ("contract", 1600.00, 60.00, "`insured_whole` (осигурена с цялата сума) и "
                                         "`beside_gross` (извън БРУТО)")):
        listed = lists(base, without=[life])
        days = 20 if gross == 1660.00 else 19
        pay = 1600.00 if base == "accrued" or days == 20 else 1684.21
        right = row(pay, 1600.00 + part, gross, days=days, **gift)
        label = f"{part:.2f} of a benefit from `without_contributions`, {base}, {gross:.2f}"
        text = judged(label, [plain, right], listed, [life], held=[3])[3]
        says(label, text, A.QUESTION, f"„{life}“ в {answer}", silent=("точен, ако доходът",))
        text = judged(f"{label}, and a wrong row", [plain, right, row(
            pay, 1500.00, gross, days=days, **gift)], listed, [life], found=[(4, F1, None)],
            held=[3])[4]
        says(label, text, f"{1600.00 + part:.2f}, ако „{life}“ е в {answer}")
    two = dict(gift, **{dpo: 50.00})
    text = judged("two of them share the threshold", [plain, row(
        1600.00, 1710.00 - free, 1710.00, **two)], lists(without=[life, dpo]), [life, dpo],
        held=[3])[3]
    says("two of them", text, f"„{life}“ и „{dpo}“ в {over_it}")
    for base, more in (("accrued", ""), ("contract", A.COUNTED_BESIDE)):
        pay, days = (1600.00, 20) if base == "accrued" else (1684.21, 19)
        text = judged(f"insured whole it is a finding, {base}", [plain, row(
            pay, 1660.00, 1660.00, days=days, **gift)], lists(base, without=[life]), [life],
            found=[(3, F1, 1600.00 if base == "accrued" else None)])[3]
        if not text.endswith(f"мястото ѝ е в `insured_whole`{more}"):
            fail(f"answers: insured whole, {base}: {text!r}")
    # A payment that is wrongly insured takes no due figure away, over the cap as under it.
    pays = lists(without=[notice, leaver])
    judged("notice pay insured, and declared over the cap", [plain, row(
        2350.00, 2500.00, 2500.00, **{notice: 150.00})], pays, [notice, leaver],
        found=[(3, B4, 2350.00)])
    text = judged("either of two payments of one size", [plain, row(1600.00, 1700.00, 1800.00, **{
        notice: 100.00, leaver: 100.00})], pays, [notice, leaver], found=[(3, F1, 1600.00)])[3]
    says("either of two", text, f"ако доходът включва „{notice}“ или „{leaver}“, а описът")
    # Of many answers that fit the cap three are named, and that there are others is said.
    for n in (3, 4):
        many = {f"Придобивка {'АБВГ'[i]}": 60.00 + i for i in range(n)}
        text = judged(f"{n} answers fit the cap", [plain, row(new - 50, new, **many)],
                      lists(ignore=many), list(many), found=[(3, F1, new - 50)])[3]
        says("many answers", text, "„Придобивка В“ в `insured_whole`",
             *[A.AND_OTHERS] * (n > 3), silent=("„Придобивка Г“", *[A.AND_OTHERS] * (n == 3)))
    # And where the cap has both explanations, both are said.
    text = judged("at the cap, a payment or an answer", [plain, row(2350.00, new, 2450.00, **{
        notice: 100.00, life: 60.00})], lists(without=[notice], ignore=[life]), [notice, life],
        found=[(3, F1, 2350.00)])[3]
    says("at the cap", text, f"„{life}“ в `insured_whole`", f"ако доходът включва „{notice}“")

    # What a row has to declare is never over the cap, and of two questions each is one answer.
    text = judged("over the cap by the mapping", [plain, row(new - 10, new - 10, **gift)],
                  said_whole, [life], held=[3])["coverage"]
    says("over the cap", text, f"По описа доходът е {new:.2f} на ред 3",
         silent=(f"{new + 50:.2f}",))
    text = judged("two questions for one row", [ask[0], row(1700.00, 1750.00, **{dpo: 50.00}), row(
        1800.00, 1500.00, **two)], lists(ignore=[life, dpo]), [life, dpo], found=[(4, F1, None)],
        held=[2, 3])[4]
    says("two questions", text, f"1860.00, ако {at_whole}; 1850.00, ако „{dpo}“", A.ONE_BY_ONE)

    # One mapping for all the sheets: what a row of one contradicts is in question on the others,
    # whichever comes first, and wherever the column stands there.
    one, two_, in_ignore = "01.2027 А", "01.2027 Б", lists(ignore=[life, "Бележка"])
    there = [plain, row(new - 55, new, **gift), row(
        1600.00, 1500.00, **gift, **{"Бележка": 77.00}), row(1600.00, 1600.00, **gift), row(
            1601.00, 1500.00, **{"Бележка": 77.00})]
    for first, second in ((one, two_), (two_, one)):
        sheets = {one: [plain, *ask], two_: there}
        text = judged(f"two sheets, {first} first", {k: sheets[k] for k in (first, second)},
                      in_ignore, {one: [life], two_: ["Бележка", life]},
                      found=[((two_, 4), F1, None), ((two_, 6), F1, 1601.00)],
                      held=[(one, 3), (one, 4), (one, 5), (two_, 3)], listed=[(two_, 5)])
        says("two sheets", text[two_, 4], f"{A.DEPENDS}1660.00, ако {at_whole}")
        says("no answer fits", text[two_, 6], silent=("попитай дружеството",))
    judged("two sheets, and nobody asks", {one: [plain], two_: there}, in_ignore,
           {one: [life], two_: ["Бележка", life]}, found=[
               ((two_, 3), F1, new - 55), ((two_, 4), F1, 1600.00), ((two_, 6), F1, 1601.00)])
    # Also to and from a sheet on which the full check has not run, and one without the column.
    stale = row(old, old, **gift)
    judged("a sheet with a column that nobody has named asks", {
        one: [plain, row(1600.00, 1500.00, **gift)], two_: [plain, stale], "01.2027 В": [plain]},
        said_whole, {one: [life], two_: [life, "Служебна"], "01.2027 В": []},
        found=[((one, 3), F1, None)], held=[(two_, 3)])
    judged("and is told of what another one shows", {
        one: [plain, row(1600.00, 1600.00, **gift)], two_: [plain, row(old + 30, old, **gift)]},
        said_whole, {one: [life], two_: [life, "Служебна"]}, found=[((two_, 3), B4, None)],
        held=[(one, 3)])


def _known_person(rng, name, contract, sign, night, aid, beside, income, stated, insured=False,
                  card_in=False, mistake="none", given=None, given_insured=0, given_in=0,
                  jobless=0, hidden=0, there=False):
    """The columns of one person with this true income. `given` are the other benefits, with the
    health premium, `given_insured` what of them is in the income and `given_in` what of them is
    in БРУТО, `jobless` a payment in БРУТО that owes the pension contributions alone, `hidden`
    money there that is in no column, or None for the leave a second time, and `there` says that
    nothing was taken off for absence."""
    leave_days = rng.choice((0, 1, 2, 3, 4, 20))
    absent = 0 if leave_days == 20 or there else rng.choice((0, 0, 1, 2))
    paid = {night: rng.choice((0, round(rng.uniform(20, 220), 2)))}
    klas = rng.choice((0, round(rng.uniform(20, 150), 2)))
    card = rng.choice((0, 30.00))
    # The work and the leave.
    by_days = round(income - paid[night] - klas - insured * card - given_insured, 2)
    salary = round(by_days * 20 / (20 - absent), 2)
    leave = round(salary * leave_days / 20, 2)
    paid[aid] = rng.choice((0, round(rng.uniform(50, 400), 2), leave))
    off = round(salary - by_days, 2)
    apart = round(off * rng.choice((0, 0, 0.4)), 2)
    shown = salary if contract else round(by_days - leave + off, 2)
    unused = rng.choice((0, 0, 0, leave_days, leave_days + 1, rng.randint(1, 9)))
    left = round(salary * unused / 20, 2)
    bruto = round(income + paid[aid] + jobless + (0 if beside else left)
                  + (card_in - insured) * card - given_insured + given_in
                  + (leave if hidden is None else hidden), 2)
    stated = round(stated + MISTAKES[mistake]({
        "Основна за отработеното": shown, "Клас сума": klas, "Платен отпуск": leave,
        COMP: left, CARD: card, "БРУТО": bruto, "income": income, **paid},
        night, aid, insured), 2)
    out = _y2027_row(name, bruto, stated, base=shown, card=card)
    out.update({"Основна за отработеното": shown,
                "Отраб. дни": 20 - leave_days - absent, "Дни платен отпуск": leave_days,
                "Платен отпуск": leave, "Клас сума": klas,
                CUT: sign * round(off - apart, 2), LATE: sign * apart,
                COST: round(stated * 0.19, 2), "Обезщетение чл. 224": left, **paid,
                **{h: round(stated * pct / 100, 2) for h, pct in FUND.items()},
                ADVANCE: sign * rng.choice((0, 100.00, 250.00, 500.00)),
                DAY_RATE: round(salary / 20, 2), JOBLESS: jobless, **(given or {})})
    return out


def _company(file, card_in, extra, drop=(), placed=True, gifts=None):
    """The mapping of the company that filled in this file."""
    contract, _, night, aid, beside = file
    card = [CARD] if CARD not in drop else []
    comp = [COMP] if COMP not in drop else []
    premium = [DZO] if DZO not in drop else []
    gifts = {k: list((gifts or {}).get(k, ())) for k in (
        "insured_whole", "insured_over_threshold", "in_gross", "beside_gross",
        "without_contributions")}
    asked = {night, aid, JOBLESS, *(h for names in gifts.values() for h in names)}
    return PF.Mapping({
        "ignore": [h for h in extra if h not in asked], "payments": {
            "base_salary": "contract" if contract else "accrued",
            "with_contributions": [night],
            "pension_only": [JOBLESS] * (JOBLESS in extra),
            **gifts, "without_contributions": [aid] + gifts["without_contributions"],
            "in_gross": comp * (placed and not beside) + card * card_in + gifts["in_gross"],
            "beside_gross": comp * (placed and beside) + card * (not card_in) + premium
            + gifts["beside_gross"]}})


def _judge_payments(tmpdir, where, rows, true, wrong_at, file, insured, card_in, extra, cap,
                    drop=(), also_right=None, premium=None, unsaid=(), for_a_person=(),
                    placed=True, gifts=None, **book):
    """Asks audit.py about a sheet whose company fills in `payments`, and about every row of it:
    no correct one is accused, no wrong one passes in silence, and a due figure is the right
    one. `true` is {row: income}, `also_right` {row: other figures that are not a mistake of
    F1's}, `premium` {row: (what the health premium adds to its income or would, what the other
    benefits are more by where it is left out and has used the threshold up)}, `unsaid` the rows
    with something that the mapping has left open, `for_a_person` the rows that nobody else may
    settle, `placed` whether the mapping says where чл. 224 pay stands, and `gifts` {list of
    `payments`: the other benefits in it}. Returns the outcomes, counted, and the rows that are
    for a person.
    """
    contract, out = file[0], Counter()
    findings, (cov,) = A.check(
        _y2027_book(os.path.join(tmpdir, "known.xlsx"), rows, add=extra, drop=drop, **book),
        _company(file, card_in, extra, drop, placed, gifts), "62", "3", 0.4)
    if not cov["composition_ran"]:
        fail(f"{where}: {cov['composition_gate_reason']}")
        return out, set()
    open_practice = "".join(f["text"] for f in findings
                            if f["id"] == A.F10_PRACTICE_NOT_ESTABLISHABLE)
    named = {r for held in cov["by_hand"].values() for r in held} | {
        r for key in A.STALE_CAP_BY_HAND for r in cov[key]}
    # Whether the file insures its premiums shows from the rows where the two differ. Where the
    # right ones among them are three and two thirds, it is known, and excuses no row.
    premium = premium or {}
    tell = [r for r, (adds, used) in premium.items() if adds - used > A.TOL and r not in named
            and abs(rows[r - 2]["Осигурителен доход"] - cap) > 0.01]
    right = [r for r in tell if r not in wrong_at]
    known = len(right) >= 3 and 3 * len(right) >= 2 * len(tell)
    for r, income in true.items():
        found = [f for f in findings if f["row"] == r and f["id"] not in (
            A.I1_VERTICAL, A.B1_BELOW_MIN_WAGE, A.B5_INSURABLE_BELOW_MIN_WAGE)]
        row = rows[r - 2]
        declared, held = row["Осигурителен доход"], A._figure(row[CARD])
        line = (f"{where}, row {r} of {'contract' if contract else 'accrued'} salary, card "
                f"{'in' if card_in else 'beside'}{' and insured' if insured else ''}")
        if found and r not in wrong_at:
            fail(f"{line}: a correct row is accused - {found[0]['text']}")
        due = [f["due"] for f in found if f["due"] is not None]
        if r in wrong_at and due and abs(due[0] - min(income, cap)) > 0.02:
            fail(f"{line}: due is said to be {due[0]:.2f}, and is {income:.2f}")
        # Of an unknown practice, only the card or the premium itself is not to be judged.
        # A known one that is left out may still have used the threshold up, beside the card too.
        adds, used = premium.get(r, (0, 0))
        parts = [x - income for x in (also_right or {}).get(r, ())] if known else [
            adds, -adds, used, -used, adds - used, used - adds]
        may_be = {a * b + c for a in (0, 1, -1) for b in (
            held if A._NAMES["in_kind"] in open_practice else 0,)
            for c in (0, *parts)} - {0}
        benefits_open = any(abs(declared - income - x) < 0.02 for x in may_be) or bool(
            may_be) and abs(declared - cap) < 0.01 and income + max(may_be) >= cap - A.TOL
        excused = benefits_open or any(
            abs(declared - x) <= A.TOL + 0.001 for x in (also_right or {}).get(r, ()))
        if r in for_a_person and r not in named:
            fail(f"{line}: {declared:.2f} declared for {income:.2f}, and no person is asked")
        if r in wrong_at and not found and r not in named and not excused:
            fail(f"{line}: {declared:.2f} declared for {income:.2f}, neither found nor named")
        out[f"{'wrong' if r in wrong_at else 'right'}, "
            f"{'contract' if contract else 'accrued'}"
            f"{', not all said' if r in unsaid or r in for_a_person or not placed else ''}: "
            + ("a finding with the due figure" if due else "a finding" if found else
               "named" if r in named else "not asked" if excused and r in wrong_at
               else "silent")] += 1
    return out, named


def run_known_income(tmpdir, cases=200):
    """January sheets with one person declared at exactly December's cap, whose true income
    is drawn first and the columns written from it: a contract or an accrued salary, leave for
    some days or for the whole month, a deduction for absence with either sign in one column or
    two, night pay, a payment that owes nothing under several names, an ADVANCE taken off the
    net and the two parts of the pension-FUND contribution, each unread or ignored by the
    mapping, and чл. 224 pay for some, in БРУТО or beside it, often for as many days as the
    leave taken. The payment that owes nothing is often as large as the leave pay too, the night
    pay is named after its DAY_RATE or its days in some files, and some show one day's pay in a
    column of its own. The hand-built rows above hold one or two of these at a time, and it was
    other combinations of them that accused a correct row or passed over a wrong one.

    F1 on the other rows is not asked about: pay in a column the mapping ignores, and a
    contract salary for part of a month, are what the composition pass cannot see.

    Every sheet is then written again for a company that fills in `payments`, with one row more,
    well under the caps, declared wrong in one of the ways of `MISTAKES`. The card is in БРУТО
    in some of these files and beside it in others, and insured in some. Now every row is asked
    about: no correct one is accused, no wrong one passes in silence, and a due figure is the
    right one. A person is left next to none of the correct rows of a contract salary; in the
    other files the deduction for absence is in `ignore`, and those rows stay with one.
    """
    old = A.R.for_period(A.SKILL_DIR, "max_insurable", 2026, 12)
    new = A.R.for_period(A.SKILL_DIR, "max_insurable", 2027, 1)
    said, listed, wrong_rows, whole, two_ways = Counter(), Counter(), 0, 0, 0
    for seed in range(cases):
        rng = random.Random(f"known income {seed}")
        contract, sign, wrong = rng.random() < 0.5, rng.choice((1, -1)), rng.random() < 0.5
        night = rng.choice(("Нощен труд", "Нощен труд 25%", "Труд в почивни дни"))
        aid = rng.choice(
            ("Обезщетение чл. 222", "Обезщетение без осиг. вноски", "Еднократна помощ"))
        income = round(old + rng.choice((rng.uniform(3, 95), rng.uniform(100, 900))), 2) \
            if wrong else old
        file = (contract, sign, night, aid, rng.random() < 0.25)
        with_rate = rng.random() < 0.3
        start = rng.getstate()
        rows = [_known_person(rng, f"Лице {n}", *file, pay, pay) for n, pay in enumerate(
            round(rng.uniform(900, 2200), 2) for _ in range(rng.choice((1, 2, 4))))]
        rows.append(_known_person(rng, "Лице X", *file, income, old))
        rng.shuffle(rows)
        at = 2 + [r["Име"] for r in rows].index("Лице X")
        x, extra = rows[at - 2], (night, aid, CUT, LATE, COST, ADVANCE, *FUND) + (
            (DAY_RATE,) if with_rate else ())
        mapped = rng.random() < 0.5
        path = _y2027_book(os.path.join(tmpdir, "known.xlsx"), rows, add=extra)
        findings, coverage = A.check(
            path, PF.Mapping({"ignore": list(extra)} if mapped else {}), "62", "3", 0.4)
        about = [f for f in findings if f["id"] == A.B4_ABOVE_MAX_INSURABLE or (
            f["id"] == A.F1_INSURABLE_UNEXPLAINED and f["row"] == at)]
        cov = coverage[0]
        named = any(at in cov[key] for key in A.STALE_CAP_BY_HAND if key != "stale_cap_fits")
        where = f"2027 known income, case {seed}: {income:.2f} declared as {old:.2f}"
        if [f for f in about if f["row"] != at or not wrong]:
            fail(f"{where}: a correct row is accused - {about[0]['text']}")
        due = [f["due"] for f in about if f["due"] is not None]
        if wrong and due and abs(due[0] - min(income, new)) > 0.02:
            fail(f"{where}: due is said to be {due[0]:.2f}")
        if wrong and not about and not named:
            fail(f"{where}: neither found nor named")
        # Naming every row would pass all of the above. One whose recognised pay is its БРУТО
        # to the cent has nothing to be asked about: it is reported or it is right - unless
        # БРУТО is the declared income and the amounts named with it, to the cent as well.
        for way in cov["stale_cap_either"].get(at, (0, ()))[1]:
            two_ways += 1
            left = x["Обезщетение чл. 224"]
            if min(abs(x["БРУТО"] - old - sum(x[h] for h in way) - v) for v in (0, left)) > 0.02:
                fail(f"{where}: БРУТО is said to close with {way}, and does not")
        closes = abs(x["БРУТО"] - x["Основна за отработеното"] - x["Клас сума"]
                     - x["Платен отпуск"] - x["Обезщетение чл. 224"]) < 0.005
        if closes and at not in cov["stale_cap_either"] and (named or wrong and not about):
            fail(f"{where}: its pay is its БРУТО and it is {'named' if named else 'passed over'}")
        whole += closes
        wrong_rows += wrong
        said["a finding with the due figure" if due else "a finding" if about else
             "named" if named else "silent"] += 1

        # The same people - drawn again from the same state - in a file that says where the
        # card stands, and one person more.
        rng.setstate(start)
        more = random.Random(f"benefits {seed}")
        insured, card_in = more.random() < 0.5, more.random() < 0.5
        mistake = more.choice(list(MISTAKES))
        benefit = dict(insured=insured, card_in=card_in)
        rows = [_known_person(rng, f"Лице {n}", *file, pay, pay, **benefit) for n, pay in enumerate(
            round(rng.uniform(900, 2200), 2) for _ in range(rng.choice((1, 2, 4))))]
        rows.append(_known_person(rng, "Лице X", *file, income, old, **benefit))
        lower = round(more.uniform(900, 2200), 2)
        rows.append(_known_person(more, "Лице Y", *file, lower, lower, **benefit, mistake=mistake))
        rng.shuffle(rows)
        names = [r["Име"] for r in rows]
        at, other = 2 + names.index("Лице X"), 2 + names.index("Лице Y")
        y = rows[other - 2]
        true = {n: r["Осигурителен доход"] for n, r in enumerate(rows, start=2)}
        true.update({at: income, other: lower})
        wrong_at = {at} if wrong else set()
        if abs(y["Осигурителен доход"] - lower) > 0.01:
            wrong_at.add(other)
        listed.update(_judge_payments(
            tmpdir, f"2027 known income, case {seed}, mistake {mistake}", rows, true, wrong_at,
            file, insured, card_in, extra, new)[0])
    asked = listed["right, contract: named"]
    if asked > cases / 20:
        fail(f"2027 known income: {asked} correct rows of a contract salary left to a person")
    if whole < cases / 25 or not two_ways:
        fail(f"2027 known income: only {whole} rows whose pay is their БРУТО, {two_ways} that "
             f"close two ways - {dict(said)}")
    print(f"ok   2027: {cases} sheets with a known income, {wrong_rows} wrong, {whole} whose "
          f"pay is their БРУТО -> {dict(said)}, with the payments listed "
          f"{dict(sorted(listed.items()))}")


def run_payments_known(tmpdir, cases=200):
    """Sheets of a company that fills in `payments`, in 2026 and in 2027, with the true income
    drawn first as in run_known_income(), and with what that one does not draw: somebody who did
    not work a day - ill, in maternity or on unpaid leave - a figure declared at the cap in force
    for less, or at the other cap of the year, amounts written as text, zeros left blank, a net
    before deductions that is there only for some, up to three benefits under various names, each
    insured whole, over the tax-free threshold or not at all, in БРУТО or beside it or not placed,
    a health premium that shares the threshold with them, columns in `ignore` that are no
    benefit, чл. 222, ал. 1 pay, чл. 224 pay that the mapping does not place, a БРУТО that holds
    the leave twice or money in no column, columns that the file does not have, one mistake made
    with several people, and software that applies no cap.
    """
    free = A.R.load_flat(A.SKILL_DIR)["social_expense_threshold_eur"]
    caps = {year: [A.R.for_period(A.SKILL_DIR, "max_insurable", *period) for period in periods]
            for year, periods in ((2026, ((2026, 6), (2026, 9))), (2027, ((2026, 12), (2027, 1))))}
    seen, kinds = Counter(), Counter()
    for seed in range(cases):
        rng = random.Random(f"payments known {seed}")
        year = rng.choice((2026, 2027))
        last, cap = caps[year]
        night = rng.choice(("Нощен труд", "Нощен труд 25%", "Труд в почивни дни"))
        aid = rng.choice(
            ("Обезщетение чл. 220", "Обезщетение без осиг. вноски", "Еднократна помощ"))
        file = (rng.random() < 0.6, rng.choice((1, -1)), night, aid, rng.random() < 0.25)
        contract, benefit = file[0], dict(insured=rng.random() < 0.5, card_in=rng.random() < 0.5)
        mistake = rng.choice(list(MISTAKES) + ["a benefit"] * 4 + ["the premium"] * 3)
        how = {h: (rng.choice(("whole", "over", "out")), rng.choice(("in", "beside", "beside", "")))
               for h in rng.sample(GIFTS, rng.choice((0, 0, 1, 1, 2, 3)))}
        # One that is not insured has no place in the mapping: in БРУТО it is a payment that owes
        # nothing, and beside it it is in `ignore`.
        how = {h: (kind, place or "beside") if kind == "out" else (kind, place)
               for h, (kind, place) in how.items()}
        premiums, premium_in, first = rng.random() < 0.5, rng.random() < 0.5, rng.random() < 0.5
        # A card or a premium treated against the others is a mistake of one row: repeated, it is
        # what the file does.
        repeated = rng.random() < 0.4 and mistake not in (
            "the premium", "the card, against the others", "БРУТО", *["the columns"] * premiums)
        # And so is a benefit of 30.00, which is what a card is.
        sizes = (20.00, 60.00) if repeated and mistake == "a benefit" else (20.00, 30.00, 60.00)
        alike = rng.random() < 0.3      # one amount of a benefit for everybody, as in most files
        amount_of = {h: rng.choice(sizes) for h in how}
        no_cap = rng.random() < 0.2
        notes = rng.sample(sorted(NOTES), rng.choice((0, 1, 2)))
        with_jobless, placed = rng.random() < 0.3, rng.random() < 0.8
        way = rng.randrange(4)

        def benefits(work=True):
            """({header: amount}, what is insured of them, what the premium adds or would, what
            the others are more by if it is left out and has used the threshold up, what of them
            is in БРУТО), in this file's ways."""
            given = {h: rng.choice((0, amount_of[h])) if alike else rng.choice(
                (0, *sizes, round(rng.uniform(5, 120), 2))) for h in how}
            given[DZO] = rng.choice((0, 20.00, 50.00)) if premiums and work else 0
            adds, used = with_premium(given)
            return (given, insured_of(given, how), adds, used,
                    sum(v for h, v in given.items() if how.get(h, "--")[1] == "in"))

        def with_premium(given, how=how):
            shared = sum(v for h, v in given.items() if how.get(h, "-")[0] == "over")
            return (round(max(0, shared + given[DZO] - free) - max(0, shared - free), 2),
                    round(max(0, shared - max(0, free - given[DZO])) - max(0, shared - free), 2))

        def insured_of(given, how):
            """What of the benefits is in the income, if they are insured as `how` says."""
            whole = sum(v for h, v in given.items() if how.get(h, "-")[0] == "whole")
            shared = sum(v for h, v in given.items() if how.get(h, "-")[0] == "over")
            adds, used = with_premium(given, how)
            return round(whole + max(0, shared - free) + (
                adds if premium_in else used if first else 0), 2)

        def one(name, income, stated=None, wrong_by_benefit=False, wrong_by_premium=False,
                **more):
            """One person, and what is to be known of the row."""
            given, part, adds, used, in_ = benefits()
            stated = income if stated is None else stated
            if wrong_by_premium:
                stated = round(stated - adds if premium_in else stated + adds - used * first, 2)
            if wrong_by_benefit:        # left out, whole, one that is not insured, each its own
                over = [v for h, v in given.items() if how.get(h, "-")[0] == "over"]
                stated = round(stated + (
                    premium_in * max(0, given[DZO] - free) - part,
                    sum(over) - max(0, sum(over) - free),
                    sum(v for h, v in given.items() if how.get(h, "-")[0] == "out"),
                    sum(max(0, v - free) for v in over) - max(0, sum(over) - free))[way], 2)
            row = _known_person(rng, name, *file, income, stated, **benefit, given=given,
                                given_insured=part, given_in=in_, **more)
            row.update({h: rng.choice((0, NOTES[h])) for h in notes})
            read = sum(row[h] for h in (night, "Основна за отработеното", "Клас сума",
                                        "Платен отпуск"))
            apart = in_ + row[aid] + benefit["card_in"] * row[CARD] + (
                0 if file[4] else row[COMP])
            return row, income, dict(
                premium=(adds, used), given=given,
                over_columns=round(row["БРУТО"] - apart - read, 2),
                unplaced=any(v and how[h][1] == "" for h, v in given.items() if h in how))

        people = [one(f"Лице {n}", round(rng.uniform(900, 2000), 2))
                  for n in range(rng.choice((2, 4, 6)))]
        fault = (dict(wrong_by_benefit=True) if mistake == "a benefit" else
                 dict(wrong_by_premium=True) if mistake == "the premium" else
                 dict(mistake=mistake))
        people += [one(f"Лице Y{n}", round(rng.uniform(900, 2000), 2), **fault)
                   for n in range(rng.choice((2, 3, 5)) if repeated else 1)]
        # Software that applies no cap declares all that was earned.
        people += [one(f"Лице W{n}", round(rng.uniform(cap + 3, cap + 1500), 2), **(
            fault if repeated and "mistake" not in fault else {}))
            for n in range(rng.choice((2, 3, 4)) if no_cap else 0)]
        people.append(one("Лице X", round(last + rng.uniform(3, 900), 2), last))
        people.append(one("Лице C", round(rng.choice((
            rng.uniform(900, cap), rng.uniform(cap - 70, cap), rng.uniform(cap, cap + 70),
            rng.uniform(cap, cap + 500))), 2), cap))
        # A БРУТО that is wrong itself, and the cap declared for less, or one under it. In a file
        # of accrued pay without a deduction for absence, which is in no column that the mapping
        # reads: as large as the leave that is there twice, the two mistakes are none.
        low, at = round(rng.uniform(1300, cap - 100), 2), rng.choice((cap, cap, cap - 1))
        hidden = rng.choice((None, round(rng.uniform(300, 1200), 2)))
        people.append(one("Лице H", low, at, there=not contract, hidden=hidden))
        if with_jobless:
            low, pay = round(rng.uniform(900, 2000), 2), round(rng.uniform(900, 2500), 2)
            people.append(one("Лице P", low, rng.choice((low, min(round(low + pay, 2), cap))),
                              jobless=pay))
        # Nobody at work: the income is what the employer pays for the first days of the illness.
        kind = rng.choice(("ill", "maternity", "unpaid"))
        salary = round(rng.uniform(900, 2200), 2)
        sick = round(rng.uniform(40, 200), 2) if kind == "ill" else 0
        card, aid_paid = rng.choice((0, 30.00)), rng.choice((0, 0, 250.00))
        given, part, _, _, in_ = benefits(work=False)
        shown = salary if contract else 0
        gone = _y2027_row("Лице Z", round(sick + aid_paid + benefit["card_in"] * card + in_, 2),
                          round(rng.choice((sick, sick, 0, salary, salary + sick, sick + part)), 2),
                          card=card)
        gone.update({"Отраб. дни": 0, "Основна за отработеното": shown,
                     "Болнични (работодател)": sick, night: 0, aid: aid_paid,
                     "Дни болничен": 20 if kind == "ill" else 0,
                     "Дни майчинство": 20 if kind == "maternity" else 0, JOBLESS: 0, **given,
                     **dict.fromkeys(notes, 0)})
        people.append((gone, sick, dict(
            premium=(0, 0), given=given, over_columns=0,
            unplaced=any(v and how[h][1] == "" for h, v in given.items() if h in how))))
        rng.shuffle(people)
        rows = [row for row, _, _ in people]
        true = {r: income for r, (_, income, _) in enumerate(people, start=2)}
        about = {r: known for r, (_, _, known) in enumerate(people, start=2)}
        wrong_at = {r for r, income in true.items() if abs(
            rows[r - 2]["Осигурителен доход"] - min(income, cap)) > A.TOL + 0.001}
        # A benefit makes no income by itself (чл. 6, ал. 2 КСО), and a file that insures the card
        # all the same is asked about its practice, not about this row.
        away = 2 + rows.index(gone)
        also_right = {away: (sick + card,)}
        # Money in no column on a contract salary that was not all earned: as long as БРУТО stays
        # under the columns it reads as pay, and then that, or a cap that it reaches, is right.
        for r, row in enumerate(rows, start=2):
            if row["Име"] == "Лице H" and contract and about[r]["over_columns"] <= A.TOL:
                more = row["Платен отпуск"] if hidden is None else hidden
                also_right[r] = (cap, round(true[r] + more, 2))
            # A premium that is left out may have used the threshold up or not, whatever this
            # file does.
            used = about[r]["premium"][1]
            if not premium_in and used:
                other = round(true[r] + (-used if first else used), 2)
                also_right[r] = also_right.get(r, ()) + (min(other, cap),)
        money = (night, aid, CARD, COMP, "Платен отпуск", "Клас сума", "Болнични (работодател)",
                 "Основна за отработеното", *how, *([DZO] * premiums))
        as_text, blank, bare = rng.random() < 0.5, rng.random() < 0.5, rng.random() < 0.5
        for row in rows:
            if bare and rng.random() < 0.5:
                row["НЕТО преди удръжки"] = None
            for h in money + ("ДДФЛ",):
                if blank and not row.get(h):
                    row[h] = None
                elif as_text and h != "ДДФЛ" and row[h] and rng.random() < 0.3:
                    row[h] = f"{row[h]:,.2f}".replace(",", " ").replace(".", ",")
        drop = [h for h in (CARD, COMP, DZO, "Бонус", "Клас сума", "Болнични (работодател)")
                if rng.random() < 0.7 and not any(row.get(h) for row in rows)]
        extra = (night, aid, CUT, LATE, COST, ADVANCE, *FUND, *how, *notes) + (
            JOBLESS,) * with_jobless
        gifts = {"insured_whole": [h for h, (k, _) in how.items() if k == "whole"],
                 "insured_over_threshold": [h for h, (k, _) in how.items() if k == "over"],
                 "without_contributions": [h for h, said in how.items() if said == ("out", "in")],
                 **{f"{side}_gross": [h for h, (k, place) in how.items()
                                      if place == side and k != "out"]
                    for side in ("in", "beside")}}
        where = f"{year} payments known, case {seed}, mistake {mistake}, {kind}, {how}"
        book = dict(title="09.2026" if year == 2026 else "01.2027")
        got, named = _judge_payments(
            tmpdir, where, rows, true, wrong_at, file, **benefit, extra=extra, cap=cap, drop=drop,
            also_right=also_right, **book, placed=placed, gifts=gifts,
            premium={r: k["premium"] for r, k in about.items()},
            unsaid=[r for r, k in about.items() if k["unplaced"]],
            for_a_person=[r for r, row in enumerate(rows, start=2) if row.get(JOBLESS)])
        if how:
            # The same file, and one answer that is wrong: the benefit is in another list. That
            # accuses no row that is right, asks about each that shows it, and says which rows
            # are right by it. The people may be on two sheets, the mapping is one for both.
            h, (true_kind, place) = rng.choice(sorted(how.items()))
            kind_said = "out" if place == "in" and true_kind != "out" and rng.random() < 0.5 else \
                rng.choice([k for k in ("whole", "over", "out") if k != true_kind])
            other = {**how, h: (kind_said, place or "beside" if kind_said == "out" else place)}
            wrong_gifts = {k: [x for x in names if x != h] for k, names in gifts.items()}
            if kind_said != "out":
                wrong_gifts[LISTS[kind_said]].append(h)
                if place:
                    wrong_gifts[f"{place}_gross"].append(h)
            elif place == "in":
                wrong_gifts["without_contributions"].append(h)
            half = len(rows) // 2 if rng.random() < 0.4 else len(rows)
            there = {(f"{book['title']} {'АБ'[n >= half]}", 2 + n - half * (n >= half)): r
                     for n, r in enumerate(true)}
            findings, coverage = A.check(_y2027_sheets(os.path.join(tmpdir, "known.xlsx"), {
                title: [rows[there[t, n] - 2] for t, n in there if t == title]
                for title in dict.fromkeys(t for t, _ in there)}, dict.fromkeys(
                    [t for t, _ in there], extra), drop),
                _company(file, benefit["card_in"], extra, drop, placed, wrong_gifts),
                "62", "3", 0.4)
            has = [r for r, k in about.items() if k["given"][h] and r != away and abs(
                insured_of(k["given"], how) - insured_of(k["given"], other)) > 2 * A.TOL]
            found = {there[f["sheet"], f["row"]]: f for f in findings if f["row"] and f[
                "id"] not in (A.I1_VERTICAL, A.B1_BELOW_MIN_WAGE, A.B5_INSURABLE_BELOW_MIN_WAGE)}
            held = {there[c["sheet"], r]: why for c in coverage
                    for why, rows_ in c["by_hand"].items() for r in rows_}
            rests = {there[c["sheet"], r] for c in coverage
                     for rows_ in c["by_open_answer"].values() for r in rows_}
            # Said to owe nothing, and insured whole: that is what a payment wrongly insured looks
            # like, and such a row is a finding that says both.
            as_payment = (kind_said, place, true_kind) == ("out", "in", "whole")

            def names_it(text):
                """Whether the right answer is named, and not as one of two that are both wrong; or
                that there are more than the three named."""
                hints = re.findall(f"„{re.escape(h)}“ в ([^„]*)", text)
                also = r"(?! и `)" if (kind_said, place) != ("out", "in") else ""
                return A.AND_OTHERS in text or (
                    f"точно без „{h}“" in text if true_kind == "out" else any(re.search(
                        rf"`{LISTS[true_kind]}` \([^)]*\){also}", hint) for hint in hints))
            says = any(why.startswith(A.QUESTION) and names_it(why) for why in held.values())
            for r in has:
                declared, what = rows[r - 2]["Осигурителен доход"], None
                # What the file does with a card or a premium is learned from the other rows,
                # and a wrong answer may teach it wrongly.
                unsure = about[r]["given"][DZO] or A._figure(rows[r - 2][CARD])
                if r in found and r not in wrong_at and as_payment:
                    # Where the right answer leaves it to a person too, without a due figure, as
                    # below.
                    seen["a wrong answer: a benefit accused as a payment"] += 1
                    if not unsure and not (r in named and found[r]["due"] is None) and (
                            f"„{h}“" not in found[r]["text"].partition("ако доходът включва")[2]):
                        what = f"is accused, and not told of the answer - {found[r]['text']}"
                elif r in found and r not in wrong_at and abs(declared - cap) <= A.TOL and not says:
                    # Any amount that is large enough ends at the cap, so one row there asks
                    # nothing: it is a finding, which says what else would be right.
                    seen["a wrong answer: a correct row at the cap accused"] += 1
                    if not names_it(found[r]["text"]):
                        what = f"is accused, and not told of the answer - {found[r]['text']}"
                elif r in found and r not in wrong_at:
                    # By the right answer such a row is a person's for an amount in `ignore`:
                    # two things at once, and where no other row asks about the answer nothing
                    # shows the second. Then the finding has no due figure.
                    seen["a wrong answer: a correct row accused"] += 1
                    if r not in named or found[r]["due"] is not None:
                        what = f"is accused - {found[r]['text']}"
                elif r in found or r in held or declared > min(cap, last) - 0.01:
                    continue
                elif r not in wrong_at and r not in named and not unsure:
                    # One of `named` may have a deduction for absence as large as the benefit.
                    what = "is right, and nobody is asked about it"
                elif says and r not in rests and not unsure:
                    what = "is right by that answer, and the report does not say so"
                if what:
                    fail(f"{where}: „{h}“ is said to be {kind_said}, and row {r} {what}")
            asks = any(why.startswith(A.QUESTION) for why in held.values())
            seen[f"a wrong answer: {'' if asks else 'not '}questioned"] += 1
            kinds.update({"two sheets": len(coverage) > 1, "a benefit said to owe nothing": (
                kind_said, place) == ("out", "in")})
        seen.update(got)
        kinds.update({kind: 1, "text": as_text, "blank": blank, "dropped": bool(drop),
                      "no subtotal": bare, "чл. 222, ал. 1": with_jobless, "not placed": not placed,
                      "a premium": premiums, "a note": bool(notes), "repeated": repeated,
                      "no cap applied": no_cap, "two benefits": len(how) > 1, "alike": alike,
                      "the premium, by one": premiums and mistake == "the premium",
                      **{f"insured: {k}": 1 for k, _ in how.values()},
                      **{f"stands: {place or 'not said'}": 1 for _, place in how.values()}})
    right = sum(v for k, v in seen.items() if k.startswith("right, contract:"))
    if seen["right, contract: named"] > right / 25:
        fail(f"payments known: {seen['right, contract: named']} of {right} correct rows of a "
             f"contract salary left to a person")
    if seen["a wrong answer: a correct row accused"] > cases / 25:
        fail(f"payments known: {seen['a wrong answer: a correct row accused']} correct rows "
             f"accused for a wrong answer")
    if min(kinds.values()) < cases / 30 or len(kinds) != 24:
        fail(f"payments known: the draw has gone one-sided - {dict(kinds)}")
    print(f"ok   {cases} sheets of both years with the payments listed -> "
          f"{dict(sorted(seen.items()))}")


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
    # A check that never ends says nothing. All of this takes under a minute.
    faulthandler.dump_traceback_later(600, exit=True)
    with tempfile.TemporaryDirectory() as tmp:
        run_hand_built(tmp)
        run_2027(tmp)
        run_payments(tmp)
        run_answers_in_question(tmp)
        run_known_income(tmp)
        run_payments_known(tmp)
    faulthandler.cancel_dump_traceback_later()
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
