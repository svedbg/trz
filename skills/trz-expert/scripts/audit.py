#!/usr/bin/env python3
"""B, F and I, computed from a real workbook instead of read in prose.

The first external review of this skill's tools found the model rewrites all 86
checks as a fresh script every audit, and that its measured accuracy is worst on the
multi-step arithmetic - the checks in these three groups above all. This script
covers the subset of them that is both mechanical (a comparison against a rate, or a
row's own numbers against each other) and safe for a generic tool to claim: it never
guesses at column meaning beyond `preflight.py`'s CONCEPTS, and every rate it uses is
read fresh from `references/stavki.md` at call time via `rates.py`, never typed in
here - the one rule this whole project exists to enforce applies to this file exactly
as it does to the model's prose.

What is covered, and why the rest of each group is not:

* **I1 (vertical reconciliation)** - a payslip's own numbers must chain: БРУТО minus
  the personal contributions minus the tax gives НЕТО преди удръжки; that minus the
  three personal deductions gives НЕТО за изплащане. Pure row arithmetic, no rate
  needed beyond what the row already states. From 2027 a second withheld tax can stand
  in the chain - the final tax on food vouchers (чл. 38, ал. 16 ЗДДФЛ) - and no rule
  says where a payroll shows it: before the subtotal, after it, or already inside
  „ДДФЛ“. The sheet's own closed rows say which, see voucher_layouts(); where they do
  not, either figure is accepted and none is named as the due one. The same rows say
  whether a column like „Данък ваучери (работодател)“ is that tax at all, see
  voucher_tax_column(). A net that is short
  of nothing for it is not called wrong either: the employer has until the end of the
  next month (чл. 65, ал. 18), so the row is reported without a due figure when other
  rows do withhold it, and named in the coverage when none does.
* **I5, narrow** - an amount accrued for sick pay with zero sick days recorded is a
  contradiction regardless of any calendar. The fuller I5 ("do the day columns sum to
  the month's working-day norm") needs a public-holiday calendar this script does not
  have, so it is not attempted here.
* **B1 / B5 (minimum wage)** - основна and осигурителен доход each have a floor,
  read from `references/stavki/mrz-mod.md` for the row's own period. Only for a row
  that worked full time for the whole month: чл. 1, ал. 2 НСОРЗ prorates the floor
  for anything less, and this script has neither the contract nor a public-holiday
  calendar. Both halves of "full" are read off the sheet - the highest hours-per-day
  declared on it, and the month's working-day norm as the largest отработени + отпуск
  + болничен + майчинство any row declares (see the comment at the computation).
* **B4 (maximum insurable income)** - a ceiling from the same file, exceeded or copied
  from another period. Inside one year a figure equal to the other half's cap is enough.
  Across the year boundary (a January sheet still capped at December's figure) it is
  not, because 2300.00 is also a salary people have: there the row's own accruals must
  exceed the old cap, and they are known to be its income only where they add up to its
  БРУТО - see row_income(). „Основна“ is the contract salary in some files, a deduction or
  an unnamed payment moves БРУТО in others, and what a row that does not add up has earned
  is not worked out here: it is named in the coverage for a manual check. What needs the
  composition pass is only the exact due figure below the new cap, and a row that gets past
  the old one on a contested element. БРУТО also says whether a „Прослужено време“ is the
  pay or the years, see amounts_by_gross().
* **F5 (ТЗПБ)** - the accident-and-disease rate is rarely stated directly; it is
  extracted algebraically from the employer's total contributions the same way
  `proverki/f.md` describes, and compared against the rate the mapping declares for
  the company's КИД. Skipped for a row with sick or maternity days, because the
  employer's total there also carries the healthcare contribution on МОД (F9), which
  the same formula would misread as ТЗПБ.
* **K2 (amount in a day column)** - a day count is always a whole number; a value
  with a fractional part in one of the four day-count concepts (worked days, paid
  leave, sick leave, maternity leave) means an amount was typed where a day count
  belongs. Not the proverki.md text's second clause ("or above the norm"): the norm
  varies by contract and this script has no calendar for it, the same reason B1/B5
  read theirs off the sheet instead of computing one.
* **I8 (duplicated people)** - flagged when a name repeats AND
  бруто/осигурителен доход/нето all agree exactly with an earlier row under that
  name. Read as "probably" a copy-pasted row, not settled as one: preflight.py's
  CONCEPTS has no identity column (no ЕГН, by design - it is personal data this
  tool never reads), so two different employees on identical МРЗ pay who happen to
  share a name cannot be told apart from a genuine duplicate by any column this
  script has. Under-reports rather than over-reports as a result: proverki/i.md's
  I8 is "a person appearing twice", broader than what a name-plus-three-figures
  match can prove. Never prints the name itself, the same rule preflight.py
  already follows for its own report.
* **F1 / F10 (insurable-income composition) and the two statutory placements it also
  settles** - ported from test/structural_test.py's "solve the composition" method:
  which subset of the contested elements (доход в натура, превишение над необлагаемия
  праг) explains the insurable income, alongside the two elements the law has already
  settled (болнични always in, чл. 224 always out - чл. 3, ал. 1 НЕВДПОВ and
  чл. 1, ал. 8, т. 7 НЕВДПОВ respectively). Never settles which contested reading is
  correct: the file's own practice is inferred from at least three usable rows with a
  clear (2/3) majority, and only rows that disagree with THAT are findings
  (F10_in_kind_asymmetry, F10_excess_asymmetry). Where the practice cannot be
  established at all, only the two statutory placements are still checked
  (F1_compensation_in_insurable, F9_sick_pay_out_of_insurable), by enumerating every
  placement of the contested elements rather than assuming one
  (F10_practice_not_establishable names the gap instead of guessing through it).
  Skipped entirely for a row with no accruals for work (чл. 6, ал. 2 КСО - a benefit
  alone creates no insurable income) or sitting at the insurable-income cap (many
  different compositions reach the same capped figure). Gated on the reference having a
  maximum insurable income for the period - without it a capped row and an understated
  one are the same figure, and the threshold for the excess is in another currency
  before 2026 - and on the sheet having NO unrecognised columns at all: an unrecognised accrual or benefit column would make a
  real composition silently unreachable, exactly the false-positive risk that limited
  K1/K3/K4/K7 in k_checker.py - in practice this means a mapping.yaml that declares
  every administrative/breakdown column (row numbers, department, per-fund
  contribution breakdowns already summed into a total the mapping does recognise) as
  `ignore`, and every payment in БРУТО that is no concept under `payments`; without one, a
  real file's incidental columns will commonly block this pass entirely, safely, rather than
  wrongly. With `payments` filled in, a row has one income - its columns, or its БРУТО where
  „Основна“ is the contract salary - or is left to a person, see settled_income().

  F10_in_kind_asymmetry and F10_excess_asymmetry are **partial**: the same two ids
  can also be raised from the TAXABLE base's side (a different composition, over the
  чл. 19, ал. 2 relief - see below), which this script does not compute. Verified
  against test/structural_test.py's own reference implementation directly (not only
  test/generate_wide.py's manifest) across 300 seeds: zero false positives, and every
  miss traced to the taxable-side occurrence of the same id, none to the insurable
  side this script claims.

Left to the model for now, a future increment: F6/F7/F9's remaining piece needs the
same composition method PLUS every placement of the чл. 19, ал. 2 relief enumerated
against it - test/structural_test.py needed several seed-specific bug fixes to get
that combination right even against the synthetic model with fixed column names, and
a wrong compliance finding from a rushed port is worse than the model computing it in
prose. Left to the model permanently, for the same reason K1/K3/K4/K7 are left to
k_checker.py: B2/B3/B6 need a company-specific number (the МОД threshold, or another
employer's declaration) mapping.yaml does not carry; F2/F3/F4 need a birth date or a
labour-category classification no payroll column carries; F8 needs the annual
reconciliation, which one month cannot show; K1/K3/K4/K7/K8 are k_checker.py's own
closed-vocabulary risk.
"""
import argparse
import os
import re
import sys
from collections import Counter, namedtuple
from itertools import combinations

try:
    import openpyxl
except ImportError:                                          # pragma: no cover
    sys.exit("openpyxl is required: pip install -r test/requirements.txt")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import finding as FN                                          # noqa: E402
import preflight as PF                                       # noqa: E402
import rates as R                                             # noqa: E402

SKILL_DIR = os.path.dirname(HERE)

TOL = 0.02                  # money comparisons: two cents, the rounding a chain of
                             # per-row roundings can legitimately accumulate

I1_VERTICAL = "I1_vertical"
I5_SICK_PAY_WITHOUT_DAYS = "I5_sick_pay_without_days"
B1_BELOW_MIN_WAGE = "B1_below_minimum_wage"
B4_ABOVE_MAX_INSURABLE = "B4_cap_from_wrong_period"
B5_INSURABLE_BELOW_MIN_WAGE = "B5_insurable_below_minimum_wage"
F5_TZPB_BELOW_DUE = "F5_tzpb_below_due"
F1_INSURABLE_UNEXPLAINED = "F1_insurable_unexplained"
F1_COMPENSATION_IN_INSURABLE = "F1_compensation_in_insurable"
F9_SICK_PAY_OUT_OF_INSURABLE = "F9_sick_pay_out_of_insurable"
F10_IN_KIND_ASYMMETRY = "F10_in_kind_asymmetry"
F10_EXCESS_ASYMMETRY = "F10_excess_asymmetry"
F10_PRACTICE_NOT_ESTABLISHABLE = "F10_practice_not_establishable"
K2_AMOUNT_IN_DAY_COLUMN = "K2_amount_in_day_column"
I8_DUPLICATED_PEOPLE = "I8_duplicated_people"

# The four day-count concepts preflight.py's CONCEPTS names. A day count is always a
# whole number; a value with a fractional part in one of these means an amount was
# typed where a day count belongs (proverki/k.md's K2) - the same shape
# test/generate_wide.py's m_amount_in_day_column() injects (a sick-pay amount typed
# into "Дни болничен"). Not attempting the proverki.md text's second clause ("or above
# the norm"): the norm varies by contract and this script has no calendar, the same
# reason B1/B5 stand in the sheet's own maximum rather than compute one.
DAY_CONCEPTS = ("отработени дни", "дни отпуск", "дни болничен", "дни майчинство")

# A header carrying one of these words names a BALANCE, an ENTITLEMENT or an AVERAGE,
# not the count of days this row actually states - a different quantity that is
# legitimately fractional (a proportional leave entitlement under чл. 155, ал. 2 КТ,
# 20 x 5/12 = 8.33; an average). preflight.classify()'s substring pass reads a
# DAY_CONCEPTS spelling out of "Остатък дни отпуск" or "Средно отработени дни" just
# the same as out of the plain concept header, so K2 excludes by the header's own
# wording rather than trusting the concept name alone.
K2_HEADER_EXCLUDE = re.compile(r"остатък|полагаем|неизползван|среден|средно|баланс",
                               re.I)

