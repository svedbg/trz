#!/usr/bin/env python3
"""Pre-flight check for a real payroll workbook, run before the audit.

This is not a second auditor. It is a gatekeeper: it answers whether the file can be
audited at all, and names what is missing so the answer is not discovered halfway
through. Half the checks in `references/proverki.md` come back „недостатъчни данни" for
reasons visible before the audit starts and fixable once.

Three rules shape the whole tool:

* **The original is never modified.** The workbook is evidence. It is opened, read and
  closed; the normalised extract goes to a separate file the caller names.
* **Nothing is guessed.** Period boundaries are read from `references/stavki.md`, the
  same file the skill takes its figures from, so this tool cannot drift from it. Values
  that are not in the workbook at all - КИД, квалификационна група, ТЗПБ - are reported
  as required inputs, never inferred from the numbers.
* **No personal data leaves the file.** The report is keyed by sheet, row and column
  header; the extract by sheet and cell reference. The name column is located precisely
  so that it can be left out of both.

**It describes, it does not prescribe.** The report says what is wrong with the shape
and never offers the corrected file, or a patch, or a rewritten header. A suggested fix
is an invitation to edit the evidence before the audit has seen it, and the one thing
worse than an unauditable payroll is a tidied one. Merged cells are reported with
„раздели ги в работно копие, не в оригинала" for the same reason.

The mapping describes columns, and only columns. Internal wage rules, a КТД or the
contracts are documents the audit reads as documents (C6); they are not layout, and
folding them into mapping.yaml would turn a description of a spreadsheet into a second,
unversioned copy of company policy. `payments` is still about columns: what „Основна“
shows and which of those in БРУТО owe no contributions are facts no header states.

The checks emit **signals** - machine-readable ids - and the Bulgarian report is
rendered from them. That split is what lets the shape suite assert a planted defect is
found exactly once and *nothing else* is raised; asserting on rendered prose would pass
on a coincidence of wording.

Code and comments are English, per the repository convention. Two things are Bulgarian
because they are data rather than prose: the column headers, matched by their real text,
and the report, read by Bulgarian payroll staff in the same words as the audit it feeds.

Usage:
    python skills/trz-expert/scripts/preflight.py ВЕДОМОСТ.xlsx [--mapping mapping.yaml]
                              [--kid 62] [--group 3] [--tzpb 0.4]
                              [--out report.md] [--extract extract.json]

Exit codes: 0 auditable (warnings allowed), 1 blocked, 2 could not read the file.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys

try:
    import openpyxl
    from openpyxl.utils import get_column_letter
except ImportError:                                          # pragma: no cover
    sys.exit("openpyxl is required: pip install -r test/requirements.txt")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rates as R                                             # noqa: E402

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAVKI = os.path.join(SKILL_DIR, "references", "stavki.md")

# ------------------------------------------------------------------------- signals
# Blocking signals stop the audit; the rest travel into the report's closing section.
# Ids are stable: the shape suite names them, and so will phase 3's consumers.
NO_HEADER = "NO_HEADER"
NO_PERIOD = "NO_PERIOD"
NO_TOTALS = "NO_TOTALS"
NO_FORMULAS = "NO_FORMULAS"
NO_CACHED_VALUES = "NO_CACHED_VALUES"
MERGED_IN_DATA = "MERGED_IN_DATA"
MISSING_REQUIRED = "MISSING_REQUIRED"
UNKNOWN_COLUMNS = "UNKNOWN_COLUMNS"
DUPLICATE_CONCEPT = "DUPLICATE_CONCEPT"
MID_YEAR_BOUNDARY = "MID_YEAR_BOUNDARY"
YEAR_BOUNDARY = "YEAR_BOUNDARY"
MAPPING_UNKNOWN_CONCEPT = "MAPPING_UNKNOWN_CONCEPT"
MAPPING_COLUMN_ABSENT = "MAPPING_COLUMN_ABSENT"
MAPPING_PAYMENTS_UNREADABLE = "MAPPING_PAYMENTS_UNREADABLE"
MAPPING_PAYMENT_CONFLICT = "MAPPING_PAYMENT_CONFLICT"
MAPPING_PAYMENT_DOUBTFUL = "MAPPING_PAYMENT_DOUBTFUL"
MAPPING_PAYMENT_ABSENT = "MAPPING_PAYMENT_ABSENT"
ERROR_CELLS = "ERROR_CELLS"
HIDDEN_SHEET = "HIDDEN_SHEET"
HIDDEN_ROWS = "HIDDEN_ROWS"
HIDDEN_COLUMNS = "HIDDEN_COLUMNS"
NUMBERS_AS_TEXT = "NUMBERS_AS_TEXT"
EXTERNAL_LINKS = "EXTERNAL_LINKS"
NO_KID = "NO_KID"
NO_TZPB = "NO_TZPB"
# A department subtotal earlier in the block matches TOTALS_LABEL too, and taking the
# first match silently truncated every real employee row after it out of the audited
# range - the same failure mode NO_TOTALS exists to name, just with a wrong row instead
# of none. Blocking rather than a guess at which candidate is the real one: the wrong
# guess is a false "everyone after this row was never audited", not a defect to report.
MULTIPLE_TOTALS_CANDIDATES = "MULTIPLE_TOTALS_CANDIDATES"
# A row inside the data block where every known column is blank - a spacer, or an
# employee row someone inserted and never filled in. Neither formula-coverage nor
# cached-value counters see a wholly empty row (nothing to count), so it was invisible
# before this signal existed.
BLANK_DATA_ROW = "BLANK_DATA_ROW"

# The seven values Excel stores when a formula does not resolve.
EXCEL_ERRORS = {"#N/A", "#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#NULL!", "#NUM!"}

BLOCKING = {NO_HEADER, NO_PERIOD, MISSING_REQUIRED, DUPLICATE_CONCEPT,
            MAPPING_UNKNOWN_CONCEPT, MAPPING_COLUMN_ABSENT, MAPPING_PAYMENTS_UNREADABLE,
            MAPPING_PAYMENT_CONFLICT, MULTIPLE_TOTALS_CANDIDATES}

# --------------------------------------------------------------- column vocabulary
# concept -> (required, accepted header spellings). The canonical spellings are the ones
# test/trz_model.py generates, which mirror a real accounting-firm layout; the rest are
# the variants real exports use for the same quantity. test/preflight_test.py asserts
# every canonical name is still recognised here, so the two cannot drift apart silently.
CONCEPTS = {
    "име":            (True,  ["име", "имена", "трите имена", "служител", "работник",
                               "лице"]),
    # Neither „раб. дни" nor a bare „отработени": the first reads more naturally as
    # „работни дни" - the month's norm, a different quantity from days actually worked -
    # and it claimed „Извънр. часове (раб. дни)" on a real layout. The second swallows
    # „Отработени часове", which is hours, not days. Days are named in full here.
    "отработени дни": (True,  ["отраб. дни", "отработени дни", "изработени дни",
                               "отработени работни дни"]),
    "основна":        (True,  ["основна за отработеното", "основна заплата",
                               "основно възнаграждение", "основна", "заплата"]),
    "бруто":          (True,  ["бруто", "брутно", "брутно възнаграждение",
                               "общо начислено", "всичко начислено"]),
    "осиг. доход":    (True,  ["осигурителен доход", "осиг. доход", "осиг доход",
                               "доход за осигуряване"]),
    "данъчна основа": (True,  ["данъчна основа", "основа за данък",
                               "облагаема основа"]),
    # From 2027 (чл. 38, ал. 16 and чл. 65, ал. 18 ЗДДФЛ): a final tax the employer
    # withholds on food vouchers, separate from the 10% advance tax. Read as „данък“ it
    # makes the sheet name the tax twice and DUPLICATE_CONCEPT stops the whole file.
    # The spellings here are only the plain ones - the word order and the punctuation
    # vary too much for a list, so final_tax_concept() decides the rest.
    "данък ваучери":  (False, ["данък ваучери", "данък върху ваучери", "ддфл ваучери",
                               "окончателен данък"]),
    "данък":          (True,  ["ддфл", "данък", "данък общ доход", "дод"]),
    "лични вноски":   (True,  ["лични вноски общо", "лични осигуровки",
                               "осигуровки лице", "лични вноски"]),
    # A real file rarely carries both, but scripts/audit.py's I1 needs to walk the
    # chain from one to the other - "НЕТО преди удръжки" is гросс minus contributions
    # minus tax, "НЕТО за изплащане" is that minus the personal deductions. Collapsing
    # them into one concept, as before 2.17.0, raised DUPLICATE_CONCEPT on any file
    # that names both, which every generate_wide.py fixture does.
    "нето":           (True,  ["нето за изплащане", "нето", "сума за получаване",
                               "за получаване"]),
    "нето преди удръжки": (False, ["нето преди удръжки"]),
    # Same reason, same fix: "Вноски работодател ДОО+ТЗПБ" is one fund's contribution,
    # "Вноски работодател общо" is the sum across all funds - a bare "вноски
    # работодател" spelling matched both by substring, because it is a literal prefix
    # of the first. Removed rather than widened: an exact "Вноски работодател" header
    # still matches through the exact-match pass this concept's remaining spellings
    # cover.
    "вноски раб-л":   (False, ["вноски работодател общо", "осигуровки работодател"]),
    # „Клас %" and „Клас сума" are the rate and the amount - different quantities, and
    # collapsing them into one concept made a correct real layout look like it named the
    # same thing twice. Found by running this tool against test/vedomost_05_2026.xlsx.
    "клас %":         (False, ["клас %", "клас процент", "процент клас"]),
    "клас":           (False, ["клас сума", "клас прослужено време",
                               "прослужено време", "стаж"]),
    "дни отпуск":     (False, ["дни платен отпуск", "дни отпуск", "отпуск дни"]),
    "дни болничен":   (False, ["дни болничен", "болнични дни", "дни временна "
                               "неработоспособност"]),
    "дни майчинство": (False, ["дни майчинство", "майчинство дни"]),
    "болнични":       (False, ["болнични (работодател)", "болнични работодател",
                               "обезщетение чл. 40, ал. 5"]),
    "изплатено":      (False, ["изплатено", "платено", "изплатена сума"]),
    # Added for scripts/audit.py's F1/F6/F9/F10 (2.17.0): the composition-solving method
    # needs every accrual and benefit column named, not only the ones the older checks
    # used - an unrecognised one here is exactly the false-positive risk K1 already
    # taught this file to fear, so audit.py refuses those checks outright rather than
    # guess when UNKNOWN_COLUMNS is non-empty (see analyse()).
    #
    # чл. 224 before „платен отпуск“: under its everyday name it contains that spelling,
    # and the two are opposites - one is insurable income, the other owes no
    # contributions at all (чл. 1, ал. 8, т. 7 НЕВДПОВ).
    "обезщетение чл. 224": (False, ["обезщетение чл. 224", "обезщетение по чл. 224",
                               "обезщетение за неизползван платен отпуск",
                               "обезщетение неизползван платен отпуск",
                               "обезщетение за неизползван отпуск",
                               "обезщетение неизползван отпуск"]),
    "платен отпуск":  (False, ["платен отпуск", "възнаграждение за отпуск",
                               "сума платен отпуск"]),
    "бонус":          (False, ["бонус", "бонуси"]),
    "удръжка доброволно осиг.": (False, ["удръжка доброволно осиг. (лична)",
                               "удръжка доброволно осигуряване"]),
    "удръжка живот":  (False, ["удръжка застраховка живот (лична)",
                               "удръжка застраховка живот"]),
    "удръжка карта":  (False, ["удръжка карта (лична част)"]),
    "карта работодател": (False, ["карта (за сметка на работодателя)"]),
    "доброволно здравно осиг. премия": (False, ["доброволно здравно осигуряване (премия)"]),
    # чл. 22г1 ЗДДФЛ from 2027, § 3 ПЗР ЗДБРБ in 2026: the child relief taken monthly
    # through the employer. No script computes with it - F7 is the model's check - but a
    # sheet that shows it must not lose the insurable-income pass over an "unknown" column.
    # The relief for a child with a disability (чл. 22г) is a second, separate amount and
    # often a second column. Both are in EXACT_ONLY below.
    "облекчение деца": (False, ["облекчение деца", "облекчение за деца",
                               "данъчно облекчение деца", "данъчно облекчение за деца"]),
    "облекчение дете с увреждане": (False, [
        "облекчение дете с увреждане", "облекчение за дете с увреждане",
        "облекчение деца с увреждания", "облекчение за деца с увреждания",
        "данъчно облекчение за дете с увреждане",
        "данъчно облекчение за деца с увреждания"]),
    # B1/B5 (2.18.0): the minimum wage is proportional to contracted time (chl 1 ал.2
    # НСОРЗ), and a part-time row compared against the full МРЗ is a false positive
    # audit.py's own suite-1 fixture caught directly - Стефка Ангелова, 4 hours a day,
    # correctly under the full МРЗ and flagged anyway before this concept existed.
    "часове на ден":  (False, ["раб. време (ч/ден)", "работно време (часове)",
                               "часове на ден", "договорени часове"]),
}

# Concepts recognised by their exact spelling and by nothing looser. No script computes
# with them, so all a guess could do is claim a neighbour - „Брой деца за облекчение“,
# „Основа след облекчение за деца“ - and turn a correct sheet into a blocking
# DUPLICATE_CONCEPT. A header that is close but not exact stays an unknown column, which
# is reported and does not block; the mapping names it if it matters.
EXACT_ONLY = {"облекчение деца", "облекчение дете с увреждане"}

# Concepts never written into the normalised extract. „име" is the payroll's personal
# data; the extract is keyed by row instead, and the audit asks for a name only if a
# finding actually needs one.
NEVER_EXTRACTED = {"име"}

# Which check groups stop being answerable when a concept is absent. Only groups the
# audit would otherwise run - this is the bridge into the report's closing section, and
# the wording matches „какво не е проверено" in SKILL.md on purpose.
DEPENDS = {
    "осиг. доход":    "B3, B4, F1, F2 - осигурителният доход не може да се сверява",
    "данъчна основа": "F6, I1 - данъчната основа не може да се сверява",
    "данък":          "F6, F7, I1 - данъкът не може да се сверява",
    "лични вноски":   "F2, I1 - разпределението на вноските не може да се провери",
    "нето":           "I1, K7 - вертикалната сверка не може да се затвори",
    "нето преди удръжки": "I1 - веригата бруто -> нето преди удръжки не може да се провери отделно от крайното нето",
    "бруто":          "I2, K1 - хоризонталната сверка не може да се затвори",
    "клас":           "C1, C2, C3 - класът не може да се провери",
    "дни болничен":   "F9 - дните за сметка на работодателя не могат да се разделят",
    "изплатено":      "I9 - веригата до изплатеното не може да се затвори",
}

TOTALS_LABEL = re.compile(r"(общо|всичко|тотал|сума|\btotal\b)", re.I)
MONTHS = {"януари": 1, "февруари": 2, "март": 3, "април": 4, "май": 5, "юни": 6,
          "юли": 7, "август": 8, "септември": 9, "октомври": 10, "ноември": 11,
          "декември": 12}


def norm(text):
    """Header text reduced to what identifies it: lowercase, no punctuation runs."""
    s = str(text or "").strip().lower().replace("ё", "е")
    s = re.sub(r"[«»\"'`]+", "", s)
    return re.sub(r"\s+", " ", s)


def regime_boundaries(path=STAVKI):
    """Period boundaries as (start, end) dates, read from the МОД table in stavki.md.

    Read rather than hardcoded: the mid-year split is the thing a copied sheet gets
    wrong, and a second copy of those dates here would be one more place to forget when
    the budget moves them. Same reason rates_test.py parses the file instead of trusting
    trz_model.py.

    stavki.md is an index since 2.14.4 - the МРЗ and МОД tables that carry these date
    ranges live in references/stavki/<topic>.md now, not in the index itself. Every file
    under that directory is read alongside `path`, so a topic move does not silently
    empty this function out.
    """
    try:
        with open(path, encoding="utf8") as f:
            text = f.read()
    except OSError:
        return []
    subdir = os.path.join(os.path.dirname(path), "stavki")
    if os.path.isdir(subdir):
        for fn in sorted(os.listdir(subdir)):
            if fn.endswith(".md"):
                try:
                    with open(os.path.join(subdir, fn), encoding="utf8") as f:
                        text += "\n" + f.read()
                except OSError:
                    continue
    seen, out = set(), []
    for a, b in re.findall(r"\|\s*(\d{2}\.\d{2}\.\d{4})\s*[–-]\s*(\d{2}\.\d{2}\.\d{4})",
                           text):
        if (a, b) in seen:
            continue
        seen.add((a, b))
        try:
            out.append((dt.datetime.strptime(a, "%d.%m.%Y").date(),
                        dt.datetime.strptime(b, "%d.%m.%Y").date()))
        except ValueError:
            continue
    return sorted(out)


# ------------------------------------------------------------------- phase 2: mapping
# `payments` in a mapping: what only the company can say of БРУТО. The payments in it under no
# concept of their own, by whether they owe contributions - none, all of them, or the pension
# ones alone; where чл. 224 pay and the benefits stand, which files count in БРУТО or show
# beside it; which other benefits it insures, whole or over the tax-free threshold; and what
# „Основна“ shows.
WITHOUT, WITH, PENSION_ONLY = "without_contributions", "with_contributions", "pension_only"
IN_GROSS, BESIDE_GROSS = "in_gross", "beside_gross"
PAYMENT_LISTS = (WITHOUT, WITH, PENSION_ONLY, IN_GROSS, BESIDE_GROSS)
INSURED_WHOLE, INSURED_OVER = "insured_whole", "insured_over_threshold"
INSURED_LISTS = (INSURED_WHOLE, INSURED_OVER)
BASE_SALARY, CONTRACT, ACCRUED = "base_salary", "contract", "accrued"
PAYMENT_KEYS = (BASE_SALARY,) + PAYMENT_LISTS + INSURED_LISTS
# Insurable under every reading: pay for work and paid leave (чл. 1, ал. 1 НЕВДПОВ) and the
# employer's sick pay (чл. 3, ал. 1). A list that says otherwise of one of them by its exact
# name stops the file; of a column that only resembles one, it is asked about.
ALWAYS_INSURABLE = ("основна", "клас", "бонус", "платен отпуск", "болнични")
COMPENSATION_224 = "обезщетение чл. 224"
BENEFITS = ("карта работодател", "доброволно здравно осиг. премия")
PLACED = (COMPENSATION_224,) + BENEFITS


class MappingError(ValueError):
    """A mapping no figure may be worked out from."""


class Mapping:
    """A company's declared layout, so month two does not re-guess month one.

    Every company's ведомост differs and the checks look columns up by exact Bulgarian
    text. Declaring the layout once turns the unknown-column list from a monthly
    negotiation into a one-off. The file carries no personal data - column headers and
    the company's КИД, nothing per person - so it can live in version control.
    """

    def __init__(self, raw=None, path=None):
        raw = raw or {}
        self.path = path
        self.company = raw.get("company")
        self.kid = raw.get("kid")
        self.group = raw.get("group")
        self.tzpb = raw.get("tzpb")
        self.header_row = raw.get("header_row")
        self.columns = {k: str(v) for k, v in (raw.get("columns") or {}).items()}
        self.ignore = {norm(x) for x in (raw.get("ignore") or [])}
        # A typo in a concept key would silently do nothing, which is the worst
        # outcome for a file whose whole job is to remove ambiguity.
        self.unknown_concepts = sorted(k for k in self.columns if k not in CONCEPTS)
        self._by_header = {norm(v): k for k, v in self.columns.items()
                           if k in CONCEPTS}
        self._read_payments(raw.get("payments"))

    def _read_payments(self, raw):
        """`payments`, whole or not at all. Half an answer is the dangerous one: without what
        „Основна“ shows, without the payments that owe nothing or the benefits that are insured,
        a row has two incomes, and whichever of them the file declares looks right.

        A key left empty after its colon is not answered; „[]“ says that there are none.
        """
        self.payments, self.insured, self.base_salary = {}, {}, None
        self.payment_errors, self.payment_conflicts = [], []
        if raw is None:
            return
        if not isinstance(raw, dict):
            self.payment_errors.append("под `payments` се очакват ключове, а не стойност")
            return
        self.payment_errors += [f"непознат ключ `{k}`" for k in raw if k not in PAYMENT_KEYS]
        answers = {k: v for k, v in raw.items() if k in PAYMENT_KEYS and v is not None}
        if not answers and not self.payment_errors:
            return
        for k in PAYMENT_LISTS + INSURED_LISTS:
            if k not in answers:
                continue
            items = [answers[k]] if isinstance(answers[k], str) else answers[k]
            if not isinstance(items, list) or any(
                    isinstance(x, bool) or not isinstance(x, (str, int)) or not str(x).strip()
                    for x in items):
                self.payment_errors.append(
                    f"`{k}` не е списък от имена на колони (ако няма такива, напиши [])")
                continue
            (self.insured if k in INSURED_LISTS else self.payments)[k] = {
                norm(x): str(x).strip() for x in items}
        if answers.get(BASE_SALARY) in (CONTRACT, ACCRUED):
            self.base_salary = answers[BASE_SALARY]
        else:
            self.payment_errors.append(
                f"`{BASE_SALARY}` трябва да е {CONTRACT} („Основна“ е договорената заплата за "
                f"целия месец) или {ACCRUED} („Основна“ е начисленото за отработеното)")
        if WITHOUT not in answers:
            self.payment_errors.append(
                f"липсва `{WITHOUT}` — плащанията в БРУТО, върху които не се дължат вноски "
                f"([], ако няма)")
        self.payment_errors += [
            f"липсва `{k}` — придобивките, които дружеството осигурява {what} ([], ако няма)"
            for k, what in ((INSURED_WHOLE, "с цялата сума"),
                            (INSURED_OVER, "само над необлагаемия праг")) if k not in answers]
        places = {}
        for k, listed in [*self.payments.items(), *self.insured.items()]:
            for n, h in listed.items():
                places.setdefault(n, (h, []))[1].append(k)
        for n, (h, lists) in places.items():
            lists += ["ignore"] * (n in self.ignore)
            # Of an insured benefit two things are said: that it is, and where it stands.
            placed = len({IN_GROSS, BESIDE_GROSS} & set(lists)) == 1
            if len(lists) > 1 + (placed and not set(INSURED_LISTS).isdisjoint(lists)):
                self.payment_conflicts.append(
                    f"„{h}“ е и в " + " и в ".join(f"`{k}`" for k in lists))

    def payment(self, header):
        """The list of `payments` that names this header, else None."""
        return next((k for k, listed in self.payments.items() if norm(header) in listed), None)

    def insures(self, header):
        """How the company says that it insures this benefit: one of INSURED_LISTS, else None."""
        return next((k for k, listed in self.insured.items() if norm(header) in listed), None)

    def places_answered(self):
        """Whether the company has said of both places what stands there, „[]“ for nothing. A
        file with no card column has no cards then, and is not one that fails to show them."""
        return bool(self.base_salary) and {IN_GROSS, BESIDE_GROSS} <= set(self.payments)

    @classmethod
    def load(cls, path):
        import yaml                                            # already a dependency
        with open(path, encoding="utf8") as f:
            return cls(yaml.safe_load(f) or {}, path=path)

    def concept_for(self, header):
        return self._by_header.get(norm(header))

    def ignored(self, header):
        return norm(header) in self.ignore


# A tax word followed by one of these and then by the voucher or final tax: a column
# that says what it does (or does not) include is the income tax itself, not the final
# one. „ДДФЛ общо (вкл. данък ваучери)“, „Данък без ваучери“. The same for a base.
# „и“ joins two nouns as easily, so it counts only straight after the tax or the base:
# „ДДФЛ и ваучери“, and not „Данък карти и ваучери“.
_WITH_OR_WITHOUT = (
    r"(?:.*(?:\bвкл|\bс\b|\bсъс\b|\bплюс\b|\+|\bбез\b|\bслед\b|\bпреди\b)"
    r"|(?:\W|\b(?:общ|общо|доход|месечен|за месеца)\b)*\bи\b).*(?:ваучер|\bокончател)")
_BASE_WITH = re.compile(rf"\b(?:данък|ддфл|основа|осн|база)\b{_WITH_OR_WITHOUT}")
_INCOME_TAX_WITH = re.compile(rf"\b(?:данък|ддфл)\b{_WITH_OR_WITHOUT}")
# The same in looser words: something that only the income tax is said of, then a joint, then
# the other tax. „Данък върху доходите и ваучерите“, „Данък 10% и данък ваучери 7%“. Loose
# enough to be asked of the sheet, see names_both_taxes().
_BOTH_TAXES = re.compile(
    r"^(?!.*(?:карт|разход|социалн|придобив|хран|натура|нето|бруто|основа"
    r"|\bосн\b|облагаем))"
    r"(?=.*\b(?:данък|ддфл)\b)(?:(?!ваучер|\bокончател).)*"
    r"(?:доход|заплат|възнагражд|трудов|авансов|(?<![\d.,])(?P<rate>\d+(?:[.,]\d+)?) ?%)"
    r"(?:(?!ваучер|\bокончател).)*(?:\bи\b|\bвкл|\bс\b|\bсъс\b|\bплюс\b|[+/])"
    r".*(?:ваучер|\bокончател)")
# The first tax the header names is a tax on something in particular, not on the income.
_TAX_ON_SOMETHING = re.compile(
    r"(?:(?!\b(?:данък|ддфл)\b).)*\b(?:данък|ддфл)\b (?:(?:върху|в/у) (?!доход|общ)"
    r"|за (?=карт|ваучер|храна|хран|социалн|придобив))")

# The header ends in the tax, set apart from what it is charged on: „Ваучери над 102.26 -
# данък 7%“ is the tax, „Ваучери над 102.26 (за данък)“ may be the excess.
_ENDS_IN_THE_TAX = re.compile(r"[-–—:] ?(?:окончателен )?(?:данък|ддфл)(?: \d[\d.,]* ?%)?$")
# What leaves open whether the column is the tax the person pays: the company's own
# expense tax, the vouchers' cost, the excess the tax is charged on. „за сметка на
# работодателя“ is said of the vouchers as often as of the tax; „удържан от работодателя“
# only of the person's.
_MAYBE_THE_COMPANYS = re.compile(r"разход|(?<!\bот )\b(?:работодател|дружеств|фирм)")
_MAYBE_THE_EXCESS = re.compile(
    r"облагаем|подлежащ|\bза (?:окончателен )?(?:данък|ддфл)\b"
    r"|^(?:(?!\b(?:данък|ддфл)\b).)*(?:превишени|над \d)")
NOT_A_TAX, MAYBE_THE_TAX = object(), object()


# The word for a rate or a coefficient, with no number right beside it. „7%“ and „ставка 7%“
# only say at what rate the amount is.
_A_RATE = re.compile(
    r"(?<!\d)(?<!\d )(?:%|\bпроц(?:ент\w*)?\b)|\bст(?:авк\w*|ав|-ка)\b(?!\W*\d)|\bкоеф")


def _rate_alone(h):
    """Whether the column holds a rate and no amount: „Данък ваучери %“, „% ДДФЛ“, „Ставка данък
    ваучери“. Not where the header names the number too, or the way the tax is worked out:
    „Данък ваучери (ставка от 7%)“, „Данък ваучери по ставката на чл. 38“."""
    return bool(_A_RATE.search(h)) and not re.search(
        r"\bпо ставк|(?<![\d.,])\d{1,2}(?:[.,]\d+)?(?![\d.,])", _ARTICLE.sub(" ", h))


def _final_at_the_income_rate(h):
    """„Окончателен ДДФЛ 10%“: final by its name, and the income tax by its rate. It is neither
    the vouchers' tax nor, by its name alone, the income tax."""
    said = {float(x.replace(",", ".")) for x in re.findall(r"(\d+(?:[.,]\d+)?) ?(?:%|на сто)", h)}
    return ("ваучер" not in h and _income_tax_rate() in said
            and bool(re.search(r"\bокончател(?:ен|ния|ният) (?:данък|ддфл)", h)))


