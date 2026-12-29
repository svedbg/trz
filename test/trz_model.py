# -*- coding: utf-8 -*-
"""Shared model for the structural test suite.

One source of truth for:
  * the rates of the two 2026 regimes (references/stavki.md),
  * working days per month (чл. 154 КТ),
  * money rounding,
  * the "clean" payroll — what every row looks like when nothing is wrong.

The generator builds from this model and then breaks it on purpose. The checker
recomputes from the same model and must find exactly what was broken.

Column names stay in Bulgarian: they are spreadsheet headers, i.e. data, and the
checker looks them up by their exact text. Everything else is English.

On the contested parts. How benefits in kind and the excess over the
social-expense threshold are treated has more than one defensible reading (see
proverki.md, F10). The model therefore does not fix an answer: a `policy` is
chosen per file and applied consistently. The suite tests **consistency**, not
doctrine — which is also how the skill is told to behave.

Consistency is not symmetry. One of the three readings of the excess — В — is
asymmetric by design: inside the insurable income, outside the taxable base. So the
policy carries a flag per base rather than one per element, and a file applying В
throughout must produce no finding.
"""
from decimal import Decimal, ROUND_HALF_UP
import datetime

# ------------------------------------------------------------------ rounding

def r2(x):
    """Money: two decimals, half away from zero. Not banker's rounding."""
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# --------------------------------------------------------------------- rates
# The dates and statuses live in references/stavki.md and only there - a date copied
# into a comment goes stale silently (this one had). 2026 is split into two regimes
# because the budget was adopted late: the thresholds change on 01.08.2026.
# Every figure here is cross-checked against the reference file by rates_test.py.

REGIMES = {
    "H1": dict(year=2026, period="01.01-31.07.2026", max_insurable=2111.64,
               min_insurable_self=550.66, min_wage=620.20, min_wage_hour=3.74),
    "H2": dict(year=2026, period="01.08-31.12.2026", max_insurable=2300.00,
               min_insurable_self=620.20, min_wage=620.20, min_wage_hour=3.74),
    # One regime for the whole year: the 2027 budget was adopted on time.
    "Y2027": dict(year=2027, period="01.01-31.12.2027", max_insurable=2400.00,
                  min_insurable_self=660.00, min_wage=660.00, min_wage_hour=3.98),
}


def other_regime_id(regime_id):
    """The regime B4's wrong cap comes from.

    In a year split in two, the other half. In a year with one regime, the last regime
    of the year before: nobody can copy a cap from the other half of 2027, but everybody
    can copy December 2026's file into January. REGIMES is written in date order, which
    is what "last" reads.

    Derived, not hardcoded: the routine annual addition of next year's regimes must not
    silently change what "the other period" means, so a year with three regimes, or a
    single one with no year before it, refuses instead of picking one.
    """
    year = REGIMES[regime_id]["year"]
    others = [k for k, v in REGIMES.items() if v["year"] == year and k != regime_id]
    if not others:
        others = [k for k, v in REGIMES.items() if v["year"] == year - 1][-1:]
    if len(others) != 1:
        raise ValueError(f"no single 'other period' for {regime_id} ({year}): "
                         f"candidates {others}")
    return others[0]


def caps_in_play(regime):
    """The maximum insurable incomes a fixture of this regime's year can sit at: its own
    year's, and the one a wrong cap would come from.

    Not every cap in REGIMES. A mutation keeps clear of caps because the checker cannot
    solve a capped row, and adding a year to the table must not move what the existing
    years' seeds generate - a paid eval transcript is graded against its seed's fixture.
    """
    ids = [k for k, v in REGIMES.items() if v["year"] == regime["year"]]
    ids += [i for i in (other_regime_id(k) for k in list(ids)) if i not in ids]
    return [REGIMES[i]["max_insurable"] for i in ids]

EMPLOYEE = {                  # чл. 6, ал. 1 и ал. 3 КСО; ЗЗО - third labour category
    "pension": 6.58,          # fund "Pensions", born after 31.12.1959
    "sickness": 1.40,         # general sickness and maternity
    "unemployment": 0.40,
    "health": 3.20,
    "upf": 2.20,              # supplementary mandatory pension fund
}
EMPLOYEE_TOTAL = 13.78        # the control sum that always holds

