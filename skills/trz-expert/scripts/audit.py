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
  exceed the old cap. An unrecognised column can only add to those accruals, never take
  away, so the comparison runs on every sheet with an „основна“ column; what needs the
  composition pass is only the exact due figure below the new cap, and a row that gets
  past the old one on a contested element. БРУТО keeps the sum honest: „Основна“ is the
  contract salary in some files, printed beside the prorated pay, and where the accruals
  add up to more than БРУТО only БРУТО itself is income - see row_income(). It also says
  whether a „Прослужено време“ is the pay or the years, see amounts_by_gross().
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
  `ignore`; without one, a real file's incidental columns will commonly block this
  pass entirely, safely, rather than wrongly.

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
from collections import Counter
from itertools import combinations

try:
    import openpyxl
    from openpyxl.utils import get_column_letter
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

# What is insurable under every reading, for the year-boundary half of B4: pay for work
# and paid leave (чл. 1, ал. 1 НЕВДПОВ) and the employer's sick pay (чл. 3, ал. 1).
# Neither the contested elements nor чл. 224 are here.
ALWAYS_INSURABLE = ("основна", "клас", "бонус", "платен отпуск", "болнични")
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
# Contributions and the income they are due on are no part of БРУТО, whoever reads them. What
# the employer pays into a voluntary fund is a benefit, and may be.
A_CONTRIBUTION = re.compile(
    r"^(?!.*(?:доброволн|\bдпо\b|\bдзо\b)).*(?:вноск|осигуровк|тзпб|дзпо|\bдоо\b|"
    r"\bосиг\w*\.? доход)", re.I)
COUNTS_YEARS = re.compile(r"годин|\bгод\b|\(г\.?\)|месец", re.I)


def is_amount(concept, header, mapping=None):
    """Whether the name of a column read as `concept` settles that it holds money. The
    company's own mapping does, whatever the header looks like. „клас“ is the one that
    needs asking most: „Прослужено време“ is the pay for length of service in one file and
    the years themselves in the next. False is not „no“ but „the name does not say“ -
    amounts_by_gross() answers from the figures.
    """
    if mapping and mapping.concept_for(header):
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
# Benefits a file may or may not count in БРУТО.
BENEFITS = ("карта работодател", "доброволно здравно осиг. премия")
CHILD_RELIEF = ("облекчение деца", "облекчение дете с увреждане")
CONTESTED = ("in_kind", "excess")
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