def names_both_taxes(header):
    """Whether an unrecognised header is the income tax and the vouchers' tax in one amount,
    in looser words than final_tax_concept() reads by itself. Asked of the sheet: beside any
    other column named after a tax it is their total or a second look at one of them."""
    h = re.sub(r"(ваучер\w*) за храна", r"\1", norm(header))
    m = _BOTH_TAXES.search(h)
    return bool(m) and not _rate_alone(h) and (
        m["rate"] is None or float(m["rate"].replace(",", ".")) == _income_tax_rate())


def final_tax_concept(h):
    """What a normalised header says when it speaks of both a tax and the vouchers, or of
    a final tax: „данък ваучери“, „данък“ (the income tax, said to include or leave out
    the other one), „данъчна основа“ likewise, or None when it speaks of something else.

    Decided from the words, not from a spelling list: „Данък (ваучери)“, „Ваучери -
    данък 7%“ and „Окончателен данък 7%“ are one column under three names, and the
    substring pass finds „данък“ inside each of them before anything else can match.

    NOT_A_TAX for its base, its rate and a net after it. MAYBE_THE_TAX where the words fit the
    tax and something beside it alike: no concept is claimed, and scripts/audit.py asks
    the row's own net which one it is.
    """
    # The adjective only: „Окончателно ДДФЛ“ is the income tax, worked out again.
    if not re.search(r"ваучер|\bокончател(?:ен|ния|ният) (?:данък|ддфл)", h):
        return None
    taxed = re.search(r"\b(?:данък|ддфл)\b", h)
    if taxed and (_rate_alone(h) or _final_at_the_income_rate(h)):
        return NOT_A_TAX
    if re.search(r"основа|\bосн\b|\bбаза\b", h):
        if not (taxed or re.search(r"данъчн|данъка", h)):
            return None
        with_it = _BASE_WITH.search(h) and not _TAX_ON_SOMETHING.match(h)
        return "данъчна основа" if with_it else NOT_A_TAX
    if not taxed:
        return None
    if re.search(r"\bнето\b|\bбруто\b", h) or re.search(
            r"\bза (?:получаване|изплащане)\b", h[:taxed.start()]):
        named = [c for c in ("нето", "нето преди удръжки")
                 if any(" " in s and h.startswith(s) for s in CONCEPTS[c][1])]
        return named[0] if named else NOT_A_TAX
    if "зкпо" in h:
        return NOT_A_TAX
    if "разход" in h:
        return MAYBE_THE_TAX
    if _INCOME_TAX_WITH.search(h) and not _TAX_ON_SOMETHING.match(h):
        return "данък"
    if names_both_taxes(h):
        return NOT_A_TAX
    if _INCOME_TAX_WITH.search(h):
        return MAYBE_THE_TAX
    # Ending in the tax tells it from its excess, and says nothing about who pays it. A rate in
    # words, „ставка от 7%“, may be all that the column holds.
    if _MAYBE_THE_COMPANYS.search(h) or re.search(r"\bи ваучер", h) or _A_RATE.search(h) or (
            _MAYBE_THE_EXCESS.search(h) and not _ENDS_IN_THE_TAX.search(h)):
        return MAYBE_THE_TAX
    return "данък ваучери"


