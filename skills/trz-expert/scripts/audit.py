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
  Skipped for a row with no accruals for work (чл. 6, ал. 2 КСО - a benefit alone creates
  no insurable income) or sitting at the insurable-income cap (many different
  compositions reach the same capped figure) - unless `payments` in the mapping gives the
  row an income, see reaches_cap(). Gated on the reference having a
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
  „Основна“ is the contract salary, and the benefits that the company says it insures - or is
  left to a person, see settled_income(). So is a row that is not right by the mapping and is
  by one other answer about a benefit, see question().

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
# Of them, what no file is without: the rest may be a payment that nobody there gets.
ALWAYS_NEEDED = ("основна", "осиг. доход")
CHILD_RELIEF = ("облекчение деца", "облекчение дете с увреждане")
CONTESTED = ("in_kind", "excess")
PREMIUM = "доброволно здравно осиг. премия"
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
NOT_PLACED = ("описът не казва дали обезщетението по чл. 224 КТ или придобивката на реда е в "
              "БРУТО (`in_gross`) или извън него (`beside_gross`)")
PENSION_PAY = (
    "върху „{}“ според описа се дължат само вноските за „Пенсии“ и ДЗПО (чл. 9, ал. 3, т. 5 и "
    "ал. 5 КСО), а върху останалото — всички: доходът за едните и за другите е различен")
NO_THRESHOLD = "няма необлагаем праг за придобивките в references/stavki/"
OWN_THRESHOLD = (
    "осигурителният доход се получава, ако необлагаемият праг се приспадне от всяка придобивка "
    "поотделно, а той е един за лицето (stavki/socialni-razhodi.md)")
BENEFIT_ALONE = (
    "лицето няма начисления за труд, а е осигурено върху придобивка: сама по себе си тя не "
    "създава осигурителен доход (чл. 6, ал. 2 КСО)")
QUESTION = ("осигурителният доход не е този по описа, а е точен, ако един отговор в него е друг: "
            "или отговорът е грешен, или редът — попитай дружеството")
COUNTED_IN = (
    ". Декларираният е точен, ако доходът включва {}, а описът казва, че върху това не се дължат "
    "вноски (`without_contributions`). Ако е плащане, осигурено е погрешно. Ако е придобивка, "
    "която дружеството осигурява, мястото ѝ е в `insured_whole`")
COUNTED_BESIDE = ", а ако не се осигурява и стои извън БРУТО — в `ignore`"
DEPENDS = (". Колко се дължи, зависи от отговор в описа, на който друг ред от файла противоречи: "
           "доходът е ")
AND_OTHERS = ", а има и други такива отговори"
ONE_BY_ONE = " — всеки отговор сам по себе си"
NOT_ALL_EARNED = (". Колоните и така дават БРУТО, затова е възможно само ако част от договорената "
                  "заплата не е изработена — виж дните")
# Where a benefit stands in the mapping, and what that says of it.
NOT_INSURED = "ignore"
PLACES = {PF.INSURED_WHOLE: "осигурена с цялата сума",
          PF.INSURED_OVER: "осигурена само над необлагаемия праг",
          NOT_INSURED: "не се осигурява",
          PF.IN_GROSS: "вътре в БРУТО", PF.BESIDE_GROSS: "извън БРУТО"}
# A benefit in `ignore` may need two answers: БРУТО holds the whole of it, and the income less.
OVER_IN_GROSS = (PF.INSURED_OVER, PF.IN_GROSS)
# One that is not insured is in neither list of those that are, and БРУТО may hold it or not.
UNINSURED = {(NOT_INSURED, PF.IN_GROSS): "`without_contributions` (в БРУТО, не се осигурява)",
             (NOT_INSURED, PF.BESIDE_GROSS): "`ignore` (извън БРУТО, не се осигурява)"}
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


def _named(headers):
    """„A“, „B“ и „C“."""
    return _listed_with("и", headers)


def _listed_with(word, headers):
    *first, last = [f"„{h}“" for h in headers]
    return f"{', '.join(first)} {word} {last}" if first else last


def _answer(place):
    """„`list` (what that says)“ of an answer of the mapping, or of two that go together."""
    return UNINSURED.get(place) or " и ".join(f"`{k}` ({PLACES[k]})" for k in _parts(place))


def _parts(place):
    return place if isinstance(place, tuple) else (place,)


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


def _statutory_misplacements(work_base, insurable, el, tol, used=0.0):
    """Which of the two STATUTE-SETTLED elements (болнични always in, чл. 224 always
    out) sits on the unlawful side of the insurable income, without assuming a
    placement for the CONTESTED elements (in_kind, excess) at all - every combination
    of theirs is tried, and an element is reported only when every combination
    reaching the declared figure puts it on the unlawful side. Ported from
    test/structural_test.py's statutory_misplacements(), but for `used`, which that has no
    need of: what the insured benefits are more by beside a premium that is left out.
    """
    sums = [s for _, s in _subsets([("in_kind", el["in_kind"]), ("excess", el["excess"])])]
    sums += [used, used + el["in_kind"]] if used else []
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
    says that the row has leave or sick pay beside it, `whole_month` that nobody on the sheet
    has more days, and `confirmed` that the net follows from БРУТО.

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
    # A benefit of which nobody has said where it stands closes БРУТО on two incomes, unless the
    # whole salary was earned: beside it, or in it and as large as what was not earned.
    unplaced = any(v for _, v in benefits)
    if closes and (whole_month or not unplaced):
        return Income(pay, "columns", True, None)
    if not confirmed:
        return Income(None, None, False, "нетото не следва от БРУТО")
    if comp_224 or unplaced:
        return Income(None, None, False, NOT_PLACED)
    if gross > pay + TOL:
        return Income(None, None, False, "в БРУТО има сума, която не е в описана колона")
    if gross < pay - basic - TOL:
        return Income(None, None, False, (
            "в БРУТО липсва начисление (K1): колоните дават повече, а договорената заплата не "
            "обяснява разликата"))
    if whole_month:
        return Income(None, None, False, (
            "колоните дават повече от БРУТО, а повече дни от този ред няма никой на листа: или в "
            "БРУТО липсва начисление (K1), или никой не е работил целия месец и част от "
            "договорената заплата не е изработена — виж работните дни на месеца"))
    return Income(gross, "gross", False, None)


def net_confirms(row):
    """Whether the row's net pay follows from its БРУТО, up to the subtotal where the file has
    one: the deductions after it say nothing about БРУТО."""
    if row["neto_pre"] is None:
        return any(_closes(row, x) for x in VOUCHER_LAYOUTS)
    due = [_net_chain(row, x)[0] for x in VOUCHER_LAYOUTS]
    return None not in due and any(abs(row["neto_pre"] - x) <= TOL for x in due)


def stale_cap_finding(sheet, row, year, stated, income, max_insurable, exact, sick_pay,
                      late=(0.0, ""), note=None, depends=False):
    """B4 for a figure that is exactly an earlier period's cap, on a row whose income
    exceeds it. `income` is row_income()'s; `exact` says that nothing more can be insurable,
    so below the new cap the income is the due figure and not only a floor. At the new cap
    more income changes nothing. `note` is what the text says of an income that rests on БРУТО
    and not on columns that add up to it: then no figure is called due. Nor is it where that
    `depends` on an answer of the mapping that the report asks about.

    Nor is one where only pay that may be for an earlier month takes the row past the old cap:
    `late` is (its amount, its name), and then the row may be right. What the text calls due
    is what the finding carries.
    """
    capped = income >= max_insurable - TOL
    amount, name = late
    past_work = round(income - amount, 2) <= stated + TOL
    due = (min(max_insurable, income)
           if (exact or capped) and not past_work and not note and not depends else None)
    text = (f"{sheet}!{row}: осигурителен доход {stated:.2f} е точно максималният за "
            f"предходен период, при доход за осигуряване {'' if exact else 'поне '}"
            f"{income:.2f}; за {year} г. максималният е {max_insurable:.2f}")
    if due is not None:
        text += f", дължимо {due:.2f}"
    elif not past_work and not capped and not depends:
        text += f", дължимо поне {income:.2f}"
    if note:
        text += note
    if abs(round(income - sick_pay, 2) - stated) < 0.005:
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


