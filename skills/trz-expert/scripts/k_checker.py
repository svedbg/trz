#!/usr/bin/env python3
"""K5 and K6, computed instead of read: the two group-K checks safe to automate.

Group K (`references/proverki.md`) has eight checks and none of them cites a statute -
they compare the file with itself. That should make all eight easy to hand to code, but
most of them need something a generic tool cannot promise: K1 needs the full set of
accrual columns, and a real file legitimately carries accrual columns this tool's closed
concept vocabulary (`skills/trz-expert/scripts/preflight.py`'s CONCEPTS) does not name - a bonus, a
severance payment, a benefit. Flagging БРУТО for not equalling the columns this tool
happens to recognise would be a false positive on every clean file that has one more
accrual column than the vocabulary does, and this project treats a false positive as no
better than a miss (CONTRIBUTING.md). K3, K4, K7 and K8 fail the same test for other
reasons: K3 needs to know contributions are stale rather than merely fixed, K4 needs the
control column's formula, K7 needs a number the workbook does not carry, K8 needs the
neighbouring sheet.

K5 (a hand-typed total) and K6 (rounding beyond two decimals) ask nothing about what a
money column *means*, only about its own numbers, so they carry no such risk - a money
column either sums to its totals-row cell or it does not, and a money cell either
rounds to two decimals or it does, regardless of what else the file contains. K5 does
still need one piece of column meaning, learned the hard way (below): a percentage
column is not money, because its totals row is often an average rather than a sum, and
"totals row" alone cannot tell the two apart.

Reuses skills/trz-expert/scripts/preflight.py's column resolution (Mapping, classify()) so a company's
layout is declared once, in one file, not twice - but neither check is limited to the
concept vocabulary. 2.14.0 iterated `analyse()`'s known-concept columns only, and missed
every K5 defect landing in a column outside that closed list (a benefit column, a
deduction column - real ones, just not ones this tool names): 0 of 28 found against
test/generate_wide.py's injected fixtures. Both checks now walk every header on the
sheet instead.

That same release counted a K6 chain reaction as two findings: an unrounded class
supplement flows into the gross by construction, so the same defect surfaced once in
its own column and once in БРУТО. `otchet.md` forbids counting a cause and its
consequence twice, and test/structural_test.py already enforces "one finding per row"
for this same check - this tool now does too, reporting the first money-like column
found and moving on to the next row.

2.14.1 walking every header for K5 also opened a new false positive: a real layout
sometimes writes the *average* of a percentage column (e.g. „Клас %“) into the totals
row rather than its sum, which a generic sum check cannot distinguish from a hand-typed
total. K5 now excludes the same day/percentage/hour columns K6 already excluded for the
same reason - the trade is giving up K5 on a day-column total, which would still sum
validly, for removing a confirmed false positive on percentage columns.

2.14.2 fixed a rate or a coefficient reading as an unrounded accrual: „Часова ставка“
(1000/21/8 = 5.9524) or a чл. 9б НРВПО СИРВ coefficient (25/24 = 1.0417) legitimately
carries four decimals and is not an accrual at all - proverki.md's K6 is explicit that
it means a sum paid out, not a rate a sum is computed from. Excluded by whole word, the
same way „час“ was corrected against matching inside „**час**т“: a substring match on
„ставка“ or „коеф“ would have caught real accrual names in passing too readily to risk
it. The trade here is the same as for day columns - K5 on a rate column's total is given
up (a rate column rarely has a sum worth checking anyway) to remove the false positive.

Usage:
    python skills/trz-expert/scripts/k_checker.py ВЕДОМОСТ.xlsx [--mapping skills/trz-expert/scripts/mapping.example.yaml]
                              [--kid 62] [--group 3] [--tzpb 0.4] [--out report.md]

Exit codes: 0 nothing found, 1 at least one finding, 2 could not read the file.
"""
import argparse
import os
import re
import sys

try:
    import openpyxl
    from openpyxl.utils import get_column_letter
except ImportError:                                          # pragma: no cover
    sys.exit("openpyxl is required: pip install -r test/requirements.txt")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import finding as FN                                          # noqa: E402
import preflight as PF                                       # noqa: E402

K5_TOTAL_NOT_SUM = "K5_total_not_sum"
K6_UNROUNDED_ACCRUAL = "K6_unrounded_accrual"

ROUND_EPS = 1e-9
SUM_EPS = 0.01                   # a cent: what a rate rounded before multiplying costs

# K6 is money only: a day count, a percentage or an hour count is not an "accrual with
# more than two decimals" just because it happens to carry one. The known concepts that
# name a day count or a percentage are excluded by concept; an unrecognised header is
# excluded by the same words a real layout uses for those columns.
_DAY_OR_PERCENT_CONCEPTS = {"отработени дни", "дни отпуск", "дни болничен", "клас %"}
# Whole words only: a bare "час" as a substring also matches "**час**т" ("частта",
# "лична част" - a real column name of one of the three generate_wide.py targets for
# K5), which is a share, not an hour. Same reasoning for "ставка" and "коеф": a rate or
# a coefficient is not an accrual, however many decimals it legitimately carries, but a
# substring match would also catch it inside real accrual names in passing.
# „Процент“ is the unit of a column that begins or ends with it; „Премия (процент от
# продажбите)“ is an amount.
_NOT_MONEY = re.compile(
    r"\bдни\b|%|\bчас(а|ове)?\b|\bставк[аи]\b|\bст-ка\b|\bкоеф(\.|ициент(и|а)?)?\b"
    r"|^\W*процент\b|\b(?:проц(?:ент)?|став)\b\W*$", re.I)