# „ДДФЛ“ or „Данък“ with nothing beside it but a rate, a unit, or a word that says it is
# this month's tax withheld. A closed list on purpose: „ДДФЛ за връщане“, „Основа за ДДФЛ“
# and „ДДФЛ %“ are other quantities.
_TAX_AND_RATE = re.compile(
    r"(?:(?:удържан|авансов|месечен|сума|удръжка|общо|за месеца|данък|ддфл|лв|eur|евро|€"
    r"|\d+(?:[.,]\d+)? ?(?:%|на сто))(?:[\s.,:;()/-]+|$))+")


def _tax_rate_said(h):
    """(whether a normalised header is a bare tax, the rate it names or None)."""
    h = re.sub(r"^[^\w%]+", "", h)           # „% ДДФЛ“ is the rate and not the tax
    if not (_TAX_AND_RATE.fullmatch(h) and re.search(r"\b(?:данък|ддфл)\b", h)):
        return False, None
    said = {float(x.replace(",", ".")) for x in re.findall(r"(\d+(?:[.,]\d+)?) ?(?:%|на)", h)}
    return len(said) < 2, next(iter(said), None)


def _income_tax_rate():
    return R.load_flat(SKILL_DIR).get("tax_rate_pct")


def _at_another_rate(h):
    """A bare tax at a rate that is not the income tax's: „ДДФЛ 7%“ beside „ДДФЛ 10%“."""
    bare, rate = _tax_rate_said(h)
    return bare and rate is not None and _income_tax_rate() not in (None, rate)