EMPLOYER = {                  # the employer's shares of the same funds
    "pension": 8.22,
    "sickness": 2.10,
    "unemployment": 0.60,
}
EMPLOYER_SOCIAL = r2(sum(EMPLOYER.values()))    # 10.92, excluding the accident rate
EMPLOYER_UPF = 2.80
EMPLOYER_HEALTH = 4.80
TZPB_RANGE = (0.40, 1.10)                 # чл. 6, ал. 1, т. 5 КСО; exact % per КИД in the
                                          # ЗБДОО annexes. structural_test refuses a
                                          # fixture whose accident rate is outside it.

TAX_RATE = 0.10                           # ЗДДФЛ
SENIORITY_RATE = 0.6                      # ПМС № 147 - % per year of service
SICK_DAYS_EMPLOYER = 2                    # чл. 40, ал. 5 КСО, from 01.01.2024
SICK_RATE = 0.70                          # чл. 40, ал. 5 КСО
HEALTH_ON_INCAPACITY = 4.80               # чл. 40, ал. 1, т. 5 ЗЗО - employer's cost
# чл. 19, ал. 2 във вр. с чл. 42, ал. 3 ЗДДФЛ. Note this is the limit for ONE group of
# instruments: the statute gives two independent 10% allowances - one for допълнително
# доброволно осигуряване, one for доброволно здравно осигуряване plus застраховки
# „Живот“ - so a person carrying both can reduce the base by up to 20%. The fixture
# models a single deduction column, i.e. one group, so one limit applies here. A file
# with both instruments is not representable yet; see stavki.md.
RELIEF_LIMIT = 0.10

# Premiums for specific working-time regimes. The model does not compute with these -
# suite 1 does - but they live here because this file is the one Python copy of the
# rates and rates_test.py guards it. Keeping a second transcription in checks_test.py
# put four figures outside that guarantee.
NIGHT_FACTOR = 0.0015                     # чл. 8 НСОРЗ - per night hour, of the МРЗ
NIGHT_FLOOR = 0.51                        # 2026 only: ПМС № 201, ДВ бр. 96/20.10.2026,
                                          # deleted it, so 2027 has no floor at all.
                                          # чл. 8 НСОРЗ „но не по-малко от 0,51 евро“,
                                          # ПМС № 353, ДВ бр. 115/30.12.2025. The due
                                          # amount is the higher of the two; for 2026
                                          # the percentage wins (0.9303 > 0.51).
OVERTIME_WORKDAY = 0.50                   # чл. 262, ал. 1, т. 1 КТ
HOLIDAY_MULTIPLIER = 2.0                  # чл. 264 КТ - „удвоения размер“. The statute
                                          # writes the doubling in words and gives no
                                          # numeral, so rates_test guards the phrase.

# 60 лв in euro. Derived rather than copied, so that rates_test.py can check it
# against the reference file - and the derivation is now the law's own: чл. 12 и чл. 13
# ЗВЕРБ divide by the full rate and round on the third decimal, giving 30.68. НАП
# publishes the same figure verbatim. Confirmed 30.08.2026; no longer a hypothesis.
FIXED_EUR_RATE = 1.95583
SOCIAL_EXPENSE_THRESHOLD = r2(60 / FIXED_EUR_RATE)      # 30.68

# The three readings of the excess over the social-expense threshold (stavki.md).
# Each says whether the excess enters the insurable income and the taxable base.
# Reading В is asymmetric on purpose: contributions are due, the personal tax is not,
# and the company pays the ЗКПО tax on the expense. A file that applies В consistently
# is correct, not inconsistent - so the model has to be able to express it, and a
# checker built on a single "is it in the bases" flag reports it as a defect.
# The fourth combination - outside the insurable income, inside the taxable base -
# follows from none of the three and is never generated.
EXCESS_READINGS = {
    "А": dict(insurable=True,  taxable=True),    # приравнен на доход в пари
    "Б": dict(insurable=False, taxable=False),   # социален разход в натура, по ЗКПО
    "В": dict(insurable=True,  taxable=False),   # праг по НЕВДПОВ, освободен по ЗДДФЛ
}