def _is_money_like(header, concept):
    if concept:
        return concept not in _DAY_OR_PERCENT_CONCEPTS
    # „Данък 7%“ is an amount and its rate; „Данък, %“ and „% ДДФЛ“, a rate alone, are none of
    # the three.
    return (PF.may_be_voucher_tax(header) or PF.may_be_income_tax(header)
            or PF.names_both_taxes(header) or not _NOT_MONEY.search(header))


def check(path, mapping=None, kid=None, group=None, tzpb=None):
    """Findings as a list of dicts. Never writes; reads the workbook once, values only.

    Every header on the sheet is walked, not only the ones skills/trz-expert/scripts/preflight.py's closed
    concept vocabulary recognises - K5 and K6 are arithmetic on one column at a time and
    do not need to know what the column means. K6 finds at most one column per row
    (headers in sheet order, first money-like column that fails); K5 checks every
    column that has a totals row at all.
    """
    mapping = mapping or PF.Mapping()
    data = PF.analyse(path, mapping, kid, group, tzpb)
    wb = openpyxl.load_workbook(path, data_only=True)
    findings = []

    for s in data["sheets"]:
        if s["header_row"] is None or not s["first_row"]:
            continue
        ws = wb[s["name"]]
        last_data_row = (s["totals_row"] - 1) if s["totals_row"] else ws.max_row
        if last_data_row < s["first_row"]:
            continue

        # What the sheet as a whole says first: „ДДФЛ 10%“ is no concept by its name alone.
        read = {m["col"]: concept for concept, m in s["known"].items()}
        headers = {}                         # col -> (header text, concept or None)
        for c in range(1, (ws.max_column or 1) + 1):
            raw = ws.cell(s["header_row"], c).value
            text = str(raw).strip() if raw is not None else ""
            if not text or mapping.ignored(text):
                continue
            headers[c] = (text, read.get(c) or PF.classify(text, mapping))

        for r in range(s["first_row"], last_data_row + 1):
            for c, (header, concept) in headers.items():
                if not _is_money_like(header, concept):
                    continue
                v = ws.cell(r, c).value
                if isinstance(v, (int, float)) and not isinstance(v, bool) \
                        and abs(v - round(v, 2)) > ROUND_EPS:
                    findings.append(FN.make_finding(
                        K6_UNROUNDED_ACCRUAL, sheet=s["name"],
                        ref=f"{get_column_letter(c)}{r}", label=concept or header,
                        value=v,
                        text=f"{get_column_letter(c)}{r} ({concept or header}): "
                             f"{v!r} не се закръгля до {round(v, 2):g}",
                    ))
                    break               # one finding per row: the rest is the chain

        if s["totals_row"]:
            for c, (header, concept) in headers.items():
                if not _is_money_like(header, concept):
                    continue          # a percentage column's total is often an average,
                                      # not a sum - a real layout writes it there and a
                                      # day-column total, while it would sum validly, is
                                      # not worth the same risk for the coverage it buys
                stated = ws.cell(s["totals_row"], c).value
                if not (isinstance(stated, (int, float)) and not isinstance(stated, bool)):
                    continue
                computed = sum(
                    cv for cv in (ws.cell(r, c).value
                                  for r in range(s["first_row"], last_data_row + 1))
                    if isinstance(cv, (int, float)) and not isinstance(cv, bool))
                if abs(stated - computed) > SUM_EPS:
                    computed = round(computed, 2)
                    findings.append(FN.make_finding(
                        K5_TOTAL_NOT_SUM, sheet=s["name"],
                        ref=f"{get_column_letter(c)}{s['totals_row']}",
                        label=concept or header, stated=stated, due=computed,
                        text=f"{get_column_letter(c)}{s['totals_row']} "
                             f"({concept or header}): редът с общите суми показва "
                             f"{stated:g}, сборът на клетките е {computed:g}",
                    ))
    return findings


def report(path, findings):
    L = [f"# K5/K6 — `{os.path.basename(path)}`\n",
         "Само две от осемте проверки на група K: другите шест изискват знание извън "
         "тази електронна таблица, а тук грешният отговор е по-лош от липсващия.\n"]
    if not findings:
        L.append("Нищо не е намерено.")
        return "\n".join(L) + "\n"
    by_sheet = {}
    for f in findings:
        by_sheet.setdefault(f["sheet"], []).append(f)
    for sheet, items in by_sheet.items():
        L.append(f"\n## Лист „{sheet}“\n")
        for f in items:
            short = "K5" if f["id"] == K5_TOTAL_NOT_SUM else "K6"
            L.append(f"- **{short}** {f['text']}")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("workbook")
    ap.add_argument("--mapping", help="mapping.yaml describing this company's layout")
    ap.add_argument("--kid", help="КИД code of the company, e.g. 62")
    ap.add_argument("--group", help="qualification group for the МОД row")
    ap.add_argument("--tzpb", help="accident-insurance percentage for the КИД")
    ap.add_argument("--out", help="write the report here instead of stdout")
    a = ap.parse_args(argv)

    if not os.path.exists(a.workbook):
        print(f"няма такъв файл: {a.workbook}", file=sys.stderr)
        return 2
    mapping = None
    if a.mapping:
        try:
            mapping = PF.Mapping.load(a.mapping)
        except Exception as exc:                              # noqa: BLE001
            print(f"описът не може да бъде прочетен: {exc}", file=sys.stderr)
            return 2
    try:
        findings = check(a.workbook, mapping, a.kid, a.group, a.tzpb)
    except Exception as exc:                                  # noqa: BLE001
        print(f"файлът не може да бъде прочетен: {exc}", file=sys.stderr)
        return 2

    text = report(a.workbook, findings)
    if a.out:
        with open(a.out, "w", encoding="utf8") as f:
            f.write(text)
        print(f"докладът е записан в {a.out}")
    else:
        print(text)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