def may_be_income_tax(header):
    """Whether an unrecognised header is the income tax if no other column is. Asked of the
    sheet and not of the header alone: beside a plain „ДДФЛ“, „ДДФЛ 10%“ is a part of it,
    and claiming both would stop a correct file with DUPLICATE_CONCEPT. A rate the
    reference does not confirm settles nothing."""
    bare, rate = _tax_rate_said(norm(header))
    return bare and (rate is None or rate == _income_tax_rate())


# What a header may say of a tax without holding one: its base, a relief, a code, a net.
_BESIDE_A_TAX = re.compile(
    r"основа|\bосн\b|\bбаза\b|облагаем|облекч|\bкод\b|^(?:доход|нето)\b")


def names_another_tax(header):
    """Whether an unrecognised header speaks of a tax that is not the vouchers': „ДДФЛ
    авансово“, „Начислен ДДФЛ“. No concept is claimed for it, and beside it no other column
    is taken for the income tax by elimination. Its rate and its base are no tax."""
    h = norm(header)
    if not re.search(r"\b(?:данък|ддфл)\b", h) or _rate_alone(h) or _BESIDE_A_TAX.search(h):
        return False
    return _final_at_the_income_rate(h) or (
        final_tax_concept(h) is None and not _at_another_rate(h))


def may_be_voucher_tax(header):
    """Whether an unrecognised header may still be the tax on the vouchers."""
    h = norm(header)
    return final_tax_concept(h) is MAYBE_THE_TAX or _at_another_rate(h)


# „неплатен отпуск“ contains its opposite, and beside another quantity it makes that
# quantity's own column into a different one: „Лични вноски за неплатен отпуск“. Only where
# the header says the leave is left out, or merely counted in, is the column what the rest
# of it says - and then it is read without the phrase.
_NOT_PAID = r"\bнепл(?:ат(?:ен\w*)?)?\b"             # „неплатен“, „неплат.“, „непл.“
_UNPAID = re.compile(rf"{_NOT_PAID}\.?(?: ?отп(?:уск\w*|\b\.?))?")
_UNPAID_ASIDE = re.compile(
    r"(?:\bбез\b|\bизвън\b|изключ|\bслед\b|\bминус\b|приспадн|намален[оаи]?\b|\bвкл|\+)"
    rf".*{_NOT_PAID}|{_NOT_PAID}.*(?:изключен|приспаднат|включен)"
    r"|^(?:дни )?отпуск\b.*\bплатен и неплатен")
_PAID_LEAVE = {"платен отпуск", "дни отпуск"}
_LEAVE_COMPENSATION = re.compile(r"обезщетение.*(?:неизползван|неползван|224)")
_DAYS_FIRST = re.compile(
    r"\bброй\b|\bбр\b\.? ?(?:\w+ )?дни\b|^(?:неизползвани |неползвани )?дни\b")
_ARTICLE = re.compile(r"\b(?:чл|ал|т)\b\.? ?\d+\w*")
_PAID_FOR_DAYS = re.compile(                         # „5 кал. дни“ and not „2026г. дни“
    r"(?:\b\d{1,2} ?|\bза |\bнеизползвани |\bнеползвани )(?:[^\W\d]+\. ?)?дни\b")


def _counts_days(h):
    """Whether a header about the compensation for unused leave names its days and not its
    money. „за неизползвани дни“ and „за 5 дни“ say what the amount is paid for; any other
    „дни“ is the unit of the column, whatever brackets or dashes stand around it."""
    if _DAYS_FIRST.search(h):
        return True
    return bool(re.search(r"\bдни\b", _PAID_FOR_DAYS.sub(" ", _ARTICLE.sub(" ", h))))


# Unpaid leave said to be in the figure or out of it. Any other word before it - „за“, „при“,
# nothing at all - makes the column one about the leave. So does another absence joined to it
# by a bare „и“: „Лични вноски (болничен и неплатен отпуск)“. After „в т.ч.“ the rest of the
# figure is there whatever word follows: „Осигурителен доход (в т.ч. при неплатен отпуск)“.
# The same words count after the leave: „(неплатен отпуск не се брои)“.
_UNPAID_AS_PART = re.compile(
    r"(?:\b(?:в\.? ?)?т[.\- ]{0,2}ч\b\.?|\bв това число\b)\W*(?:\w+ ){0,3}" + _NOT_PAID
    + r"|(?:включ\w*|\bвкл\b\.?|\bсъс?\b|\bс\b|\bбез\b|\bизвън\b|\bосвен\b|\bизкл\w*\.?"
    r"|\bслед\b|\bминус\b|\bплюс\b|\b(?:от|в) (?:ко[ий]то|която|което|тях)\b|приспад\w*"
    r"|намал\w*|\bудържан\w*)\W*(?:(?!за\b|при\b)\w+ ){0,2}" + _NOT_PAID
    + rf"|(?<!\bза )(?<!\bпри ){_UNPAID.pattern}\W*(?:не )?(?:се |са |е )*"
    r"(?:включ|вкл\b|изключ|изкл\b|приспад|отчет|удържан|участва|брои|броят|отделно)")
_UNPAID_JOINED = re.compile(
    rf"^(?!.*(?:болнич|майчин)).*(?:\bи\b|[+/]) ?{_NOT_PAID}")
_UNPAID_LEFT_OUT = re.compile(
    r"(?:\bбез\b|\bизвън\b|\bосвен\b|\bизкл|\bслед\b|\bминус\b|приспад|намал|\bудържан).*"
    rf"{_NOT_PAID}|{_NOT_PAID}.*(?:\bне (?:се |са |е )*(?:включ|вкл\b|отчет|участва|бро[ия])"
    r"|\bизкл|приспад|удържан|отделно)")


def required_beside_unpaid_leave(header):
    """The required concept of a header that also says it counts unpaid leave in or out, or
    None: „Брой отработени дни (в т.ч. неплатен отпуск)“ is the days worked. For analyse(),
    which takes it only where no other column of the sheet is that concept."""
    h = norm(header)
    if not (_UNPAID_AS_PART.search(h) or _UNPAID_JOINED.search(h)):
        return None
    concept = classify(_UNPAID.sub(" ", h))
    return concept if concept in CONCEPTS and CONCEPTS[concept][0] and (
        concept not in NEVER_EXTRACTED) else None


