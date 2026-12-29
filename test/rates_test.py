# -*- coding: utf-8 -*-
"""Cross-checks the rates in `trz_model.py` against `references/stavki.md`.

    python test/rates_test.py

Why it exists. The skill has one first rule: no rate from memory, every figure
comes from stavki.md. The test model, however, is Python and keeps its own copy
of the same numbers - it cannot compute anything otherwise. That is a second
source of truth, and two sources drift apart. Update stavki.md and the other
suites keep passing on yesterday's figures with nothing to say about it.

This file closes that hole. It is also the only test worth running on **every**
change to the skill, because it is the only one that reads the skill.

Result: per rate, whether it was located in the reference file and whether it
matches the model. A value that cannot be located is also a failure: it means the
reference file was restructured and the correspondence is no longer verifiable.

The patterns match Bulgarian text, because the reference file is Bulgarian.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import trz_model as M                                          # noqa: E402

SKILL_DIR = os.path.normpath(os.path.join(HERE, "..", "skills", "trz-expert"))
sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))
import rates as SR                                             # noqa: E402

REFERENCES = os.path.normpath(os.path.join(
    HERE, "..", "skills", "trz-expert", "references"))
RATES_FILE = os.path.join(REFERENCES, "stavki.md")

# stavki.md is an index since 2.14.4: the rate tables themselves live in per-topic
# files under references/stavki/, one topic per file, loaded only when that topic is
# still relevant. A rate this test cross-checks can now be in either place, so every
# topic file is read alongside the index and searched as one text - the "exactly one
# match" rule in extract() below still holds, and now also catches a rate accidentally
# duplicated between the index and a topic file.
_STAVKI_DIR = os.path.join(REFERENCES, "stavki")
_parts = []
with open(RATES_FILE, encoding="utf8") as f:
    _parts.append(f.read())
if os.path.isdir(_STAVKI_DIR):
    for _fn in sorted(os.listdir(_STAVKI_DIR)):
        if _fn.endswith(".md"):
            with open(os.path.join(_STAVKI_DIR, _fn), encoding="utf8") as f:
                _parts.append(f.read())
TEXT = "\n".join(_parts)


def extract(pattern):
    """The captured group as a number, or None when the pattern matches nowhere.

    Exactly one match is required. re.search took the first, so a row added above the
    one a pattern was written for - a decoy period line, a second table with the same
    label - was read as the rate, silently, and the "correspondence" pointed at the
    wrong figure. Two matches is a restructured reference file, and that is a loud
    failure, not a guess.
    """
    found = [m.group(1) for m in re.finditer(pattern, TEXT)]
    if len(found) > 1:
        raise SystemExit(f"pattern matches {len(found)} places in stavki.md, so which "
                         f"figure it means is undecidable: {pattern!r} -> {found[:4]}. "
                         f"Narrow the pattern or the file.")
    return float(found[0].replace(",", ".")) if found else None


# Default tolerance: recorded values are compared, not computed ones. A larger
# tolerance is given explicitly where the reference file holds the exact value
# while the model works with the money amount rounded to two decimals.
TOLERANCE = 0.001

# --- what is cross-checked: (label, pattern in stavki.md, value in the model) --
CHECKS = [
    ("minimum wage 2026, monthly",
     r"01\.01\.2026 – 31\.12\.2026 \|[^|]*\*\*([\d.]+) EUR\*\*",
     M.REGIMES["H1"]["min_wage"]),
    # The same wage rows, against the H2 copies. МРЗ does not change on 1 August, so
    # the two regimes must carry the same figure - a drift between them is a model
    # bug the H1-only checks above cannot see.
    ("minimum wage 2026, monthly - H2 copy",
     r"01\.01\.2026 – 31\.12\.2026 \|[^|]*\*\*([\d.]+) EUR\*\*",
     M.REGIMES["H2"]["min_wage"]),
    ("minimum wage per hour, 2026 - H2 copy",
     r"01\.01\.2026 – 31\.12\.2026 \|[^|]*\|[^|]*?\*\*([\d.]+) EUR\*\*",
     M.REGIMES["H2"]["min_wage_hour"]),
    ("maximum insurable income, 01.01-31.07.2026",
     r"01\.01\.2026 – 31\.07\.2026 \|[^|]*\|\s*\*\*([\d.]+) EUR\*\*",
     M.REGIMES["H1"]["max_insurable"]),
    ("minimum insurable income, self-employed, 01.01-31.07.2026",
     r"01\.01\.2026 – 31\.07\.2026 \|\s*([\d.]+) EUR",
     M.REGIMES["H1"]["min_insurable_self"]),
    ("maximum insurable income, 01.08-31.12.2026",
     r"01\.08\.2026 – 31\.12\.2026 \|[^|]*\|\s*\*\*([\d.]+) EUR\*\*",
     M.REGIMES["H2"]["max_insurable"]),
    ("minimum insurable income, self-employed, 01.08-31.12.2026",
     r"01\.08\.2026 – 31\.12\.2026 \|\s*([\d.]+) EUR",
     M.REGIMES["H2"]["min_insurable_self"]),

    # 2027. The minimum-wage row and the thresholds row carry the SAME date range here,
    # because the year has one regime - in 2026 the ranges differ and the patterns above
    # can lean on that. Here the bold first figure is the wage row and the plain one the
    # thresholds row, so each pattern spells out both cells it crosses.
    ("minimum wage 2027, monthly",
     r"01\.01\.2027 – 31\.12\.2027 \|\s*\*\*([\d.]+) EUR\*\*",
     M.REGIMES["Y2027"]["min_wage"]),
    ("minimum wage per hour, 2027",
     r"01\.01\.2027 – 31\.12\.2027 \|\s*\*\*[\d.]+ EUR\*\*\s*\|\s*\*\*([\d.]+) EUR\*\*",
     M.REGIMES["Y2027"]["min_wage_hour"]),
    ("minimum insurable income, self-employed, 2027",
     r"01\.01\.2027 – 31\.12\.2027 \|\s*([\d.]+) EUR",
     M.REGIMES["Y2027"]["min_insurable_self"]),
    ("maximum insurable income, 2027",
     r"01\.01\.2027 – 31\.12\.2027 \|\s*[\d.]+ EUR\s*\|\s*\*\*([\d.]+) EUR\*\*",
     M.REGIMES["Y2027"]["max_insurable"]),

    ("pension fund - employee share",
     r"Пенсии — родени след 1959 г\. \|[^|]*\|[^|]*\|\s*([\d.]+)\s*\|",
     M.EMPLOYEE["pension"]),
    ("pension fund - employer share",
     r"Пенсии — родени след 1959 г\. \|[^|]*\|\s*([\d.]+)\s*\|",
     M.EMPLOYER["pension"]),
    ("sickness and maternity - employee share",
     r"Общо заболяване и майчинство \|[^|]*\|[^|]*\|\s*([\d.]+)\s*\|",
     M.EMPLOYEE["sickness"]),
    ("sickness and maternity - employer share",
     r"Общо заболяване и майчинство \|[^|]*\|\s*([\d.]+)\s*\|",
     M.EMPLOYER["sickness"]),
    ("unemployment - employee share",
     r"\| Безработица \|[^|]*\|[^|]*\|\s*([\d.]+)\s*\|",
     M.EMPLOYEE["unemployment"]),
    ("unemployment - employer share",
     r"\| Безработица \|[^|]*\|\s*([\d.]+)\s*\|",
     M.EMPLOYER["unemployment"]),
    ("health insurance - employee share",
     r"\| Здравно осигуряване \| 8\.00 \|[^|]*\|\s*([\d.]+)\s*\|",
     M.EMPLOYEE["health"]),
    ("health insurance - employer share",
     r"\| Здравно осигуряване \| 8\.00 \|\s*([\d.]+)\s*\|",
     M.EMPLOYER_HEALTH),
    ("supplementary pension fund - employee share",
     r"ДЗПО — УПФ \|[^|]*\|[^|]*\|\s*([\d.]+)\s*\|",
     M.EMPLOYEE["upf"]),
    ("supplementary pension fund - employer share",
     r"ДЗПО — УПФ \|[^|]*\|\s*([\d.]+)\s*\|",
     M.EMPLOYER_UPF),

    ("control sum of the employee contributions",
     r"Лични вноски, трета категория \|\s*\*\*([\d.]+)%\*\*",
     M.EMPLOYEE_TOTAL),
    # scripts/rates.py's FLAT_PATTERNS["employer_no_tzpb_pct"] uses this exact pattern
    # to feed audit.py's F5 (ТЗПБ). Kept here too, against the model's own sum of the
    # three funds it stands for, so the value is cross-checked, not only "matched
    # somewhere" - the new FLAT_PATTERNS loop below only proves the pattern matches
    # once, never that the number is right.
    ("control sum of the employer contributions, excluding ТЗПБ",
     r"без ТЗПБ, трета категория \|\s*\*\*([\d.]+)%\*\*",
     M.r2(M.EMPLOYER_SOCIAL + M.EMPLOYER_UPF + M.EMPLOYER_HEALTH)),
    ("rounding allowance when summing the five contributions",
     r"осигурителния доход с до \*\*([\d.]+)\*\*",
     0.03),
    ("income tax rate",
     r"\| Данъчна ставка \|\s*\*\*([\d.]+)%\*\*",
     M.TAX_RATE * 100),
    ("length-of-service supplement per year",
     r"Минимален размер за всяка година придобит стаж \|\s*\*\*([\d.]+)%\*\*",
     M.SENIORITY_RATE),
    ("sick days at the employer's expense",
     r"Режимът е \*\*(\d+) работни дни",
     M.SICK_DAYS_EMPLOYER),
    ("rate for the first sick days",
     r"неработоспособност (\d+) на сто от среднодневното брутно възнаграждение",
     M.SICK_RATE * 100),
    ("health insurance during incapacity and maternity",
     r"\| Размер \|\s*\*\*([\d.]+)%\*\* — т\. 5: вноските са за сметка на работодателя",
     M.HEALTH_ON_INCAPACITY),
    # The two worked examples the reference states for that contribution, recomputed
    # from the model's own rate and thresholds. A rate or a threshold that drifts in
    # the model while its row above still matches (a typo in the multiplication, a
    # regime mix-up) shows up here; the payroll suites cannot see it, because the
    # generator and the checker compute this figure with the same constants.
    ("4.8% of the self-employed minimum, 01.01-31.07.2026 - worked example",
     r"режим 01\.01–31\.07: 4\.8% × 550\.66 = \*\*([\d.]+) EUR\*\*",
     M.r2(M.HEALTH_ON_INCAPACITY / 100.0 * M.REGIMES["H1"]["min_insurable_self"])),
    ("4.8% of the self-employed minimum, 01.08-31.12.2026 - worked example",
     r"От 01\.08\.2026: 4\.8% × 620\.20 = \*\*([\d.]+) EUR\*\*",
     M.r2(M.HEALTH_ON_INCAPACITY / 100.0 * M.REGIMES["H2"]["min_insurable_self"])),
    ("4.8% of the self-employed minimum, 2027 - worked example",
     r"За 2027 г\., цялата година: 4\.8% × 660\.00 = \*\*([\d.]+) EUR\*\*",
     M.r2(M.HEALTH_ON_INCAPACITY / 100.0 * M.REGIMES["Y2027"]["min_insurable_self"])),
    # The band the checker refuses a manifest outside of - both ends.
    ("accident and occupational disease rate - lower end of the band",
     r"\| Трудова злополука и професионална болест \| \*\*([\d.]+) – [\d.]+%\*\*",
     M.TZPB_RANGE[0]),
    ("accident and occupational disease rate - upper end of the band",
     r"\| Трудова злополука и професионална болест \| \*\*[\d.]+ – ([\d.]+)%\*\*",
     M.TZPB_RANGE[1]),
    ("limit of the чл. 19 ЗДДФЛ relief",
     r"удържани от работодателя \| до \*\*([\d.]+)%\*\*",
     M.RELIEF_LIMIT * 100),
    ("social-expense threshold in euro, from 01.01.2026",
     r"Същият праг \*\*в евро от 01\.01\.2026\*\* \| \*\*([\d.]+) EUR\*\*",
     M.SOCIAL_EXPENSE_THRESHOLD),
    ("the чл. 12/13 ЗВЕРБ conversion behind it",
     r"60 ÷ 1\.95583 = ([\d.]+)…",
     60 / M.FIXED_EUR_RATE, 0.0001),
    ("fixed euro rate",
     r"фиксиран курс \*\*([\d.]+) лв\. за 1 евро\*\*",
     M.FIXED_EUR_RATE),

    ("minimum wage per hour, 2026",
     r"01\.01\.2026 – 31\.12\.2026 \|[^|]*\|[^|]*?\*\*([\d.]+) EUR\*\*",
     M.REGIMES["H1"]["min_wage_hour"]),
    ("night-hour supplement 2026 - 0.15% of the minimum wage",
     r"\| 2026 \| 620\.20 EUR \| ([\d.]+) →",
     round(M.NIGHT_FACTOR * M.REGIMES["H1"]["min_wage"], 4), 0.0001),
    ("night-hour supplement 2027 - 0.15% of the minimum wage",
     r"\| 2027 \| 660\.00 EUR \| ([\d.]+) →",
     round(M.NIGHT_FACTOR * M.REGIMES["Y2027"]["min_wage"], 4), 0.0001),
    ("overtime premium on working days",
     r"\| Работни дни \| \*\*\+([\d.]+)%\*\*",
     M.OVERTIME_WORKDAY * 100),
    ("night-work floor after the euro changeover",
     r"\| 2026 \| 620\.20 EUR \|[^|]*\| ([\d.]+) EUR \|",
     M.NIGHT_FLOOR),
]

# --- rules the reference states in words, with no figure to extract ----------
# чл. 264 КТ writes the doubling as „удвоения размер“ and gives no numeral, so there is
# nothing for a regex to capture. Guard the wording instead: if the rule is ever
# restated, the constant in the model has to be revisited by hand rather than silently
# kept.
PHRASES = [
    ("work on a public holiday is paid at double",
     r"от удвоения размер на трудовото му възнаграждение",
     "M.HOLIDAY_MULTIPLIER", M.HOLIDAY_MULTIPLIER, 2.0),
]

# --- rates the reference file explicitly marks as unconfirmed ---------------
UNCONFIRMED = [
]


def main():
    print(f"Cross-check against {os.path.relpath(RATES_FILE, os.path.join(HERE, '..'))}")
    print("=" * 78)
    failed = []
    for check in CHECKS:
        label, pattern, in_model = check[:3]
        tolerance = check[3] if len(check) > 3 else TOLERANCE
        in_reference = extract(pattern)
        if in_reference is None:
            print(f"  NOT FOUND   {label}")
            print("              the reference file holds no value matching this "
                  "pattern - either it changed or the row was restructured")
            failed.append(label)
            continue
        if abs(in_reference - in_model) > tolerance:
            print(f"  MISMATCH    {label}")
            print(f"              stavki.md: {in_reference} | trz_model.py: {in_model}")
            failed.append(label)
        else:
            print(f"  ok          {label:58} {in_reference}")

    print()
    for label, pattern, name, in_model, expected in PHRASES:
        if not re.search(pattern, TEXT):
            print(f"  CHANGED     {label}")
            print(f"              the reference file no longer states this rule in "
                  f"these words. {name} rests on it - re-read the section before "
                  f"trusting the constant.")
            failed.append(label)
        elif in_model != expected:
            print(f"  MISMATCH    {label}")
            print(f"              the wording still says double, but {name} is "
                  f"{in_model}, not {expected}")
            failed.append(label)
        else:
            print(f"  ok          {label:58} {name} = {in_model}")

    print()
    for label, pattern, constant in UNCONFIRMED:
        if re.search(pattern, TEXT):
            print(f"  ok          {label} - still marked `за потвърждение`;")
            print(f"              {constant} is a working hypothesis, findings resting "
                  f"on it are `за проверка`")
        else:
            print(f"  CHANGED     {label}")
            print(f"              the status in the reference file is no longer "
                  f"`за потвърждение`. If it has been confirmed, verify {constant} "
                  f"and drop it from this list.")
            failed.append(label)

    print()
    # scripts/rates.py is audit.py's own extraction layer - a second, independent set of
    # patterns against the same reference text, not covered by CHECKS above. Only two of
    # its ten FLAT_PATTERNS entries are read by audit.py today (employer_no_tzpb_pct,
    # social_expense_threshold_eur); the rest are reserved for checks not wired up yet.
    # Without this loop a stavki.md restructure could silently break one of those eight -
    # load_flat() fails closed (the name is just absent from its result, per its own
    # docstring), so audit.py would never crash, and no other suite exercises them.
    #
    # This loop only proves each pattern matches EXACTLY ONCE (load_flat()'s own
    # contract) - it does not compare the extracted number against anything, so a
    # pattern that matches the wrong row would still print `ok`. Where a CHECKS entry
    # above happens to use the identical pattern text, that entry is the real value
    # check; employer_no_tzpb_pct now has one for exactly this reason. A FLAT_PATTERNS
    # name added later without a matching CHECKS entry is "exists" but not "correct".
    flat = SR.load_flat(SKILL_DIR)
    for name in SR.FLAT_PATTERNS:
        label = f"scripts/rates.py FLAT_PATTERNS[{name!r}]"
        if name in flat:
            print(f"  ok          {label:58} {flat[name]}")
        else:
            print(f"  NOT FOUND   {label}")
            print("              pattern matched zero or more than once in the current "
                  "reference tree - a check reading it would get None and refuse "
                  "silently, per rates.py's fail-closed contract")
            failed.append(label)

    # PERIOD_PATTERNS, against the model's regimes and not only for existence. The
    # minimum-wage row and the 2027 thresholds row share a date range, so a pattern that
    # slipped from one to the other would still "find a value" - 660.00 where 2400.00 is
    # meant - and only a comparison notices. The first month of each regime is read, and
    # December of the last one, plus the month after it: a year with no row must answer
    # None, never the nearest row.
    period_checks = 0
    model_key = {"min_wage_month": "min_wage", "max_insurable": "max_insurable"}
    months = [(2026, 1, "H1"), (2026, 7, "H1"), (2026, 8, "H2"), (2026, 12, "H2"),
              (2027, 1, "Y2027"), (2027, 12, "Y2027"), (2028, 1, None)]
    for name in SR.PERIOD_PATTERNS:
        for year, month, regime_id in months:
            period_checks += 1
            label = f"scripts/rates.py PERIOD_PATTERNS[{name!r}] for {year}-{month:02d}"
            v = SR.for_period(SKILL_DIR, name, year, month)
            want = M.REGIMES[regime_id][model_key[name]] if regime_id else None
            if v == want:
                print(f"  ok          {label:58} {v}")
            else:
                print(f"  MISMATCH    {label}")
                print(f"              for_period(): {v} | trz_model.py: {want}")
                failed.append(label)
    # earlier_periods() crosses the year boundary, for B4 in a year with one regime.
    # Latest first: December's figure is the one a January file most likely carries.
    h1, h2 = (M.REGIMES[k]["max_insurable"] for k in ("H1", "H2"))
    for year, month, want in ((2027, 1, [h2, h1]), (2027, 12, [h2, h1]),
                              (2026, 8, [h1]), (2026, 1, []), (2028, 1, [])):
        period_checks += 1
        label = f"scripts/rates.py earlier_periods('max_insurable') for {year}-{month:02d}"
        v = SR.earlier_periods(SKILL_DIR, "max_insurable", year, month)
        if v == want:
            print(f"  ok          {label:58} {v}")
        else:
            print(f"  MISMATCH    {label}")
            print(f"              earlier_periods(): {v} | expected: {want}")
            failed.append(label)

    # What the three lookups refuse. The reference file is correct, so none of it can
    # show a refusal; these rows are invented (1.00, 2.00 ... are not rates) and are
    # rendered in the shape of the real one, read off its own text.
    shape = re.search(SR.PERIOD_PATTERNS["max_insurable"], SR._read_all(SKILL_DIR))
    refusals = (
        # rows as (start, end, value), then lookup, then the answer for 2031-01
        ("two rows disagree on the month",
         [("01.01.2031", "31.12.2031", 2), ("01.01.2031", "31.12.2031", 3)],
         SR.for_period, None),
        ("two rows agree on the month",
         [("01.01.2031", "31.12.2031", 2), ("01.01.2031", "31.12.2031", 2)],
         SR.for_period, 2.0),
        ("an impossible date is not a row", [("01.13.2031", "31.12.2031", 2)],
         SR.for_period, None),
        ("no row for the month", [("01.01.2030", "31.12.2030", 1)],
         SR.earlier_periods, []),
        ("two rows starting on different days cover the month",
         # The first row ends before both starts, so a lookup that picks either one of
         # them returns something - not only when set order happens to pick the later.
         [("01.01.2029", "31.12.2029", 4), ("01.01.2030", "31.12.2030", 1),
          ("01.01.2031", "31.12.2031", 2), ("15.12.2030", "31.12.2031", 2)],
         SR.earlier_periods, []),
        ("a row that overlaps this one is not an earlier period",
         [("01.06.2030", "30.06.2031", 2), ("01.01.2029", "31.12.2030", 1),
          ("01.02.2031", "31.12.2031", 4)], SR.earlier_periods, []),
        ("latest first, a repeated value once",
         [("01.01.2028", "31.12.2028", 5), ("01.01.2029", "31.12.2029", 1),
          ("01.01.2030", "31.12.2030", 5), ("01.01.2031", "31.12.2031", 2)],
         SR.earlier_periods, [5.0, 1.0]),
        ("a later year is not an earlier period",
         [("01.01.2031", "31.12.2031", 2), ("01.01.2032", "31.12.2032", 3)],
         SR.earlier_periods, []),
        ("the other half only, not the month's own",
         [("01.01.2031", "30.06.2031", 2), ("01.07.2031", "31.12.2031", 3),
          ("01.01.2030", "31.12.2030", 1)], SR.other_periods_in_year, [3.0]),
    )
    real = SR._read_all
    for name, rows, lookup, want in refusals:
        period_checks += 1
        text = ""
        for a, b, v in rows:
            line = shape.group(0)
            for old, new in zip(shape.groups(), (a, b, f"{v:.2f}")):
                line = line.replace(old, new, 1)
            text += line + "\n"
        label = f"scripts/rates.py {lookup.__name__}(): {name}"
        SR._read_all = lambda skill_dir, text=text: text
        try:
            v = lookup(SKILL_DIR, "max_insurable", 2031, 1)
        finally:
            SR._read_all = real
        if v == want:
            print(f"  ok          {label:58} {v}")
        else:
            print(f"  MISMATCH    {label}")
            print(f"              got: {v} | expected: {want}")
            failed.append(label)

    print("=" * 78)
    total = len(CHECKS) + len(PHRASES) + len(UNCONFIRMED) + len(SR.FLAT_PATTERNS) + \
        period_checks
    if failed:
        print(f"FAILED: {len(failed)} of {total}")
        print("A rate in the reference file has drifted from test/trz_model.py. Fix "
              "the model, not the reference - the reference is the source of truth.")
        return 1
    print(f"OK: {total} rates match the reference file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