# How far from a whole number a day count may sit and still be read as one. 0.005, not
# the money TOL (0.02): a typed amount always ends in exactly two decimals, so its
# fractional part can be as little as .01 or .99 away from the nearest whole number -
# a threshold of 0.01 or looser missed those at the boundary (172.01 read as "close
# enough" to 172). Two places apply the same rule and must keep applying the same one:
# K2 itself, and the month's working-day norm B1/B5 gate on, which reads a value that
# fails this test as the amount K2 says it is rather than as days.
DAY_TOL = 0.005

# What is insurable under every reading, for the year-boundary half of B4. Neither the
# contested elements nor чл. 224 are here.
ALWAYS_INSURABLE = PF.ALWAYS_INSURABLE
# Words that say a column is a rate, a count or a balance, although the concept it was read
# as is an amount. After a number „дни“ says what the amount is paid for („Болнични, първите
# 2 дни“) and is no unit.
NOT_AN_AMOUNT = re.compile(r"%|процент|(?<!\d)(?<!\d )(?<!два )\bдни\b(?! ?\d)|\bброй\b|"
                           + K2_HEADER_EXCLUDE.pattern, re.I)
SAYS_AMOUNT = re.compile(r"сума|\bлв|eur|евро|€", re.I)
# The supplement, unless it stands after the service: „ДТВ за прослужено време“ is money and
# „Прослужено време за ДТВ“ the years it is worked out from. „Доп. стаж“ is service too.
SUPPLEMENT_FIRST = re.compile(
    r"(?:(?!прослуж|стаж).)*(?:доплащ|възнагражд|добавк|надбавк|\bвъзн\b"
    r"|\bдоп\b(?!\W*стаж)|\bдтв\b|клас)", re.I)
COUNTS_YEARS = re.compile(r"годин|\bгод\b|\(г\.?\)|месец", re.I)
# Not what proves a БРУТО: contributions, taxes, rates, counts. Taken for pay, the 5% for the
# supplementary pension fund is one day's pay in a month of 20 days, and a „№“ of 6 makes up
# what a night pay is short of. But „Нощен труд 25%“ and „Труд в почивни дни“ are pay, so a
# column this matches is still counted wherever that can only leave its row to a person.
NOT_PAY = re.compile(r"вноск|осиг|тзпб|дзпо|пенси|безработиц|\b(?:доо|упф|ппф|зо|озм)\b"
                     r"|\bданък|\bддфл\b|\bставк|\bкоеф|%"
                     r"|№|\bномер|\bкод\b|\bдни\b|\bчас(?:а|ове)?\b|\bгодин", re.I)


def is_amount(concept, header, mapping=None):
    """Whether the name of a column read as `concept` settles that it holds money. The
    company's own mapping does, whatever the header looks like. „клас“ is the one that
    needs asking most: „Прослужено време“ is the pay for length of service in one file and
    the years themselves in the next. False is not „no“ but „the name does not say“ -
    amounts_by_gross() answers from the figures.
    """
    if mapping and (mapping.concept_for(header) or mapping.payment(header) == PF.WITH):
        return True
    if NOT_AN_AMOUNT.search(header):
        return False
    if concept != "клас" or SAYS_AMOUNT.search(header):
        return True
    return bool(SUPPLEMENT_FIRST.match(header)) and not COUNTS_YEARS.search(header)

DEDUCTION_CONCEPTS = ("удръжка доброволно осиг.", "удръжка живот", "удръжка карта")

# The concepts the insurable-income composition needs every one of, to run at all on a
# sheet - see the module docstring for why an unrecognised accrual/benefit column makes
# a real composition silently unreachable.
COMPOSITION_CONCEPTS = ("основна", "клас", "бонус", "платен отпуск", "болнични",
                       "обезщетение чл. 224", "карта работодател",
                       "доброволно здравно осиг. премия", "осиг. доход")
CHILD_RELIEF = ("облекчение деца", "облекчение дете с увреждане")
CONTESTED = ("in_kind", "excess")
# The rows at an earlier year's cap whose accruals are not shown to be their income: named for
# a manual check, named with the columns that decide it, right to the cent with them, and
# named because БРУТО closes with the declared income as well.
STALE_CAP_BY_HAND = ("stale_cap_unsettled", "stale_cap_unread", "stale_cap_fits",
                     "stale_cap_either")
# What is said of an income that is read from БРУТО, and of one whose columns are not its БРУТО.
FROM_GROSS = (". „Основна“ според описа е договорената заплата, затова доходът е БРУТО без "
              "плащанията, върху които според него не се дължат вноски")
WHOLE_GROSS = (". Таванът се дължи, ако всяка сума в БРУТО е в някоя колона")
NOT_CLOSED = ("според описа „Основна“ е начислената за отработеното, а колоните не дават БРУТО: "
              "в него липсва начисление или има сума извън колоните (K1)")
NOT_CLOSED_ANYWHERE = (
    "според описа „Основна“ е начислената за отработеното, а повечето редове с отпуск или "
    "болничен не дават БРУТО — провери дали не е договорената заплата (`base_salary`)")
NO_COMBINATION = ("осигурителният доход не се получава нито с придобивката на реда, нито без "
                  "нея, а дали файлът я осигурява, не се вижда")
_NAMES = {"in_kind": "доходът в натура", "excess": "превишението над необлагаемия праг",
          "sick_pay": "болничните от работодателя (чл. 40, ал. 5 КСО)",
          "comp_224": "обезщетението по чл. 224 КТ"}
_ID_FOR = {"comp_224": F1_COMPENSATION_IN_INSURABLE, "sick_pay": F9_SICK_PAY_OUT_OF_INSURABLE,
           "in_kind": F10_IN_KIND_ASYMMETRY, "excess": F10_EXCESS_ASYMMETRY}


