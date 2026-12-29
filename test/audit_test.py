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
import sys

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
                        + c["composition_rows_skipped_no_value"])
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
# the 06.2026 fixture above cannot show it. The rates are read, never typed: the shapes
# are built from what scripts/rates.py returns for the two periods.
def _y2027_row(name, gross, insurable, voucher_tax=0.0, tax_before_net=False,
               child_relief=0.0, card=0.0):
    """One person working the whole month on a plain salary, every figure following.

    `card` is a benefit in kind shown beside the pay and never part of БРУТО; whether it
    is inside `insurable` is the caller's to decide."""
    personal = round(insurable * 0.1378, 2)
    base = round(max(0.0, gross - personal - child_relief), 2)
    tax = round(base * 0.10, 2)
    net_pre = round(gross - personal - tax - (voucher_tax if tax_before_net else 0), 2)
    net = round(net_pre - (0 if tax_before_net else voucher_tax), 2)
    row = dict(zip(HEADERS, [name, 20, gross, gross, insurable, base, tax, personal,
                             net_pre, net] + [0] * (len(HEADERS) - 10)))
    return dict(row, **{"Данък ваучери": voucher_tax, "Облекчение за деца": child_relief,
                        "Карта (за сметка на работодателя)": card})


def _y2027_book(path, rows, title="01.2027"):
    headers = HEADERS + ["Данък ваучери", "Облекчение за деца"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title
    for c, h in enumerate(headers, start=1):
        ws.cell(1, c, h)
        for i, row in enumerate(rows, start=2):
            ws.cell(i, c, row[h])
    wb.save(path)
    return path


def run_2027(tmpdir):
    old = A.R.for_period(A.SKILL_DIR, "max_insurable", 2026, 12)
    new = A.R.for_period(A.SKILL_DIR, "max_insurable", 2027, 1)
    old_wage = A.R.for_period(A.SKILL_DIR, "min_wage_month", 2026, 12)
    new_wage = A.R.for_period(A.SKILL_DIR, "min_wage_month", 2027, 1)
    plain = _y2027_row("Лице 1", 1500.00, 1500.00)
    cases = [
        ("a clean January", [plain, _y2027_row("Лице 2", new + 600, new)], {}),
        # December's file copied forward: accruals over the old cap, declared at it.
        ("December's cap carried over", [plain, _y2027_row("Лице 2", new + 600, old)],
         {A.B4_ABOVE_MAX_INSURABLE: (old, new)}),
        # Between the two caps the due figure is the accruals, not the new cap.
        ("the old cap, accruals between the two",
         [plain, _y2027_row("Лице 2", old + 50, old)],
         {A.B4_ABOVE_MAX_INSURABLE: (old, old + 50)}),
        # Past the old cap only once the card is counted, in a file whose other rows
        # count it: the old cap explains the figure, so it is not "unexplained".
        ("the old cap, exceeded only with the card in",
         [_y2027_row(f"Лице {i}", 1500.00 + i, 1550.00 + i, card=50.00)
          for i in (1, 2, 3)] + [_y2027_row("Лице 4", old - 20, old, card=50.00)],
         {A.B4_ABOVE_MAX_INSURABLE: (old, old + 30)}),
        # The same row where no other row shows a practice: silent on the cap, and the
        # existing "cannot be established" note says why.
        ("the same row with no practice to read",
         [plain, _y2027_row("Лице 2", old - 20, old, card=50.00)],
         {A.F10_PRACTICE_NOT_ESTABLISHABLE: (None, None)}),
        # Over the old cap on pay alone, no practice for the card: the finding stands,
        # the due figure is only a floor and is not stated as one.
        ("the old cap with the card's practice unknown",
         [plain, _y2027_row("Лице 2", old + 50, old, card=20.00)],
         {A.B4_ABOVE_MAX_INSURABLE: (old, None),
          A.F10_PRACTICE_NOT_ESTABLISHABLE: (None, None)}),
        # The same figure as a salary somebody simply earns - not a stale cap.
        ("a salary equal to the old cap", [plain, _y2027_row("Лице 2", old, old)], {}),
        # Last year's minimum wage: both floors, and nothing about a cap.
        ("December's minimum wage carried over",
         [plain, _y2027_row("Лице 2", old_wage, old_wage)],
         {A.B1_BELOW_MIN_WAGE: (old_wage, new_wage),
          A.B5_INSURABLE_BELOW_MIN_WAGE: (old_wage, new_wage)}),
        ("voucher tax withheld after the subtotal",
         [plain, _y2027_row("Лице 2", 1600.00, 1600.00, voucher_tax=3.34)], {}),
        ("voucher tax withheld before the subtotal",
         [plain, _y2027_row("Лице 2", 1600.00, 1600.00, voucher_tax=3.34,
                            tax_before_net=True)], {}),
        ("child relief in the monthly base",
         [plain, _y2027_row("Лице 2", 1600.00, 1600.00, child_relief=100.00)], {}),
    ]
    # Shown in its own column and never withheld: the net is short of nothing on paper
    # and the chain does not close.
    unwithheld = _y2027_row("Лице 2", 1600.00, 1600.00)
    unwithheld["Данък ваучери"] = 3.34
    net = unwithheld["НЕТО за изплащане"]
    cases.append(("voucher tax shown but not withheld", [plain, unwithheld],
                  {A.I1_VERTICAL: (net, round(net - 3.34, 2))}))
    # Withheld twice - before the subtotal and again after it.
    twice = _y2027_row("Лице 2", 1600.00, 1600.00, voucher_tax=3.34, tax_before_net=True)
    net = twice["НЕТО за изплащане"]
    twice["НЕТО за изплащане"] = round(net - 3.34, 2)
    cases.append(("voucher tax withheld twice", [plain, twice],
                  {A.I1_VERTICAL: (round(net - 3.34, 2), net)}))
    for label, rows, expected in cases:
        path = _y2027_book(os.path.join(tmpdir, "y2027.xlsx"), rows)
        findings, coverage = A.check(path, kid="62", group="3", tzpb=0.4)
        got = {f["id"]: (f["stated"], f["due"]) for f in findings}
        want = {i: tuple(v if v is None else round(v, 2) for v in pair)
                for i, pair in expected.items()}
        if len(findings) != len(got) or got != want:
            fail(f"2027, {label}: expected {want or 'nothing'}, got "
                 f"{[(f['id'], f['stated'], f['due']) for f in findings] or 'nothing'}")
            continue
        if not coverage[0]["composition_ran"]:
            fail(f"2027, {label}: the composition pass did not run - "
                 f"{coverage[0]['composition_gate_reason']}")
            continue
        # The act cited is the payroll's own year's, and the reference carries it.
        for f in findings:
            if f["id"] == A.B4_ABOVE_MAX_INSURABLE and "2027" not in f["basis"]:
                fail(f"2027, {label}: B4 cites {f['basis']!r}")
            problem = grounded(f["id"], f["basis"])
            if problem:
                fail(f"2027, {label}: {problem}")
        print(f"ok   2027: {label:42s} -> {sorted(got) or 'nothing'}")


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
    print()
    run_static()
    print()
    for year in sorted(M.RATES_KNOWN_YEARS):
        print(f"generate_wide.py, payrolls dated {year}")
        run_wide(a.seeds, year)

    print("=" * 78)
    if failures:
        print(f"FAILED: {len(failures)} check(s)")
        sys.exit(1)
    print("OK: I1/B4/F5 match generate_wide.py's manifest exactly, the suite-1 "
          "fixture matches expected_findings.md including the part-time row that "
          "must stay silent, and the hand-built shapes for I5/B5/F9/K2/I8 each "
          "fire once with the right figures")