def counts_unpaid_leave(header):
    """Whether a count of days worked says that it holds the unpaid leave too. It is then no
    proof that anybody worked the whole month."""
    h = norm(header)
    return bool(_UNPAID.search(h)) and not _UNPAID_LEFT_OUT.search(h)


def classify(header, mapping=None):
    """The concept a header names, or None.

    The declared mapping wins outright - it is the company saying what its own column
    is, against which a guess has no standing. Then three passes, narrowest first:
    exact spelling, substring, and every word of a spelling present in any order - with
    the two withheld taxes told apart after the first, see final_tax_concept(). The
    last pass recognises „Болнични от работодател" as „Болнични (работодател)": real
    headers insert a preposition, a bracket or a unit into an otherwise standard name.
    """
    if mapping:
        declared = mapping.concept_for(header)
        if declared:
            return declared
    h = norm(header)
    if not h:
        return None
    for concept, (_, spellings) in CONCEPTS.items():
        if h in spellings:
            return concept
    tax = final_tax_concept(h)
    if tax is NOT_A_TAX or tax is MAYBE_THE_TAX:      # nothing looser may claim it either
        return None
    if tax:
        return tax
    if _at_another_rate(h):
        return None
    if _UNPAID.search(h):
        if not _UNPAID_ASIDE.search(h):
            return None
        h = _UNPAID.sub(" ", h)
    compensation = _LEAVE_COMPENSATION.search(h)
    if compensation and _counts_days(h):
        return None                      # the days beside the amount, which has the concept
    barred = EXACT_ONLY | (_PAID_LEAVE if compensation else set())
    guessable = [(c, spellings) for c, (_, spellings) in CONCEPTS.items()
                 if c not in barred]
    for concept, spellings in guessable:
        for s in spellings:
            if len(s) >= 5 and s in h:
                return concept
    words = set(re.findall(r"\w+", h))
    for concept, spellings in guessable:
        for s in spellings:
            # Tokens of four characters or more, and at least two of them. Three-letter
            # fragments are too generic to carry a match: „раб. дни" claimed
            # „Извънр. часове (раб. дни)" as отработени дни on a real layout, because
            # „раб" and „дни" both happened to appear in it.
            tokens = [t for t in re.findall(r"\w+", s) if len(t) >= 4]
            if len(tokens) >= 2 and set(tokens) <= words:
                return concept
    return None


def _named_exactly(header, mapping):
    """The concept a header is by the mapping's word or by a spelling of its own, else None."""
    h = norm(header)
    return mapping.concept_for(header) or next(
        (c for c, (_, spellings) in CONCEPTS.items() if h in spellings), None)


def _may_be_listed(concept, kind):
    """Whether a column of this concept may stand in that list of `payments`. Pay for work owes
    contributions and чл. 224 pay does not, so there the list says it twice; `in_gross` and
    `beside_gross` are for the three that files place differently, and `pension_only` for a
    payment that no concept is."""
    return (concept in PLACED if kind in (IN_GROSS, BESIDE_GROSS) else
            concept == COMPENSATION_224 if kind == WITHOUT else
            concept in ALWAYS_INSURABLE and kind == WITH)


# чл. 1, ал. 8, т. 7 НЕВДПОВ takes both out of the insurable income, and чл. 222, ал. 1, which it
# does not name, owes the pension contributions alone (stavki/bolnichni.md).
_NEVER_INSURED = re.compile(r"\bчл\W*22[02]\b")
_PENSION_PAY = re.compile(r"\bчл\W*222\W+ал\W*1\b")
# Pay for work and sick pay under a name that no concept has: they owe contributions whatever a
# list says. Not a list to be completed - what it misses is the company's word, and is printed.
# Food for the night shift and aid for a treatment are neither.
_ALWAYS_INSURED = re.compile(
    r"^(?!.*\b(?:храна|помощ|лечени)).*(?:\bболничн|\b(?:нощен|извънреден) труд\b)")
_WHICH_PARAGRAPH = re.compile(r"\bчл\W*222\b(?!\W+ал)")


def _doubt(header, concept, kind):
    """What the name of a listed column says against the list it stands in, else None."""
    h = norm(header)
    if _PENSION_PAY.search(h) and kind != PENSION_ONLY:
        return ("върху обезщетението по чл. 222, ал. 1 КТ се дължат само вноските за „Пенсии“ и "
                f"ДЗПО — мястото му е в `{PENSION_ONLY}`")
    if kind in (WITH,) + INSURED_LISTS and _NEVER_INSURED.search(h):
        return ("върху обезщетенията по чл. 220 и чл. 222, ал. 2–4 КТ не се дължат вноски (чл. 1, "
                "ал. 8, т. 7 НЕВДПОВ)")
    if kind == WITHOUT and concept is None and _ALWAYS_INSURED.search(h):
        return ("върху възнаграждението за труд и болничните от работодателя вноски се дължат "
                "винаги (чл. 1, ал. 1 и чл. 3, ал. 1 НЕВДПОВ)")
    if concept in ALWAYS_INSURABLE + PLACED and not _may_be_listed(concept, kind):
        return (f"прилича на „{concept}“ — {_belongs(concept)}; ако е такава, кажи го под "
                f"`columns`")
    return None


def _belongs(concept):
    """Where a column that is in the wrong list should be."""
    if concept in PLACED:
        return f"мястото му е в `{IN_GROSS}` или `{BESIDE_GROSS}`"
    if concept in ALWAYS_INSURABLE:
        return "върху него вноски се дължат винаги"
    return "не е плащане"


def sheet_period(sheet_name, ws):
    """(year, month) for a sheet, from its name or the first few cells, else None.

    Real files label the month in the tab, in a title cell, or not at all. Nothing is
    inferred from the numbers: an unlabelled sheet is reported as unlabelled, because
    guessing the period picks the thresholds.
    """
    haystacks = [str(sheet_name)]
    for row in ws.iter_rows(min_row=1, max_row=4, max_col=12, values_only=True):
        haystacks += [str(v) for v in row if isinstance(v, str)]
    for h in haystacks:
        m = re.search(r"(\d{1,2})[-./](\d{4})", h)
        if m and 1 <= int(m.group(1)) <= 12:
            return int(m.group(2)), int(m.group(1))
        m = re.search(r"(\d{4})[-./](\d{1,2})(?!\d)", h)
        if m and 1 <= int(m.group(2)) <= 12:
            return int(m.group(1)), int(m.group(2))
        low = h.lower()
        for name, num in MONTHS.items():
            if name in low:
                y = re.search(r"(20\d{2})", h)
                if y:
                    return int(y.group(1)), num
    return None


def find_header_row(ws, mapping=None, limit=15):
    """The row that names the columns: the one matching most known concepts.

    Scored rather than assumed to be row 1, because real files carry a title, a company
    line and sometimes a blank before the headers start. A declared header_row is taken
    as given - but still scored, so a mapping that has gone stale says so instead of
    quietly reading a blank row.
    """
    if mapping and mapping.header_row:
        r = int(mapping.header_row)
        score = sum(1 for c in ws[r] if classify(c.value, mapping))
        return (r, score) if score >= 3 else (None, score)
    best, best_score = None, 0
    for r in range(1, min(limit, ws.max_row or 1) + 1):
        score = sum(1 for c in ws[r] if classify(c.value, mapping))
        if score > best_score:
            best, best_score = r, score
    return (best, best_score) if best_score >= 3 else (None, best_score)


def _blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def data_range(ws, header_row):
    """(first, last, totals, candidates): data rows run to the row before the totals
    row. `candidates` is every row in range that matched TOTALS_LABEL, in order -
    `totals` is always its first element when non-empty, so a caller not interested in
    the ambiguity keeps reading exactly as before.

    The totals row is excluded because it is not a person, and every per-row check that
    treats it as one produces a finding against nobody.

    TOTALS_LABEL is searched anywhere in the cell, not anchored to its start: a real
    export's label was "Report Total in EUR (from 24 records):" - "Total" is not the
    first word, so an anchored match missed it entirely, and the totals row was then
    read as a 25th person. A B4 finding at that row (the sum of everyone's insurable
    income, always "over the cap") is the visible symptom - caught by auditing real
    payrolls, not by any suite here, since every generated fixture's totals row starts
    with the label word.

    Taking the FIRST match, unconditionally, has the same shape of risk in the other
    direction: a department subtotal earlier in the block matches the same label, and
    stopping there silently drops every real employee row below it from `last` with no
    signal at all - the row range shrinks, nothing raises. analyse() reports
    MULTIPLE_TOTALS_CANDIDATES and blocks rather than have this function guess which
    candidate is the real total.
    """
    first = header_row + 1
    last = ws.max_row
    candidates = []
    for r in range(first, (ws.max_row or first) + 1):
        for c in range(1, min(4, (ws.max_column or 1) + 1)):
            if TOTALS_LABEL.search(str(ws.cell(r, c).value or "")):
                candidates.append(r)
                break
    totals = candidates[0] if candidates else None
    if totals:
        last = totals - 1
    return first, last, totals, candidates