class Sheet:
    """One payroll sheet as the checks read it: its columns, the thresholds of its period, the
    money of each row, and what has been found and looked at so far (`findings`, `cov`).

    The steps of __init__ build on each other in this order. first_pass(), row by row, is what a
    row says by itself. judge() needs what all the rows say of the file's practice, and what those
    of every sheet say of the answers in the mapping: judge_together() runs the steps.
    """

    def __init__(self, ws, s, last, mapping, flat, tzpb):
        self.ws, self.s, self.name, self.known = ws, s, s["name"], s["known"]
        self.mapping, self.flat = mapping, flat
        self.tax_rate = flat.get("tax_rate_pct")
        self.tax_free = flat.get("social_expense_threshold_eur")
        self.declared_tzpb = tzpb if tzpb is not None else mapping.tzpb
        self.rows = range(s["first_row"], last + 1)
        self.findings = []
        self.cov = dict(sheet=self.name, rows_total=len(self.rows),
                        composition_ran=False, composition_gate_reason=None,
                        composition_rows_evaluated=0,
                        composition_rows_skipped_no_work=0,
                        composition_rows_skipped_at_cap=0,
                        composition_rows_skipped_no_value=0,
                        stale_cap_check=None, stale_cap_unsettled=[],
                        stale_cap_unread={}, stale_cap_fits=[], stale_cap_either={},
                        base_salary=mapping.base_salary, from_gross=[], by_hand={}, by_mapping={},
                        by_open_answer={},
                        payments=PF.listed_payments(s),
                        payments_would_help=False, left_out=[], voucher_tax_unwithheld=[],
                        voucher_tax_read=None, voucher_tax_open=[],
                        min_wage_gate=None)
        self.stale_rows = {}    # row -> (the income of its B4, what the text says of it)
        self.at_least = set()   # those of them whose income is only a floor
        self.contradicted = {}  # row -> answers_for() it, where it is not right by the mapping
        self.open_answers = []  # all of those, each once, and those of the other sheets
        self.composition = None     # composed() of the rows, where the whole sheet can be read
        self.practice = None        # practice_of() them
        self.at_cap_b4 = {}     # row -> index in `findings` of its B4 over this period's cap,
        self.other_cap = set()  # or, for these rows, exactly at another period's

        self._read_thresholds()
        self._read_norms()
        self._read_net()
        self._read_payments()
        self.own = {r: self.income_of(r) for r in self.rows}
        self.benefit = {r: self.insured_benefits(r) if self.work_in(r) > 0 else 0
                        for r in self.rows}
        # The rows with leave or sick pay say whether „Основна“ is what was earned. Where most
        # of them do not close, the company has ticked the wrong word, or БРУТО is wrong all
        # over: nobody is accused on the strength of that word.
        self.denied = mapping.base_salary == PF.ACCRUED and _mostly(
            [self.own[r].closes for r in self.rows if self.own[r].source and self.away_in(r)
             and self.basic_in(r) > TOL]) is False

    def first_pass(self):
        for r in self.rows:
            self.check_days(r)
            self.check_net(r)
            self.check_sick_days(r)
            self.check_minimum(r)
            self.check_cap(r)
            self.check_tzpb(r)
        self.check_people()
        self.read_composition()

    def add(self, check_id, r, **said):
        self.findings.append(FN.make_finding(check_id, sheet=self.name, row=r, **said))

    # ------------------------------------------------------------ what the sheet is
    def _read_thresholds(self):
        self.year = self.min_wage = self.max_insurable = None
        self.other_caps, self.stale_caps = [], []
        if not self.s["period"]:
            return
        self.year, month = self.s["period"]
        self.min_wage = R.for_period(SKILL_DIR, "min_wage_month", self.year, month)
        self.max_insurable = R.for_period(SKILL_DIR, "max_insurable", self.year, month)
        self.other_caps = R.other_periods_in_year(SKILL_DIR, "max_insurable", self.year, month)
        # Earlier years' caps, for a year with one regime. Kept apart from
        # other_caps on purpose: that list is enough to raise B4 on a bare match,
        # which is safe for a figure like 2111.64 and is not for 2300.00 - a round
        # number somebody can simply earn. These are raised only where the row's own
        # income exceeds them.
        if self.max_insurable is not None and not self.other_caps:
            self.stale_caps = [
                c for c in R.earlier_periods(SKILL_DIR, "max_insurable", self.year, month)
                if c < self.max_insurable - TOL]

    def _read_norms(self):
        """The hours and the days of somebody who worked all month, off the sheet itself."""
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
        hours = [self.cell("часове на ден", r) for r in self.rows]
        self.full_time_hours = max((h for h in hours if h is not None), default=None)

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
        # belongs (K2 reports it), not a day count, so it contributes nothing to
        # the sum it appears in - counting seed 339's 161.02 sick "days" would read
        # that month as a 181-day one and gate the whole sheet off instead.
        counted = [c for c in DAY_CONCEPTS
                   if c in self.known and not K2_HEADER_EXCLUDE.search(self.known[c]["header"])]
        totals = []
        for r in self.rows:
            days = [v for v in (self.cell(c, r) for c in counted)
                    if v is not None and abs(v - round(v)) <= DAY_TOL]
            if days:
                totals.append(sum(days))
        self.full_month_days = max(totals, default=None)

        # Unpaid leave counted in with the days worked: then nobody's days say that they
        # worked the whole month, and pay under the minimum wage may be the right one.
        worked = self.known.get("отработени дни")
        if worked is not None and PF.counts_unpaid_leave(worked["header"]):
            self.cov["min_wage_gate"] = worked["header"]

    def _headers(self, wanted):
        """[(column, header)] of the sheet's columns that `wanted` says yes to."""
        row, last = self.s["header_row"], self.ws.max_column or 1
        named = [(c, str(self.ws.cell(row, c).value or "").strip()) for c in range(1, last + 1)]
        return [(c, h) for c, h in named if wanted(h)]

    def _read_net(self):
        """The voucher tax, and what the net pay of every row is made of."""
        self.unread = self._headers(lambda h: h in self.s["unknown"])
        self.tax_column, self.tax_open = self.known.get("данък ваучери"), []
        if self.tax_column is None:
            may_be = [dict(col=c, header=h) for c, h in self.unread if PF.may_be_voucher_tax(h)
                      and any(_num(self.ws, dict(col=c), r) for r in self.rows)]
            asked = [(m, [self.chain_row(r, m, False) for r in self.rows]) for m in may_be]
            self.tax_column, self.tax_open = voucher_tax_column(asked, self.tax_rate)
            if self.tax_column:
                self.cov["voucher_tax_read"] = self.tax_column["header"]
                self.unread.remove((self.tax_column["col"], self.tax_column["header"]))
            else:
                for m, taxed in asked:
                    with_it = [x["row"] for x in taxed
                               if sheet_voucher_layouts([x], self.tax_rate)]
                    self.cov["voucher_tax_open"].append((m["header"], with_it, [
                        x["row"] for x in taxed if abs(x["voucher_tax"]) > TOL
                        and x["row"] not in with_it and _closes(x, "inside")]))
        self.chain = {r: self.tax_row(r) for r in self.rows}
        self.layouts = set() if self.tax_open else sheet_voucher_layouts(
            self.chain.values(), self.tax_rate)

    def _read_payments(self):
        """Which columns are pay, which stand in БРУТО and are none, and what is left open."""
        # What the mapping says БРУТО holds: `owing` is pay, `free` owes no contributions or is
        # a benefit, which owes them by the file's own practice and not by standing there.
        self.placed = {c: self.mapping.payment(self.known[c]["header"])
                       for c in PF.PLACED if c in self.known}
        self.owing = self.s["payments"][PF.WITH]
        self.pension = self.s["payments"][PF.PENSION_ONLY]
        self.free = self.s["payments"][PF.WITHOUT] + [
            self.known[c] for c, place in self.placed.items()
            if place in (PF.WITHOUT, PF.IN_GROSS)]
        # And the other benefits that it insures, wherever they stand.
        self.whole, self.over = (self.s["insured"][k] for k in PF.INSURED_LISTS)
        self.free += [m for m in self.whole + self.over if m["place"] == PF.IN_GROSS]
        self.doubtful = self.s["doubtful"]
        self.ignored = self._headers(self.mapping.ignored)

        # Whether an accrual column holds money: from its name, or from БРУТО where the name
        # leaves it open. One that neither settles is not added to an income, and closes the
        # composition pass: added, a „Прослужено време“ in years is wrong on every row of
        # one kind of file, and dropped it is wrong on every row of the other.
        accruals = {c: self.known[c] for c in ALWAYS_INSURABLE if c in self.known}
        open_ = [c for c, m in accruals.items() if not is_amount(c, m["header"], self.mapping)
                 and any(self.money(c, r) for r in self.rows)]
        settled = amounts_by_gross([
            (sum(self.money(c, r) for c in accruals if c not in open_) + self.paid(self.owing, r),
             {c: self.money(c, r) for c in open_},
             [(PF.COMPENSATION_224, self.outside_gross(r)[0])] + self.outside_gross(r)[1],
             self.gross(r)) for r in self.rows]) if open_ else {}
        self.left_out = {c: settled.get(c) for c in open_ if settled.get(c) is not True}
        self.cov["left_out"] = [(accruals[c]["header"], said)
                                for c, said in self.left_out.items()]
        self.insurable = [c for c in accruals if c not in self.left_out]
        if self.stale_caps:
            self.cov["stale_cap_check"] = (
                "known" if "основна" in self.insurable and "осиг. доход" in self.known
                else "none")

    # ------------------------------------------------------------ what a row holds
    def cell(self, concept, r):
        return _num(self.ws, self.known.get(concept), r)

    def value(self, concept, r):
        return self.cell(concept, r) or 0

    def money(self, concept, r):
        """A payment of the row. With `payments` in the mapping it counts where the cell holds it
        as text too: it is a part of БРУТО there, and passed over it accuses a correct row."""
        if self.mapping.base_salary and concept in self.known:
            return self.figure(self.known[concept]["col"], r)
        return self.value(concept, r)

    def figure(self, col, r, unread=0):
        return _figure(self.ws.cell(r, col).value, unread)

    def chain_row(self, r, tax, tax_sure=True):
        """What I1 reads of one row, with the column `tax` as the voucher tax."""
        return dict(
            row=r, tax_sure=tax_sure, tax_header=None if tax_sure else tax["header"],
            bruto=self.cell("бруто", r), lichni=self.cell("лични вноски", r),
            danak=self.cell("данък", r), base=self.cell("данъчна основа", r),
            neto_pre=self.cell("нето преди удръжки", r), neto=self.cell("нето", r),
            relief=sum(self.value(c, r) for c in CHILD_RELIEF),
            voucher_tax=_num(self.ws, tax, r) or 0,
            deductions=sum(self.value(c, r) for c in DEDUCTION_CONCEPTS))

    def tax_row(self, r):
        """The row with its voucher tax. Of several columns that may be it, the one the
        row closes with; else the one that leaves the least of its net unexplained.
        Their order in the sheet says nothing."""
        if not self.tax_open:
            return self.chain_row(r, self.tax_column)
        ways = [self.chain_row(r, m, False) for m in self.tax_open]
        return min([w for w in ways if abs(w["voucher_tax"]) > TOL] or ways, key=lambda w: len(
            vertical_findings(self.name, w, set(), self.tax_rate)[0]))

    def paid(self, columns, r):
        return round(sum(self.figure(m["col"], r) for m in columns), 2)

    def insured_benefits(self, r):
        """What the income of somebody who worked holds of the benefits that the company says it
        insures. The tax-free threshold is one for the person (stavki/socialni-razhodi.md)."""
        return round(self.paid(self.whole, r)
                     + max(0, self.paid(self.over, r) - (self.tax_free or 0)), 2)

    def premium_parts(self, r, others):
        """What the health premium does beside `others`, the benefits that are insured over the
        threshold: (what it adds if it is insured, what they are more by if it is not and has
        used the threshold up before them). The two are one amount where it is all under it."""
        premium = self.money(PREMIUM, r)
        if self.tax_free is None or not premium:
            return 0.0, 0.0
        over = max(0.0, others - self.tax_free)
        return (round(max(0.0, premium + others - self.tax_free) - over, 2),
                round(max(0.0, others - max(0.0, self.tax_free - max(0.0, premium))) - over, 2))

    def work_in(self, r):
        """The row's pay for work: what it earned but for the employer's sick pay. A benefit
        beside none of it makes no income (чл. 6, ал. 2 КСО)."""
        own = self.own[r]
        return round((own.amount if own and own.source == "gross" else self.accrued(r))
                     - self.money("болнични", r), 2)

    def gross(self, r):
        """БРУТО without what the mapping says is in it and is no pay."""
        v = self.cell("бруто", r)
        if v is None and self.mapping.base_salary and "бруто" in self.known and not self.cell(
                "отработени дни", r):
            v = 0                       # a whole month away, and the zero is left blank
        return None if v is None else round(v - self.paid(self.free, r), 2)

    def outside_gross(self, r):
        """What БРУТО may hold or not, for all the mapping says: (чл. 224, benefits)."""
        read = [(c, 0 if self.placed.get(c) or c not in self.known else
                 self.figure(self.known[c]["col"], r)) for c in PF.PLACED]
        return read[0][1], read[1:] + [(m["header"], self.figure(m["col"], r))
                                       for m in self.whole + self.over if not m["place"]]

    def least_gross(self, r):
        """gross() without that: what of it is pay for certain."""
        comp_224, benefits = self.outside_gross(r)
        return round(self.gross(r) - comp_224 - sum(v for _, v in benefits), 2)

    def paid_in(self, columns, r, bruto):
        """[(header, amount)] of the columns that may hold a part of this row's БРУТО: not
        a deduction shown with a minus, nor more than the БРУТО itself."""
        read = [(h, self.figure(c, r)) for c, h in columns]
        return [(h, v) for h, v in read if 0 < v <= (bruto or 0)]

    def accrued(self, r):
        return round(sum(self.money(c, r) for c in self.insurable) + self.paid(self.owing, r), 2)

    def late_in(self, r):
        """(amount, name) of the row's pay that may be for an earlier month: a bonus, and
        whatever the mapping lists as a payment - „Премия“ and „Тринадесета заплата“ are
        bonuses too, and last month's overtime is paid in this one as often."""
        parts = self.extra_in(r)
        return round(sum(v for _, v in parts), 2), " и ".join(name for name, _ in parts)

    def extra_in(self, r):
        """[(name, amount)] of the row's pay beside the salary, the leave and the sick pay."""
        parts = [("бонусът", self.money("бонус", r) if "бонус" in self.insurable else 0)] + [
            (f"„{m['header']}“", self.paid([m], r)) for m in self.owing]
        return [(name, v) for name, v in parts if v]

    def unnamed_in(self, r):
        return [h for c, h in self.unread if self.figure(c, r)]

    def away_in(self, r):
        return any(self.money(c, r) > TOL for c in ("платен отпуск", "болнични"))

    def basic_in(self, r):
        return round(sum(self.money(c, r) for c in ("основна", "клас") if c in self.insurable), 2)

    def not_a_number(self, r):
        """The headers of the row's cells that an income has to be read from and cannot be. A
        payment may be text that says a number, and БРУТО and what the net is made of may not:
        the net check reads numbers alone."""
        pay = self.owing + self.free + self.pension + self.whole + self.over + [
            self.known[c] for c in ALWAYS_INSURABLE + PF.PLACED if c in self.known]
        chain = [self.known[c] for c in ("бруто", "лични вноски", "данък", (
            "нето" if self.no_subtotal(r) else "нето преди удръжки")) if c in self.known]
        return [m["header"] for m in pay if self.figure(m["col"], r, None) is None] + [
            m["header"] for m in chain
            if _num(self.ws, m, r) is None and self.figure(m["col"], r, None) != 0]

    def no_subtotal(self, r):
        """Some files fill in the net before deductions only where there are any."""
        m = self.known.get("нето преди удръжки")
        return m is None or not self.figure(m["col"], r, None)

    def net_confirms(self, r):
        """net_confirms() of the row, with an empty cell for the zero it stands for: no tax is
        due of a low pay with children, and most files leave that cell blank. An empty subtotal
        stands for no zero, and the final net answers alone, as in a file without the column."""
        blank = {k: 0 for k, c in (("bruto", "бруто"), ("lichni", "лични вноски"),
                                   ("danak", "данък"), ("neto", "нето"))
                 if c in self.known and self.chain[r][k] is None}
        return net_confirms(dict(self.chain[r], **blank))

    def income_of(self, r):
        """settled_income() of the row, None where the mapping has no `payments`."""
        if not self.mapping.base_salary:
            return None
        why = None
        unnamed, unread_as = self.unnamed_in(r), self.not_a_number(r)
        asked = [m for m in self.doubtful if self.figure(m["col"], r)]
        pension = [m for m in self.pension if self.figure(m["col"], r)]
        if unnamed:
            why = "не са описани " + ", ".join(f"„{h}“" for h in unnamed)
        elif unread_as:
            why = f"„{unread_as[0]}“ не е записано като число"
        elif asked:
            why = f"„{asked[0]['header']}“ е в `{asked[0]['list']}`, а {asked[0]['why']}"
        elif pension:
            why = PENSION_PAY.format(pension[0]["header"])
        elif self.tax_free is None and self.paid(self.over, r):
            why = NO_THRESHOLD
        if why:
            return Income(None, None, False, why)
        return settled_income(self.mapping.base_salary, self.accrued(r), self.gross(r),
                              *self.outside_gross(r), self.basic_in(r), self.away_in(r),
                              self.whole_month(r), self.net_confirms(r))

    def whole_month(self, r):
        """Whether nobody on the sheet has more days than the row, and it has no leave."""
        days = self.cell("отработени дни", r)
        return (not self.away_in(r) and not self.cov["min_wage_gate"]
                and None not in (days, self.full_month_days)
                and days >= self.full_month_days - DAY_TOL)

    def by_hand(self, why, r):
        held = self.cov["by_hand"].setdefault(why, [])
        if r not in held:
            held.append(r)
        if r in self.at_cap_b4:         # it is not the cap that is due, or nobody knows
            self.findings[self.at_cap_b4[r]]["due"] = None

    def from_gross(self, r):
        if self.own[r] and self.own[r].source == "gross" and r not in self.cov["from_gross"]:
            self.cov["from_gross"].append(r)

    def set_aside(self, r):
        """[(what it is called, sum, may be no payment)] of every one or two amounts of the row
        that the mapping leaves in `ignore`. One may be a payment that its lists have missed."""
        held = [(h, abs(self.figure(c, r))) for c, h in self.ignored]
        return [(" и ".join(f"„{h}“" for h, _ in way), round(sum(v for _, v in way), 2),
                 any(NOT_PAY.search(h) for h, _ in way))
                for n in (1, 2) for way in combinations([x for x in held if x[1]], n)]

    # ------------------------------------------------------ what else the mapping might say
    def other_answers(self, r, ignored):
        """[(columns, their place)]: what the mapping could say of the benefits that the row has
        and does not, for one of them or for all, and of one or two of the columns in `ignored`.
        The place of a benefit is the list that says how it is insured, where it stands, or both.

        One in `without_contributions` may be a payment, and nobody insures a payment over the
        threshold, or in БРУТО and once more beside it: these answers are about a benefit. That
        it is insured whole is the mistake made with payments, and fits_if() speaks of it."""
        listed = [m for m in self.whole + self.over if self.figure(m["col"], r)]
        insured = PF.INSURED_LISTS if self.tax_free is not None else (PF.INSURED_WHOLE,)
        for group in [[m] for m in listed] + ([listed] if len(listed) > 1 else []):
            for place in (*insured, NOT_INSURED):
                if {self.mapping.insures(m["header"]) for m in group} != {place}:
                    yield group, place
            for place, other in ((PF.IN_GROSS, PF.BESIDE_GROSS), (PF.BESIDE_GROSS, PF.IN_GROSS)):
                there = [m for m in group if m["place"] == place]
                if there:
                    yield there, other
                    for kind in (*insured, NOT_INSURED):
                        if {self.mapping.insures(m["header"]) for m in there} != {kind}:
                            yield there, (kind, other)
        for n in (1, 2):
            for way in combinations(ignored, n):
                for place in insured:
                    yield list(way), place
        free = [m for m in self.s["payments"][PF.WITHOUT] if self.figure(m["col"], r) > 0]
        places = [OVER_IN_GROSS] * (PF.INSURED_OVER in insured) + [
            (kind, PF.BESIDE_GROSS) for kind in insured] * (self.own[r].source == "gross")
        for n in (1, 2):
            for way in combinations(free, n):
                for place in places:
                    yield list(way), place

    def split_income(self, r, answers):
        """(what the row earned, its benefits that are insured whole, those over the threshold)
        by the mapping, or if it gave these `answers`, [(columns, place)]."""
        start, at, inside = self.own[r].amount, {}, {m["col"] for m in self.free}
        for place, columns in ((PF.INSURED_WHOLE, self.whole), (PF.INSURED_OVER, self.over)):
            at.update((m["col"], (place, self.figure(m["col"], r))) for m in columns)
        for columns, place in answers:
            for m in columns:
                c = m["col"]
                v = at[c][1] if c in at else max(0, self.figure(c, r))
                for k in _parts(place):
                    if k not in (PF.IN_GROSS, PF.BESIDE_GROSS):
                        at[c] = k, v
                    elif self.own[r].source == "gross" and (k == PF.IN_GROSS) != (c in inside):
                        start += -v if k == PF.IN_GROSS else v
        return (start, *([v for place, v in at.values() if place == k] for k in PF.INSURED_LISTS))

    def incomes(self, r, answers=(), practice=None):
        """The incomes that a row with a known one may have by the mapping, or by `answers`: one
        for each way to insure its card and its premium, or as `practice` says that the file
        does."""
        start, whole, over = self.split_income(r, answers)
        over = sum(over)
        return self.with_contested(
            round(start + sum(whole) + max(0, over - (self.tax_free or 0)), 2),
            self.money("карта работодател", r), *self.premium_parts(r, over), practice)

    def by_own_threshold(self, r, answers=(), practice=None):
        """incomes() of a file that takes the threshold off each of the benefits."""
        start, whole, over = self.split_income(r, answers)
        each = [max(0, v - (self.tax_free or 0)) for v in (*over, self.money(PREMIUM, r))]
        return self.with_contested(round(start + sum(whole) + sum(each[:-1]), 2), self.money(
            "карта работодател", r), round(each[-1], 2), 0, practice)

    @staticmethod
    def with_contested(start, card, excess, used, practice=None):
        """`start` with the card and the premium in it, or not, as `practice` leaves open."""
        practice = practice or dict.fromkeys(CONTESTED)
        cards = [v for v, inside in ((0, False), (card, True))
                 if practice["in_kind"] in (None, inside)]
        parts = [v for v, inside in ((0, False), (used, False), (excess, True))
                 if practice["excess"] in (None, inside)]
        return sorted({round(start + c + p, 2) for c in cards for p in parts})

    def fits(self, r, answers=(), practice=None):
        """Whether the row declares to the cent what its income is by these answers."""
        stated = self.cell("осиг. доход", r)
        return any(abs(v - stated) <= TOL for v in self.incomes(r, answers, practice))

    def is_all_columns(self, r):
        """Whether a row whose income is its БРУТО declares what its columns add up to."""
        own, stated = self.own[r], self.cell("осиг. доход", r)
        return own.source == "gross" and any(
            abs(v + self.accrued(r) - own.amount - stated) <= TOL for v in self.incomes(r))

    def by_threshold(self, r, practice=None):
        """The columns in `ignore` any of which may be a benefit that is in БРУТО and insured
        over the threshold, where the row declares less by what is left of that. Whatever their
        amounts are, so it does not point to one of them. An amount that is under the threshold
        is all of the difference, and missed_payment() names it."""
        if self.own[r].source != "gross" or self.tax_free is None:
            return []
        stated, known = self.cell("осиг. доход", r), self.incomes(r, (), practice)
        return [dict(col=c, header=h) for c, h in self.ignored if self.figure(c, r) > 0
                and self.fits(r, [([dict(col=c)], OVER_IN_GROSS)], practice)
                and not any(abs(v - self.figure(c, r) - stated) <= TOL for v in known)]

    def threshold_left(self):
        return (f" за лицето от необлагаемия праг от {self.tax_free:.2f}. Провери дали в БРУТО "
                f"няма придобивка, осигурена само над прага, която описът не поставя там "
                f"(`in_gross`)")

    def may_be_asked(self, r):
        """Whether an answer about a benefit says anything of the row: its income is known, and
        it worked. A benefit alone makes none."""
        return bool(self.own[r] and self.own[r].source) and self.work_in(r) > 0

    def fitting(self, r, practice, answers):
        """Those of `answers`, [(columns, place)], by any of which alone the row declares its
        income to the cent, or the cap where the income reaches it."""
        stated = self.cell("осиг. доход", r)
        at_cap = abs(stated - self.max_insurable) <= TOL
        return [(columns, place) for columns, place in answers if self.paid(columns, r) and any(
            v >= stated - TOL if at_cap else abs(v - stated) <= TOL
            for v in self.incomes(r, [(columns, place)], practice))]

    def answers_for(self, r, practice):
        """(the answers about a benefit by any one of which the declared income of the row is
        right, whether what is left of the threshold is another, which points to no column)."""
        if not self.may_be_asked(r):
            return [], False
        # A contract salary that is insured as it stands is a mistake of its own, and the amount
        # for the days off, left in `ignore`, would explain each one.
        held = [dict(col=c, header=h) for c, h in self.ignored if self.figure(c, r) > 0]
        fit = {(tuple(m["col"] for m in columns), place): columns for columns, place in
               self.fitting(r, practice, self.other_answers(
                   r, [] if self.is_all_columns(r) else held))}
        # Of both the list and where it stands, when neither of the two is enough by itself.
        answers = [(columns, place) for (cols, place), columns in fit.items()
                   if place in PLACES or not any((cols, k) in fit for k in place)]
        rest = self.by_threshold(r, practice)
        return answers + [([m], OVER_IN_GROSS) for m in rest if len(rest) == 1], len(rest) > 1

    def say_answers(self, r, answers, threshold=False, without_only=False):
        """answers_for() the row in words, or "". A row that has another reason gets the benefits
        that it is without, and no more."""
        at_cap = abs(self.cell("осиг. доход", r) - self.max_insurable) <= TOL
        without, shown, enough = [], {}, set()
        for columns, place in sorted(answers, key=lambda a: self.paid(a[0], r)) if at_cap \
                else answers:
            # What lifts an income to the cap is any amount that is large enough: not two of
            # them where one is, and of the others the smallest.
            if at_cap and len(columns) > 1 and enough & {m["col"] for m in columns}:
                continue
            enough |= {m["col"] for m in columns}
            names = _named(m["header"] for m in columns if self.figure(m["col"], r))
            if place == NOT_INSURED:
                without.append(names)
            else:
                shown.setdefault(names, []).append(_answer(place))
        texts = [f"{names} в {' или в '.join(dict.fromkeys(places))}"
                 for names, places in shown.items()]
        less = "" if not without else (
            f". Декларираният е точно без {' или без '.join(dict.fromkeys(without))}")
        if without_only:
            return less
        return less + (f". {'Таванът' if at_cap else 'Декларираният'} е точен при друг отговор в "
                       f"описа: {' или '.join(texts[:3])}{AND_OTHERS * (len(texts) > 3)}"
                       if texts else "") + (
            f". Разликата е остатъкът{self.threshold_left()}" if threshold else "")

    def find_contradictions(self):
        """Which answers about a benefit the rows contradict: for question() and depends().

        A figure at a cap contradicts none, as any amount that is large enough ends there; nor
        does one over it, which is wrong by every answer. The second time, when the practice is
        known, only a row with a card or a premium can say anything else than the first."""
        before, self.contradicted, self.open_answers = self.contradicted, {}, []
        for r in self.stale_rows if self.composition is None else [
                x["row"] for x in self.composition]:
            if self.practice and not any(
                    self.money(c, r) for c in ("карта работодател", PREMIUM)):
                if r in before:
                    self.contradicted[r] = before[r]
            elif self.may_be_asked(r) and r not in self.other_cap \
                    and self.cell("осиг. доход", r) < self.max_insurable - TOL \
                    and not self.fits(r, (), self.practice):
                self.contradicted[r] = self.answers_for(r, self.practice)
        self.open_to_all([a for answers, _ in self.contradicted.values() for a in answers])

    def open_to_all(self, answers):
        """Takes `answers` among those in question on this sheet, each once."""
        for answer in answers:
            if answer not in self.open_answers:
                self.open_answers.append(answer)

    def same_columns(self, columns):
        """The columns of this sheet with the headers of these, which are of another one."""
        wanted = {PF.norm(m["header"]) for m in columns}
        return [m for m in self.whole + self.over + self.s["payments"][PF.WITHOUT] + [
            dict(col=c, header=h) for c, h in self.ignored] if PF.norm(m["header"]) in wanted]

    def question(self, r, practice=None):
        """Why a person has to look at a row that is not right by the mapping, and is to the cent
        by one other answer about a benefit, else "": the answer is wrong, or the row is, and the
        figures do not say which. One row is enough, and no number of them proves an answer: to
        count the rows for it and against it was tried, and three reviews found correct rows
        accused or wrong ones excused by the count.

        At the cap it has to be an answer that another row contradicts, and so where a contract
        salary is insured as it stands: an amount that is large enough makes the one right, and
        an amount for the days off the other."""
        answers, threshold = self.contradicted.get(r, ((), False))
        if self.may_be_asked(r) and (
                abs(self.cell("осиг. доход", r) - self.max_insurable) <= TOL
                or r in self.contradicted and self.is_all_columns(r)):
            answers = self.fitting(r, practice, self.open_answers)
        said = self.say_answers(r, answers, threshold)
        if said:
            self.from_gross(r)
            self.cov["by_mapping"][r] = self.capped(r, (), practice)
        return said and QUESTION + said

    def capped(self, r, answers, practice):
        """incomes(), none of them over the cap: what the row has to declare."""
        return sorted({min(v, self.max_insurable) for v in self.incomes(r, answers, practice)})

    def open_to(self, r):
        """The answers that another row contradicts, and that say anything of this one."""
        return [(columns, place) for columns, place in self.open_answers
                if self.may_be_asked(r) and self.paid(columns, r)]

    def turns_on(self, r, practice=None):
        """{one of those answers in words: what the row has to declare by it}, where that is not
        what it has to by the mapping."""
        known = self.open_to(r) and self.capped(r, (), practice)
        by = {}
        for columns, place in self.open_to(r):
            names = [m["header"] for m in columns if self.figure(m["col"], r)]
            by[f"{_named(names)} {'са' if len(names) > 1 else 'е'} в {_answer(place)}"] = \
                self.capped(r, [(columns, place)], practice)
        return {answer: due for answer, due in by.items() if due != known}

    def depends(self, r, practice=None):
        """What a finding says, and gives no due figure for, where that depends on an answer
        which another row contradicts; else ""."""
        said = [f"{' или '.join(f'{v:.2f}' for v in due)}, ако {answer}"
                for answer, due in self.turns_on(r, practice).items()]
        return DEPENDS + "; ".join(said) + ONE_BY_ONE * (len(said) > 1) if said else ""

    def fits_if(self, r, practice):
        """What a finding says next to a declared income that is not the row's: the other answer
        that it fits, and the payment without contributions that it holds."""
        said = self.say_answers(r, *self.answers_for(r, practice))
        said += " — попитай дружеството, преди да го повториш" if said else ""
        counted = [m["header"] for m in self.s["payments"][PF.WITHOUT] if self.may_be_asked(r)
                   and self.fitting(r, practice, [([m], PF.INSURED_WHOLE)])]
        return said + (COUNTED_IN.format(_listed_with("или", counted)) + COUNTED_BESIDE * (
            self.own[r].source == "gross") if counted else "")

    def missed_payment(self, r, incomes, stated):
        """Why a person has to look, where such amounts are all that one of `incomes` is
        over the declared one by: if they are a payment, the row is right. Else None."""
        names = [name for x in incomes for name, v, _ in self.set_aside(r)
                 if abs(round(x - v, 2) - stated) <= TOL]
        return names and (
            f"доходът се получава точно без {' или '.join(dict.fromkeys(names))}, което "
            f"описът оставя в `ignore`. Ако е плащане в БРУТО, мястото му е в `payments`")

    def wrong_gross(self, x, incomes):
        """The same where the declared income may be right and the fault is elsewhere (K1): money
        that is in БРУТО and in no column, declared with the rest, in a file of accrued pay, or
        a payment that is declared and that the БРУТО of a contract salary is short of. A БРУТО
        under the accrued pay excuses nobody who declares it: what was earned is in the columns.
        """
        r, stated, own = x["row"], x["stated"], self.own[x["row"]]
        if own.source == "columns":
            more = {round(self.gross(r) - own.amount - less, 2)
                    for less in (0, self.outside_gross(r)[0])}
            return NOT_CLOSED if any(v > TOL and abs(round(income + v, 2) - stated) <= TOL
                                     for v in more for income in incomes) else None
        cap = self.max_insurable
        if abs(stated - cap) <= TOL:
            names = [name for v in incomes for name, part in self.extra_in(r)
                     if v < cap - TOL <= v + part]
            return names and (f"БРУТО стига тавана само ако в него липсва {names[0]} (K1): или "
                              f"липсва, или осигурителният доход е завишен")
        names = [name for v in incomes for name, part in self.extra_in(r)
                 if abs(round(v + part, 2) - stated) <= TOL]
        return names and (
            f"осигурителният доход е точно БРУТО и още веднъж {names[0]}: или в БРУТО липсва това "
            f"начисление (K1), или е осигурено два пъти")

    # ------------------------------------------------------------ first pass: one row by itself
    def check_days(self, r):
        """K2: an amount typed into a column meant for days."""
        # DAY_TOL rather than the money TOL, for the reason given at its
        # definition; the norm estimate reads the same rule the same way.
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
            meta = self.known.get(concept)
            if meta is None or K2_HEADER_EXCLUDE.search(meta["header"]):
                continue
            v = self.cell(concept, r)
            if v is not None and abs(v - round(v)) > DAY_TOL:
                self.add(K2_AMOUNT_IN_DAY_COLUMN, r,
                         text=f"{self.name}!{r}: „{meta['header']}“ ({concept}) е {v:.2f} — "
                              f"дробна част в колона за дни означава, че там е "
                              f"въведена сума, не брой дни")

    def check_net(self, r):
        """I1: vertical reconciliation."""
        vertical, unwithheld = vertical_findings(self.name, self.chain[r], self.layouts,
                                                 self.tax_rate)
        self.findings += vertical
        if unwithheld and not self.tax_open:
            self.cov["voucher_tax_unwithheld"].append(r)

    def check_sick_days(self, r):
        """I5, narrow: sick pay accrued with zero sick days."""
        sick_pay = self.value("болнични", r)
        if sick_pay > TOL and self.cell("дни болничен", r) == 0:
            self.add(I5_SICK_PAY_WITHOUT_DAYS, r,
                     text=f"{self.name}!{r}: болнични от работодателя {sick_pay:.2f}, но "
                          f"дни болничен е 0")

    def check_minimum(self, r):
        """B1 and B5: основна and осиг. доход below the minimum wage."""
        # A row's own hours below the sheet's full-time hours, or its own
        # worked days below the full-month days, means B1/B5 cannot
        # compare it against the full МРЗ without the missing fraction - skip
        # rather than prorate a number this script was not given.
        hours, days = self.cell("часове на ден", r), self.cell("отработени дни", r)
        if (self.min_wage is None or self.cov["min_wage_gate"] is not None
                or (None not in (self.full_time_hours, hours)
                    and hours < self.full_time_hours - TOL)
                or (None not in (self.full_month_days, days)
                    and days < self.full_month_days - TOL)):
            return
        for concept, check_id, name in (
                ("основна", B1_BELOW_MIN_WAGE, "основна"),
                ("осиг. доход", B5_INSURABLE_BELOW_MIN_WAGE, "осигурителен доход")):
            v = self.cell(concept, r)
            if v is not None and v < self.min_wage - TOL:
                self.add(check_id, r, stated=v, due=self.min_wage,
                         text=f"{self.name}!{r}: {name} {v:.2f} под МРЗ {self.min_wage:.2f} "
                              f"за периода")

    def check_cap(self, r):
        """B4: осиг. доход above the maximum insurable income, or capped at a
        neighbouring period's threshold instead of this period's own."""
        osig = self.cell("осиг. доход", r)
        if self.max_insurable is None or osig is None:
            return
        if osig > self.max_insurable + TOL:
            self.at_cap_b4[r] = len(self.findings)
            self.add(B4_ABOVE_MAX_INSURABLE, r, stated=osig, due=self.max_insurable,
                     basis=FN.cap_basis(self.year),
                     text=f"{self.name}!{r}: осигурителен доход {osig:.2f} над "
                          f"максималния {self.max_insurable:.2f} за периода")
        elif osig < self.max_insurable - TOL and any(
                abs(osig - oc) < TOL for oc in self.other_caps):
            self.at_cap_b4[r] = len(self.findings)
            self.other_cap.add(r)
            self.add(B4_ABOVE_MAX_INSURABLE, r, stated=osig, due=self.max_insurable,
                     basis=FN.cap_basis(self.year),
                     text=f"{self.name}!{r}: осигурителен доход {osig:.2f} съвпада с "
                          f"максималния за друг период, не {self.max_insurable:.2f} "
                          f"за този")
        elif self.cov["stale_cap_check"] == "known" and any(
                abs(osig - c) < 0.005 for c in self.stale_caps):
            self.check_stale_cap(r, osig)

    def check_stale_cap(self, r, osig):
        """The other half of B4: a row at an earlier year's cap. What it says of the income goes
        to `stale_rows`; a row whose income the sheet does not show is for a person."""
        pay, bruto, benefit = self.accrued(r), self.gross(r), self.benefit[r]
        osig -= benefit             # what of the declared figure is pay
        comp_224, benefits = self.outside_gross(r)
        apart = self.paid_in(self.unread + self.ignored, r, bruto)
        shown = row_income(pay, comp_224, benefits, [
            x for x in self.paid_in(self.unread, r, bruto) if not NOT_PAY.search(x[0])], bruto)
        either = {frozenset(way): way for inside in {comp_224, 0} for way in (
            row_income(osig, inside, benefits, apart, bruto) or (0, []))[1] if way}
        # Or beside the amounts that the accruals themselves needed to close.
        for way in shown[1] if shown else ():
            rest = [x for x in apart if x not in way]
            for part in (p for n in (1, 2) for p in combinations(rest, n)):
                if abs(pay - sum(v for _, v in part) - osig) <= TOL:
                    either.setdefault(frozenset(way + part), way + part)
        own = self.own[r]
        if own and not self.unnamed_in(r) and not (
                self.mapping.base_salary == PF.CONTRACT and own.source == "columns"):
            self.settle_old_cap(r, pay, bruto, osig)
        elif shown and shown[0] > osig + TOL and either:
            # Right if a part of „Основна“ was not earned, wrong if all of it was.
            self.cov["stale_cap_either"][r] = (
                round(shown[0] + benefit, 2), [[h for h, _ in way] for way in either.values()])
        elif shown is None:
            # Not its income - unless nothing on the sheet reaches the old cap,
            # in БРУТО or in a column of either kind, and there is no question.
            could = round(pay + sum(v for _, v in apart), 2)
            if max(could, bruto or 0) > osig + TOL:
                self.cov["stale_cap_unsettled"].append(r)
                if own:
                    self.by_hand(own.why, r)
            elif could >= osig - TOL:
                self.cov["stale_cap_fits"].append(r)
        elif shown[0] > osig + TOL:
            # A payment nobody has named, as large as the leave pay: „Основна“
            # may hold the leave already, and what else БРУТО needs to close may
            # be pay or not. Of the incomes this leaves over the old cap, the
            # smallest is all that is certain.
            leave = self.money("платен отпуск", r)
            less = leave and row_income(pay - leave, comp_224, benefits, apart, bruto)
            possible = [round(less[0] + sum(v for _, v in part), 2)
                        for way in (less[1] if less else ())
                        for n in range(len(way)) for part in combinations(way, n)]
            least = min((x for x in possible if x > osig + TOL), default=pay)
            if least < pay:
                self.at_least.add(r)
                pay = least
            self.stale_rows[r] = (round(pay + benefit, 2), None)
        else:
            # What the mapping leaves aside proves no income, and may be some.
            _, ways = row_income(pay, comp_224, benefits, apart, bruto)
            over = [[h for h, _ in way] for way in ways
                    if pay + sum(v for _, v in way) > osig + TOL]
            if over:
                self.cov["stale_cap_unread"][r] = over

    def settle_old_cap(self, r, pay, bruto, osig):
        """A row at an earlier year's cap whose income income_of() has worked out, or has
        said why it is not known. Of an income that is not over that cap there is nothing
        to say here: what it is short or over is F1, in the second pass. `osig` is the cap
        without the benefits that the company insures."""
        income, benefit = self.own[r], self.benefit[r]
        if income.source is None:
            if max(pay, bruto or 0) > osig + TOL:
                self.cov["stale_cap_unsettled"].append(r)
            self.by_hand(income.why, r)
        elif income.closes:
            if pay <= osig + TOL:
                return
            if self.closes_beside(r):
                self.cov["stale_cap_unsettled"].append(r)
                self.by_hand(NOT_PLACED, r)
            else:
                self.stale_rows[r] = (round(pay + benefit, 2), None)
        elif income.source == "columns":
            # What was earned, by the mapping, and БРУТО does not agree with it.
            if pay > osig + TOL and self.denied:
                self.cov["stale_cap_unsettled"].append(r)
                self.by_hand(NOT_CLOSED_ANYWHERE, r)
            elif min(pay, self.least_gross(r)) > osig + TOL:
                self.at_least.add(r)
                self.stale_rows[r] = (round(min(pay, self.least_gross(r)) + benefit, 2),
                                      self.disagree(r))
            elif pay > osig + TOL:
                self.cov["stale_cap_unsettled"].append(r)
                self.by_hand(NOT_CLOSED, r)
        elif income.amount > osig + TOL:
            missed = self.missed_payment(r, [income.amount], osig)
            if missed:
                self.cov["stale_cap_unsettled"].append(r)
                self.by_hand(missed, r)
                return
            self.from_gross(r)
            self.at_least.add(r)
            # A contribution or a rate is no payment, whatever list it is in.
            least = min([income.amount] + [
                x for x in (round(income.amount - v, 2) for _, v, no_pay in self.set_aside(r)
                            if not no_pay) if x > osig + TOL])
            self.stale_rows[r] = (round(least + benefit, 2), FROM_GROSS + (
                ", и без сума от `ignore`, която може да е такова плащане"
                if least < income.amount else "") + WHOLE_GROSS)
        elif abs(income.amount - osig) <= TOL:
            self.from_gross(r)      # right, and that has to be said where nothing else is run

    def disagree(self, r):
        """What a finding says next to its figure where accrued pay is not the row's БРУТО."""
        return (f". Колоните дават {self.accrued(r):.2f}, а БРУТО {self.gross(r):.2f} — провери и "
                f"защо не се събират (K1)")

    def check_tzpb(self, r):
        """F5: ТЗПБ extracted below the declared rate."""
        # Skipped on sick/maternity days: the employer's total there also carries
        # the ЗО по т. 5 contribution on МОД (F9), which this algebra would
        # misread as part of ТЗПБ.
        employer_no_tzpb = self.flat.get("employer_no_tzpb_pct")
        osig, paid = self.cell("осиг. доход", r), self.cell("вноски раб-л", r)
        if (None in (self.declared_tzpb, employer_no_tzpb, paid) or not osig or osig <= TOL
                or self.value("дни болничен", r) or self.value("дни майчинство", r)):
            return
        implied = round(paid / osig * 100.0 - employer_no_tzpb, 4)
        if implied < self.declared_tzpb - 0.05:
            self.add(F5_TZPB_BELOW_DUE, r, stated=implied, due=self.declared_tzpb,
                     text=f"{self.name}!{r}: изведен ТЗПБ {implied:.2f}% под "
                          f"декларирания {self.declared_tzpb:.2f}%")

    def check_people(self):
        """I8: duplicated people."""
        # A copy-pasted row, not two different people who happen to share a name:
        # flagged only when the name AND бруто/осиг. доход/нето all agree exactly,
        # the same way F1/F9/F10 never print the name column's own content
        # (preflight.py's own rule: the name column is not reproduced in a report).
        figures = ("бруто", "осиг. доход", "нето")
        if any(c not in self.known for c in ("име",) + figures):
            return
        seen = {}
        for r in self.rows:
            name = self.ws.cell(r, self.known["име"]["col"]).value
            if not isinstance(name, str) or not name.strip():
                continue
            fig = [self.cell(c, r) for c in figures]
            if None in fig:
                continue
            # One finding per repeated row, not one per EARLIER match: three
            # identical rows are one copy-pasted error repeated twice, not three
            # things to fix, the same "one cause, not N findings" principle
            # otchet.md states for the report as a whole - so stop at the first
            # match instead of reporting against every earlier occurrence.
            others = seen.setdefault(" ".join(name.split()).casefold(), [])
            same = next((other for other, theirs in others
                         if all(abs(a - b) <= TOL for a, b in zip(fig, theirs))), None)
            if same:
                self.add(I8_DUPLICATED_PEOPLE, r,
                         text=f"{self.name}!{r}: същото име и същите "
                              f"бруто/осиг. доход/нето като ред {same} — "
                              f"може да е копиран ред, а може и да са две "
                              f"лица със същото име и еднакво заплащане; "
                              f"провери преди да заключиш")
            others.append((r, fig))

    # ------------------------------------------------------------ second pass: the composition
    def read_composition(self):
        """Every row as the composition reads it, or why the sheet cannot be read so."""
        # The first gate is the cap itself: with no maximum insurable income for the
        # period, „capped“ and „declared too low“ are the same figure.
        # A column that may hold no money is a gate too, see `left_out`.
        # One that the nets have shown to be the voucher tax is not unrecognised any more.
        unknown = len(self.s["unknown"]) - bool(self.cov["voucher_tax_read"])
        # A concept whose only column the mapping lists as another payment is not missing: the
        # rows with an amount in it are for a person, and the others have none.
        # Nor is one that the file has no column for, once the company has said where everything
        # stands and no column is left unnamed: nobody has a card then. БРУТО still has to close.
        missing = [c for c in COMPOSITION_CONCEPTS if c not in self.known
                   and c not in {m["concept"] for m in self.doubtful}
                   and not (self.mapping.places_answered() and c not in ALWAYS_NEEDED)]
        if missing or unknown or self.max_insurable is None or self.left_out:
            self.cov["composition_gate_reason"] = self._why_not_read(missing, unknown)
            return
        self.cov["composition_ran"] = True
        if self.cov["stale_cap_check"]:
            self.cov["stale_cap_check"] = "full"
        self.composition = [x for x in map(self.composed, self.rows) if x]

    def judge(self):
        """F1/F10/F9(insurable)/F1(compensation): what the insurable income is made of.

        A second pass, over every row again: the file's practice for the contested
        elements can only be inferred after every row's own composition is solved
        once. See the module docstring for the method and its two hard limits: without
        `payments` nothing is decided at the cap, nor without accruals for work. Where the
        composition is not read, only the rows at an old cap that the first pass has settled.
        """
        for x in self.composition or ():
            self.check_income(x, self.practice)
        for r, (income, note) in self.stale_rows.items() if self.composition is None else ():
            why = self.question(r)
            if why:
                self.by_hand(why, r)
            else:
                self.add_stale_cap(r, income, False, note)
        return [f for f in self.findings if f]

    def _why_not_read(self, missing, unknown):
        reasons = []
        if self.max_insurable is None:
            reasons.append("няма максимален осигурителен доход за периода в "
                           "references/stavki/ — ред на тавана не се различава от "
                           "занижен")
        if missing:
            reasons.append("липсващи понятия: " + ", ".join(missing) + (
                f" (ако файлът няма такива колони, отговори и на `{PF.IN_GROSS}`, и на "
                f"`{PF.BESIDE_GROSS}` — [] значи „няма“)"
                if self.mapping.base_salary and not set(missing) & set(ALWAYS_NEEDED) else ""))
        if unknown:
            reasons.append(f"{unknown} неразпознати колони")
        reasons += [f"„{h}“ не е сума — БРУТО се затваря без нея" if said is False else
                    f"не се вижда дали „{h}“ е сума — обяви колоната в mapping.yaml"
                    for h, said in self.cov["left_out"]]
        return "; ".join(reasons)

    def add_stale_cap(self, r, income, exact, note, practice=None):
        depends = self.depends(r, practice)
        finding = stale_cap_finding(
            self.name, r, self.year, self.cell("осиг. доход", r), income, self.max_insurable,
            exact, self.money("болнични", r), self.late_in(r), note, bool(depends))
        finding["text"] += self.with_benefits(r) + depends
        self.findings.append(finding)

    def with_benefits(self, r):
        """What a figure that the reader will not find in the columns says of itself."""
        return "" if not self.benefit[r] else (
            f". От този доход {self.benefit[r]:.2f} са придобивки, които дружеството осигурява "
            f"според описа")

    def composed(self, r):
        """The row as the composition reads it, None where it declares no insurable income:
        `base` is its pay for work with the benefits that the company insures, `el` what else its
        income may be made of, `columns` what the accrual columns give, and `inside` the contested
        elements it holds, or not, as far as the declared figure shows it. `used` is what the
        other benefits are more by where the file leaves the premium out and it has used the
        threshold up before them, and `tells` whether the row can show what it does with it."""
        stated = self.cell("осиг. доход", r)
        if stated is None:
            self.cov["composition_rows_skipped_no_value"] += 1
            return None
        base = columns = round(sum((self.money(c, r) for c in (
            "основна", "клас", "бонус", "платен отпуск")), 0.0) + self.paid(self.owing, r), 2)
        el = dict(in_kind=self.money("карта работодател", r), excess=0.0,
                  sick_pay=self.money("болнични", r), comp_224=self.money(PF.COMPENSATION_224, r))
        el["excess"], used = self.premium_parts(r, self.paid(self.over, r))
        own = self.own[r]
        if own and own.source == "gross":
            # The employer's sick pay is in БРУТО and has its own place in `el`.
            base = round(own.amount - el["sick_pay"], 2)
        at_cap = any(abs(stated - c) < 0.005 for c in [self.max_insurable] + self.other_caps)
        no_work = base <= 0
        base = round(base + self.benefit[r], 2)
        columns = round(columns + self.benefit[r], 2)
        inside = {}
        if not at_cap and not no_work and not (own and own.source is None):
            inside = self.held(base + el["sick_pay"], stated, el["in_kind"], el["excess"], used)
        return dict(row=r, base=base, el=el, columns=columns, stated=stated, at_cap=at_cap,
                    no_work=no_work, inside=inside, used=used, tells=el["excess"] - used > TOL)

    def learn_practice(self):
        """What the file does with its cards and premiums, from the rows that show it. One that
        shows the opposite by an answer in question shows nothing: in a file that does not insure
        what the mapping says it does, an insured card of the same size looks left out."""
        if self.composition is None:
            return
        says = [(x, [self.shown(x["row"], [answer]) for answer in self.open_to(x["row"])])
                for x in self.composition]
        self.practice = self.practice_of([dict(x, inside={
            k: v for k, v in x["inside"].items() if all(way.get(k, v) == v for way in ways)})
            for x, ways in says])

    def shown(self, r, answers):
        """{contested element: whether the declared income holds it} by these answers, as far as
        it shows: inside of composed() for an answer that is not the mapping's."""
        start, whole, over = self.split_income(r, answers)
        start += sum(whole) + max(0, sum(over) - (self.tax_free or 0))
        return self.held(start, self.cell("осиг. доход", r), self.money("карта работодател", r),
                         *self.premium_parts(r, sum(over)))

    @staticmethod
    def held(start, stated, card, excess, used):
        """{contested element: whether it is in `stated`}, where every way from `start` to it
        agrees."""
        ways = {(with_card, premium) for with_card in {False, bool(card)}
                for premium, part in ((False, 0.0), (False, used), (True, excess))
                if abs(round(start + with_card * card + part, 2) - stated) <= TOL}
        return {k: said.pop() for k, said in zip(CONTESTED, map(set, zip(*ways)))
                if len(said) == 1}

    def practice_of(self, rows):
        """{contested element: whether the file insures it, None where that is not known}."""
        practice = {}
        for k in CONTESTED:
            sample = [x["inside"][k] for x in rows if k in x["inside"] and x["el"][k]
                      and (k != "excess" or x["tells"])]
            practice[k] = _mostly(sample) if len(sample) >= 3 else None
            if practice[k] is None and any(x["el"][k] for x in rows):
                self.add(F10_PRACTICE_NOT_ESTABLISHABLE, None,
                         text=f"{self.name}: практиката на файла за "
                              f"{_NAMES[k]} в осигурителния доход не може да "
                              f"се изведе от самия файл ({len(sample)} използваеми реда)")
        return practice

    def check_income(self, x, practice):
        """The declared income of one row against what it is made of."""
        r, el, stated, own = x["row"], x["el"], x["stated"], self.own[x["row"]]
        if x["no_work"] and not own:
            self.cov["composition_rows_skipped_no_work"] += 1
            return
        reached = x["at_cap"] and (self.reaches_cap(x, practice) if own else (True, True))
        if reached and all(reached):
            if own and r in self.at_cap_b4 and not all(self.reaches_cap(x, practice, True)):
                self.findings[self.at_cap_b4[r]]["due"] = None      # see recheck_cap()
            self.from_gross(r)
            self.right_by_answer(r, practice)
            self.cov["composition_rows_skipped_at_cap"] += 1
            return                          # B4 already covers the cap
        if any(r in self.cov[k] for k in STALE_CAP_BY_HAND):
            return                          # not known to be all its income, see row_income()
        if own and own.source is None:
            self.by_hand(own.why, r)
            return
        if reached and any(reached):        # the columns reach the cap and БРУТО does not
            self.by_hand(NOT_PLACED if self.closes_beside(r) else NOT_CLOSED, r)
            return
        if x["no_work"]:
            # The income is the employer's sick pay, and a benefit alone makes none (чл. 6, ал. 2
            # КСО). A file that insures it all the same is not what this check is about.
            practice = dict.fromkeys(CONTESTED)
        by_columns = own is None or own.closes
        known = not any(el[k] and practice[k] is None for k in CONTESTED)
        allowed = {k for k in CONTESTED if practice[k] and el[k]}
        expected = round(x["base"] + el["sick_pay"] + sum(el[k] for k in allowed), 2)
        # Of a premium that the file leaves out nobody says whether it has used the threshold up
        # before the benefits that it insures. Both incomes are right, and neither is the due one.
        x["right"] = [expected] + [round(expected + x["used"], 2)] * (
            practice["excess"] is False and x["used"] > TOL)
        clear = known and len(x["right"]) == 1

        # A cap carried over the year boundary. Two ways to know the row's income
        # exceeds it. What is insurable under every reading alone does - decided
        # in the first pass, nothing about the file's practice matters, and what
        # this pass adds is the exact due figure. Or it takes a contested element
        # to get past the cap: then only an established practice says it is
        # inside, decided in compare_income(), where the row would otherwise be called
        # unexplained while the old cap explains it.
        why = self.question(r, practice) if r in self.stale_rows else self.doubt(
            x, practice, known, allowed, by_columns)
        if why:
            self.by_hand(why, r)
            return
        self.count_row(r)
        if r in self.stale_rows:
            amount, note = self.stale_rows[r]
            if r in self.at_least:
                self.add_stale_cap(r, amount, False, note, practice)
            else:
                self.add_stale_cap(r, expected, clear, note, practice)
            return
        if r in self.at_cap_b4:
            self.recheck_cap(x, practice, expected, clear, by_columns)
        if known and not any(abs(stated - v) <= TOL for v in x["right"]):
            self.compare_income(x, practice, allowed, by_columns)
        elif not self.check_statutory(x, practice):
            self.right_by_answer(r, practice)

    def right_by_answer(self, r, practice):
        """A row with nothing to say of, where that rests on an answer another row contradicts."""
        answers = [] if r in self.at_cap_b4 else list(self.turns_on(r, practice))
        if answers:
            self.cov["by_open_answer"].setdefault("; или ако ".join(answers), []).append(r)

    def check_statutory(self, x, practice):
        """F9 and F1 of what the law has settled: whether the row has one of the two."""
        r, el, stated = x["row"], x["el"], x["stated"]
        wrong_side = _statutory_misplacements(x["base"], stated, el, TOL, x["used"])
        depends = self.depends(r, practice) if wrong_side else ""
        if "sick_pay" in wrong_side:
            self.add(F9_SICK_PAY_OUT_OF_INSURABLE, r,
                     text=f"{self.name}!{r}: {_NAMES['sick_pay']} "
                          f"({el['sick_pay']:.2f}) е вън от осигурителния "
                          f"доход {stated:.2f} — нито една "
                          f"комбинация от спорните елементи го достига с "
                          f"тях вътре{depends}")
        if "comp_224" in wrong_side:
            self.add(F1_COMPENSATION_IN_INSURABLE, r,
                     text=f"{self.name}!{r}: {_NAMES['comp_224']} "
                          f"({el['comp_224']:.2f}) е вътре в осигурителния "
                          f"доход {stated:.2f} — нито една "
                          f"комбинация от спорните елементи го достига без "
                          f"него{depends}")
        return bool(wrong_side)

    def reaches_cap(self, x, practice, certain=False):
        """Whether the row's income can be this period's cap, which it is declared at, with every
        benefit that the file is not known to leave out - `certain` counts only those that it is
        known to insure, and then it has to be the cap: one answer for each reading of the
        income. Accrued pay that is not its БРУТО has two. An income that the mapping leaves open
        reaches nothing: how little it may be depends on what is not known of it, so the row is a
        person's, with the reason. A cap of another period is no cap to be reached, unless it is
        over this one's."""
        r, own = x["row"], self.own[x["row"]]
        if r in self.other_cap or own.source is None:
            return False, False
        readings = (own.amount,) * 2
        if own.source == "columns" and (not own.closes or self.closes_beside(r)):
            readings = self.least_gross(r), own.amount
        benefits = self.with_contested(self.benefit[r], x["el"]["in_kind"], x["el"]["excess"],
                                       x["used"], practice)
        cap = min(x["stated"], self.max_insurable)
        return tuple(v + (min if certain else max)(benefits) >= cap - TOL for v in readings)

    def closes_beside(self, r):
        """The чл. 224 pay of a row whose accrued pay is its БРУТО only if that pay stands
        beside it, where the mapping does not say so and an amount in `ignore` is as large,
        else 0. If that is a deduction for absence of as many days, the pay is in БРУТО and
        less was earned."""
        comp_224 = self.outside_gross(r)[0]
        return comp_224 if abs(round(self.gross(r) - self.own[r].amount, 2)) <= TOL and any(
            abs(v - comp_224) <= TOL for _, v, _ in self.set_aside(r)) else 0

    def count_row(self, r):
        self.cov["composition_rows_evaluated"] += 1
        self.from_gross(r)

    def doubt(self, x, practice, known, allowed, by_columns):
        """Why the row is for a person although its income is known, else None."""
        r, el, stated, own = x["row"], x["el"], x["stated"], self.own[x["row"]]
        if not own:
            return None
        possible = self.with_contested(x["base"] + el["sick_pay"], el["in_kind"], el["excess"],
                                       x["used"], practice)
        if self.closes_beside(r):
            return NOT_PLACED
        if any(abs(v - stated) <= TOL for v in possible):
            return NOT_CLOSED if not by_columns and own.source == "columns" else None
        others, why = self.other_benefits(x, practice, possible)
        # Declared over the cap, and over it by every reading: then the cap is due.
        over = r in self.at_cap_b4 and min([stated] + possible) >= self.max_insurable - TOL
        if any(abs(v - stated) <= TOL for v in others) and not over:
            return why + self.say_answers(r, *self.answers_for(r, practice), without_only=True)
        # Before a row whose columns are not its БРУТО is accused, or one that a contract
        # salary closes only because such an amount is as large as what was not earned:
        # what the mapping has left aside may be all that is wrong, and it is the mapping.
        # No sheet shows that all of a salary was earned: the row with the most days on it may be
        # of somebody who left with all the others.
        possible = possible + others
        beside = not by_columns or self.mapping.base_salary == PF.CONTRACT
        why = beside and self.missed_payment(r, possible, stated)
        if why and by_columns:
            asked = self.question(r, practice)
            why = (f"{asked}. Друга възможност: " if asked else "") + why + NOT_ALL_EARNED
        elif why:
            why += self.say_answers(r, *self.answers_for(r, practice), without_only=True)
        why = why or self.question(r, practice)
        if not by_columns:
            why = why or (NOT_CLOSED_ANYWHERE if self.denied else
                          self.wrong_gross(x, possible))
        if why:
            return why
        # The same by an answer that another row contradicts: it may be the right one, and then
        # the row would be a person's.
        possible = [v for answer in self.open_to(r) for v in self.incomes(r, [answer], practice)]
        why = beside and self.missed_payment(r, possible, stated)
        why = why + NOT_ALL_EARNED * by_columns if why else (
            not by_columns and self.wrong_gross(x, possible))
        if why:
            return why + self.depends(r, practice)
        # Wrong whatever the file does with its benefits, and by how much depends on it.
        if r in self.at_cap_b4 or _statutory_misplacements(
                x["base"], stated, el, TOL, x["used"]) or known and (
                    len(x["right"]) == 1 or 1 in map(len, self.misplaced(x, allowed))):
            return None
        return self.no_combination(x, practice)

    def no_combination(self, x, practice):
        """The reason for a row that is wrong by an amount that the file does not show."""
        open_ = [self.known[c]["header"] for k, c in (
            ("in_kind", "карта работодател"), ("excess", PREMIUM))
            if x["el"][k] and practice[k] is None]
        names = _named(open_) if open_ else None
        if x["no_work"]:
            return (f"лицето няма начисления за труд, а осигурителният доход не е болничните от "
                    f"работодателя, нито те заедно с {names}")
        if not open_:
            why = (f"осигурителният доход не се получава нито ако необлагаемият праг се приспадне "
                   f"от придобивките, които дружеството осигурява, нито ако го изчерпва "
                   f"„{self.known[PREMIUM]['header']}“, която файлът не осигурява")
        else:
            why = (f"осигурителният доход не се получава нито с {names}, нито без "
                   + ("нея, а дали файлът я осигурява" if len(open_) == 1 else
                      "тях, а дали файлът ги осигурява") + ", не се вижда")
        return why + self.say_answers(x["row"], *self.answers_for(x["row"], practice))

    def other_benefits(self, x, practice, possible):
        """(the incomes with the benefits that the company insures counted in another way than
        this script does, why a person has to look at a row that declares one of them)."""
        r = x["row"]
        if x["no_work"]:
            return [round(v + self.insured_benefits(r), 2) for v in possible], BENEFIT_ALONE
        return self.by_own_threshold(r, practice=practice), OWN_THRESHOLD

    def misplaced(self, x, allowed):
        """(what is in the declared income and should not be, what is not and should): each of
        them alone explains it."""
        el, stated = x["el"], x["stated"]
        inside = allowed | ({"sick_pay"} if el["sick_pay"] else set())

        def explains(k, sign):
            # What the others are more by stands beside a premium that is left out, and an
            # insured one leaves nothing of it.
            start = x["right"] if k != "excess" else x["right"][:1] if sign > 0 else [
                x["right"][0], x["right"][0] + x["used"]]
            return any(abs(round(v + sign * el[k], 2) - stated) <= TOL for v in start)
        return ([k for k, v in el.items() if v and k not in inside and explains(k, 1)],
                [k for k in inside if explains(k, -1)])

    def recheck_cap(self, x, practice, expected, clear, by_columns):
        """Declared over the cap or at another period's, on a row whose own income may not reach
        this one's: B4 named the cap as the due figure before the composition was known."""
        r, own, cap = x["row"], self.own[x["row"]], self.max_insurable
        at, due = self.at_cap_b4[r], min(expected, cap)
        if r in self.other_cap and abs(expected - x["stated"]) <= TOL:
            self.findings[at] = None        # it is what the person earned, and no cap at all
            return
        depends = self.depends(r, practice)
        if depends:
            self.findings[at]["due"] = None
            self.findings[at]["text"] += (
                f", а по описа доходът е {expected:.2f}" if clear else "") + depends
            return
        # The cap is due only if the income reaches it: whether a benefit lifts it there
        # is not known, or the columns do and БРУТО does not.
        reached = due if by_columns or own.source == "gross" else min(
            due, self.least_gross(r) + self.benefit[r])
        if own and reached < cap - TOL:
            self.findings[at]["due"] = None
        if clear and due < cap - TOL:
            by = "съставките на реда" if by_columns or own.source == "columns" else "БРУТО"
            # By another answer the income is what the row declares, and the cap is due. A payment
            # that is wrongly insured is no such answer, and the text says so of it.
            other, asked = self.fits_if(r, practice), any(self.answers_for(r, practice))
            self.findings[at] = FN.make_finding(
                B4_ABOVE_MAX_INSURABLE, sheet=self.name, row=r, stated=x["stated"],
                due=due if by_columns and not asked else None, basis=FN.cap_basis(self.year),
                text=self.findings[at]["text"] + f", а по {by} е {due:.2f}" + (
                    self.with_benefits(r) + other))

    def compare_income(self, x, practice, allowed, by_columns):
        """The declared income is not the expected one: one element on the wrong side, last
        year's cap, or no explanation at all."""
        r, el, stated, own = x["row"], x["el"], x["stated"], self.own[x["row"]]
        ref, expected = f"{self.name}!{r}", x["right"][0]
        added, removed = self.misplaced(x, allowed)
        if len(added) == 1:
            k = added[0]
            self.add(_ID_FOR[k], r,
                     text=f"{ref}: {_NAMES[k]} ({el[k]:.2f}) е вътре в "
                          f"осигурителния доход, докато другите редове го "
                          f"оставят вън" + self.fits_if(r, practice) + self.depends(r, practice))
        elif len(removed) == 1:
            k = removed[0]
            self.add(_ID_FOR[k], r,
                     text=f"{ref}: {_NAMES[k]} ({el[k]:.2f}) е вън от "
                          f"осигурителния доход, докато другите редове го "
                          f"включват" + self.fits_if(r, practice) + self.depends(r, practice))
        elif len(x["right"]) > 1 and self.check_statutory(x, practice):
            return          # two incomes are right and none is due: it is wrong by the law
        elif any(abs(stated - c) < 0.005 and expected > c + TOL for c in self.stale_caps):
            self.add_stale_cap(r, expected, True, None if by_columns else (
                FROM_GROSS + WHOLE_GROSS if own.source == "gross" else self.disagree(r)), practice)
        elif r not in self.at_cap_b4:       # B4 already carries this row's due figure
            due = min(expected, self.max_insurable)
            limit = (f", ограничено до максималния {self.max_insurable:.2f}"
                     if due < expected else "")
            text = (f"{ref}: осигурителният доход {stated:.2f} не съвпада "
                    f"с работната база {x['base']:.2f} плюс допустимото по "
                    f"практиката на файла ({expected:.2f}){limit}")
            if not by_columns and own.source == "gross":
                text = (f"{ref}: осигурителният доход {stated:.2f} не "
                        f"съвпада с дохода по БРУТО, който с допустимото по "
                        f"практиката на файла е {expected:.2f}{limit}"
                        f"{FROM_GROSS}, а колоните дават {x['columns']:.2f}. "
                        f"Провери и дали в БРУТО не липсва начисление (K1)")
            elif not by_columns:
                text += (f". „Основна“ според описа е начислената, но колоните не "
                         f"дават БРУТО ({self.gross(r):.2f}) — провери и него (K1)")
            depends = self.depends(r, practice)
            text += self.with_benefits(r) + self.fits_if(r, practice) + depends
            if not own and not row_income(self.accrued(r), *self.outside_gross(r), [],
                                          self.gross(r)):
                self.cov["payments_would_help"] = True
            self.add(F1_INSURABLE_UNEXPLAINED, r, stated=stated,
                     due=due if by_columns and not depends else None, text=text)