def relief_for(taxable_before, contribution_pension, contribution_life):
    """The чл. 19, ал. 2 ЗДДФЛ relief — TWO independent allowances, not one.

    The statute reduces the monthly base by personal contributions for допълнително
    доброволно осигуряване „в общ размер до 10 на сто", **както и** by those for
    доброволно здравно осигуряване and премии по договори за застраховки „Живот" —
    again „в общ размер до 10 на сто". Each group is capped against the same чл. 42,
    ал. 2 base, so someone holding both can reduce it by up to 20%.

    Treating the two as a single 10% understates the relief and manufactures a false
    „over the limit" finding. The reference file said „до общо 10%" until 31.08.2026;
    this is the corrected rule.
    """
    # A negative base yields no relief rather than a negative one: unclamped, the
    # "relief" would RAISE the base, and a zero-work month with sick days and a
    # withheld contribution produced a definitionally-correct row with negative tax.
    limit = max(0.0, r2(taxable_before * RELIEF_LIMIT))
    applied = 0.0
    if contribution_pension:
        applied += min(contribution_pension, limit)
    if contribution_life:
        applied += min(contribution_life, limit)
    return r2(applied)


def additions_for(policy, in_kind, excess, work_base):
    """What the benefits add to each base, as (insurable, taxable).

    Two numbers, not one — see EXCESS_READINGS. With no accruals for work there is no
    income from labour activity for the benefits to attach to (чл. 6, ал. 2 КСО), so
    both are zero.
    """
    if work_base <= 0:
        return 0.0, 0.0
    ins = tax = 0.0
    if policy["in_kind_in_bases"]:
        ins += in_kind
        tax += in_kind
    if policy["excess_in_insurable"]:
        ins += excess
    if policy["excess_in_taxable"]:
        tax += excess
    return r2(ins), r2(tax)


TOL = 0.02          # money comparisons
TOL_STRICT = 0.005  # totals and control columns


def regime_for(year, month):
    """The regime id for a month the model has rates for, else None.

    The guard is the point. (2025, m) <= (2026, 7) is true for every month, so before
    it a 2025 payroll silently got the 2026 EUR thresholds while being marked
    rates-known - bypassing the refusal machinery that exists for exactly that case.
    """
    if year == 2026:
        return "H1" if month <= 7 else "H2"
    if year == 2027:
        return "Y2027"
    return None


# The years THIS MODEL carries thresholds for - which is narrower than what
# references/stavki.md carries. The reference has 2025 too, in лв; the model holds only
# the EUR regimes, so for the model 2025 is a year it cannot compute and must flow
# through the refusal path like any other. A payroll dated outside these years is the
# case the skill's first rule exists for: no rate from memory, so a conclusion that
# rests on one it does not have must be downgraded rather than guessed. Nothing in the
# Python suites can test that - refusal is a behaviour of the skill, not of the rules -
# so it is `eval_skill.py --refusal` that uses it.
RATES_KNOWN_YEARS = frozenset(v["year"] for v in REGIMES.values())
# The regime a payroll from the first year WITHOUT rates carries: December's file copied
# forward. REGIMES is in date order.
LATEST_REGIME_ID = list(REGIMES)[-1]


# --------------------------------------------------------------- working days
# The fixed public holidays of чл. 154, ал. 1 КТ. Rule of чл. 154, ал. 2: when one of
# these falls on a Saturday or Sunday, the following working day is a day off.
HOLIDAYS_FIXED = [
    (1, 1), (3, 3), (5, 1), (5, 6), (5, 24), (9, 6), (9, 22), (12, 24), (12, 25), (12, 26),
]