def _num(ws, meta, r):
    if meta is None:
        return None
    v = ws.cell(r, meta["col"]).value
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _figure(v, unread=0):
    """A cell as a number even where it is stored as text („1 700,00 лв.“), else `unread`. For
    what has to be subtracted before БРУТО can be called income: there a figure that is passed
    over accuses a correct row, and one read by mistake only leaves it unsettled."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    m = re.fullmatch(r"\s*(-?[\d\s.,]*\d)\s*(?:лв\.?|eur|евро|€)?\s*", str(v or ""), re.I)
    if not m:
        return 0 if re.fullmatch(r"[\s\-–—]*", str(v or "")) else unread
    whole, dot, cents = re.sub(r"\s", "", m[1]).replace(",", ".").rpartition(".")
    if dot and len(cents) != 3:
        return float(f"{whole.replace('.', '')}.{cents}")
    return float(whole.replace(".", "") + cents)


def _subsets(elements):
    """All subsets of [(name, value)] as [(frozenset(names), sum)]. Ported verbatim
    from test/structural_test.py - the same method, the same rounding.
    """
    out = [(frozenset(), 0.0)]
    for name, v in elements:
        if not v:
            continue
        out += [(frozenset(m | {name}), round(s + v, 2)) for m, s in out]
    return out


def _mostly(votes):
    """What two thirds of the votes say, None where they are split or there are none."""
    if not votes:
        return None
    value, count = Counter(votes).most_common(1)[0]
    return value if count / len(votes) >= 2 / 3 else None


def amounts_by_gross(rows):
    """{concept: True or False} for the columns whose name leaves open whether they hold
    money: True where БРУТО adds up only with them, False where it adds up only without.
    A concept no row settles, or on which the rows disagree, is not in the answer.

    `rows` is [(accruals that are money, {concept: value}, may be outside БРУТО, БРУТО)].
    """
    votes = {}
    for sure, open_, outside, bruto in rows:
        if bruto is None:
            continue
        closing = [names for names, s in _subsets(list(open_.items()) + outside)
                   if abs(round(sure + s, 2) - bruto) <= TOL]
        for concept, value in open_.items():
            inside = {concept in names for names in closing}
            if value and len(inside) == 1:
                votes.setdefault(concept, []).append(inside.pop())
    said = {c: _mostly(v) for c, v in votes.items()}
    return {c: v for c, v in said.items() if v is not None}


def _statutory_misplacements(work_base, insurable, el, tol):
    """Which of the two STATUTE-SETTLED elements (болнични always in, чл. 224 always
    out) sits on the unlawful side of the insurable income, without assuming a
    placement for the CONTESTED elements (in_kind, excess) at all - every combination
    of theirs is tried, and an element is reported only when every combination
    reaching the declared figure puts it on the unlawful side. Ported from
    test/structural_test.py's statutory_misplacements().
    """
    sums = [s for _, s in _subsets([("in_kind", el["in_kind"]), ("excess", el["excess"])])]
    matches = []
    for sick_in in ((True, False) if el["sick_pay"] else (True,)):
        for comp_in in ((False, True) if el["comp_224"] else (False,)):
            base = round(work_base + (el["sick_pay"] if sick_in else 0.0)
                         + (el["comp_224"] if comp_in else 0.0), 2)
            if any(abs(round(base + s, 2) - insurable) <= tol for s in sums):
                matches.append((sick_in, comp_in))
    out = set()
    if matches and el["sick_pay"] and all(not si for si, _ in matches):
        out.add("sick_pay")
    if matches and el["comp_224"] and all(ci for _, ci in matches):
        out.add("comp_224")
    return out


VOUCHER_LAYOUTS = ("before", "after", "inside")


def voucher_layouts(danak, base, voucher_tax, tax_rate, relief=0):
    """Where this row's own tax figures allow the voucher tax to be, out of: taken before
    the subtotal, taken after it, already inside „ДДФЛ“.

    Only the taxable base tells the third from the first two: a „ДДФЛ“ of 10% of the base
    does not contain it, one of 10% plus the voucher tax does. Where neither holds, or
    the base is not there, all three stay possible - a column that says „данък ваучери“
    and a net short of nothing is then either an unwithheld tax or one counted in the
    column beside it, and the row alone cannot say which.

    `relief` is the child relief the file shows in a column of its own. Some files state
    the base before it and some after, so the tax may be 10% of either.
    """
    if None in (danak, base, tax_rate):
        return VOUCHER_LAYOUTS
    plain = {round(b * tax_rate / 100.0, 2) for b in (base, max(0.0, base - relief))}
    without = any(abs(danak - p) <= TOL for p in plain)
    included = any(abs(danak - round(p + voucher_tax, 2)) <= TOL for p in plain)
    if included and not without:
        return ("inside",)
    if without and not included:
        return ("before", "after")
    return VOUCHER_LAYOUTS


def _net_chain(row, layout):
    """The two figures the row's chain must close at under one voucher-tax layout:
    (НЕТО преди удръжки, НЕТО за изплащане), None for a level with a missing input."""
    v = row["voucher_tax"]
    pre = net = None
    if None not in (row["bruto"], row["lichni"], row["danak"]):
        pre = round(row["bruto"] - row["lichni"] - row["danak"]
                    - (v if layout == "before" else 0), 2)
    if row["neto_pre"] is not None:
        net = round(row["neto_pre"] - row["deductions"]
                    - (v if layout == "after" else 0), 2)
    return pre, net


def _closes(row, layout):
    pre, net = _net_chain(row, layout)
    if row["neto_pre"] is None and None not in (pre, row["neto"]):
        # No subtotal in the file: the final net alone, straight from БРУТО.
        net = pre - row["deductions"] - (row["voucher_tax"] if layout == "after" else 0)
        return abs(round(row["neto"] - net, 2)) <= TOL
    return (None not in (pre, net, row["neto_pre"], row["neto"])
            and abs(row["neto_pre"] - pre) <= TOL and abs(row["neto"] - net) <= TOL)


def voucher_tax_column(candidates, tax_rate):
    """(the column that is the voucher tax or None, the columns that still may be) among
    those whose header may name it or something beside it. `candidates` is [(column, the
    sheet's rows with that column as the tax)].

    The nets answer, each row with one vote. A column two thirds of them close only with is
    the tax. One that all of them close without is not, or not one withheld here. Anything
    between leaves the column open, and no figure may be called due over it: the one row that
    closes with it may be the only one the tax was withheld from this month, or one short by
    the same amount for another reason. So does a second column that some row closes with.
    """
    said = []
    for col, rows in candidates:
        votes = [bool(sheet_voucher_layouts([row], tax_rate))
                 for row in rows if abs(row["voucher_tax"]) > TOL
                 and (sheet_voucher_layouts([row], tax_rate) or _closes(row, "inside"))]
        said.append((col, votes))
    closing = [(col, votes) for col, votes in said if any(votes)]
    if len(closing) == 1 and _mostly(closing[0][1]):
        return closing[0][0], []
    return None, [col for col, votes in said if any(votes) or not votes]


def sheet_voucher_layouts(rows, tax_rate):
    """The layouts this sheet demonstrably uses: every one that some row closes under
    while closing under none of the others its own tax figures allow. A row that closes
    only as „inside“ proves it when its „ДДФЛ“ says so too, not when nothing does.
    """
    out = set()
    for row in rows:
        if abs(row["voucher_tax"]) <= TOL:
            continue
        own = voucher_layouts(row["danak"], row["base"], row["voucher_tax"], tax_rate,
                              row["relief"])
        closed = [x for x in own if _closes(row, x)]
        if row["neto_pre"] is None and closed == ["before", "after"]:
            closed = ["after"]               # with no subtotal the two are one
        if len(closed) == 1 and (closed[0] != "inside" or own == ("inside",)):
            out.add(closed[0])
    return out


def vertical_findings(sheet, row, layouts, tax_rate):
    """(findings, unwithheld): I1 for one row - the two levels of the chain, each compared
    against every voucher-tax layout still possible for the row. `layouts` is what the
    sheet uses. The voucher tax may be negative: a refund of what was withheld in excess.

    A net short of exactly nothing for a voucher tax the row states is not yet a wrong
    net: чл. 65, ал. 18 ЗДДФЛ gives the employer until the end of the next month. Where
    other rows show the file does withhold it, the row is reported and no figure is
    called due; where none does, `unwithheld` is True and the coverage names the row.

    A wrong subtotal under a net that closes from the right one is one wrong cell, and
    one finding: reported again at the second level it would ask for a net pay computed
    from the figure the first finding has just called wrong.
    """
    ref = f"{sheet}!{row['row']}"
    possible = own = ("none",)
    taxed = abs(row["voucher_tax"]) > TOL
    if taxed:
        own = voucher_layouts(row["danak"], row["base"], row["voucher_tax"], tax_rate,
                              row["relief"])
        if not row["tax_sure"]:                # then the net may owe it nothing
            own = tuple(dict.fromkeys(own + ("inside",)))
        possible = tuple(x for x in own if x in layouts) or own
    out, unwithheld = [], False
    for level, stated_name, formula, tax_in in (
            (0, "НЕТО преди удръжки", "БРУТО − лични вноски − данък", "before"),
            (1, "НЕТО за изплащане", "НЕТО преди удръжки − удръжките", "after")):
        stated = row["neto_pre"] if level == 0 else row["neto"]
        due = {x: _net_chain(row, x)[level] for x in possible}
        if stated is None or None in due.values():
            continue
        matched = tuple(x for x in possible if abs(stated - due[x]) <= TOL)
        if not matched and out:
            matched = tuple(
                x for x in possible if abs(stated - round(
                    due[x] - row["neto_pre"] + _net_chain(row, x)[0], 2)) <= TOL)
        if matched:
            possible = matched
            continue
        if taxed and abs(stated - _net_chain(row, "inside")[level]) <= TOL:
            if not layouts:
                unwithheld = True
                continue
            # A refund is owed to the person, and the deadline for paying a tax in is not
            # a deadline for giving one back.
            said = (f"без да е удържан данъкът върху ваучерите {row['voucher_tax']:.2f}, "
                    f"който другите редове показват удържан. Не е нарушение, ако се удържа "
                    f"до края на следващия месец (чл. 65, ал. 18 ЗДДФЛ) — виж следващата "
                    f"ведомост" if row["voucher_tax"] > 0 else
                    f"без да е добавен възстановеният данък върху ваучерите "
                    f"{-row['voucher_tax']:.2f}, който редът показва. Провери дали е "
                    f"изплатен отделно")
            out.append(FN.make_finding(
                I1_VERTICAL, sheet=sheet, row=row["row"], stated=stated, due=None,
                text=f"{ref}: {stated_name} е {stated:.2f}, {said}"))
            continue
        figures = {}
        tax_said = f"данък ваучери {row['voucher_tax']:.2f}" if row["tax_sure"] else (
            f"„{row['tax_header']}“ {row['voucher_tax']:.2f} (ако е данък за сметка на лицето)")
        for x in possible:
            figures.setdefault(due[x], formula + (f" − {tax_said}" if x == tax_in else ""))
        said = " или ".join(f"{f} = {v:.2f}" for v, f in figures.items())
        if len(figures) > 1:
            said += (" — кое от двете, зависи от това къде файлът показва данъка върху "
                     "ваучерите, а от него самия не се вижда")
        out.append(FN.make_finding(
            I1_VERTICAL, sheet=sheet, row=row["row"], stated=stated,
            due=next(iter(figures)) if len(figures) == 1 else None,
            text=f"{ref}: {stated_name} е {stated:.2f}, а {said}"))
    # Closed only as „already inside ДДФЛ“, which neither its own tax figures nor any
    # other row shows: the same question, not an answer to it.
    if not out and possible == ("inside",) and own != possible and "inside" not in layouts:
        unwithheld = True
    return out, unwithheld


def row_income(accruals, comp_224, benefits, unread, bruto):
    """(income, ways) of a row whose accruals are its income, or None where the sheet does
    not show that they are.

    They are where БРУТО is their sum to the cent, with the чл. 224 pay, with or without the
    benefits, which a file may count in БРУТО or not, and with at most two of `unread`, the
    [(header, amount)] of the columns nobody has named: an unmapped night pay is still pay.
    `ways` are all the choices of those that close it: what they hold may be insurable or
    not, and a БРУТО that also closes without them, or with a card of the same amount, has
    not said which.

    check() asks the same of the declared figure. A БРУТО that closes with it too, and with an
    amount nobody has named, does not say that the whole of the accruals was earned: a leaver
    paid for the notice as much as the days of leave taken is right, and closes both ways. To
    ask that, the чл. 224 pay may stand beside the БРУТО too: a question accuses nobody.

    The accruals are never made to close by leaving the чл. 224 pay out. A leaver paid for as
    many unused days as the days of leave taken has the two in the same amount, so „Основна“
    with the whole contract salary closes too, although a part of it was not earned.

    None is not „wrong“ but „look at it by hand“. „Основна“ may be the contract salary, БРУТО
    may be short of an accrual or of a deduction for absence, or hold a payment that is in no
    column. Rules that worked out which of these it was - from the days, from the tax and the
    net, from the other rows - were tried, and every review of them found correct rows accused
    or wrong ones passed over.
    """
    if bruto is None:
        return None
    income = round(accruals, 2)
    gaps = [round(bruto - income - comp_224 - s, 2) for _, s in _subsets(benefits)]
    ways = [way for terms in (0, 1, 2) for way in combinations(unread, terms)
            if any(abs(gap - sum(v for _, v in way)) <= TOL for gap in gaps)]
    return (income, ways) if ways else None


Income = namedtuple("Income", "amount source closes why")


def settled_income(base_salary, pay, gross, comp_224, benefits, basic, away, whole_month,
                   confirmed):
    """The one income of a row in a file whose mapping says what its БРУТО holds:
    Income(amount, "columns" or "gross", whether the accruals close to БРУТО, None), or with no
    source and the reason, and then a person works it out. It is never two incomes to choose
    from: whichever of them the row declares would look right.

    `pay` is the accruals and `gross` БРУТО without what the mapping says is in it and is no
    insurable pay. `comp_224` and `benefits` are the amounts of which it does not say whether
    БРУТО holds them. `basic` is the part of `pay` that a contract salary overstates, `away`
    says that the row has leave or sick pay beside it, `whole_month` that it has no absence at
    all, and `confirmed` that the net follows from БРУТО.

    Where „Основна“ is what was earned, the columns are the income. Where it is the contract
    salary they are only on a row that closes, and what was not earned is known from БРУТО
    alone. So БРУТО has to be whole there: no more than the columns give, which would be money
    in no column, and no less than a contract salary can explain, which is a missing accrual.
    """
    if gross is None:
        return Income(None, None, False, "редът няма БРУТО")
    # чл. 224 pay beside БРУТО closes nothing on a contract salary: paid for as many days as
    # the leave taken, the two are one amount, see row_income().
    places = (comp_224,) if base_salary == PF.CONTRACT else (comp_224, 0)
    closes = any(row_income(pay, x, benefits, [], gross) for x in places)
    if base_salary == PF.ACCRUED:
        return Income(pay, "columns", closes, None)
    if closes and away and basic > TOL:
        return Income(None, None, True, (
            "редът има отпуск или болничен, а колоните дават точно БРУТО. С договорена заплата "
            "в „Основна“ биха дали повече: или тук „Основна“ е начислената, или в БРУТО има "
            "сума, която описът не брои в него"))
    if closes:
        return Income(pay, "columns", True, None)
    if not confirmed:
        return Income(None, None, False, "нетото не следва от БРУТО")
    if comp_224 or any(v for _, v in benefits):
        return Income(None, None, False, (
            "описът не казва дали обезщетението по чл. 224 КТ или придобивката на реда е в "
            "БРУТО (`in_gross`) или извън него (`beside_gross`)"))
    if gross > pay + TOL:
        return Income(None, None, False, "в БРУТО има сума, която не е в описана колона")
    if whole_month or gross < pay - basic - TOL:
        return Income(None, None, False, (
            "в БРУТО липсва начисление (K1): колоните дават повече, а договорената заплата не "
            "обяснява разликата"))
    return Income(gross, "gross", False, None)


def net_confirms(row):
    """Whether the row's net pay follows from its БРУТО, up to the subtotal where the file has
    one: the deductions after it say nothing about БРУТО."""
    if row["neto_pre"] is None:
        return any(_closes(row, x) for x in VOUCHER_LAYOUTS)
    due = [_net_chain(row, x)[0] for x in VOUCHER_LAYOUTS]
    return None not in due and any(abs(row["neto_pre"] - x) <= TOL for x in due)


def stale_cap_finding(sheet, row, year, stated, income, max_insurable, exact, sick_pay,
                      late=(0.0, ""), note=None):
    """B4 for a figure that is exactly an earlier period's cap, on a row whose income
    exceeds it. `income` is row_income()'s; `exact` says that nothing more can be insurable,
    so below the new cap the income is the due figure and not only a floor. At the new cap
    more income changes nothing. `note` is what the text says of an income that rests on БРУТО
    and not on columns that add up to it: then no figure is called due.

    Nor is one where only pay that may be for an earlier month takes the row past the old cap:
    `late` is (its amount, its name), and then the row may be right. What the text calls due
    is what the finding carries.
    """
    capped = income >= max_insurable - TOL
    amount, name = late
    past_work = bool(amount) and round(income - amount, 2) <= stated + TOL
    due = (min(max_insurable, income)
           if (exact or capped) and not past_work and not note else None)
    text = (f"{sheet}!{row}: осигурителен доход {stated:.2f} е точно максималният за "
            f"предходен период, при доход за осигуряване {'' if exact else 'поне '}"
            f"{income:.2f}; за {year} г. максималният е {max_insurable:.2f}")
    if due is not None:
        text += f", дължимо {due:.2f}"
    elif not past_work and not capped:
        text += f", дължимо поне {income:.2f}"
    if note:
        text += note
    if sick_pay and abs(round(income - sick_pay, 2) - stated) < 0.005:
        # The same figure with two causes. Which one it is changes what is corrected in
        # the software, not what is owed.
        text += (f". Същото число се получава и ако болничните от работодателя "
                 f"({sick_pay:.2f}) са пропуснати от основата (F9) — дължимото е едно и "
                 f"също, причината се проверява")
    if past_work:
        text += (f". Над стария таван го качва само {name} ({amount:.2f}): ако е за труд от "
                 f"минал период, той се разпределя към месеците, в които е положен (чл. 6, "
                 f"ал. 2 КСО), и редът може да е верен")
    return FN.make_finding(B4_ABOVE_MAX_INSURABLE, sheet=sheet, row=row, stated=stated,
                           due=due, basis=FN.cap_basis(year), text=text)


def check(path, mapping=None, kid=None, group=None, tzpb=None):
    """(findings, coverage): findings as a list of dicts, coverage as one dict per
    sheet describing how many rows this script actually evaluated against how many
    are there - never writes, reads the workbook once, values only.

    A finding says what is wrong; coverage says what was looked at, which a reader
    cannot get from the findings alone - a clean sheet and an unevaluated one both
    raise nothing. The insurable-income composition pass in particular is gated on
    the whole sheet (any unrecognised column blocks it entirely, see the module
    docstring) and skips individual rows at the cap or with no accruals for work -
    both silent before this return value existed.
    """
    mapping = mapping or PF.Mapping()
    data = PF.analyse(path, mapping, kid, group, tzpb)
    problems = PF.payment_problems(data)
    if problems:
        raise PF.MappingError("; ".join(problems))
    wb = openpyxl.load_workbook(path, data_only=True)
    findings = []
    coverage = []

    flat = R.load_flat(SKILL_DIR)
    employer_no_tzpb = flat.get("employer_no_tzpb_pct")
    tax_rate = flat.get("tax_rate_pct")
    declared_tzpb = tzpb if tzpb is not None else mapping.tzpb

    for s in data["sheets"]:
        if s["header_row"] is None or not s["first_row"]:
            coverage.append(dict(sheet=s["name"], rows_total=0,
                                 skip_reason="no header row found"))
            continue
        ws = wb[s["name"]]
        last = (s["totals_row"] - 1) if s["totals_row"] else ws.max_row
        if last < s["first_row"]:
            coverage.append(dict(sheet=s["name"], rows_total=0,
                                 skip_reason="no data row found"))
            continue
        known = s["known"]
        sheet_cov = dict(sheet=s["name"], rows_total=last - s["first_row"] + 1,
                         composition_ran=False, composition_gate_reason=None,
                         composition_rows_evaluated=0,
                         composition_rows_skipped_no_work=0,
                         composition_rows_skipped_at_cap=0,
                         composition_rows_skipped_no_value=0,
                         stale_cap_check=None, stale_cap_unsettled=[],
                         stale_cap_unread={}, stale_cap_fits=[], stale_cap_either={},
                         base_salary=mapping.base_salary, from_gross=[], by_hand={},
                         payments=PF.listed_payments(s),
                         left_out=[], voucher_tax_unwithheld=[],
                         voucher_tax_read=None, voucher_tax_open=[],
                         min_wage_gate=None)
        coverage.append(sheet_cov)

        year = min_wage = max_insurable = None
        other_caps, stale_caps = [], []
        if s["period"]:
            year, month = s["period"]
            min_wage = R.for_period(SKILL_DIR, "min_wage_month", year, month)
            max_insurable = R.for_period(SKILL_DIR, "max_insurable", year, month)
            other_caps = R.other_periods_in_year(SKILL_DIR, "max_insurable", year, month)
            # Earlier years' caps, for a year with one regime. Kept apart from
            # other_caps on purpose: that list is enough to raise B4 on a bare match,
            # which is safe for a figure like 2111.64 and is not for 2300.00 - a round
            # number somebody can simply earn. These are raised only where the row's own
            # income exceeds them.
            if max_insurable is not None and not other_caps:
                stale_caps = [c for c in
                              R.earlier_periods(SKILL_DIR, "max_insurable", year, month)
                              if c < max_insurable - TOL]

        # B1/B5 only compare against the full МРЗ for a row working full time -
        # чл. 1, ал. 2 НСОРЗ prorates the minimum for contracted part-time work, and
        # this sheet may not say who is full-time except by comparison. Neither has a
        # public-holiday calendar to compute the true month norm (see the module
        # docstring), so the highest declared hours on the sheet stands in for "full
        # time" instead: the *mode* was tried first and rejected - in a small office
        # where nobody that month has zero leave or sick days, the most common day
        # count is itself a partial one, and comparing against it still produced false
        # positives at scale against test/generate_wide.py. The max is right whenever
        # at least one row that month is undiminished, which a full working month
        # almost always has one of.
        hours_meta = known.get("часове на ден")
        full_time_hours = None
        if hours_meta is not None:
            hours_values = [_num(ws, hours_meta, r) for r in range(s["first_row"], last + 1)]
            hours_values = [h for h in hours_values if h is not None]
            if hours_values:
                full_time_hours = max(hours_values)

        # The worked-day half of the same gate needs the month's working-day norm, and
        # the sheet does carry it - just not in any one column. Someone employed the
        # whole month has отработени + отпуск + болничен + майчинство = the norm,
        # whatever mix of the four they had, so the largest such SUM on the sheet is
        # the norm as soon as ONE row was employed all month. The highest "отработени
        # дни" alone - the proxy this replaces - needed a far stronger condition, one
        # row with no leave and no sick day AT ALL, and across test/generate_wide.py's
        # 3000 seeds eleven sheets had nobody like that: the sheet's own maximum was
        # itself short of the norm, and a row sitting exactly on it was compared
        # against the full МРЗ with its own pay legitimately prorated below it. Eleven
        # false positives (ten B1, one B5), and the reason the nightly deep run had
        # been red since 2026-09-07. Seed 339, July: 21 worked days + 2 sick out of
        # a 23-day norm, with основна prorated to 584.42 - under that month's МРЗ.
        # A sum is never below its own first term, so this estimate is never below the
        # one it replaces: it can only silence a comparison, never open a new one.
        #
        # A fractional value in a day column is an amount typed where a day count
        # belongs (K2 below reports it), not a day count, so it contributes nothing to
        # the sum it appears in - counting seed 339's 161.02 sick "days" would read
        # that month as a 181-day one and gate the whole sheet off instead.
        days_meta = known.get("отработени дни")
        norm_metas = [m for m in (known.get(c) for c in DAY_CONCEPTS)
                      if m is not None and not K2_HEADER_EXCLUDE.search(m["header"])]
        full_month_days = None
        if norm_metas:
            row_totals = []
            for r in range(s["first_row"], last + 1):
                values = [_num(ws, m, r) for m in norm_metas]
                values = [v for v in values
                          if v is not None and abs(v - round(v)) <= DAY_TOL]
                if values:
                    row_totals.append(sum(values))
            if row_totals:
                full_month_days = max(row_totals)

        # Unpaid leave counted in with the days worked: then nobody's days say that they
        # worked the whole month, and pay under the minimum wage may be the right one.
        if days_meta is not None and PF.counts_unpaid_leave(days_meta["header"]):
            sheet_cov["min_wage_gate"] = days_meta["header"]

        rows = range(s["first_row"], last + 1)
        unread = [(c, str(ws.cell(s["header_row"], c).value).strip())
                  for c in range(1, (ws.max_column or 1) + 1)
                  if str(ws.cell(s["header_row"], c).value or "").strip() in s["unknown"]]

        def chain_row(r, tax=known.get("данък ваучери"), tax_sure=True):
            """What I1 reads of one row, with the column `tax` as the voucher tax."""
            return dict(
                row=r, tax_sure=tax_sure,
                tax_header=None if tax_sure else tax["header"],
                bruto=_num(ws, known.get("бруто"), r),
                lichni=_num(ws, known.get("лични вноски"), r),
                danak=_num(ws, known.get("данък"), r),
                base=_num(ws, known.get("данъчна основа"), r),
                neto_pre=_num(ws, known.get("нето преди удръжки"), r),
                neto=_num(ws, known.get("нето"), r),
                relief=sum(_num(ws, known.get(c), r) or 0 for c in CHILD_RELIEF),
                voucher_tax=_num(ws, tax, r) or 0,
                deductions=sum(_num(ws, known.get(c), r) or 0
                               for c in DEDUCTION_CONCEPTS))

        tax_column, tax_open = known.get("данък ваучери"), []
        if tax_column is None:
            may_be = [dict(col=c, header=h) for c, h in unread if PF.may_be_voucher_tax(h)
                      and any(_num(ws, dict(col=c), r) for r in rows)]
            asked = [(m, [chain_row(r, m, False) for r in rows]) for m in may_be]
            tax_column, tax_open = voucher_tax_column(asked, tax_rate)
            if tax_column:
                sheet_cov["voucher_tax_read"] = tax_column["header"]
                unread.remove((tax_column["col"], tax_column["header"]))
            else:
                for m, taxed in asked:
                    with_it = [x["row"] for x in taxed if sheet_voucher_layouts([x], tax_rate)]
                    sheet_cov["voucher_tax_open"].append((m["header"], with_it, [
                        x["row"] for x in taxed if abs(x["voucher_tax"]) > TOL
                        and x["row"] not in with_it and _closes(x, "inside")]))

        def tax_row(r):
            """The row with its voucher tax. Of several columns that may be it, the one the
            row closes with; else the one that leaves the least of its net unexplained.
            Their order in the sheet says nothing."""
            if not tax_open:
                return chain_row(r, tax_column)
            ways = [chain_row(r, m, False) for m in tax_open]
            return min([w for w in ways if abs(w["voucher_tax"]) > TOL] or ways, key=lambda w: len(
                vertical_findings(s["name"], w, set(), tax_rate)[0]))

        chain = {r: tax_row(r) for r in rows}
        layouts = set() if tax_open else sheet_voucher_layouts(chain.values(), tax_rate)

        def value(concept, r):
            return _num(ws, known.get(concept), r) or 0

        # What the mapping says БРУТО holds: `owing` is pay, `free` owes no contributions or is
        # a benefit, which owes them by the file's own practice and not by standing there.
        placed = {c: mapping.payment(known[c]["header"]) for c in PF.PLACED if c in known}
        owing = s["payments"][PF.WITH]
        free = s["payments"][PF.WITHOUT] + [
            known[c] for c, place in placed.items() if place in (PF.WITHOUT, PF.IN_GROSS)]
        doubtful = s["doubtful"]

        def paid(columns, r):
            return round(sum(_figure(ws.cell(r, m["col"]).value) for m in columns), 2)

        def gross(r):
            """БРУТО without what the mapping says is in it and is no pay."""
            v = _num(ws, known.get("бруто"), r)
            return None if v is None else round(v - paid(free, r), 2)

        def outside_gross(r):
            """What БРУТО may hold or not, for all the mapping says: (чл. 224, benefits)."""
            read = [(c, 0 if placed.get(c) or c not in known else
                     _figure(ws.cell(r, known[c]["col"]).value)) for c in PF.PLACED]
            return read[0][1], read[1:]

        # Whether an accrual column holds money: from its name, or from БРУТО where the name
        # leaves it open. One that neither settles is not added to an income, and closes the
        # composition pass: added, a „Прослужено време“ in years is wrong on every row of
        # one kind of file, and dropped it is wrong on every row of the other.
        accruals = {c: known[c] for c in ALWAYS_INSURABLE if c in known}
        open_ = [c for c, m in accruals.items()
                 if not is_amount(c, m["header"], mapping) and any(value(c, r) for r in rows)]
        settled_amounts = amounts_by_gross([
            (sum(value(c, r) for c in accruals if c not in open_) + paid(owing, r),
             {c: value(c, r) for c in open_},
             [(PF.COMPENSATION_224, outside_gross(r)[0])] + outside_gross(r)[1],
             gross(r)) for r in rows]) if open_ else {}
        left_out = {c: settled_amounts.get(c) for c in open_
                    if settled_amounts.get(c) is not True}
        sheet_cov["left_out"] = [(accruals[c]["header"], said)
                                 for c, said in left_out.items()]
        insurable = [c for c in accruals if c not in left_out]

        if stale_caps:
            sheet_cov["stale_cap_check"] = (
                "known" if "основна" in insurable and "осиг. доход" in known else "none")
        ignored = [(c, str(ws.cell(s["header_row"], c).value).strip())
                   for c in range(1, (ws.max_column or 1) + 1)
                   if mapping.ignored(ws.cell(s["header_row"], c).value or "")]

        def paid_in(columns, r, bruto):
            """[(header, amount)] of the columns that may hold a part of this row's БРУТО: not
            a deduction shown with a minus, nor more than the БРУТО itself."""
            read = [(h, _figure(ws.cell(r, c).value)) for c, h in columns]
            return [(h, v) for h, v in read if 0 < v <= (bruto or 0)]

        def accrued(r):
            return round(sum(value(c, r) for c in insurable) + paid(owing, r), 2)

        def late_in(r):
            """(amount, name) of the row's pay that may be for an earlier month: a bonus, and
            whatever the mapping lists as a payment - „Премия“ and „Тринадесета заплата“ are
            bonuses too, and last month's overtime is paid in this one as often."""
            parts = [("бонусът", value("бонус", r) if "бонус" in insurable else 0)] + [
                (f"„{m['header']}“", paid([m], r)) for m in owing]
            parts = [(name, v) for name, v in parts if v]
            return round(sum(v for _, v in parts), 2), " и ".join(name for name, _ in parts)

        def unnamed_in(r):
            return [h for c, h in unread if _figure(ws.cell(r, c).value)]

        def away_in(r):
            return any(value(c, r) > TOL for c in ("платен отпуск", "болнични"))

        def basic_in(r):
            return round(sum(value(c, r) for c in ("основна", "клас") if c in insurable), 2)

        def income_of(r):
            """settled_income() of the row, None where the mapping has no `payments`."""
            if not mapping.base_salary:
                return None
            why = None
            unnamed, unread_as = unnamed_in(r), [
                m["header"] for m in owing + free
                if _figure(ws.cell(r, m["col"]).value, None) is None]
            asked = [m for m in doubtful if _figure(ws.cell(r, m["col"]).value)]
            if unnamed:
                why = "не са описани " + ", ".join(f"„{h}“" for h in unnamed)
            elif unread_as:
                why = f"„{unread_as[0]}“ не е записано като число"
            elif asked:
                why = f"„{asked[0]['header']}“ е в `{asked[0]['list']}`, а {asked[0]['why']}"
            if why:
                return Income(None, None, False, why)
            days = _num(ws, days_meta, r) if days_meta else None
            whole_month = (not away_in(r) and not sheet_cov["min_wage_gate"]
                           and None not in (days, full_month_days)
                           and days >= full_month_days - DAY_TOL)
            return settled_income(mapping.base_salary, accrued(r), gross(r), *outside_gross(r),
                                  basic_in(r), away_in(r), whole_month, net_confirms(chain[r]))

        own = {r: income_of(r) for r in rows}
        # The rows with leave or sick pay say whether „Основна“ is what was earned. Where most
        # of them do not close, the company has ticked the wrong word, or БРУТО is wrong all
        # over: nobody is accused on the strength of that word.
        denied = mapping.base_salary == PF.ACCRUED and _mostly(
            [own[r].closes for r in rows if own[r].source and away_in(r)
             and basic_in(r) > TOL]) is False

        def by_hand(why, r):
            held = sheet_cov["by_hand"].setdefault(why, [])
            if r not in held:
                held.append(r)
            if r in over_cap:           # it is over the cap, and by how much is not known
                findings[over_cap[r]]["due"] = None

        def from_gross(r):
            if own[r] and own[r].source == "gross" and r not in sheet_cov["from_gross"]:
                sheet_cov["from_gross"].append(r)

        def set_aside(r):
            """[(what it is called, sum)] of every one or two amounts of the row that the
            mapping leaves in `ignore`. One may be a payment that its lists have missed."""
            held = [(h, abs(_figure(ws.cell(r, c).value))) for c, h in ignored]
            return [(" и ".join(f"„{h}“" for h, _ in way), round(sum(v for _, v in way), 2),
                     any(NOT_PAY.search(h) for h, _ in way))
                    for n in (1, 2) for way in combinations([x for x in held if x[1]], n)]

        def missed_payment(r, incomes, stated):
            """Why a person has to look, where such amounts are all that one of `incomes` is
            over the declared one by: if they are a payment, the row is right. Else None."""
            names = [name for x in incomes for name, v, _ in set_aside(r)
                     if x > stated + TOL and abs(round(x - v, 2) - stated) <= TOL]
            return names and (
                f"доходът се получава точно без {' или '.join(dict.fromkeys(names))}, което "
                f"описът оставя в `ignore`. Ако е плащане в БРУТО, мястото му е в `payments`")

        stale_rows = {}         # row -> (the income of its B4, what the text says of it)
        at_least = set()        # those of them whose income is only a floor
        over_cap = {}           # row -> index of its B4 in `findings`

        def settle_old_cap(r, pay, bruto, osig):
            """A row at an earlier year's cap whose income income_of() has worked out, or has
            said why it is not known. Of an income that is not over that cap there is nothing
            to say here: what it is short or over is F1, in the second pass."""
            income = own[r]
            if income.source is None:
                if max(pay, bruto or 0) > osig + TOL:
                    sheet_cov["stale_cap_unsettled"].append(r)
                by_hand(income.why, r)
            elif income.closes:
                if pay > osig + TOL:
                    stale_rows[r] = (pay, None)
            elif income.source == "columns":
                # What was earned, by the mapping, and БРУТО does not agree with it.
                if pay > osig + TOL and denied:
                    sheet_cov["stale_cap_unsettled"].append(r)
                    by_hand(NOT_CLOSED_ANYWHERE, r)
                elif min(pay, bruto) > osig + TOL:
                    at_least.add(r)
                    stale_rows[r] = (min(pay, bruto), (
                        f". Колоните дават {pay:.2f}, а БРУТО {bruto:.2f} — провери и защо не "
                        f"се събират (K1)"))
                elif pay > osig + TOL:
                    sheet_cov["stale_cap_unsettled"].append(r)
                    by_hand(NOT_CLOSED, r)
            elif income.amount > osig + TOL:
                missed = missed_payment(r, [income.amount], osig)
                if missed:
                    sheet_cov["stale_cap_unsettled"].append(r)
                    by_hand(missed, r)
                    return
                from_gross(r)
                at_least.add(r)
                # A contribution or a rate is no payment, whatever list it is in.
                least = min([income.amount] + [
                    x for x in (round(income.amount - v, 2) for _, v, no_pay in set_aside(r)
                                if not no_pay) if x > osig + TOL])
                stale_rows[r] = (least, FROM_GROSS + (
                    ", и без сума от `ignore`, която може да е такова плащане"
                    if least < income.amount else "") + WHOLE_GROSS)
            elif abs(income.amount - osig) <= TOL:
                from_gross(r)       # right, and that has to be said where nothing else is run

        for r in range(s["first_row"], last + 1):
            osnovna = _num(ws, known.get("основна"), r)
            osig = _num(ws, known.get("осиг. доход"), r)
            vnoski_rab = _num(ws, known.get("вноски раб-л"), r)
            dni_bolnichen = _num(ws, known.get("дни болничен"), r)
            dni_maichinstvo = _num(ws, known.get("дни майчинство"), r)
            bolnichni = _num(ws, known.get("болнични"), r)
            ref = f"{s['name']}!{r}"

            # --- K2: an amount typed into a column meant for days -------------
            # DAY_TOL rather than the money TOL, for the reason given at its
            # definition; the norm estimate above reads the same rule the same way.
            #
            # preflight.classify()'s substring pass reads "дни отпуск" out of
            # "Остатък дни отпуск" or "Полагаеми дни отпуск" (a leave BALANCE or
            # ENTITLEMENT, legitimately fractional under чл. 155, ал. 2 КТ's
            # proportional accrual - 20 x 5/12 = 8.33) and "отработени дни" out of
            # "Средно отработени дни" (an average). Those are a different quantity
            # from the concept, not a typo, so K2_HEADER_EXCLUDE skips them by the
            # header's own wording - found by adversarial review asking exactly this
            # question, not by any suite here.
            for concept in DAY_CONCEPTS:
                meta = known.get(concept)
                if meta is None or K2_HEADER_EXCLUDE.search(meta["header"]):
                    continue
                v = _num(ws, meta, r)
                if v is not None and abs(v - round(v)) > DAY_TOL:
                    findings.append(FN.make_finding(
                        K2_AMOUNT_IN_DAY_COLUMN, sheet=s["name"], row=r,
                        text=f"{ref}: „{meta['header']}“ ({concept}) е {v:.2f} — "
                             f"дробна част в колона за дни означава, че там е "
                             f"въведена сума, не брой дни",
                    ))

            # --- I1: vertical reconciliation ---------------------------------
            vertical, unwithheld = vertical_findings(s["name"], chain[r], layouts,
                                                     tax_rate)
            findings += vertical
            if unwithheld and not tax_open:
                sheet_cov["voucher_tax_unwithheld"].append(r)

            # --- I5, narrow: sick pay accrued with zero sick days ------------
            if bolnichni and bolnichni > TOL and dni_bolnichen == 0:
                findings.append(FN.make_finding(
                    I5_SICK_PAY_WITHOUT_DAYS, sheet=s["name"], row=r,
                    text=f"{ref}: болнични от работодателя {bolnichni:.2f}, но "
                         f"дни болничен е 0",
                ))

            # A row's own hours below the sheet's modal (full-time) hours, or its own
            # worked days below the modal (full-month) days, means B1/B5 cannot
            # compare it against the full МРЗ without the missing fraction - skip
            # rather than prorate a number this script was not given.
            row_hours = _num(ws, hours_meta, r) if hours_meta is not None else None
            row_days = _num(ws, days_meta, r) if days_meta is not None else None
            part_time = (
                sheet_cov["min_wage_gate"] is not None
                or (full_time_hours is not None and row_hours is not None
                 and row_hours < full_time_hours - TOL)
                or (full_month_days is not None and row_days is not None
                    and row_days < full_month_days - TOL))

            # --- B1: основна below the minimum wage --------------------------
            if (not part_time and min_wage is not None and osnovna is not None
                    and osnovna < min_wage - TOL):
                findings.append(FN.make_finding(
                    B1_BELOW_MIN_WAGE, sheet=s["name"], row=r,
                    stated=osnovna, due=min_wage,
                    text=f"{ref}: основна {osnovna:.2f} под МРЗ {min_wage:.2f} "
                         f"за периода",
                ))

            # --- B5: осиг. доход below the minimum wage -----------------------
            if (not part_time and min_wage is not None and osig is not None
                    and osig < min_wage - TOL):
                findings.append(FN.make_finding(
                    B5_INSURABLE_BELOW_MIN_WAGE, sheet=s["name"], row=r,
                    stated=osig, due=min_wage,
                    text=f"{ref}: осигурителен доход {osig:.2f} под МРЗ "
                         f"{min_wage:.2f} за периода",
                ))

            # --- B4: осиг. доход above the maximum insurable income, or capped at a
            # neighbouring period's threshold instead of this period's own ----------
            if max_insurable is not None and osig is not None:
                if osig > max_insurable + TOL:
                    over_cap[r] = len(findings)
                    findings.append(FN.make_finding(
                        B4_ABOVE_MAX_INSURABLE, sheet=s["name"], row=r,
                        stated=osig, due=max_insurable, basis=FN.cap_basis(year),
                        text=f"{ref}: осигурителен доход {osig:.2f} над "
                             f"максималния {max_insurable:.2f} за периода",
                    ))
                elif osig < max_insurable - TOL and any(
                        abs(osig - oc) < TOL for oc in other_caps):
                    findings.append(FN.make_finding(
                        B4_ABOVE_MAX_INSURABLE, sheet=s["name"], row=r,
                        stated=osig, due=max_insurable, basis=FN.cap_basis(year),
                        text=f"{ref}: осигурителен доход {osig:.2f} съвпада с "
                             f"максималния за друг период, не {max_insurable:.2f} "
                             f"за този",
                    ))
                elif sheet_cov["stale_cap_check"] == "known" and any(
                        abs(osig - c) < 0.005 for c in stale_caps):
                    pay, bruto = accrued(r), gross(r)
                    apart = paid_in(unread + ignored, r, bruto)
                    shown = row_income(pay, *outside_gross(r), [
                        x for x in paid_in(unread, r, bruto) if not NOT_PAY.search(x[0])], bruto)
                    comp_224, benefits = outside_gross(r)
                    either = {frozenset(way): way for inside in {comp_224, 0} for way in (
                        row_income(osig, inside, benefits, apart, bruto) or (0, []))[1] if way}
                    # Or beside the amounts that the accruals themselves needed to close.
                    for way in shown[1] if shown else ():
                        rest = [x for x in apart if x not in way]
                        for part in (p for n in (1, 2) for p in combinations(rest, n)):
                            if abs(pay - sum(v for _, v in part) - osig) <= TOL:
                                either.setdefault(frozenset(way + part), way + part)
                    if own[r] and not unnamed_in(r) and not (
                            mapping.base_salary == PF.CONTRACT and own[r].source == "columns"):
                        settle_old_cap(r, pay, bruto, osig)
                    elif shown and shown[0] > osig + TOL and either:
                        # Right if a part of „Основна“ was not earned, wrong if all of it was.
                        sheet_cov["stale_cap_either"][r] = (
                            shown[0], [[h for h, _ in way] for way in either.values()])
                    elif shown is None:
                        # Not its income - unless nothing on the sheet reaches the old cap,
                        # in БРУТО or in a column of either kind, and there is no question.
                        could = round(pay + sum(v for _, v in apart), 2)
                        if max(could, bruto or 0) > osig + TOL:
                            sheet_cov["stale_cap_unsettled"].append(r)
                            if own[r]:
                                by_hand(own[r].why, r)
                        elif could >= osig - TOL:
                            sheet_cov["stale_cap_fits"].append(r)
                    elif shown[0] > osig + TOL:
                        # A payment nobody has named, as large as the leave pay: „Основна“
                        # may hold the leave already, and what else БРУТО needs to close may
                        # be pay or not. Of the incomes this leaves over the old cap, the
                        # smallest is all that is certain.
                        leave = value("платен отпуск", r)
                        less = leave and row_income(pay - leave, *outside_gross(r), apart, bruto)
                        possible = [round(less[0] + sum(v for _, v in part), 2)
                                    for way in (less[1] if less else ())
                                    for n in range(len(way)) for part in combinations(way, n)]
                        least = min((x for x in possible if x > osig + TOL), default=pay)
                        if least < pay:
                            at_least.add(r)
                            pay = least
                        stale_rows[r] = (pay, None)
                    else:
                        # What the mapping leaves aside proves no income, and may be some.
                        _, ways = row_income(pay, *outside_gross(r), apart, bruto)
                        over = [[h for h, _ in way] for way in ways
                                if pay + sum(v for _, v in way) > osig + TOL]
                        if over:
                            sheet_cov["stale_cap_unread"][r] = over

            # --- F5: ТЗПБ extracted below the declared rate -------------------
            # Skipped on sick/maternity days: the employer's total there also carries
            # the ЗО по т. 5 contribution on МОД (F9), which this algebra would
            # misread as part of ТЗПБ.
            has_sick_or_maternity = bool(dni_bolnichen) or bool(dni_maichinstvo)
            if (declared_tzpb is not None and employer_no_tzpb is not None
                    and vnoski_rab is not None and osig and osig > TOL
                    and not has_sick_or_maternity):
                implied_tzpb = round(vnoski_rab / osig * 100.0 - employer_no_tzpb, 4)
                if implied_tzpb < declared_tzpb - 0.05:
                    findings.append(FN.make_finding(
                        F5_TZPB_BELOW_DUE, sheet=s["name"], row=r,
                        stated=implied_tzpb, due=declared_tzpb,
                        text=f"{ref}: изведен ТЗПБ {implied_tzpb:.2f}% под "
                             f"декларирания {declared_tzpb:.2f}%",
                    ))

        # --- I8: duplicated people ------------------------------------------
        # A copy-pasted row, not two different people who happen to share a name:
        # flagged only when the name AND бруто/осиг. доход/нето all agree exactly,
        # the same way F1/F9/F10 above never print the name column's own content
        # (preflight.py's own rule: the name column is not reproduced in a report).
        name_meta = known.get("име")
        if (name_meta is not None and "бруто" in known and "осиг. доход" in known
                and "нето" in known):
            seen = {}
            for r in range(s["first_row"], last + 1):
                name = ws.cell(r, name_meta["col"]).value
                if not isinstance(name, str) or not name.strip():
                    continue
                key_name = " ".join(name.split()).casefold()
                bruto_r = _num(ws, known.get("бруто"), r)
                osig_r = _num(ws, known.get("осиг. доход"), r)
                neto_r = _num(ws, known.get("нето"), r)
                if None in (bruto_r, osig_r, neto_r):
                    continue
                fig = (bruto_r, osig_r, neto_r)
                # One finding per repeated row, not one per EARLIER match: three
                # identical rows are one copy-pasted error repeated twice, not three
                # things to fix, the same "one cause, not N findings" principle
                # otchet.md states for the report as a whole - so stop at the first
                # match instead of reporting against every earlier occurrence.
                for other_r, other_fig in seen.get(key_name, []):
                    if all(abs(a - b) <= TOL for a, b in zip(fig, other_fig)):
                        findings.append(FN.make_finding(
                            I8_DUPLICATED_PEOPLE, sheet=s["name"], row=r,
                            text=f"{s['name']}!{r}: същото име и същите "
                                 f"бруто/осиг. доход/нето като ред {other_r} — "
                                 f"може да е копиран ред, а може и да са две "
                                 f"лица със същото име и еднакво заплащане; "
                                 f"провери преди да заключиш",
                        ))
                        break
                seen.setdefault(key_name, []).append((r, fig))

        # --- F1/F10/F9(insurable)/F1(compensation): insurable-income composition --
        # A second pass, over every row again: the file's practice for the contested
        # elements can only be inferred after every row's own composition is solved
        # once. See the module docstring for the method and its two hard limits
        # (nothing decided at the cap, nothing decided without accruals for work).
        # The first gate is the cap itself: with no maximum insurable income for the
        # period, „capped“ and „declared too low“ are the same figure.
        # A column that may hold no money is a gate too, see `left_out`.
        # One that the nets have shown to be the voucher tax is not unrecognised any more.
        unknown = len(s["unknown"]) - bool(sheet_cov["voucher_tax_read"])
        # A concept whose only column the mapping lists as another payment is not missing: the
        # rows with an amount in it are for a person, and the others have none.
        missing = [c for c in COMPOSITION_CONCEPTS if c not in known
                   and c not in {m["concept"] for m in doubtful}]
        if (not missing and not unknown
                and max_insurable is not None and not left_out):
            sheet_cov["composition_ran"] = True
            if sheet_cov["stale_cap_check"]:
                sheet_cov["stale_cap_check"] = "full"
            social_threshold = flat.get("social_expense_threshold_eur")
            rows_data = []
            for r in range(s["first_row"], last + 1):
                osnovna_c = _num(ws, known.get("основна"), r) or 0.0
                klas_c = _num(ws, known.get("клас"), r) or 0.0
                bonus_c = _num(ws, known.get("бонус"), r) or 0.0
                leave_c = _num(ws, known.get("платен отпуск"), r) or 0.0
                columns = round(osnovna_c + klas_c + bonus_c + leave_c + paid(owing, r), 2)
                work_base = columns
                el = {
                    "in_kind": _num(ws, known.get("карта работодател"), r) or 0.0,
                    "excess": 0.0,
                    "sick_pay": _num(ws, known.get("болнични"), r) or 0.0,
                    "comp_224": _num(ws, known.get("обезщетение чл. 224"), r) or 0.0,
                }
                if own[r] and own[r].source == "gross":
                    # The employer's sick pay is in БРУТО and has its own place in `el`.
                    work_base = round(own[r].amount - el["sick_pay"], 2)
                premium = _num(ws, known.get("доброволно здравно осиг. премия"), r) or 0.0
                if premium and social_threshold is not None:
                    el["excess"] = round(max(0.0, premium - social_threshold), 2)
                osig_c = _num(ws, known.get("осиг. доход"), r)
                if osig_c is None:
                    sheet_cov["composition_rows_skipped_no_value"] += 1
                    continue
                at_cap = any(abs(osig_c - c) < 0.005
                             for c in [max_insurable] + other_caps)
                no_work = work_base <= 0
                inside_unique = None
                if not at_cap and not no_work and not (own[r] and own[r].source is None):
                    matches = [mask for mask, sm in
                              _subsets([(k, el[k]) for k in CONTESTED])
                              if abs(round(work_base + el["sick_pay"] + sm, 2)
                                    - osig_c) <= TOL]
                    if len(matches) == 1:
                        inside_unique = matches[0]
                rows_data.append(dict(row=r, work_base=work_base, el=el, columns=columns,
                                      insurable=osig_c, at_cap=at_cap,
                                      no_work=no_work, inside_unique=inside_unique))

            def practice_for(el_name):
                sample = [el_name in d["inside_unique"] for d in rows_data
                         if d["inside_unique"] is not None and d["el"][el_name]]
                if len(sample) < 3:
                    return None, len(sample)
                return _mostly(sample), len(sample)

            def count_row(r):
                sheet_cov["composition_rows_evaluated"] += 1
                from_gross(r)

            practice = {}
            for el_name in CONTESTED:
                said, size = practice_for(el_name)
                practice[el_name] = said
                if said is None and any(d["el"][el_name] for d in rows_data):
                    findings.append(FN.make_finding(
                        F10_PRACTICE_NOT_ESTABLISHABLE, sheet=s["name"], row=None,
                        text=f"{s['name']}: практиката на файла за "
                             f"{_NAMES[el_name]} в осигурителния доход не може да "
                             f"се изведе от самия файл ({size} използваеми реда)",
                    ))

            for d in rows_data:
                if d["no_work"]:
                    sheet_cov["composition_rows_skipped_no_work"] += 1
                    continue
                if d["at_cap"]:
                    sheet_cov["composition_rows_skipped_at_cap"] += 1
                    continue                # B4 already covers the cap
                if any(d["row"] in sheet_cov[k] for k in STALE_CAP_BY_HAND):
                    continue                # not known to be all its income, see row_income()
                income = own[d["row"]]
                if income and income.source is None:
                    by_hand(income.why, d["row"])
                    continue
                by_columns = income is None or income.closes
                el = d["el"]
                practice_clear = not any(el[k] and practice[k] is None
                                        for k in CONTESTED)
                allowed = {k for k in CONTESTED if practice[k] and el[k]}
                allowed_sum = round(sum(el[k] for k in allowed), 2)
                inside_expected = allowed | ({"sick_pay"} if el["sick_pay"] else set())
                expected_insurable = round(d["work_base"] + el["sick_pay"]
                                          + allowed_sum, 2)
                ref = f"{s['name']}!{d['row']}"

                due_insurable = min(expected_insurable, max_insurable)

                # A cap carried over the year boundary. Two ways to know the row's income
                # exceeds it. What is insurable under every reading alone does - decided
                # in the first pass, nothing about the file's practice matters, and what
                # this pass adds is the exact due figure. Or it takes a contested element
                # to get past the cap: then only an established practice says it is
                # inside, decided below, where the row would otherwise be called
                # unexplained while the old cap explains it.
                stale = (s["name"], d["row"], year, d["insurable"], expected_insurable,
                         max_insurable, practice_clear, el["sick_pay"], late_in(d["row"]))
                note = None if by_columns else (
                    FROM_GROSS + WHOLE_GROSS if income.source == "gross" else "")
                if d["row"] in stale_rows:
                    amount, note = stale_rows[d["row"]]
                    if d["row"] in at_least:
                        stale = (*stale[:4], amount, max_insurable, False, *stale[7:])
                    count_row(d["row"])
                    findings.append(stale_cap_finding(*stale, note=note))
                    continue

                # Before a row whose columns are not its БРУТО is accused, or one that a contract
                # salary closes only because such an amount is as large as what was not earned:
                # what the mapping has left aside may be all that is wrong, and it is the mapping.
                possible = [round(d["work_base"] + el["sick_pay"] + sm, 2)
                            for names, sm in _subsets([(k, el[k]) for k in CONTESTED])
                            if all(practice[k] is None or not el[k]
                                   or (k in names) == practice[k] for k in CONTESTED)]
                explained = any(abs(x - d["insurable"]) <= TOL for x in possible)
                why = None
                if not by_columns and explained and income.source == "columns":
                    why = NOT_CLOSED
                elif income and not explained and (
                        not by_columns or mapping.base_salary == PF.CONTRACT):
                    why = missed_payment(d["row"], possible, d["insurable"]) or (
                        NOT_CLOSED_ANYWHERE if denied else None)
                # Wrong whatever the file does with its benefits, and by how much depends on it.
                if income and not (why or explained or practice_clear or d["row"] in over_cap
                                   or _statutory_misplacements(d["work_base"], d["insurable"],
                                                               el, TOL)):
                    why = NO_COMBINATION
                if why:
                    by_hand(why, d["row"])
                    continue
                count_row(d["row"])

                # Declared over the cap, on a row whose own income does not reach it: B4
                # named the cap as the due figure before the composition was known.
                over = d["row"] in over_cap
                # The cap is due only if the income reaches it: whether a benefit lifts it there
                # is not known, or the columns do and БРУТО does not.
                if over and income and max_insurable - TOL > (
                        due_insurable if by_columns or income.source == "gross" else
                        min(due_insurable, gross(d["row"]))):
                    findings[over_cap[d["row"]]]["due"] = None
                if over and practice_clear and due_insurable < max_insurable - TOL:
                    findings[over_cap[d["row"]]] = FN.make_finding(
                        B4_ABOVE_MAX_INSURABLE, sheet=s["name"], row=d["row"],
                        stated=d["insurable"], due=due_insurable if by_columns else None,
                        basis=FN.cap_basis(year),
                        text=f"{ref}: осигурителен доход {d['insurable']:.2f} над "
                             f"максималния {max_insurable:.2f} за периода, а по "
                             + ("съставките на реда" if by_columns or income.source ==
                                "columns" else "БРУТО") + f" е {due_insurable:.2f}",
                    )

                if practice_clear and abs(d["insurable"] - expected_insurable) > TOL:
                    added = [k for k, v in el.items()
                            if v and k not in inside_expected
                            and abs(round(expected_insurable + v, 2)
                                    - d["insurable"]) <= TOL]
                    removed = [k for k in inside_expected
                              if abs(round(expected_insurable - el[k], 2)
                                    - d["insurable"]) <= TOL]
                    if len(added) == 1:
                        k = added[0]
                        findings.append(FN.make_finding(
                            _ID_FOR[k], sheet=s["name"], row=d["row"],
                            text=f"{ref}: {_NAMES[k]} ({el[k]:.2f}) е вътре в "
                                 f"осигурителния доход, докато другите редове го "
                                 f"оставят вън",
                        ))
                    elif len(removed) == 1:
                        k = removed[0]
                        findings.append(FN.make_finding(
                            _ID_FOR[k], sheet=s["name"], row=d["row"],
                            text=f"{ref}: {_NAMES[k]} ({el[k]:.2f}) е вън от "
                                 f"осигурителния доход, докато другите редове го "
                                 f"включват",
                        ))
                    elif any(abs(d["insurable"] - c) < 0.005
                             and expected_insurable > c + TOL for c in stale_caps):
                        findings.append(stale_cap_finding(*stale, note=note))
                    elif not over:          # B4 already carries this row's due figure
                        limit = (f", ограничено до максималния {max_insurable:.2f}"
                                 if due_insurable < expected_insurable else "")
                        text = (f"{ref}: осигурителният доход {d['insurable']:.2f} не съвпада "
                                f"с работната база {d['work_base']:.2f} плюс допустимото по "
                                f"практиката на файла ({expected_insurable:.2f}){limit}")
                        if not by_columns and income.source == "gross":
                            text = (f"{ref}: осигурителният доход {d['insurable']:.2f} не "
                                    f"съвпада с дохода по БРУТО, който с допустимото по "
                                    f"практиката на файла е {expected_insurable:.2f}{limit}"
                                    f"{FROM_GROSS}, а колоните дават {d['columns']:.2f}. "
                                    f"Провери и дали в БРУТО не липсва начисление (K1)")
                        elif not by_columns:
                            text += (f". „Основна“ според описа е начислената, но колоните не "
                                     f"дават БРУТО ({gross(d['row']):.2f}) — провери и него (K1)")
                        findings.append(FN.make_finding(
                            F1_INSURABLE_UNEXPLAINED, sheet=s["name"], row=d["row"],
                            stated=d["insurable"], due=due_insurable if by_columns else None,
                            text=text))
                elif el["sick_pay"] or el["comp_224"]:
                    wrong_side = _statutory_misplacements(d["work_base"],
                                                          d["insurable"], el, TOL)
                    if "sick_pay" in wrong_side:
                        findings.append(FN.make_finding(
                            F9_SICK_PAY_OUT_OF_INSURABLE, sheet=s["name"], row=d["row"],
                            text=f"{ref}: {_NAMES['sick_pay']} "
                                 f"({el['sick_pay']:.2f}) е вън от осигурителния "
                                 f"доход {d['insurable']:.2f} — нито една "
                                 f"комбинация от спорните елементи го достига с "
                                 f"тях вътре",
                        ))
                    if "comp_224" in wrong_side:
                        findings.append(FN.make_finding(
                            F1_COMPENSATION_IN_INSURABLE, sheet=s["name"], row=d["row"],
                            text=f"{ref}: {_NAMES['comp_224']} "
                                 f"({el['comp_224']:.2f}) е вътре в осигурителния "
                                 f"доход {d['insurable']:.2f} — нито една "
                                 f"комбинация от спорните елементи го достига без "
                                 f"него",
                        ))
        else:
            for r, (income, note) in stale_rows.items():
                findings.append(stale_cap_finding(
                    s["name"], r, year, _num(ws, known.get("осиг. доход"), r), income,
                    max_insurable, False, value("болнични", r), late_in(r), note))
            reasons = []
            if max_insurable is None:
                reasons.append("няма максимален осигурителен доход за периода в "
                               "references/stavki/ — ред на тавана не се различава от "
                               "занижен")
            if missing:
                reasons.append("липсващи понятия: " + ", ".join(missing))
            if unknown:
                reasons.append(f"{unknown} неразпознати колони")
            reasons += [f"„{h}“ не е сума — БРУТО се затваря без нея" if said is False else
                        f"не се вижда дали „{h}“ е сума — обяви колоната в mapping.yaml"
                        for h, said in sheet_cov["left_out"]]
            sheet_cov["composition_gate_reason"] = "; ".join(reasons)
    return findings, coverage


def left_to_a_person(coverage):
    """{sheet: the rows whose income nobody has settled}, for the line that says nothing is
    found: a sheet with such rows is not a clean one."""
    out = {}
    for c in coverage:
        if c.get("skip_reason"):
            continue
        held = {r for k in STALE_CAP_BY_HAND if k != "stale_cap_fits" for r in c[k]}
        held.update(r for rows in c["by_hand"].values() for r in rows)
        if held:
            out[c["sheet"]] = sorted(held)
    return out


def report(path, findings, coverage=()):
    L = [f"# B/F/I/K — `{os.path.basename(path)}`\n",
         "Само механичните проверки, изброени в докстринга на скрипта; останалите "
         "от групите остават на анализа.\n"]
    left = left_to_a_person(coverage)
    if left:
        L.append("**За ръчна проверка**, защото доходът не се вижда от самия лист — причините "
                 "са в „Обхват“: " + "; ".join(
                     f"„{sheet}“, редове {_listed(rows)}" for sheet, rows in left.items()) + ".\n")
    if not findings:
        L.append("Друго не е намерено." if left else "Нищо не е намерено.")
        return "\n".join(L) + "\n"
    by_sheet = {}
    for f in findings:
        by_sheet.setdefault(f["sheet"], []).append(f)
    for sheet, items in by_sheet.items():
        L.append(f"\n## Лист „{sheet}“\n")
        for f in items:
            L.append(f"- **{f['id']}** {f['text']}")
    return "\n".join(L) + "\n"


def _listed(rows, most=20):
    return ", ".join(map(str, rows[:most])) + (
        f" и още {len(rows) - most}" if len(rows) > most else "")


def coverage_report(coverage):
    """How many rows this script actually evaluated, per sheet - not a percentage
    (otchet.md's "Без процент на покритие" applies here just as much as to the model's
    own report: a denominator like "86 checks" is not uniform across files, and this
    script only ever claims the mechanical subset anyway). Counts only: found, ran,
    skipped and why.
    """
    L = ["\n## Обхват\n"]
    for c in coverage:
        L.append(f"\n### Лист „{c['sheet']}“\n")
        if c.get("skip_reason"):
            L.append(f"- {c['skip_reason']} — този лист не е обходен от скрипта")
            continue
        L.append(f"- редове с данни: {c['rows_total']}")
        if c["voucher_tax_read"]:
            L.append(f"- „{c['voucher_tax_read']}“ е четена като удържания данък върху "
                     f"ваучери: нетото се затваря само с нея")
        for header, with_it, without in c["voucher_tax_open"]:
            also = "".join(f" или с „{h}“" for h, rows, _ in c["voucher_tax_open"]
                           if h != header and set(rows) & set(with_it))
            L.append(f"- не се вижда дали „{header}“ е данък върху ваучери за сметка на лицето: "
                     + (f"нетото се затваря само с тази колона{also} на редове "
                        f"{_listed(with_it)}"
                        + (f", а на редове {_listed(without)} без нея" if without else "")
                        if with_it else "нетата на листа не показват да е удържан")
                     + ". Ако е, срокът е краят на следващия месец (чл. 65, ал. 18 ЗДДФЛ); "
                       "обяви колоната в mapping.yaml")
        if c["voucher_tax_unwithheld"]:
            L.append(f"- данък върху ваучери, който не се вижда в нетото: редове "
                     f"{_listed(c['voucher_tax_unwithheld'])}. Нетото не е променено с него, "
                     f"а „ДДФЛ“ не показва, че е вътре. За удържане срокът е краят на "
                     f"следващия месец (чл. 65, ал. 18 ЗДДФЛ) — виж следващата ведомост, "
                     f"преди да съдиш; сума с минус е данък за връщане на лицето")
        if c["min_wage_gate"]:
            L.append(f"- минималната работна заплата и минималният осигурителен доход (B1/B5) "
                     f"не са сравнени: „{c['min_wage_gate']}“ брои и неплатения отпуск, затова "
                     f"не се вижда кой е работил целия месец")
        if c["stale_cap_unsettled"]:
            L.append(f"- таван, останал от предходна година (B4): неустановено за редове "
                     f"{_listed(c['stale_cap_unsettled'])}. Осигурителният доход е точно "
                     f"старият таван, а разпознатите съставки не дават БРУТО, затова не се вижда "
                     f"какъв е доходът: „Основна“ може да е договорената заплата, БРУТО може да "
                     f"изпуска начисление (K1) или да е намалено с удръжка, да съдържа сума в "
                     f"неразпозната или пренебрегната колона, да не включва обезщетението по "
                     f"чл. 224 КТ или да не е записано като число. Сметни дохода ръчно: ако е "
                     f"над стария таван, редът е осигурен по него")
        for r, ways in c["stale_cap_unread"].items():
            names = " или с ".join(" и ".join(f"„{h}“" for h in way) for way in ways)
            L.append(f"- таван, останал от предходна година (B4): неустановено за ред {r}. "
                     f"Осигурителният доход е точно старият таван и разпознатите съставки не го "
                     f"надхвърлят, но с {names} го надхвърлят. Ако "
                     f"върху тази сума се дължат вноски, таванът е стар; ако не се дължат, редът "
                     f"е верен")
        for r, (income, ways) in c["stale_cap_either"].items():
            names = " или с ".join(" и ".join(f"„{h}“" for h in way) for way in ways)
            L.append(f"- таван, останал от предходна година (B4): неустановено за ред {r}. "
                     f"Осигурителният доход е точно старият таван, а разпознатите съставки дават "
                     f"{income:.2f}. БРУТО обаче се затваря и с декларирания доход, заедно с "
                     f"{names}. Ако „Основна“ е договорената заплата и част от нея не е "
                     f"изработена, редът е верен; ако е начислената за месеца, таванът е стар")
        L += PF.payments_said(c["base_salary"], c["payments"])
        if c["from_gross"]:
            L.append(f"- доходът на редове {_listed(sorted(c['from_gross']))} е взет от БРУТО, "
                     f"защото колоните с договорената заплата дават повече. Начисление, което липсва "
                     f"и в БРУТО, и в осигурителния доход, от тези редове не личи (K1)")
        for why, held in c["by_hand"].items():
            L.append(f"- за ръчна проверка, редове {_listed(sorted(held))}: {why}")
        if any(c[k] for k in STALE_CAP_BY_HAND if k != "stale_cap_fits") and not c[
                "base_salary"]:
            L.append("- повечето такива редове се решават, ако дружеството каже веднъж в "
                     "mapping.yaml, под `payments`, какво показва „Основна“ и върху кои "
                     "плащания в БРУТО не се дължат вноски")
        if not c["composition_ran"]:
            L.append(f"- съставът на осигурителния доход (F1/F9/F10) не е проверен "
                     f"за целия лист — {c['composition_gate_reason']}")
            if c["stale_cap_check"] == "known":
                L.append("- таван, останал от предходна година (B4): сравнен само с "
                         "разпознатите начисления — доход в неразпозната колона може да "
                         "крие още такива редове"
                         + "".join(f"; „{h}“ не е добавена" for h, said in c["left_out"]
                                   if said is None))
            elif c["stale_cap_check"] == "none":
                L.append("- таван, останал от предходна година (B4): не е проверен — "
                         "няма колона с начисленията, срещу които да се сравни")
            continue
        evaluated = c["composition_rows_evaluated"]
        skipped_no_work = c["composition_rows_skipped_no_work"]
        skipped_cap = c["composition_rows_skipped_at_cap"]
        skipped_no_value = c["composition_rows_skipped_no_value"]
        unsettled = sum(len(c[k]) for k in STALE_CAP_BY_HAND)
        left = {r for held in c["by_hand"].values() for r in held}.difference(
            *(c[k] for k in STALE_CAP_BY_HAND))
        L.append(f"- съставът на осигурителния доход: {evaluated} от "
                 f"{c['rows_total']} реда проверени"
                 + (f"; {skipped_no_work} без начисления за труд (чл. 6, ал. 2 КСО)"
                    if skipped_no_work else "")
                 + (f"; {skipped_cap} на тавана (много съставки водят до същата сума)"
                    if skipped_cap else "")
                 + (f"; {skipped_no_value} без стойност в „Осигурителен доход“"
                    if skipped_no_value else "")
                 + (f"; {unsettled} на стария таван, чиито съставки сами не показват дохода"
                    if unsettled else "")
                 + (f"; {len(left)} за ръчна проверка" if left else ""))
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
        tzpb = float(a.tzpb) if a.tzpb is not None else None
        findings, coverage = check(a.workbook, mapping, a.kid, a.group, tzpb)
    except PF.MappingError as exc:
        print(f"описът на плащанията (`payments`) не може да се ползва: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:                                  # noqa: BLE001
        print(f"файлът не може да бъде прочетен: {exc}", file=sys.stderr)
        return 2

    text = report(a.workbook, findings, coverage) + coverage_report(coverage)
    if a.out:
        with open(a.out, "w", encoding="utf8") as f:
            f.write(text)
        print(f"докладът е записан в {a.out}")
    else:
        print(text)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