def check(path, mapping=None, kid=None, group=None, tzpb=None):
    """(findings, coverage): findings as a list of dicts, coverage as one dict per
    sheet describing how many rows this script actually evaluated against how many
    are there - never writes, reads the workbook once, values only.

    A finding says what is wrong; coverage says what was looked at, which a reader
    cannot get from the findings alone - a clean sheet and an unevaluated one both
    raise nothing. The insurable-income composition pass in particular is gated on
    the whole sheet (any unrecognised column blocks it entirely, see the module
    docstring) and skips individual rows at the cap or with no accruals for work, fewer of
    them with `payments` in the mapping - both silent before this return value existed.
    """
    mapping = mapping or PF.Mapping()
    data = PF.analyse(path, mapping, kid, group, tzpb)
    problems = PF.payment_problems(data)
    if problems:
        raise PF.MappingError("; ".join(problems))
    wb = openpyxl.load_workbook(path, data_only=True)
    flat = R.load_flat(SKILL_DIR)
    findings, coverage, sheets = [], [], []
    for s in data["sheets"]:
        ws = wb[s["name"]]
        last = (s["totals_row"] - 1) if s["totals_row"] else ws.max_row
        reason = ("no header row found" if s["header_row"] is None or not s["first_row"] else
                  "no data row found" if last < s["first_row"] else None)
        if reason:
            coverage.append(dict(sheet=s["name"], rows_total=0, skip_reason=reason))
            continue
        sheets.append(Sheet(ws, s, last, mapping, flat, tzpb))
        coverage.append(sheets[-1].cov)
    for found in judge_together(sheets):
        findings += found
    return findings, coverage