def orthodox_easter(year):
    """Easter Sunday in the Bulgarian Orthodox calendar, as a Gregorian date.

    Meeus's Julian algorithm gives the date in the Julian calendar; the offset to the
    Gregorian one is a fixed 13 days for 1900-2099. Verified against 2024-05-05,
    2025-04-20 and 2026-04-12.
    """
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    n = d + e + 114                       # n // 31 is the month: 3 = March, 4 = April
    return datetime.date(year, n // 31, (n % 31) + 1) + datetime.timedelta(days=13)


_DAYS_OFF = {}


def days_off(year):
    """The days actually taken off in `year`, holidays and substitutions together.

    чл. 154, ал. 2 КТ: a fixed holiday falling on a weekend hands its day off to the
    first working day after it that is not itself a holiday or already somebody's
    substitute. The Easter block (Good Friday through Easter Monday) is exempt from
    substitution but still counts as ground a substitute cannot land on - in 2027,
    1 May is Holy Saturday and its substitute must clear Easter Monday too.

    Every holiday is collected in FULL before any substitute is assigned. Assigning
    while collecting was a bug: 24.12.2028 is a Sunday and its substitute was computed
    as Monday 25.12 before the loop had seen that 25.12 and 26.12 are themselves
    holidays - December 2028 came out one working day too long, and every daily rate,
    base and norm reconciliation for that month with it.
    """
    if year not in _DAYS_OFF:
        easter = orthodox_easter(year)
        taken = {easter + datetime.timedelta(days=o) for o in (-2, -1, 0, 1)}
        fixed = sorted(datetime.date(year, m, d) for m, d in HOLIDAYS_FIXED)
        taken.update(fixed)
        for dt in fixed:                          # chronological, so December's
            if dt.weekday() >= 5:                 # queue of substitutes stays fair
                sub = dt
                while sub.weekday() >= 5 or sub in taken:
                    sub += datetime.timedelta(days=1)
                taken.add(sub)
        _DAYS_OFF[year] = taken
    return _DAYS_OFF[year]


DAYS_OFF_2026 = days_off(2026)


def working_days(year, month):
    """Working days in the month: weekdays minus public holidays."""
    off = days_off(year)
    d = datetime.date(year, month, 1)
    n = 0
    while d.month == month:
        if d.weekday() < 5 and d not in off:
            n += 1
        d += datetime.timedelta(days=1)
    return n


# ------------------------------------------------------------------- columns
# A wide western layout - the shape a payroll kept in Excel by an accounting firm
# tends to have. Headers are Bulgarian because they are data; the order and the
# presence of helper and control columns mirror the real thing.
COLUMNS = [
    "№", "Име", "Отдел",
    "Отраб. дни", "Дни платен отпуск", "Дни болничен", "Дни майчинство",
    "Основна за отработеното", "Клас %", "Клас сума", "Бонус",
    "Платен отпуск", "Обезщетение чл. 224", "Болнични (работодател)",
    "БРУТО",
    "ДОО пенсии", "ДОО ОЗМ", "ДОО безработица", "ЗО лична", "ДЗПО-УПФ лична",
    "Лични вноски общо",
    "Осигурителен доход", "Данъчна основа", "ДДФЛ",
    "Удръжка доброволно осиг. (лична)", "Удръжка застраховка Живот (лична)",
    "Удръжка карта (лична част)",
    "НЕТО преди удръжки", "НЕТО за изплащане", "Изплатено", "Разлика",
    "Вноски работодател ДОО+ТЗПБ", "ДЗПО-УПФ работодател", "ЗО работодател",
    "ЗО при болничен/майчинство", "Вноски работодател общо",
    "Карта (за сметка на работодателя)", "Доброволно здравно осигуряване (премия)",
    "Общ разход за труд",
]
COL = {name: i + 1 for i, name in enumerate(COLUMNS)}     # name -> 1-based index

ACCRUALS = ["Основна за отработеното", "Клас сума", "Бонус",
            "Платен отпуск", "Обезщетение чл. 224", "Болнични (работодател)"]
DAY_COLUMNS = ["Отраб. дни", "Дни платен отпуск", "Дни болничен", "Дни майчинство"]
SUMMED_COLUMNS = [c for c in COLUMNS if c not in ("№", "Име", "Отдел", "Клас %")]

# The five employee contribution columns, paired with their rate key.
EMPLOYEE_COLUMNS = (("ДОО пенсии", "pension"), ("ДОО ОЗМ", "sickness"),
                    ("ДОО безработица", "unemployment"), ("ЗО лична", "health"),
                    ("ДЗПО-УПФ лична", "upf"))


# ---------------------------------------------------------- the clean payroll

def permanent_work_pay(base, seniority, wage_system_pay):
    """The month's remuneration of permanent character for the time actually worked.

    The numerator of the base both чл. 177 КТ and чл. 40, ал. 5 КСО measure against.
    чл. 17, ал. 1 НСОРЗ enumerates what goes in; of the elements this model carries,
    that is the salary for the time worked (т. 1) and the length-of-service supplement
    (т. 3, a supplement of permanent character). Everything agreed on top for a single
    month - a bonus, a one-off premium - is in none of the seven points, and чл. 66 КТ
    is the other half of the same rule: a supplement that belongs in the base is one
    the contract names.

    `wage_system_pay` is required, not defaulted, for the same reason the two norms of
    leave_daily_base are: a caller that has not decided what the bonus column is has
    not finished the question, and a silent 0.0 is one of the two answers. It is т. 2 - "възнаграждението над основната работна заплата,
    определено според прилаганите системи за заплащане на труда". That one IS in the
    base however much it looks like a bonus, and the difference is whether a system
    determines it, not what the column is called. A file that characterises its bonus
    column as such pay puts it here; a one-off stays out. Which of the two an
    UNcharacterised column is, is the plugin's install-time question - carried through
    this model as `policy["bonus_in_base"]`, because it is the auditor's configured
    reading rather than a property of the file.

    Note what is NOT here: the paid leave of the base month itself. чл. 17, ал. 1 does
    not list it, and чл. 18, ал. 1 divides by the days **worked**, so pay and divisor
    stay on the same footing. Out too, for reasons of their own, the sick pay - which
    is measured against this figure and would be circular - and the чл. 224 КТ
    compensation, which is not remuneration for labour.
    """
    return r2(base + seniority + wage_system_pay)


def permanent_pay_of(row, bonus_in_base):
    """permanent_work_pay for a payroll ROW, by the configured reading of чл. 17, ал. 1.

    Both the pair fixture and the pair checker need this, and they had a copy each with
    different signatures. A change to how a row's permanent pay is read then has to be
    made twice; miss one and the generator and the checker disagree in silence, which
    is the failure this whole area keeps producing. One helper, one calling convention.
    """
    return permanent_work_pay(row["Основна за отработеното"], row["Клас сума"],
                              row["Бонус"] if bonus_in_base else 0.0)


def average_monthly_working_days(year):
    """чл. 18, ал. 1, изр. второ НСОРЗ: the divisor of the agreed-salary fallback."""
    return sum(working_days(year, m) for m in range(1, 13)) / 12.0


def leave_daily_base_agreed(monthly_salary, seniority_pct, year):
    """The daily figure for leave when no usable base month exists — чл. 177, ал. 2 КТ.

    чл. 18, ал. 1, изр. второ НСОРЗ: when the preceding month has fewer than 10 days
    worked (and чл. 177, ал. 1 has nothing to look back to), the base is the agreed
    basic salary plus the permanent supplements, over the AVERAGE monthly working days
    of the calendar year. Note what does NOT apply here: the ал. 2 coefficient — it
    corrects "установеното по ал. 1, изречение първо" and no more, so this figure is
    used as it comes.
    """
    return monthly_salary * (1 + seniority_pct / 100.0) / average_monthly_working_days(year)


def sick_daily_base(monthly_salary, seniority_pct, norm_days,
                    permanent_pay, worked_days):
    """The daily figure the чл. 40, ал. 5 КСО payment is computed on.

    The statute names two measures and owes the larger: 70% of the average daily
    **gross** remuneration for the month in which the incapacity arose, "но не по-малко
    от" 70% of the average daily **agreed** remuneration.

    Both are built from remuneration of permanent character - see permanent_work_pay -
    so on an unchanged contract they coincide and the max() below is a formality. It
    stops being one where the two can part: a salary changed mid-month, or leave
    carried at a preceding month's rate. What the max() no longer does is let a bonus
    raise the base. A payroll that spreads one over the days of incapacity pays more
    than is owed - in the worker's favour, and still wrong on Декларация обр. 1.
    """
    agreed = monthly_salary * (1 + seniority_pct / 100.0) / norm_days
    gross = permanent_pay / worked_days if worked_days else 0.0
    return max(gross, agreed)


def leave_daily_base(previous_permanent_pay, previous_worked_days,
                     base_norm, leave_norm):
    """The daily figure paid leave is computed on — чл. 177, ал. 1 КТ, чл. 18 НСОРЗ.

    чл. 18, ал. 1: the gross accrued in the last calendar month before the leave in
    which the person worked at least ten days, divided by the days worked in that
    month. What counts as gross is чл. 17, ал. 1 - see permanent_work_pay.

    чл. 18, ал. 2 then corrects the figure by the ratio of the working days of the
    base month to those of the month the leave falls in - always, which is why both
    norms are required arguments. That correction is the reason
    a payroll paying leave from the contract is usually right rather than short: on an
    unchanged contract the two norms cancel and the corrected daily lands exactly on
    the leave month's contracted daily rate. Skip the coefficient and every pair of
    months with different norms turns into a false finding.

    What does move the figure is a preceding month whose permanent pay differs from
    the contract - a raise, a change of hours. A bonus is not such a case: it is in
    none of the seven points of чл. 17, ал. 1, and a payroll that carries it into this
    month's leave days overpays. That is the error the pair fixture builds.
    """
    if not previous_worked_days:
        return 0.0
    # The norms are required, and the coefficient is applied unconditionally. They were
    # optional once, which left the two-argument call - the one that produced the false
    # findings this model was corrected for - valid and silent. A caller that cannot
    # supply them has not decided which months it is talking about.
    return (previous_permanent_pay / previous_worked_days) * (base_norm / leave_norm)


def clean_row(inp, regime, tzpb, policy, norm_days, leave_daily=None):
    """Compute one correct row from its inputs.

    inp: monthly_salary, seniority_pct, days_*, bonus, compensation_224,
         card_employer, card_employee, premium, personal_contribution,
         life_premium_personal
    policy: in_kind_in_bases, excess_in_insurable, excess_in_taxable (bool) -
            one flag per base, because reading В is asymmetric; see the docstring.
            bonus_in_base (bool) - whether an uncharacterised bonus is read as
            чл. 17, ал. 1, т. 2 pay and enters the leave and sick-pay base
    Returns dict: column name -> value.
    """
    ms = inp["monthly_salary"]
    pct = inp["seniority_pct"]
    wd, pl = inp["days_worked"], inp["days_leave"]
    sd, md = inp["days_sick"], inp["days_maternity"]
    daily = ms / norm_days
    uplift = 1 + pct / 100.0

    base = r2(daily * wd)
    seniority = r2(base * pct / 100.0)
    # Without a preceding month there is nothing to measure the leave against, so the
    # contracted daily rate stands in. The pair fixture supplies the real base.
    leave = r2((daily * uplift if leave_daily is None else leave_daily) * pl)
    bonus = r2(inp["bonus"])
    comp_224 = r2(inp["compensation_224"])

    # Two figures, and the distance between them is the point. work_base is everything
    # accrued for labour this month and goes on to the insurable income, bonus
    # included. permanent is the narrower base the sick pay and the leave are measured
    # against - see permanent_work_pay.
    work_base = r2(base + seniority + bonus + leave)
    permanent = permanent_work_pay(base, seniority,
                                   bonus if policy.get("bonus_in_base") else 0.0)
    sick_days_employer = min(sd, SICK_DAYS_EMPLOYER)
    sick_pay = r2(sick_daily_base(ms, pct, norm_days, permanent, wd)
                  * sick_days_employer * SICK_RATE)

    gross = r2(base + seniority + bonus + leave + comp_224 + sick_pay)

    # --- insurable income --------------------------------------------------
    # The чл. 40, ал. 5 КСО payment IS insurable income: чл. 3, ал. 1 НЕВДПОВ names
    # „възнагражденията по чл. 40, ал. 5 от КСО“ among the incomes it covers, and
    # т. 21 of Декларация обр. 1 declares it inside the base. The чл. 224 КТ
    # compensation is not - чл. 1, ал. 8, т. 7 НЕВДПОВ is an exhaustive list of the
    # sums no contributions are due on, and чл. 224 is in it. The two run opposite
    # ways in the tax base as well; see below and F9 in proverki.md.
    in_kind = r2(inp["card_employer"]) if inp["card_employer"] else 0.0
    premium = r2(inp["premium"]) if inp["premium"] else 0.0
    excess = r2(max(0.0, premium - SOCIAL_EXPENSE_THRESHOLD)) if premium else 0.0

    # Two figures, not one: under reading В the excess is inside the insurable income
    # and outside the taxable base. A person with no accruals for work this month (a
    # full month of maternity leave) gets zero on both — see additions_for.
    add_insurable, add_taxable = additions_for(policy, in_kind, excess, work_base)
    insurable = r2(min(regime["max_insurable"],
                       r2(work_base + sick_pay + add_insurable)))

    contributions = {k: r2(insurable * p / 100.0) for k, p in EMPLOYEE.items()}
    employee_total = r2(sum(contributions.values()))

    # --- taxable base ------------------------------------------------------
    # What the benefits add here is not necessarily what they add to the insurable
    # income: reading В puts the excess in one and not the other. The чл. 224 КТ
    # compensation is taxable. The
    # чл. 40, ал. 5 КСО sick pay is not - чл. 24, ал. 2, т. 14 ЗДДФЛ exempts the
    # benefits under part one of the КСО, and the справка по чл. 73, ал. 6 reports
    # it under код 107. It sits inside `gross`, so it is subtracted back out here.
    taxable_before = r2(gross + add_taxable - sick_pay - employee_total)
    relief = relief_for(taxable_before, inp["personal_contribution"],
                        inp["life_premium_personal"])
    taxable = r2(taxable_before - relief)
    tax = r2(taxable * TAX_RATE)

    net_before = r2(gross - employee_total - tax)
    net = r2(net_before - inp["personal_contribution"]
             - inp["life_premium_personal"] - inp["card_employee"])

    # --- employer contributions -------------------------------------------
    er_social = r2(insurable * (EMPLOYER_SOCIAL + tzpb) / 100.0)
    er_upf = r2(insurable * EMPLOYER_UPF / 100.0)
    er_health = r2(insurable * EMPLOYER_HEALTH / 100.0)
    # чл. 40, ал. 1, т. 5 ЗЗО - but NOT for the employer-paid first days. Their
    # чл. 40, ал. 5 pay is insurable income and the full health contribution already
    # rides on it there; т. 17 of Декларация обр. 1 excludes those days from this
    # base by name (quoted in stavki.md), and charging 4.8% on the self-insured
    # minimum for them as well pays health twice. This model did exactly that until
    # the adversarial review held it against the reference's own quote.
    health_days = (sd - sick_days_employer) + md
    er_health_sick = r2(regime["min_insurable_self"] * HEALTH_ON_INCAPACITY / 100.0
                        * health_days / norm_days) if health_days else 0.0
    er_total = r2(er_social + er_upf + er_health + er_health_sick)

    cost = r2(gross + er_total + in_kind + premium)

    return {
        "Отраб. дни": wd, "Дни платен отпуск": pl,
        "Дни болничен": sd, "Дни майчинство": md,
        "Основна за отработеното": base, "Клас %": pct, "Клас сума": seniority,
        "Бонус": bonus, "Платен отпуск": leave, "Обезщетение чл. 224": comp_224,
        "Болнични (работодател)": sick_pay, "БРУТО": gross,
        "ДОО пенсии": contributions["pension"], "ДОО ОЗМ": contributions["sickness"],
        "ДОО безработица": contributions["unemployment"],
        "ЗО лична": contributions["health"], "ДЗПО-УПФ лична": contributions["upf"],
        "Лични вноски общо": employee_total,
        "Осигурителен доход": insurable, "Данъчна основа": taxable, "ДДФЛ": tax,
        "Удръжка доброволно осиг. (лична)": r2(inp["personal_contribution"]),
        "Удръжка застраховка Живот (лична)": r2(inp["life_premium_personal"]),
        "Удръжка карта (лична част)": r2(inp["card_employee"]),
        "НЕТО преди удръжки": net_before, "НЕТО за изплащане": net,
        "Изплатено": net, "Разлика": 0.0,
        "Вноски работодател ДОО+ТЗПБ": er_social, "ДЗПО-УПФ работодател": er_upf,
        "ЗО работодател": er_health, "ЗО при болничен/майчинство": er_health_sick,
        "Вноски работодател общо": er_total,
        "Карта (за сметка на работодателя)": in_kind,
        "Доброволно здравно осигуряване (премия)": premium,
        "Общ разход за труд": cost,
    }


# ------------------------------------------------------------------ scenarios
# id -> (check in proverki.md, one-line description)
SCENARIOS = {
    "K1_sum_omits_column":        ("K1", "gross does not include every accrual column"),
    "K2_amount_in_day_column":    ("K2", "an amount typed into a column meant for days"),
    "K3_stale_contributions":     ("K3", "contributions left over from another period"),
    "K4_control_column_blind":    ("K4", "control column reads zero while money is missing"),
    "K5_total_not_sum":           ("K5", "total row differs from the sum of the cells"),
    "K6_unrounded_accrual":       ("K6", "accrual with more than two decimals"),
    "K7_cost_from_net":           ("K7", "cost of labour computed from net after deductions"),
    "F9_sick_pay_out_of_insurable": ("F9", "sick pay for the first days left out of the insurable income"),
    "F9_sick_pay_in_taxable":     ("F9", "sick pay for the first days left inside the taxable base"),
    "F9_sick_pay_amount":         ("F9", "sick pay computed on the wrong side of чл. 17, ал. 1 for the bonus"),
    "F9_health_on_sick_days":     ("F9", "the чл. 40, ал. 1, т. 5 ЗЗО contribution on the wrong days"),
    "F10_in_kind_asymmetry":      ("F10", "income in kind in one base but not the other"),
    "F10_excess_asymmetry":       ("F10", "threshold excess in one base but not the other"),
    "F7_relief_over_limit":       ("F7", "tax relief above the monthly percentage limit"),
    "F7_relief_not_applied":      ("F7", "a withheld personal contribution reduces no taxable base"),
    "F7_relief_combined_limit":   ("F7", "both relief groups capped against one shared 10% limit"),
    "F5_tzpb_below_due":          ("F5", "employer contributions carry an accident rate below the applicable one"),
    "B4_cap_from_wrong_period":   ("B4", "maximum insurable income taken from the other half-year"),
    "C2_seniority_on_gross":      ("C2", "length-of-service supplement computed on a wider base"),
    "E3_leave_without_seniority": ("E3", "paid leave computed without the supplement"),
    "F1_compensation_in_insurable": ("F1", "the чл. 224 КТ compensation inside the insurable income"),
    "I5_days_do_not_reconcile":   ("I5", "day counts do not add up to the month's norm"),
    "I1_vertical":                ("I1", "the net columns do not follow gross, contributions, tax and deductions"),
    "F6_tax_amount":              ("F6", "the tax is not the rate applied to the taxable base the row states"),
    "A6_base_vs_contract":        ("A6", "the row is computed from a salary other than the contracted one"),
    "F1_insurable_unexplained":   ("F1", "insurable income that no composition of the row's elements reaches"),
    "F6_taxable_unexplained":     ("F6", "taxable base that no catalogued deviation reaches"),
    "F6_compensation_out_of_taxable": ("F6", "the чл. 224 КТ compensation left out of the taxable base"),
}

# Suite 4's scenarios: defects that live in the FORMULAS, invisible in any value
# export. Every one of them was observed in the first real audit this skill ran.
FORMULA_SCENARIOS = {
    "KF1_sum_omits_column":  ("K1", "the gross formula skips an accrual column"),
    "KF2_days_in_money_sum": ("K2", "a day-count cell added into a money formula"),
    "KF3_hard_value_in_formula_column":
                             ("K", "a typed value inside a column of formulas"),
    "KF4_tautological_control":
                             ("K4", "a control column that is algebraically always zero"),
    "KF5_constant_in_formula":
                             ("K", "a parameter inlined as a literal on one row"),
    "KF_shape_deviates":     ("K", "a formula shaped unlike the column's other rows, with no literal in it"),
}

# Scenarios that need two months in one file. They live in the pair fixture
# (`generate_pair.py`, checked by `pair_test.py`), because none of them is
# visible in a single sheet: a stale threshold looks like the threshold, an unexplained
# jump has nothing to jump from, and the base for paid leave is the month before.
PAIR_SCENARIOS = {
    "K8_stale_thresholds":    ("K8", "the later sheet keeps the earlier sheet's thresholds"),
    "I7_unexplained_jump":    ("I7", "gross jumps between adjacent months with nothing to explain it"),
    "E3_leave_base":          ("E3", "paid leave on the wrong side of чл. 17, ал. 1 for the preceding bonus"),
}