def analyse(path, mapping=None, kid=None, group=None, tzpb=None):
    """Read the workbook and return findings as signals. Never writes."""
    mapping = mapping or Mapping()
    kid = kid or mapping.kid
    group = group or mapping.group
    tzpb = tzpb if tzpb is not None else mapping.tzpb

    formulas = openpyxl.load_workbook(path, data_only=False)
    values = openpyxl.load_workbook(path, data_only=True)
    out = {"file": os.path.basename(path), "sheets": [],
           "boundaries": regime_boundaries(), "kid": kid, "group": group,
           "tzpb": tzpb, "signals": [], "mapping": mapping.path,
           "base_salary": mapping.base_salary}

    if mapping.unknown_concepts:
        out["signals"].append((MAPPING_UNKNOWN_CONCEPT, mapping.unknown_concepts))
    if not kid or not group:
        out["signals"].append((NO_KID, None))
    if tzpb in (None, ""):
        out["signals"].append((NO_TZPB, None))

    # A formula pointing at another workbook. The number in the cell was computed
    # somewhere this audit cannot see, and the link may not even resolve on the machine
    # the file arrives on - the value is then whatever Excel last cached.
    links = [str(x) for x in (getattr(formulas, "_external_links", None) or [])]
    if links:
        out["signals"].append((EXTERNAL_LINKS, len(links)))

    conflicts = list(mapping.payment_conflicts)
    declared_headers = {norm(v) for v in mapping.columns.values()}
    seen_headers = set()

    for name in formulas.sheetnames:
        wf, wv = formulas[name], values[name]
        if getattr(wv, "sheet_state", "visible") != "visible":
            # A hidden sheet is content, not an accident: the party being audited chose
            # to hide it. It is scanned like any other and named in the report.
            out["signals"].append((HIDDEN_SHEET, name))
        header_row, score = find_header_row(wv, mapping)
        info = {"name": name, "header_row": header_row, "matched": score,
                "period": sheet_period(name, wv), "rows": 0, "totals_row": None,
                "known": {}, "unknown": [], "formula_cells": 0, "value_cells": 0,
                "merged": [], "name_col": None, "signals": [], "first_row": None,
                "uncached_cells": 0, "error_cells": [], "hidden_rows": [],
                "payments": {WITHOUT: [], WITH: [], PENSION_ONLY: []}, "doubtful": [],
                "insured": {k: [] for k in INSURED_LISTS}, "listed_concepts": []}
        out["sheets"].append(info)

        if header_row is None:
            info["signals"].append((NO_HEADER, score))
            continue

        duplicates, unread, listed = {}, [], []
        for c in range(1, (wv.max_column or 1) + 1):
            raw = wv.cell(header_row, c).value
            if raw is None or not str(raw).strip():
                continue
            text = str(raw).strip()
            seen_headers.add(norm(text))
            if mapping.ignored(text):
                continue
            kind, exact = mapping.payment(text), _named_exactly(text, mapping)
            insured = mapping.insures(text)
            if insured and not exact:
                concept = classify(text)
                why = concept not in BENEFITS and _doubt(text, concept, insured)
                info["insured"][insured].append({"col": c, "header": text, "place": kind})
                if why:
                    info["doubtful"].append({"col": c, "header": text, "list": insured,
                                             "concept": concept, "why": why})
                continue
            if insured:
                conflicts.append(f"„{text}“ е „{exact}“, а стои в `{insured}` — " + (
                    "дали файлът я осигурява, се вижда от редовете (F10), затова тук не се описва"
                    if exact in BENEFITS else "там са само другите придобивки"))
            if kind in (IN_GROSS, BESIDE_GROSS) and not exact:
                exact = classify(text)
                if exact not in PLACED:
                    conflicts.append(
                        f"„{text}“ стои в `{kind}`, а не е разпозната като обезщетение по чл. "
                        f"224, карта или премия за сметка на работодателя — ако е, кажи го под "
                        f"`columns`; друго плащане в БРУТО е за `{WITHOUT}` или `{WITH}`, а "
                        f"друга колона извън него — за `ignore`. Придобивка, която дружеството "
                        f"осигурява, е и в `{INSURED_WHOLE}` или `{INSURED_OVER}`")
            elif kind and exact and not _may_be_listed(exact, kind):
                conflicts.append(
                    f"„{text}“ е „{exact}“, а стои в `{kind}` — {_belongs(exact)}")
            elif kind and not exact:
                listed.append((c, text, kind))
                continue
            concept = classify(text, mapping)
            if concept:
                if concept in info["known"]:
                    duplicates.setdefault(concept, [info["known"][concept]["header"]])
                    duplicates[concept].append(text)
                else:
                    info["known"][concept] = {"col": c, "header": text}
                if concept == "име":
                    info["name_col"] = c
            else:
                info["unknown"].append(text)
                unread.append((c, text))
        # A required column whose name says something more than its concept, only where it is
        # the one that may be it. Two of them, or another tax nobody has read: which it is is
        # not for a guess, and the file stops until the mapping says.
        second_choice = {}
        for c, text in unread:
            concept = "данък" if may_be_income_tax(text) else required_beside_unpaid_leave(text)
            second_choice.setdefault(concept, []).append((c, text))
        if not any(names_another_tax(t) for _, t in unread):
            second_choice.setdefault("данък", [(c, t) for c, t in unread if names_both_taxes(t)])
        for concept, columns in second_choice.items():
            if concept and concept not in info["known"] and len(columns) == 1:
                (c, text), = columns
                info["known"][concept] = {"col": c, "header": text}
                info["unknown"].remove(text)

        # What the mapping lists as a payment is one, whatever its name resembles: „Годишен
        # бонус“ beside „Бонус“ is a second payment and not the same concept twice. Where no
        # other column is that concept, and the list agrees with it, it is the concept too. And
        # where the list contradicts what the name resembles, neither is taken for the truth:
        # the rows with an amount there are for a person.
        for c, text, kind in listed:
            concept = classify(text)
            if _may_be_listed(concept, kind) and concept not in info["known"]:
                info["known"][concept] = {"col": c, "header": text}
            else:
                info["payments"][kind].append({"col": c, "header": text})
                why = _doubt(text, concept, kind)
                if why:
                    info["doubtful"].append({"col": c, "header": text, "list": kind,
                                             "concept": concept, "why": why})
        if info["doubtful"]:
            info["signals"].append((MAPPING_PAYMENT_DOUBTFUL, info["doubtful"]))

        info["listed_concepts"] = [
            (meta, mapping.payment(meta["header"])) for meta in info["known"].values()
            if mapping.payment(meta["header"])]

        if duplicates:
            info["signals"].append(
                (DUPLICATE_CONCEPT,
                 sorted(f"{k}: " + ", ".join(v) for k, v in duplicates.items())))

        first, last, totals, totals_candidates = data_range(wv, header_row)
        info["first_row"], info["totals_row"] = first, totals
        info["rows"] = max(0, last - first + 1)
        if totals is None:
            info["signals"].append((NO_TOTALS, None))
        elif len(totals_candidates) > 1:
            info["signals"].append((MULTIPLE_TOTALS_CANDIDATES, totals_candidates))

        # A row inside the data block where every known column is blank - a spacer row,
        # or an employee row inserted and never filled in. Neither the formula-coverage
        # nor the cached-value counters below see this: there is nothing in the row for
        # either to count, so it was invisible before this check existed.
        if info["known"]:
            blank_rows = [
                r for r in range(first, last + 1)
                if all(_blank(wv.cell(r, meta["col"]).value)
                       for meta in info["known"].values())]
            if blank_rows:
                info["signals"].append((BLANK_DATA_ROW, blank_rows))

        if info["period"] is None:
            info["signals"].append((NO_PERIOD, None))
        else:
            y, m = info["period"]
            for a, b in out["boundaries"]:
                if a.year == y and a <= dt.date(y, m, 1) <= b and (a.month, a.day) != (1, 1):
                    info["signals"].append((MID_YEAR_BOUNDARY, f"{a:%d.%m.%Y}"))
                    break
                # The other place a copied sheet carries the wrong thresholds: January,
                # built from December's file. January only - by February the file it is
                # copied from is already this year's.
                if m == 1 and a == dt.date(y, 1, 1):
                    info["signals"].append((YEAR_BOUNDARY, f"{a:%d.%m.%Y}"))
                    break

        # Rows the reader does not see. Real exports hide them - a leaver, a correction,
        # a helper row - and whether the totals include them cannot be told from the
        # printed sheet. Reported for the same reason as a hidden sheet.
        hidden_rows = [r for r in range(first, last + 1)
                       if getattr(wv.row_dimensions.get(r), "hidden", False)]
        if hidden_rows:
            info["hidden_rows"] = hidden_rows
            info["signals"].append((HIDDEN_ROWS, hidden_rows))

        # Columns hidden inside the data block, for the same reason as hidden rows.
        hidden_cols = sorted(
            get_column_letter(meta["col"]) for meta in info["known"].values()
            if getattr(wv.column_dimensions.get(get_column_letter(meta["col"])),
                       "hidden", False))
        if hidden_cols:
            info["signals"].append((HIDDEN_COLUMNS, hidden_cols))

        # Formula coverage over the data block. A values-only export is not a defect in
        # itself, but it removes the evidence the K group works from, and the audit has
        # to say so rather than quietly checking less.
        for r in range(first, last + 1):
            for c in range(1, (wf.max_column or 1) + 1):
                v = wf.cell(r, c).value
                cached = wv.cell(r, c).value
                # #N/A, #REF!, #DIV/0!: a formula that never resolved. The cell has no
                # value to audit, and every sum over it silently has none either. Excel
                # keeps these as strings, so nothing else here would notice them.
                if isinstance(cached, str) and cached.strip().upper() in EXCEL_ERRORS:
                    info["error_cells"].append(
                        f"{wv.cell(r, c).coordinate}={cached.strip()}")
                if isinstance(v, str) and v.startswith("="):
                    info["formula_cells"] += 1
                    # Excel stores the last computed result beside each formula. A file
                    # written by a script and never opened in Excel has none, and then
                    # every formula column reads as empty - the audit would see blanks
                    # where the money is and check less without noticing.
                    if wv.cell(r, c).value is None:
                        info["uncached_cells"] += 1
                elif v is not None:
                    info["value_cells"] += 1
        # A money column stored as text. It prints like a number, sums to zero, and
        # every comparison against it silently fails - the defect that looks like the
        # audit is wrong rather than the file.
        as_text = []
        for concept, meta in sorted(info["known"].items()):
            col, letter = meta["col"], get_column_letter(meta["col"])
            texty = [r for r in range(first, min(last, first + 40) + 1)
                     if isinstance(wv.cell(r, col).value, str)
                     and wv.cell(r, col).value.strip().replace(",", ".")
                     .replace(" ", "").replace("-", "", 1).replace(".", "", 1).isdigit()]
            if texty:
                as_text.append(f"{concept} ({letter}): {len(texty)}")
        if as_text:
            info["signals"].append((NUMBERS_AS_TEXT, as_text))

        if info["error_cells"]:
            info["signals"].append((ERROR_CELLS, info["error_cells"]))
        if info["formula_cells"] == 0:
            info["signals"].append((NO_FORMULAS, None))
        elif info["uncached_cells"]:
            info["signals"].append((NO_CACHED_VALUES,
                                    (info["uncached_cells"], info["formula_cells"])))

        info["merged"] = [str(rng) for rng in getattr(wf, "merged_cells", []).ranges
                          if rng.min_row >= header_row] if hasattr(
                              wf, "merged_cells") else []
        if info["merged"]:
            info["signals"].append((MERGED_IN_DATA, info["merged"]))

        missing = [c for c, (req, _) in CONCEPTS.items() if req and c not in info["known"]]
        if missing:
            info["signals"].append((MISSING_REQUIRED, missing))
        if info["unknown"]:
            info["signals"].append((UNKNOWN_COLUMNS, info["unknown"]))

    stale = sorted(declared_headers - seen_headers)
    if stale:
        out["signals"].append((MAPPING_COLUMN_ABSENT, stale))
    if mapping.payment_errors:
        out["signals"].append((MAPPING_PAYMENTS_UNREADABLE, mapping.payment_errors))
    if conflicts:
        out["signals"].append((MAPPING_PAYMENT_CONFLICT, list(dict.fromkeys(conflicts))))
    # Not blocking: a month may have no such payment. A column that only changed its name is
    # an unrecognised one now, and no income is worked out over it.
    absent = sorted({h for lists in (mapping.payments, mapping.insured)
                     for names in lists.values() for n, h in names.items()
                     if n not in seen_headers})
    if absent:
        out["signals"].append((MAPPING_PAYMENT_ABSENT, absent))
    return out