def judge_together(sheets):
    """The findings of each of these sheets of one file. The mapping is one for all of them, so an
    answer that a row of one sheet contradicts is in question on the others as well.

    What the file does with a card is learned from the rows that no such answer touches, and which
    answers a row contradicts depends on what the file does: so they are looked for twice."""
    for sheet in sheets:
        sheet.first_pass()
    for learned in (False, True):
        for sheet in sheets:
            if learned:
                sheet.learn_practice()
            sheet.find_contradictions()
        answers = [(sheet, answer) for sheet in sheets for answer in sheet.open_answers]
        for sheet in sheets:
            sheet.open_to_all([(there, place) for other, (columns, place) in answers
                               if other is not sheet and (there := sheet.same_columns(columns))])
    return [sheet.judge() for sheet in sheets]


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
                     f"защото колоните с договорената заплата дават повече. Начисление, което "
                     f"липсва и в БРУТО, и в осигурителния доход, от тези редове не личи (K1). На "
                     f"тавана не личи и сума, която е в БРУТО в повече: сравни БРУТО на такъв ред "
                     f"с договора и дните")
        for why, held in c["by_hand"].items():
            L.append(f"- за ръчна проверка, редове {_listed(sorted(held))}: {why}" + (
                "" if not why.startswith(QUESTION) else ". По описа доходът е " + _listed([
                    f"{' или '.join(f'{v:.2f}' for v in c['by_mapping'][r])} на ред {r}"
                    for r in sorted(held)])))
        for answers, held in c["by_open_answer"].items():
            L.append(f"- редове {_listed(held)} са верни по описа, а друг ред от файла му "
                     f"противоречи: точен е, ако {answers}. Поправи ли се отговорът, доходът им е "
                     f"друг: пусни проверката отново")
        if c["payments_would_help"]:
            L.append("- има находка по F1 на ред, чиито колони не дават БРУТО. „Основна“ може да "
                     "е договорената заплата, а не начислената, и тогава редът може да е верен")
        if not c["base_salary"] and (c["payments_would_help"] or any(
                c[k] for k in STALE_CAP_BY_HAND if k != "stale_cap_fits")):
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