def _figure(v):
    """A cell as a number even where it is stored as text („1 700,00 лв.“), else 0. For what
    has to be subtracted before БРУТО can be called income: there a figure that is passed
    over accuses a correct row, and one read by mistake only leaves it unsettled."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    m = re.fullmatch(r"\s*(-?[\d\s.,]*\d)\s*(?:лв\.?|eur|евро|€)?\s*", str(v or ""), re.I)
    if not m:
        return 0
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
    """(column, sure) among columns whose header may name the voucher tax or something
    beside it. `candidates` is [(column, the sheet's rows with that column as the tax)].

    The nets answer, each row with one vote. A column most of them close only with is the
    tax. One that most close without is not, or not one withheld here: (None, True). Where
    no row shows either, or they are split, the column comes back with False and no figure
    may be called due over it. One row is not enough against the others: a deduction of the
    same amount in one of them would accuse every row that is right.
    """
    said = []
    for col, rows in candidates:
        votes = [True if sheet_voucher_layouts([row], tax_rate) else False
                 for row in rows if abs(row["voucher_tax"]) > TOL
                 and (sheet_voucher_layouts([row], tax_rate) or _closes(row, "inside"))]
        said.append((col, _mostly(votes)))
    proven = [col for col, tax in said if tax]
    if len(proven) == 1:
        return proven[0], True
    undecided = [col for col, tax in said if tax is not False]
    return (undecided[0], False) if undecided else (None, True)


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


def beside_gross(rows):
    """The columns that are no part of БРУТО: some row closes without them, and none closes
    only with them. `rows` is [(accruals, may be outside БРУТО, {column: value}, БРУТО)]."""
    votes = {}
    for accruals, outside, values, bruto in rows:
        if bruto is None:
            continue
        gaps = [round(bruto - accruals - s, 2) for _, s in _subsets(outside)]
        without = any(abs(gap) <= TOL for gap in gaps)
        for col, v in values.items():
            if v and (without or any(abs(gap - v) <= TOL for gap in gaps)):
                votes.setdefault(col, []).append(not without)
    return {col for col, inside in votes.items() if not any(inside)}


def closings(accruals, outside, unnamed, taken, bruto):
    """[(off, added)]: the ways the accruals become БРУТО to the cent with columns nobody has
    named - at most one taken off, a deduction for absence, and at most two added."""
    gaps = [round(bruto - accruals - s, 2) for _, s in _subsets(outside)]
    ways = [(0.0, unnamed)] + [(a, unnamed[:i] + unnamed[i + 1:])
                               for i, a in enumerate(unnamed)] + [(a, unnamed) for a in taken]
    return [(off, round(sum(c), 2)) for off, others in ways for n in (0, 1, 2)
            for c in combinations(others, n)
            if any(abs(gap + off - sum(c)) <= TOL for gap in gaps)]


def row_income(accruals, comp_224, benefits, unread, ignored, taken, bruto):
    """(income, basis, maybe): what the row shows to be insurable under every reading, what
    that rests on, and how much more may be insurable in columns nobody has named.

    `unread` are the amounts of the unrecognised columns, `ignored` those of the columns the
    company's mapping leaves aside. It leaves them out of the comparison and not of БРУТО.
    `taken` are the negative ones of both, as positive figures.

    "accruals": `accruals` is that income. БРУТО is exactly it, with or without the чл. 224
        pay and the benefits, which a file may count in БРУТО or not, and with at most two
        amounts the script could not name (`unread`, the positive ones: a deduction for
        absence would turn a contract salary into one) - an unmapped night pay is still pay.
    "partial": the accruals fit in БРУТО and something else is there too, or there is no
        БРУТО. The income is not less than them, if they are accruals at all, less what an
        unnamed column takes off: a deduction for absence beside an unnamed payment leaves
        БРУТО above the accruals by the difference of the two.
    "gross": they do not fit. Either „Основна“ is the contract salary printed beside the
        prorated pay and the sum means nothing, or БРУТО leaves an accrual out (K1). Both
        readings leave БРУТО itself, less everything in it that may owe no contributions:
        that much is income either way.
    """
    income = round(accruals, 2)
    if bruto is None:
        return income, "partial", 0
    outside = [("обезщетение чл. 224", comp_224)] + benefits
    gaps = [round(bruto - income - s, 2) for _, s in _subsets(outside)]
    for terms in (0, 1, 2):
        for extra in (round(sum(c), 2) for c in combinations(unread, terms)):
            if any(abs(gap - extra) <= TOL for gap in gaps):
                return income, "accruals", extra
    apart = sum(v for _, v in outside)
    if income <= round(bruto - comp_224, 2) + TOL:
        unnamed = unread + ignored
        # What closes БРУТО is in it. Where nothing does, it may hold all there is room for.
        closing = closings(income, outside, unnamed, taken, bruto)
        income = round(income - max([off for off, _ in closing] + [sum(taken)]), 2)
        fills = [added for _, added in closing]
        maybe = max(fills) if fills else min(sum(unnamed), max(0, bruto - apart - income))
        return income, "partial", round(maybe, 2)
    return round(bruto - apart - sum(unread) - sum(ignored), 2), "gross", 0


def pay_by_days(salary, service, rest, worked, norms):
    """[(pay, norm)]: what the row earned if „Основна“ is the contract salary, every way of
    rounding a day's rate and of printing the pay for length of service."""
    out = []
    for norm in norms:
        if worked is None or not 0 <= worked < norm:
            continue
        for by_rate in (False, True):
            part = lambda v: round(round(v / norm, 2) * worked, 2) if by_rate else (  # noqa: E731
                round(v * worked / norm, 2))
            out += [(round(pay + rest, 2), norm)
                    for pay in {part(salary) + service, part(salary) + part(service)}]
    return out


def income_by_days(salary, service, rest, worked, norms, outside, unread, bruto):
    """(income, worked, norm, maybe) where БРУТО shows that „Основна“ is the contract salary:
    the salary for the days worked, with the row's other accruals (`rest`), is БРУТО to the
    cent.
    None where it is not, or where two readings give two incomes.

    `service` is the pay for length of service, printed for the whole month or for the days.
    `outside` may or may not be in БРУТО, and so may one unread column - one and not two as
    in row_income(), because every extra term makes a match by accident likelier. Its amount
    is `maybe`: that it is in БРУТО does not say whether it owes contributions. That the
    figures do not match proves nothing: a day's rate can be worked out in other ways.
    """
    found = {}
    for pay, norm in pay_by_days(salary, service, rest, worked, norms):
        for _, s in _subsets(outside):
            for extra in [0.0] + unread:
                if bruto is not None and abs(round(bruto - pay - s - extra, 2)) <= TOL:
                    income = round(bruto - s - extra, 2)
                    found[income] = (worked, norm,
                                     max(extra, found.get(income, (0, 0, 0))[2]))
    if not found or max(found) - min(found) > TOL:
        return None
    income = max(found)
    return (income, *found[income])


def paid_on_accruals(row, accruals, sick_pay, voluntary, comp_224, benefits, unread):
    """Whether the taxable base and the net of the row were both worked out from its
    accruals, and neither from its БРУТО: then it is БРУТО that leaves an accrual out.
    Both, because one figure alone may be the wrong one. `row` is what I1 reads."""
    if None in (row["bruto"], row["lichni"], row["danak"], row["base"], row["neto"]):
        return False

    def base_from(gross):
        relieved = [("sick", sick_pay), ("child", row["relief"])] + voluntary
        return any(abs(round(max(0.0, gross - row["lichni"] - s), 2) - row["base"]) <= TOL
                   for _, s in _subsets(relieved))

    def net_from(gross):
        stated, less = (row["neto"], row["deductions"]) if row["neto_pre"] is None else (
            row["neto_pre"], 0)
        return any(abs(round(gross - row["lichni"] - row["danak"] - less - tax, 2)
                       - stated) <= TOL for tax in (0, row["voucher_tax"]))

    apart = (0, comp_224)
    of_gross = [row["bruto"] + c - s for c in apart
                for s in [x for _, x in _subsets(benefits)] + unread]
    if any(base_from(g) or net_from(g) for g in of_gross):
        return False
    return any(base_from(accruals + c) and net_from(accruals + c) for c in apart)


def stale_cap_finding(sheet, row, year, stated, income, max_insurable, exact, sick_pay,
                      bonus=0.0, basis="accruals", how="", maybe=0):
    """B4 for a figure that is exactly an earlier period's cap, on a row whose income
    exceeds it. `income` and `basis` are row_income()'s and `how` says what settled them where
    the accruals do not fit in БРУТО; `maybe` is what may come on top; `exact` says that
    nothing more can be insurable, so below the new cap the income is the due figure and not
    only a floor. At the new cap more income changes nothing.

    No figure is called due where the row may be right after all: something in БРУТО is not
    explained by its accruals, or only a bonus takes it past the old cap and a bonus can be
    pay for an earlier month. What the text calls due is what the finding carries.
    """
    capped = income >= max_insurable - TOL
    exact = exact and basis == "accruals" and not maybe
    past_work = bool(bonus) and round(income - bonus, 2) <= stated + TOL
    due = None
    if (exact or capped) and basis != "partial" and not past_work:
        due = min(max_insurable, income)
    text = (f"{sheet}!{row}: осигурителен доход {stated:.2f} е точно максималният за "
            f"предходен период, при доход за осигуряване {'' if exact else 'поне '}"
            f"{income:.2f}; за {year} г. максималният е {max_insurable:.2f}")
    if due is not None:
        text += f", дължимо {due:.2f}"
    elif basis != "partial" and not past_work:
        text += f", дължимо поне {income:.2f}"
    if basis == "gross":
        text += (". Съставките на реда надхвърлят БРУТО, затова доходът тук е самото БРУТО "
                 "без чл. 224, придобивките и колоните, които не са разпознати или са "
                 "пренебрегнати в mapping.yaml")
    text += how
    if sick_pay and abs(round(income - sick_pay, 2) - stated) < 0.005:
        # The same figure with two causes. Which one it is changes what is corrected in
        # the software, not what is owed.
        text += (f". Същото число се получава и ако болничните от работодателя "
                 f"({sick_pay:.2f}) са пропуснати от основата (F9) — дължимото е едно и "
                 f"също, причината се проверява")
    if past_work:
        text += (f". Над стария таван го качва само бонусът ({bonus:.2f}): ако е за труд от "
                 f"минал период, той се разпределя към месеците, в които е положен (чл. 6, "
                 f"ал. 2 КСО), и редът може да е верен")
    if basis == "partial":
        text += (". Разпознатите начисления не се затварят с БРУТО — първо провери дали „Основна“ е "
                 "начисленото за отработеното, а не договорената заплата")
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
                         stale_cap_unread={}, stale_cap_fits=[],
                         left_out=[], voucher_tax_unwithheld=[],
                         voucher_tax_read=None, voucher_tax_open=None)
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
        full_month_days, day_sums = None, {}
        if norm_metas:
            for r in range(s["first_row"], last + 1):
                values = [_num(ws, m, r) for m in norm_metas]
                values = [v for v in values
                          if v is not None and abs(v - round(v)) <= DAY_TOL]
                if values:
                    day_sums[r] = sum(values)
            if day_sums:
                full_month_days = max(day_sums.values())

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

        tax_column, tax_sure = known.get("данък ваучери"), True
        if tax_column is None:
            may_be = [dict(col=c, header=h) for c, h in unread if PF.may_be_voucher_tax(h)
                      and any(_num(ws, dict(col=c), r) for r in rows)]
            tax_column, tax_sure = voucher_tax_column(
                [(m, [chain_row(r, m) for r in rows]) for m in may_be], tax_rate)
            if tax_column and tax_sure:
                sheet_cov["voucher_tax_read"] = tax_column["header"]
                unread.remove((tax_column["col"], tax_column["header"]))
            elif may_be:
                sheet_cov["voucher_tax_open"] = [m["header"] for m in may_be]
        chain = {r: chain_row(r, tax_column, tax_sure) for r in rows}
        layouts = sheet_voucher_layouts(chain.values(), tax_rate) if tax_sure else set()

        def value(concept, r):
            return _num(ws, known.get(concept), r) or 0

        def outside_gross(r):
            """What a file may count in БРУТО or beside it: (чл. 224, benefits)."""
            read = [(c, _figure(ws.cell(r, known[c]["col"]).value) if c in known else 0)
                    for c in ("обезщетение чл. 224",) + BENEFITS]
            return read[0][1], read[1:]

        # Whether an accrual column holds money: from its name, or from БРУТО where the name
        # leaves it open. One that neither settles is not added to an income, and closes the
        # composition pass: added, a „Прослужено време“ in years is wrong on every row of
        # one kind of file, and dropped it is wrong on every row of the other.
        accruals = {c: known[c] for c in ALWAYS_INSURABLE if c in known}
        open_ = [c for c, m in accruals.items()
                 if not is_amount(c, m["header"], mapping) and any(value(c, r) for r in rows)]
        by_gross = amounts_by_gross([
            (sum(value(c, r) for c in accruals if c not in open_),
             {c: value(c, r) for c in open_},
             [("обезщетение чл. 224", outside_gross(r)[0])] + outside_gross(r)[1],
             _num(ws, known.get("бруто"), r)) for r in rows]) if open_ else {}
        left_out = {c: by_gross.get(c) for c in open_ if by_gross.get(c) is not True}
        sheet_cov["left_out"] = [(accruals[c]["header"], said)
                                 for c, said in left_out.items()]
        insurable = [c for c in accruals if c not in left_out]

        # What nobody has named, and whether it can be a part of БРУТО at all.
        ignored = [(c, str(ws.cell(s["header_row"], c).value).strip())
                   for c in range(1, (ws.max_column or 1) + 1)
                   if mapping.ignored(ws.cell(s["header_row"], c).value or "")]
        unread, ignored = ([(c, h) for c, h in columns if not A_CONTRIBUTION.search(h)]
                           for columns in (unread, ignored))

        def accrued_pay(r):
            return round(sum(value(c, r) for c in insurable), 2)

        def around(r):
            comp_224, benefits = outside_gross(r)
            return [("обезщетение чл. 224", comp_224)] + benefits

        beside = beside_gross([
            (accrued_pay(r), around(r),
             {c: _figure(ws.cell(r, c).value) for c, _ in unread + ignored},
             _num(ws, known.get("бруто"), r)) for r in rows]) if stale_caps else set()

        def may_be_pay(columns, r):
            """[(header, amount)] of the columns that may be a part of this row's БРУТО."""
            read = [(h, _figure(ws.cell(r, c).value)) for c, h in columns if c not in beside]
            most = _num(ws, known.get("бруто"), r) or 0
            return [(h, v) for h, v in read if 0 < v <= most]

        def income_of(r):
            """row_income()'s arguments for one row."""
            return (accrued_pay(r), *outside_gross(r),
                    [v for _, v in may_be_pay(unread, r)],
                    [v for _, v in may_be_pay(ignored, r)],
                    [-v for v in (_figure(ws.cell(r, c).value) for c, _ in unread + ignored)
                     if v < 0], _num(ws, known.get("бруто"), r))

        def closes(r):
            """Whether the row's own columns, named or not, give its БРУТО to the cent."""
            pay, _, _, unread_pay, ignored_pay, taken, bruto = income_of(r)
            return bruto is not None and bool(
                closings(pay, around(r), unread_pay + ignored_pay, taken, bruto))

        # Is „Основна“ here the pay for the days worked, or the contract salary? Only a row
        # with leave or sick pay beside it can tell: its accruals add up to БРУТО in the
        # first kind of file and exceed it in the second. One that exceeds it by a deduction
        # on the sheet says neither. {row: it is the first}
        accrued = {}
        if stale_caps:
            sheet_cov["stale_cap_check"] = (
                "known" if "основна" in insurable and "осиг. доход" in known else "none")
            for r in rows:
                if value("основна", r) > 0 and any(
                        value(c, r) > TOL for c in ("платен отпуск", "болнични")):
                    basis = row_income(*income_of(r))[1]
                    if basis == "accruals" or basis == "gross" and not closes(r):
                        accrued[r] = basis == "accruals"

        def left_out_of_gross(r):
            """The accrual БРУТО falls short of by exactly its amount, where no column nobody
            has named is that amount too - a deduction for absence explains the same gap."""
            bruto = income_of(r)[-1]
            gaps = [round(accrued_pay(r) - bruto + x, 2) for _, x in _subsets(around(r))]
            if any(abs(gap - abs(_figure(ws.cell(r, c).value))) <= TOL
                   for gap in gaps for c, _ in unread + ignored if gap > TOL):
                return None
            for names, x in _subsets([(c, value(c, r)) for c in insurable if c != "основна"]):
                if names and any(abs(gap - x) <= TOL for gap in gaps):
                    return ", ".join(f"„{known[c]['header']}“" for c in insurable if c in names)
            return None

        def settled(r, income, basis, maybe):
            """(income, basis, how, maybe) for a row whose accruals are not its БРУТО, asked
            of the row's own days and, where they exceed it, of its own tax and net and then
            of the other rows. Two answers that contradict each other are none, and the row
            stays what it was."""
            pay, comp_224, benefits, unread_pay, ignored_pay, _, bruto = income_of(r)
            salary = value("основна", r)
            service = value("клас", r) if "клас" in insurable else 0
            worked = _num(ws, days_meta, r) if days_meta in norm_metas else None
            if worked is not None and abs(worked - round(worked)) > DAY_TOL:
                worked = None
            parts = (salary, service, pay - salary - service, worked,
                     {day_sums.get(r, 0), full_month_days or 0})
            by_days = income_by_days(*parts, around(r), unread_pay + ignored_pay, bruto)
            by_pay = basis == "gross" and paid_on_accruals(
                chain[r], pay, value("болнични", r),
                [(c, value(c, r)) for c in DEDUCTION_CONCEPTS[:2]],
                comp_224, benefits, unread_pay + ignored_pay)
            if by_days and not by_pay:
                income, days, norm, maybe = by_days
                return income, "days", (
                    f". „Основна“ е договорената заплата: за {days:g} от {norm:g} дни тя дава "
                    f"БРУТО точно, и доходът е сметнат по отработеното"), maybe
            others_accrue = _mostly([v for x, v in accrued.items() if x != r])
            if basis == "partial" and bruto is not None and not by_days and \
                    others_accrue is False and not closes(r) and (
                        value("платен отпуск", r) + value("болнични", r) > TOL
                        or worked is not None and worked < (full_month_days or 0)):
                # „Основна“ is the contract salary in the other rows, so here it is more than
                # what the days earned, and only БРУТО can be gone by - as in row_income().
                return round(bruto - sum(v for _, v in around(r)) - sum(unread_pay)
                             - sum(ignored_pay), 2), "gross", "", 0
            if basis == "partial" and not by_days:
                # Too little to be all of БРУТО, and as a contract salary it would be less
                # still. Where the columns nobody has named are enough to fill that gap too,
                # the row fits both readings and the lower one is all that is known.
                room = sum(unread_pay) + sum(ignored_pay) + sum(v for _, v in around(r))
                low = [p for p, _ in pay_by_days(*parts) if 0 <= bruto - p <= room + TOL] if (
                    bruto is not None) else []
                if low and room:
                    least = min(low + [income])
                    return least, basis, "", round(bruto - least, 2)
            if by_pay and not by_days:
                return pay, "accruals", (
                    ". Съставките на реда надхвърлят БРУТО, но данъчната основа и нетото са "
                    "сметнати по тях: сгрешено е БРУТО, което изпуска начисление (K1)"), 0
            if basis == "gross" and not by_days and not by_pay and others_accrue:
                # The other rows state accrued pay, so this one does too, and it is its
                # БРУТО that leaves something out - if what it leaves out can be seen.
                missing_pay = left_out_of_gross(r)
                if missing_pay:
                    return pay, "accruals", (
                        f". БРУТО ({bruto:.2f}) е по-малко от съставките точно с "
                        f"{missing_pay}, а в другите редове е техният сбор: провери дали не "
                        f"изпуска начисление (K1)"), 0
            return income, basis, "", maybe

        stale_rows = {}         # row -> stale_cap_finding()'s income, sick ... how, maybe
        earned = {}             # row -> its income, where „Основна“ is the contract salary
        over_cap = {}           # row -> index of its B4 in `findings`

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
            if unwithheld and tax_sure:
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
                (full_time_hours is not None and row_hours is not None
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
                elif (sheet_cov["stale_cap_check"] == "known" and osnovna
                      and osnovna > 0
                      and any(abs(osig - c) < 0.005 for c in stale_caps)):
                    income, basis, maybe = row_income(*income_of(r))
                    how = ""
                    if basis != "accruals":
                        income, basis, how, maybe = settled(r, income, basis, maybe)
                    if basis == "days":
                        earned[r], basis = income, "accruals"
                    if income > osig + TOL:
                        stale_rows[r] = (income, value("болнични", r),
                                         value("бонус", r) if "бонус" in insurable else 0,
                                         basis, how, maybe)
                    elif basis == "gross" and accrued_pay(r) + sum(
                            v for _, v in may_be_pay(unread + ignored, r)) > osig + TOL:
                        sheet_cov["stale_cap_unsettled"].append(r)
                    elif income + maybe > osig + TOL:
                        sheet_cov["stale_cap_unread"][r] = [
                            h for h, _ in may_be_pay(unread + ignored, r)]
                    elif maybe and income + maybe >= osig - TOL:
                        # Its own columns add up to what is declared, one of them unnamed.
                        sheet_cov["stale_cap_fits"].append(r)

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
        if (all(c in known for c in COMPOSITION_CONCEPTS) and not unknown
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
                work_base = round(osnovna_c + klas_c + bonus_c + leave_c, 2)
                el = {
                    "in_kind": _num(ws, known.get("карта работодател"), r) or 0.0,
                    "excess": 0.0,
                    "sick_pay": _num(ws, known.get("болнични"), r) or 0.0,
                    "comp_224": _num(ws, known.get("обезщетение чл. 224"), r) or 0.0,
                }
                if r in earned:           # the salary in „Основна“ is not
                    work_base = round(earned[r] - el["sick_pay"], 2)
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
                if not at_cap and not no_work:
                    matches = [mask for mask, sm in
                              _subsets([(k, el[k]) for k in CONTESTED])
                              if abs(round(work_base + el["sick_pay"] + sm, 2)
                                    - osig_c) <= TOL]
                    if len(matches) == 1:
                        inside_unique = matches[0]
                rows_data.append(dict(row=r, work_base=work_base, el=el, bonus=bonus_c,
                                      insurable=osig_c, at_cap=at_cap,
                                      no_work=no_work, inside_unique=inside_unique))

            def practice_for(el_name):
                sample = [el_name in d["inside_unique"] for d in rows_data
                         if d["inside_unique"] is not None and d["el"][el_name]]
                if len(sample) < 3:
                    return None, len(sample)
                return _mostly(sample), len(sample)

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
                if (d["row"] in sheet_cov["stale_cap_unsettled"]
                        or d["row"] in sheet_cov["stale_cap_unread"]
                        or d["row"] in sheet_cov["stale_cap_fits"]):
                    continue                # not known to be all its income, see row_income()
                sheet_cov["composition_rows_evaluated"] += 1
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
                         max_insurable, practice_clear, el["sick_pay"], d["bonus"])
                if d["row"] in stale_rows:
                    income, _, _, basis, how, maybe = stale_rows[d["row"]]
                    findings.append(stale_cap_finding(
                        *stale[:4], income if basis == "gross" else expected_insurable,
                        *stale[5:], basis, how, maybe))
                    continue

                # Declared over the cap, on a row whose own income does not reach it: B4
                # named the cap as the due figure before the composition was known.
                over = d["row"] in over_cap
                if over and practice_clear and due_insurable < max_insurable - TOL:
                    findings[over_cap[d["row"]]] = FN.make_finding(
                        B4_ABOVE_MAX_INSURABLE, sheet=s["name"], row=d["row"],
                        stated=d["insurable"], due=due_insurable,
                        basis=FN.cap_basis(year),
                        text=f"{ref}: осигурителен доход {d['insurable']:.2f} над "
                             f"максималния {max_insurable:.2f} за периода, а по "
                             f"съставките на реда е {due_insurable:.2f}",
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
                        findings.append(stale_cap_finding(*stale))
                    elif not over:          # B4 already carries this row's due figure
                        findings.append(FN.make_finding(
                            F1_INSURABLE_UNEXPLAINED, sheet=s["name"], row=d["row"],
                            stated=d["insurable"], due=due_insurable,
                            text=f"{ref}: осигурителният доход {d['insurable']:.2f} "
                                 f"не съвпада с работната база {d['work_base']:.2f} "
                                 f"плюс допустимото по практиката на файла "
                                 f"({expected_insurable:.2f})"
                                 + (f", ограничено до максималния {max_insurable:.2f}"
                                    if due_insurable < expected_insurable else ""),
                        ))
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
            for r, (income, sick, bonus, basis, how, maybe) in stale_rows.items():
                findings.append(stale_cap_finding(
                    s["name"], r, year, _num(ws, known.get("осиг. доход"), r), income,
                    max_insurable, False, sick, bonus, basis, how, maybe))
            missing = [c for c in COMPOSITION_CONCEPTS if c not in known]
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


def report(path, findings):
    L = [f"# B/F/I/K — `{os.path.basename(path)}`\n",
         "Само механичните проверки, изброени в докстринга на скрипта; останалите "
         "от групите остават на анализа.\n"]
    if not findings:
        L.append("Нищо не е намерено.")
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
        if c["voucher_tax_open"]:
            L.append(f"- не се вижда дали "
                     f"{', '.join(f'„{h}“' for h in c['voucher_tax_open'])} е данък върху "
                     f"ваучери за сметка на лицето: нетата на листа не показват да е удържан. Ако "
                     f"е, срокът е краят на следващия месец (чл. 65, ал. 18 ЗДДФЛ); обяви "
                     f"колоната в mapping.yaml")
        if c["voucher_tax_unwithheld"]:
            L.append(f"- данък върху ваучери, който не се вижда в нетото: редове "
                     f"{_listed(c['voucher_tax_unwithheld'])}. Нетото не е променено с него, "
                     f"а „ДДФЛ“ не показва, че е вътре. За удържане срокът е краят на "
                     f"следващия месец (чл. 65, ал. 18 ЗДДФЛ) — виж следващата ведомост, "
                     f"преди да съдиш; сума с минус е данък за връщане на лицето")
        if c["stale_cap_unsettled"]:
            L.append(f"- таван, останал от предходна година (B4): неустановено за редове "
                     f"{_listed(c['stale_cap_unsettled'])}. Осигурителният доход е точно "
                     f"старият таван, а съставките надхвърлят БРУТО: или „Основна“ е договорената "
                     f"заплата и редът може да е верен, или БРУТО изпуска начисление (K1) и "
                     f"таванът е стар. Нито дните, нито данъчната основа и нетото, нито другите "
                     f"редове показват кое от двете; сравни ръчно")
        for r, headers in c["stale_cap_unread"].items():
            names = ", ".join(f"„{h}“" for h in headers[:5]) + (
                f" и още {len(headers) - 5} колони" if len(headers) > 5 else "")
            L.append(f"- таван, останал от предходна година (B4): неустановено за ред {r}. "
                     f"Осигурителният доход е точно старият таван и разпознатите съставки не го "
                     f"надхвърлят, но с {names} го надхвърлят. Ако "
                     f"върху тази сума се дължат вноски, таванът е стар; ако не се дължат, редът "
                     f"е верен")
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
        unsettled = sum(len(c[k]) for k in ("stale_cap_unsettled", "stale_cap_unread",
                                            "stale_cap_fits"))
        L.append(f"- съставът на осигурителния доход: {evaluated} от "
                 f"{c['rows_total']} реда проверени"
                 + (f"; {skipped_no_work} без начисления за труд (чл. 6, ал. 2 КСО)"
                    if skipped_no_work else "")
                 + (f"; {skipped_cap} на тавана (много съставки водят до същата сума)"
                    if skipped_cap else "")
                 + (f"; {skipped_no_value} без стойност в „Осигурителен доход“"
                    if skipped_no_value else "")
                 + (f"; {unsettled} с начисление в колона, която не е разпозната или е "
                    f"пренебрегната, или със съставки над БРУТО"
                    if unsettled else ""))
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
    except Exception as exc:                                  # noqa: BLE001
        print(f"файлът не може да бъде прочетен: {exc}", file=sys.stderr)
        return 2

    text = report(a.workbook, findings) + coverage_report(coverage)
    if a.out:
        with open(a.out, "w", encoding="utf8") as f:
            f.write(text)
        print(f"докладът е записан в {a.out}")
    else:
        print(text)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