def all_signals(data):
    """Every signal id raised, file-level and per sheet."""
    ids = {s for s, _ in data["signals"]}
    for s in data["sheets"]:
        ids |= {sig for sig, _ in s["signals"]}
    return ids


def payment_problems(data):
    """What in `payments` stops the file: audit.py works out no figure over it either."""
    return [said for k, v in data["signals"]
            if k in (MAPPING_PAYMENTS_UNREADABLE, MAPPING_PAYMENT_CONFLICT) for said in v]


def blocked(data):
    return sorted(all_signals(data) & BLOCKING)


# ------------------------------------------------------------------ phase 3: extract
def extract(data, path):
    """Write the normalised sidecar the audit consumes. The workbook is not touched.

    Every value carries its cell reference, so a finding keeps a pointer back into the
    evidence instead of a number with no provenance. Names are never written: rows are
    identified by sheet and row number, and the audit asks for a name only when a
    finding actually needs one.

    Values come from the cached results Excel stores next to each formula. A workbook
    written by a script and never opened in Excel has formulas but no cached values, and
    those cells are absent from the extract rather than wrong - so the count is carried
    in `uncached_cells` and raised as NO_CACHED_VALUES by analyse(), instead of leaving
    the reader to wonder why a column is thin.
    """
    book = openpyxl.load_workbook(data["_path"], data_only=True)
    doc = {"file": data["file"], "generated": dt.datetime.now().isoformat(timespec="seconds"),
           "kid": data["kid"], "group": data["group"], "tzpb": data["tzpb"],
           "note": "Без имена: редовете се идентифицират по лист и номер на ред.",
           "uncached_cells": sum(s.get("uncached_cells", 0) for s in data["sheets"]),
           "sheets": []}
    for s in data["sheets"]:
        if s["header_row"] is None:
            continue
        ws = book[s["name"]]
        cols = {k: v for k, v in s["known"].items() if k not in NEVER_EXTRACTED}
        sheet = {"name": s["name"], "period": list(s["period"]) if s["period"] else None,
                 "header_row": s["header_row"], "totals_row": s["totals_row"],
                 "columns": {k: {"col": v["col"], "header": v["header"],
                                 "letter": get_column_letter(v["col"])}
                             for k, v in cols.items()},
                 "rows": []}
        last = (s["totals_row"] - 1) if s["totals_row"] else ws.max_row
        for r in range(s["first_row"], last + 1):
            cells = {}
            for concept, meta in cols.items():
                v = ws.cell(r, meta["col"]).value
                if v is None:
                    continue
                cells[concept] = {"ref": f"{get_column_letter(meta['col'])}{r}",
                                  "value": v if isinstance(v, (int, float)) else str(v)}
            if cells:
                sheet["rows"].append({"row": r, "cells": cells})
        doc["sheets"].append(sheet)
    with open(path, "w", encoding="utf8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return doc


def listed_payments(sheet):
    """{list: the headers it names on this sheet}, the columns with a concept of their own
    among them."""
    out = {k: [m["header"] for m in sheet["payments"].get(k, ())] for k in PAYMENT_LISTS}
    for k, columns in sheet["insured"].items():
        out[k] = [m["header"] for m in columns]
        for m in columns:
            if m["place"]:
                out[m["place"]].append(m["header"])
    for meta, kind in sheet["listed_concepts"]:
        out[kind].append(meta["header"])
    return out


def payments_said(base_salary, listed):
    """The report lines for what the company claims, so that somebody checks the claims."""
    said = {k: ", ".join(f"„{h}“" for h in names) for k, names in listed.items()}
    L = []
    if base_salary:
        L.append("- „Основна“ според описа е " + (
            "договорената заплата за целия месец" if base_salary == CONTRACT else
            "начисленото за отработеното") + " — твърди го дружеството")
    if said[WITHOUT]:
        L.append(f"- без осигурителни вноски според описа: {said[WITHOUT]}. Твърди го "
                 f"дружеството — свери всяко с чл. 1, ал. 8 НЕВДПОВ (stavki/bolnichni.md)")
    which = [h for h in listed[WITHOUT] if _WHICH_PARAGRAPH.search(norm(h))]
    if which:
        L.append(f"- „{which[0]}“: по коя алинея е? Без вноски са само ал. 2, 3 и 4; по ал. 1 се "
                 f"дължат вноските за „Пенсии“ и ДЗПО")
    if said[WITH]:
        L.append(f"- с осигурителни вноски според описа: {said[WITH]}")
    if said[PENSION_ONLY]:
        L.append(f"- само с вноски за „Пенсии“ и ДЗПО според описа: {said[PENSION_ONLY]}. Така е "
                 f"за обезщетението по чл. 222, ал. 1 КТ (stavki/vnoski.md) — редовете със сума "
                 f"там остават за ръчна проверка")
    if said[IN_GROSS]:
        L.append(f"- в БРУТО според описа: {said[IN_GROSS]}")
    if said[BESIDE_GROSS]:
        L.append(f"- извън БРУТО според описа: {said[BESIDE_GROSS]}")
    if base_salary:
        L.append("- придобивки извън картата и премията, които дружеството осигурява според "
                 "описа: " + ("; ".join(f"{what} {said[k]}" for k, what in (
                     (INSURED_WHOLE, "с цялата сума"),
                     (INSURED_OVER, "само над необлагаемия праг")) if said[k]) or "няма")
                 + ". Твърди го дружеството — виж stavki/socialni-razhodi.md")
    return L


# ------------------------------------------------------------------------- rendering
def report(data):
    """The pre-flight report, in Bulgarian, rendered from the signals."""
    L = []
    sig = dict(data["signals"])
    L.append(f"# Предварителна проверка — `{data['file']}`\n")
    L.append("Проверката е само за четене: файлът не е променян.\n")
    if data.get("mapping"):
        L.append(f"Приложен опис на колоните: `{os.path.basename(data['mapping'])}`\n")

    if MAPPING_UNKNOWN_CONCEPT in sig:
        L.append(f"\n> **Описът съдържа непознати понятия**: "
                 f"{', '.join(sig[MAPPING_UNKNOWN_CONCEPT])}. Правописна грешка в ключ "
                 f"не прави нищо тихо — затова спира. Допустимите понятия са: "
                 f"{', '.join(CONCEPTS)}.\n")
    if EXTERNAL_LINKS in sig:
        L.append(f"\n> **Връзки към други файлове** ({sig[EXTERNAL_LINKS]}). Част от "
                 f"числата са пресметнати някъде, което този одит не вижда, а стойността "
                 f"в клетката е последното, което Excel е запазил.\n")
    if MAPPING_COLUMN_ABSENT in sig:
        L.append(f"\n> **Описът сочи колони, които ги няма във файла**: "
                 f"{', '.join(sig[MAPPING_COLUMN_ABSENT])}. Или ведомостта е сменила "
                 f"формата си, или описът е остарял — и двете се оправят веднъж.\n")
    if MAPPING_PAYMENTS_UNREADABLE in sig:
        L.append(f"\n> **Разделът `payments` в описа не е попълнен докрай или не се чете**: "
                 f"{'; '.join(sig[MAPPING_PAYMENTS_UNREADABLE])}. Ключовете са "
                 f"{', '.join(f'`{k}`' for k in PAYMENT_KEYS)}. Половин "
                 f"отговор оставя на един ред два дохода — попълни раздела или го махни.\n")
    if MAPPING_PAYMENT_CONFLICT in sig:
        L.append(f"\n> **Описът си противоречи за плащанията**: "
                 f"{'; '.join(sig[MAPPING_PAYMENT_CONFLICT])}. От тези списъци зависи върху "
                 f"какво се дължат вноски — поправи ги, преди да тръгне одитът.\n")
    if MAPPING_PAYMENT_ABSENT in sig:
        L.append(f"\n> **Плащания от описа, които ги няма във файла**: "
                 f"{', '.join('„' + h + '“' for h in sig[MAPPING_PAYMENT_ABSENT])}. Ако този "
                 f"месец няма такова плащане, няма какво да се прави; ако колоната е сменила "
                 f"името си, поправи го в описа.\n")
    hidden = [v for k, v in data["signals"] if k == HIDDEN_SHEET]
    if hidden:
        L.append(f"\n> **Скрити листове**: {', '.join('„' + h + '“' for h in hidden)}. "
                 f"Прегледани са наравно с останалите — скритото е съдържание на файла, "
                 f"а не се пропуска, защото не се вижда при отваряне.\n")

    for s in data["sheets"]:
        ssig = dict(s["signals"])
        L.append(f"\n## Лист „{s['name']}“\n")
        if NO_HEADER in ssig:
            L.append(f"- **Заглавният ред не е намерен** (разпознати {s['matched']} "
                     f"колони). Одитът не може да тръгне по този лист.")
            continue

        L.append(f"- заглавен ред: {s['header_row']}; редове с данни: {s['rows']}"
                 + (f"; ред с общи суми: {s['totals_row']}" if s["totals_row"]
                    else "; **ред с общи суми не е намерен** (K5 няма какво да сверява)"))
        if MULTIPLE_TOTALS_CANDIDATES in ssig:
            c = ssig[MULTIPLE_TOTALS_CANDIDATES]
            L.append(f"- **повече от един ред прилича на „общо“**: "
                     f"{', '.join(str(r) for r in c)}. Взет е първият ({c[0]}) — ако е "
                     f"междинна сума на отдел, а не крайният сбор, редовете след него "
                     f"изобщо не са проверени. Одитът не може да тръгне, докато не се "
                     f"потвърди кой ред е истинският сбор.")
            continue

        if NO_PERIOD in ssig:
            L.append("- **периодът не е обявен на листа** — не се извежда от числата; "
                     "подай го, иначе всяка проверка срещу праг е недостатъчни данни")
        else:
            y, m = s["period"]
            L.append(f"- период: {m:02d}.{y}")
            if MID_YEAR_BOUNDARY in ssig:
                L.append(f"  - режимът за периода започва на {ssig[MID_YEAR_BOUNDARY]} — "
                         f"праговете се сменят в средата на годината; лист, копиран от "
                         f"предходния месец, носи чужди прагове (K8)")
            if YEAR_BOUNDARY in ssig:
                L.append(f"  - първи месец на режима от {ssig[YEAR_BOUNDARY]} — лист, "
                         f"копиран от декември, може да носи миналогодишен праг. Сравни МРЗ, "
                         f"тавана и МОД с реда за периода в stavki/mrz-mod.md (K8)")

        total = s["formula_cells"] + s["value_cells"]
        if NO_FORMULAS in ssig:
            L.append("- **няма нито една формула** — файлът е експорт само със "
                     "стойности. Групата K (конструкция на файла) отпада почти изцяло: "
                     "обхват на сумите, твърди стойности, слепи контроли. Одитът остава "
                     "възможен, но го казва изрично.")
        else:
            share = 100.0 * s["formula_cells"] / total if total else 0.0
            L.append(f"- формули: {s['formula_cells']} от {total} клетки "
                     f"({share:.0f}%) — конструкцията може да се провери")

        if NO_CACHED_VALUES in ssig:
            bad, tot = ssig[NO_CACHED_VALUES]
            L.append(f"- **{bad} от {tot} формули са без запазен резултат** — файлът е "
                     f"писан от програма и не е отварян в Excel. Стойността зад формулата "
                     f"я няма: тези клетки се четат като празни, а не като грешни, и "
                     f"одитът ще провери по-малко, без да забележи. Отвори файла в Excel "
                     f"и го запиши, или поискай експорт със запазени стойности.")
        if DUPLICATE_CONCEPT in ssig:
            L.append(f"- **две колони означават едно и също**: "
                     f"{'; '.join(ssig[DUPLICATE_CONCEPT])}. Кое от двете чете одитът не "
                     f"се решава от инструмента — назови ги в описа (K10).")
        if MERGED_IN_DATA in ssig:
            m = ssig[MERGED_IN_DATA]
            L.append(f"- **слети клетки в обхвата на данните**: {len(m)} "
                     f"({', '.join(m[:5])}) — редовете се разместват при четене; "
                     f"раздели ги в работно копие, не в оригинала")
        if MISSING_REQUIRED in ssig:
            L.append(f"- **липсващи задължителни колони**: "
                     f"{', '.join(ssig[MISSING_REQUIRED])}. Ако колоната е в листа под друго "
                     f"име, назови я в mapping.yaml, под `columns`")

        absent = [c for c in DEPENDS if c not in s["known"]]
        if absent:
            L.append("- проверки, които няма да могат да се направят:")
            L += [f"  - няма „{c}“ → {DEPENDS[c]}" for c in absent]
        if UNKNOWN_COLUMNS in ssig:
            u = ssig[UNKNOWN_COLUMNS]
            L.append(f"- неразпознати колони ({len(u)}) — опиши ги в описа на колоните "
                     f"(плащане в БРУТО — под `payments`) или ги назови при подаването: "
                     + ", ".join(f"„{x}“" for x in u[:12])
                     + (" …" if len(u) > 12 else ""))
        L += payments_said(data["base_salary"], listed_payments(s))
        for m in s["doubtful"]:
            L.append(f"- „{m['header']}“ е в `{m['list']}`, а {m['why']}. Редовете със сума в "
                     f"нея остават за ръчна проверка")
        if ERROR_CELLS in ssig:
            e = ssig[ERROR_CELLS]
            L.append(f"- клетки с грешка ({len(e)}) — формула, която не се е получила; "
                     f"стойност за проверка там няма, а сборовете над тях също: "
                     + ", ".join(e[:8]) + (" …" if len(e) > 8 else ""))
        if HIDDEN_COLUMNS in ssig:
            L.append(f"- скрити колони в данните: {', '.join(ssig[HIDDEN_COLUMNS])}. "
                     f"Прочетени са наравно с останалите")
        if NUMBERS_AS_TEXT in ssig:
            L.append(f"- числа, записани като текст: {'; '.join(ssig[NUMBERS_AS_TEXT])}. "
                     f"Печатат се като числа, сумират се като нула и всяко сравнение с "
                     f"тях мълчи")
        if HIDDEN_ROWS in ssig:
            h = ssig[HIDDEN_ROWS]
            L.append(f"- скрити редове в данните ({len(h)}): "
                     + ", ".join(str(r) for r in h[:12]) + (" …" if len(h) > 12 else "")
                     + ". Дали влизат в сборовете не личи от отпечатания лист")
        if BLANK_DATA_ROW in ssig:
            b = ssig[BLANK_DATA_ROW]
            L.append(f"- напълно празни редове в обхвата на данните ({len(b)}): "
                     + ", ".join(str(r) for r in b[:12]) + (" …" if len(b) > 12 else "")
                     + ". Разделителен ред, оставен по невнимание, или добавен служител, "
                       "чиито данни никога не са попълнени — провери преди да заключиш, "
                       "че никой ред не е пропуснат")
        if s["name_col"]:
            L.append(f"- колоната с имена е {s['name_col']} — съдържанието ѝ не се "
                     f"възпроизвежда нито в този доклад, нито в извлека")

    L.append("\n## Данни, които ги няма във файла\n")
    for label, value, why in (
            ("КИД на дружеството", data["kid"],
             "без него B3 (МОД) стига само до долната граница по група — не се сравнява "
             "с чужд бранш"),
            ("квалификационна група", data["group"],
             "МОД се чете по група; редът от приложението към ЗБДОО се подава заедно с КИД"),
            ("ТЗПБ %", data["tzpb"],
             "без него F5 е недостатъчни данни; изведеният от вноските процент се сверява "
             "с приложението към ЗБДОО")):
        L.append(f"- **{label}**: " + (f"`{value}`" if value not in (None, "")
                                       else f"не е подаден — {why}"))

    L.append("\n## Заключение\n")
    stop = blocked(data)
    if stop:
        L.append("Одитът **не може** да тръгне, докато не се отстрани:")
        L += [f"- `{b}`" for b in stop]
    else:
        L.append("Файлът е годен за одит. Ограниченията по-горе влизат в секцията "
                 "„какво не е проверено“ на отчета.")
    return "\n".join(L) + "\n", stop


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pre-flight check for a payroll workbook.")
    ap.add_argument("workbook")
    ap.add_argument("--mapping", help="mapping.yaml describing this company's layout")
    ap.add_argument("--kid", help="КИД code of the company, e.g. 62")
    ap.add_argument("--group", help="qualification group for the МОД row")
    ap.add_argument("--tzpb", help="accident-insurance percentage for the КИД")
    ap.add_argument("--out", help="write the report here instead of stdout")
    ap.add_argument("--extract", help="write the normalised sidecar here")
    a = ap.parse_args(argv)

    if not os.path.exists(a.workbook):
        print(f"няма такъв файл: {a.workbook}", file=sys.stderr)
        return 2
    mapping = None
    if a.mapping:
        try:
            mapping = Mapping.load(a.mapping)
        except Exception as exc:                              # noqa: BLE001
            print(f"описът не може да бъде прочетен: {exc}", file=sys.stderr)
            return 2
    try:
        data = analyse(a.workbook, mapping, a.kid, a.group, a.tzpb)
        data["_path"] = a.workbook
    except Exception as exc:                                  # noqa: BLE001
        print(f"файлът не може да бъде прочетен: {exc}", file=sys.stderr)
        return 2

    text, stop = report(data)
    if a.out:
        with open(a.out, "w", encoding="utf8") as f:
            f.write(text)
        print(f"докладът е записан в {a.out}")
    else:
        print(text)

    if a.extract:
        if stop:
            print("извлек не се прави, докато одитът е блокиран", file=sys.stderr)
            return 1
        extract(data, a.extract)
        print(f"извлекът е записан в {a.extract}")
    return 1 if stop else 0


if __name__ == "__main__":
    sys.exit(main())
