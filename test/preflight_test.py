#!/usr/bin/env python3
"""Tests for scripts/preflight.py - the pre-flight check that runs before an audit.

Standalone, like skill_test.py: run it directly, not through run_tests.py, which owns
the five generated suites and says so in four places.

The proving standard is the repository's. A clean workbook must raise **no** signal at
all, and each planted shape defect must raise its own signal and **nothing else** - a
false positive fails exactly like a miss, the same rule the payroll suites are held to.
Asserting on signal ids rather than on the rendered Bulgarian is deliberate: prose can
match by coincidence.

Every fixture is built in memory from invented data. No real payroll is read, and
nothing is written outside a temporary directory.

    python test/preflight_test.py
"""

import json
import os
import shutil
import sys
import tempfile

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "skills", "trz-expert", "scripts"))
sys.path.insert(0, HERE)

import generate_shapes as G                                    # noqa: E402
import preflight as P                                          # noqa: E402
import trz_model as M                                          # noqa: E402

FAILURES = []


def check(condition, message):
    print(("  ok   " if condition else "  FAIL ") + message)
    if not condition:
        FAILURES.append(message)


def signals_for(path, mapping=None, kid="62", group="3", tzpb="0.4"):
    data = P.analyse(path, mapping, kid, group, tzpb)
    data["_path"] = path
    return P.all_signals(data), data


def main():
    tmp = tempfile.mkdtemp(prefix="preflight-test-")
    try:
        print("Pre-flight check")
        print("=" * 78)

        # ---------------------------------------------------------- vocabulary drift
        # Every canonical header the generated payrolls use must still be recognised, or
        # a rename in trz_model.py silently sends real columns to the unknown list.
        wanted = {"Име", "Отраб. дни", "Основна за отработеното", "Клас сума", "БРУТО",
                  "Осигурителен доход", "Данъчна основа", "ДДФЛ", "Лични вноски общо",
                  "НЕТО за изплащане", "Изплатено", "Дни болничен",
                  "Болнични (работодател)", "Вноски работодател общо",
                  "Дни майчинство", "Платен отпуск", "Бонус", "Обезщетение чл. 224",
                  "Удръжка доброволно осиг. (лична)", "Удръжка застраховка Живот (лична)",
                  "Удръжка карта (лична част)", "Карта (за сметка на работодателя)",
                  "Доброволно здравно осигуряване (премия)"}
        missing = sorted(w for w in wanted if w not in M.COLUMNS)
        check(not missing, f"the canonical names this test pins still exist in "
                           f"trz_model.COLUMNS{' - missing ' + str(missing) if missing else ''}")
        unrecognised = sorted(w for w in wanted if P.classify(w) is None)
        check(not unrecognised, f"preflight recognises every canonical column"
                                f"{' - not ' + str(unrecognised) if unrecognised else ''}")
        check(P.classify("Болнични от работодател") == "болнични",
              "„Болнични от работодател“ maps to the sick-pay concept")
        check(P.classify("Брутно възнаграждение") == "бруто",
              "„Брутно възнаграждение“ maps to gross")
        check(P.classify("Отдел") is None, "an unrelated header stays unknown")
        # Both from running the tool against test/vedomost_05_2026.xlsx, where a correct
        # real layout was reported as naming the same quantity twice.
        check(P.classify("Клас %") != P.classify("Клас сума"),
              "the class rate and the class amount are different concepts")
        # Added alongside the F1/F6/F9/F10 vocabulary (2.17.0): a paid-leave amount is
        # not the day count, an employee's personal deduction is not the employer's
        # premium for the same kind of benefit - collapsing either pair would make the
        # composition-solving method in audit.py double-count or miscount an element.
        check(P.classify("Платен отпуск") != P.classify("Дни платен отпуск"),
              "leave pay (money) and leave days are different concepts")
        check(P.classify("Удръжка застраховка Живот (лична)")
              != P.classify("Доброволно здравно осигуряване (премия)"),
              "the employee's own life-insurance deduction is not the employer's "
              "voluntary-health premium")
        # A real generate_wide.py fixture carries both of each pair below, and once
        # did raise DUPLICATE_CONCEPT for both - blocking, so nothing past it could be
        # checked at all.
        check(P.classify("НЕТО преди удръжки") != P.classify("НЕТО за изплащане"),
              "net before personal deductions is not net paid out")
        check(P.classify("Вноски работодател ДОО+ТЗПБ")
              != P.classify("Вноски работодател общо"),
              "one employer fund's contribution is not the employer total")
        # From 2027 a payroll can carry a second withheld tax, on food vouchers. Read as
        # „данък“ it made every such sheet name the tax twice - DUPLICATE_CONCEPT,
        # blocking - and the audit stopped on a correct file.
        for header in ("Данък ваучери", "Данък ваучери 7%", "ДДФЛ ваучери",
                       "Окончателен данък ваучери", "Данък за ваучери",
                       "Данък (ваучери)", "Данък - ваучери", "Данък в/у ваучери",
                       "Ваучери - данък", "Данък 7% ваучери", "Данък ваучер",
                       "Окончателен данък", "Окончателен данък 7%",
                       "Окончателен данък (ваучери)", "В т.ч. данък ваучери",
                       "Данък върху ваучери над 102.26",
                       "Данък върху превишението на ваучерите",
                       "Данък ваучери за сметка на лицето",
                       "Окончателен данък ваучери, удържан от работодателя",
                       "Данък върху ваучери от работодател",
                       "Окончателен данък по чл. 38, ал. 16", "Данък (7%) ваучери за храна",
                       # Named after what it is charged on, and still the tax: read as the
                       # excess, every correct row got a wrong net (round 3 of the review).
                       "Ваучери над 102.26 - данък 7%", "Ваучери над 102.26 EUR - данък",
                       "Ваучери: данък", "Ваучери - данък (7%)",
                       # чл. 38 calls it so. Left open instead, it stopped a file with „ДДФЛ
                       # 10%“ beside it and was taken for the income tax beside „ДДФЛ
                       # авансово“ (round 6 of the review).
                       "Окончателен ДДФЛ", "Окончателния ДДФЛ", "Окончателен ДДФЛ 7%",
                       "Данък ваучери (ставка 7%)", "Данък ваучери по ставка 7 %",
                       "Окончателен данък 10% ваучери"):
            check(P.classify(header) == "данък ваучери",
                  f"„{header}“ is the voucher tax, not a second income-tax column")
        # A column that says it includes the voucher tax, or that it leaves it out, is
        # the income tax itself: read as the voucher tax it left the sheet with none.
        for header in ("ДДФЛ", "Данък", "Данък общ доход",
                       "ДДФЛ общо (вкл. данък ваучери)", "Данък ЗДДФЛ с данък ваучери",
                       "ДДФЛ + ваучери", "Данък 10% + ваучери 7%", "Данък без ваучери", "ДДФЛ (без ваучери)",
                       "Данък с ваучери", "ДДФЛ и ваучери", "Данък общ доход и ваучери",
                       "ДДФЛ общо (вкл. данък върху ваучери)",
                       "Данък върху доходите, вкл. ваучери",
                       "ДДФЛ общо (вкл. окончателен ДДФЛ)", "ДДФЛ (без окончателен ДДФЛ)",
                       "Данък общо (вкл. окончателен ДДФЛ)", "Данък и окончателен ДДФЛ"):
            check(P.classify(header) == "данък", f"„{header}“ is the income tax")
        # Its base, a net after it, its rate: columns that name the tax and are not it. Nor may a
        # looser pass claim them as something else.
        for header in ("Основа за данък ваучери", "Основа за окончателен данък",
                       "Осн. за данък ваучери", "База за окончателен данък (ваучери)",
                       "Данъчна основа ваучери", "Данък ваучери по ЗКПО",
                       "Нето след данък ваучери", "Основа за данък върху карти и ваучери",
                       "Основа за данък карти и ваучери",
                       "Основа за данък върху карти с ваучери",
                       # The income tax worked out again, not a final tax.
                       "Окончателно ДДФЛ", "Нето след данък доход и ваучери",
                       "Данък ваучери %", "Данък ваучери, %", "% данък ваучери",
                       "Ставка данък ваучери", "Данък ваучери (ставка)",
                       "Коеф. данък ваучери", "Процент данък ваучери", "% ДДФЛ", "ДДФЛ %",
                       "Данък ваучери, проц.", "Данък ваучери (ст-ка)", "Данък ваучери - став.",
                       # Final by its name and the income tax by its rate: neither is guessed.
                       "Окончателен ДДФЛ 10%", "Окончателен данък (10%)",
                       "Окончателен данък, 10 на сто",
                       # The number of an article is no rate.
                       "Ставка данък ваучери по чл. 38, ал. 16",
                       "Данък ваучери за сметка на работодателя, %"):
            check(P.classify(header) is None and not P.may_be_voucher_tax(header),
                  f"„{header}“ is not a tax withheld from pay")
        # The words fit the person's tax and the excess, or the company's own tax, alike.
        # No concept is claimed; audit.py asks the net of the same rows which one it is.
        for header in ("Данък ваучери за сметка на работодателя",
                       "Данък върху ваучери за сметка на работодателя",
                       "Данък ваучери (работодател)", "Данък ваучери - работодател",
                       "Окончателен данък - социални разходи (ваучери)",
                       "Данък върху разходите (ваучери)", "Удръжка за данък ваучери",
                       # „и“ joins what is taxed, and the tax at the end says nothing about
                       # who owes it: claimed, each of these stopped a correct file.
                       "Данък върху разходите за карти и ваучери", "Данък карти и ваучери",
                       "Данък върху карти и ваучери", "Данък върху карти с ваучери",
                       "Данък социални разходи, вкл. ваучери",
                       "Социални разходи (ваучери) - данък 10%",
                       "Ваучери за сметка на работодателя - данък",
                       "Ваучери над 102.26 (за данък)", "Ваучери над 102.26 (данък 7%)",
                       "Превишение на ваучерите (за данък)", "Ваучери, облагаеми с данък",
                       # A rate said in words, and its number: the rate or the amount at it.
                       "Данък ваучери (ставка от 7%)", "Данък ваучери по ставка от 7%",
                       "Данък ваучери (% 7)", "Данък ваучери (процент: 7)",
                       "Данък ваучери (7-процентов)",
                       "Данък върху ваучерите по ставката по чл. 38, ал. 16"):
            check(P.classify(header) is None and P.may_be_voucher_tax(header),
                  f"„{header}“ may be the voucher tax, and is left to the figures")
        # The base of the income tax, said to be with or without the vouchers. Refused, the
        # sheet was missing a required column and a correct file was blocked.
        for header in ("Основа за данък (без ваучери)", "Данъчна основа (без ваучери)",
                       "Данъчна основа за ДДФЛ (без ваучери)", "База за данък (без ваучери)",
                       "Облагаема основа за данък, вкл. ваучери", "Данъчна основа + ваучери",
                       "Основа за данък без окончателния данък",
                       "Данъчна основа (без окончателен ДДФЛ)"):
            check(P.classify(header) == "данъчна основа",
                  f"„{header}“ is the income tax's own base")
        check(P.classify("Основа за осигуровки (без ваучери)") != "данъчна основа",
              "a base for contributions is not a taxable base")
        for header, concept in (("НЕТО за изплащане (след данък ваучери)", "нето"),
                                ("НЕТО преди удръжки и данък ваучери", "нето преди удръжки"),
                                ("НЕТО за изплащане (след окончателен ДДФЛ)", "нето"),
                                ("НЕТО преди удръжки (преди окончателен ДДФЛ)",
                                 "нето преди удръжки"),
                                ("За получаване (след окончателния ДДФЛ)", "нето"),
                                ("Сума за получаване след данък ваучери", "нето"),
                                ("Данък ваучери за изплащане", "данък ваучери")):
            check(P.classify(header) == concept, f"„{header}“ is {concept}")
        # „ДДФЛ“ beside a rate, a unit or „удържан“ is the income tax where no other column
        # is. Unread, it left the sheet without a required column and stopped the audit.
        def with_tax(*headers):
            wb = G.clean()
            ws = wb.active
            col, = [c.column for c in ws[G.HEADER_ROW] if c.value == "ДДФЛ"]
            ws.cell(G.HEADER_ROW, col, headers[0])
            for k, header in enumerate(headers[1:], start=1):
                ws.cell(G.HEADER_ROW, ws.max_column + 1, header)
            path = os.path.join(tmp, "tax.xlsx")
            G.save(wb, path)
            sig, data = signals_for(path)
            return sig, data["sheets"][0]

        for header in ("ДДФЛ 10%", "ДДФЛ (10%)", "ДДФЛ - 10 %", "ДДФЛ 10,00%", "10% ДДФЛ",
                       "ДДФЛ, 10 на сто", "ДДФЛ (лв.)", "ДДФЛ EUR", "ДДФЛ, €",
                       "Удържан ДДФЛ", "Удържан ДДФЛ 10%", "Авансов ДДФЛ", "Месечен ДДФЛ",
                       "ДДФЛ за месеца", "ДДФЛ сума", "ДДФЛ общо", "Удръжка ДДФЛ (10%)"):
            sig, sheet = with_tax(header)
            check(not sig and sheet["known"].get("данък", {}).get("header") == header,
                  f"„{header}“ is the income tax when no other column is, got {sorted(sig)}")
        # Other quantities that name the tax, and the tax at a rate that is not its own.
        for header in ("ДДФЛ %", "% ДДФЛ", "(%) ДДФЛ", "Ставка ДДФЛ", "ДДФЛ ставка 10%",
                       "Окончателен ДДФЛ 10%", "Основа за ДДФЛ",
                       "Основа ДДФЛ 10%", "Доход преди ДДФЛ", "Нето след ДДФЛ",
                       "ДДФЛ за връщане", "ДДФЛ 10% за връщане", "ДДФЛ за довнасяне",
                       "ДДФЛ от началото на годината", "ДДФЛ предходен месец",
                       "ДДФЛ за сметка на работодателя", "Без ДДФЛ", "ДДФЛ 7%", "Данък 7%",
                       "ДДФЛ 10% / 7%"):
            sig, sheet = with_tax(header)
            check("данък" not in sheet["known"] and P.MISSING_REQUIRED in sig,
                  f"„{header}“ is not guessed to be the income tax, got {sorted(sig)}")
        # Beside the plain column it is a part of it, or its total: left unread, not a
        # second „данък“ that stops a file which was read before.
        for beside in ("ДДФЛ 10%", "Удържан ДДФЛ", "ДДФЛ общо", "ДДФЛ 7%", "Данък 7%"):
            sig, sheet = with_tax("ДДФЛ", beside)
            check(not sig & P.BLOCKING and sheet["known"]["данък"]["header"] == "ДДФЛ"
                  and beside in sheet["unknown"],
                  f"„ДДФЛ“ stays the tax beside „{beside}“, got {sorted(sig)}")
        for beside in ("ДДФЛ 7%", "Данък 7%"):
            sig, sheet = with_tax("ДДФЛ 10%", beside)
            check(not sig & P.BLOCKING and sheet["known"]["данък"]["header"] == "ДДФЛ 10%"
                  and P.may_be_voucher_tax(beside),
                  f"„ДДФЛ 10%“ beside „{beside}“: the second is left to the figures")
        sig, sheet = with_tax("ДДФЛ 10%", "Авансов ДДФЛ")
        check(P.MISSING_REQUIRED in sig and "данък" not in sheet["known"],
              "two such columns and no plain one: neither is guessed")
        # A header that names both taxes is the income tax only where no other column speaks
        # of one: beside „ДДФЛ 10%“ it is their total, and beside a tax nobody has read it may
        # be. Taken by elimination, it put a wrong net on every correct row.
        for headers, tax in (
                (("Авансов ДДФЛ", "Окончателен ДДФЛ"), "Авансов ДДФЛ"),
                (("ДДФЛ 10%", "Окончателен ДДФЛ"), "ДДФЛ 10%"),
                (("ДДФЛ, лв.", "Окончателен ДДФЛ"), "ДДФЛ, лв."),
                (("ДДФЛ 10%", "Окончателно ДДФЛ"), "ДДФЛ 10%"),
                (("ДДФЛ 10%", "Данък ваучери 7%", "ДДФЛ 10% и ваучери 7%"), "ДДФЛ 10%"),
                (("Данък ваучери 7%", "ДДФЛ 10% и ваучери 7%"), "ДДФЛ 10% и ваучери 7%"),
                (("ДДФЛ 7%", "Данък върху доходите и ваучерите"),
                 "Данък върху доходите и ваучерите"),
                (("Данък върху доходите и ваучерите за храна", "Основа за ДДФЛ"),
                 "Данък върху доходите и ваучерите за храна"),
                # Its rate, its base, a relief and a code are no second tax. „% ДДФЛ“ read as
                # the tax put a wrong net on every row.
                *(((x, "Данък върху доходите и ваучерите"), "Данък върху доходите и ваучерите")
                  for x in ("% ДДФЛ", "ДДФЛ %", "Ставка ДДФЛ", "Облагаем доход (ДДФЛ)",
                            "Облекчения по чл. 22 (ДДФЛ)", "Код ДДФЛ", "Осн. ДДФЛ", "База ДДФЛ",
                            "Доход преди ДДФЛ", "Нето след ДДФЛ")),
                (("% ДДФЛ", "ДДФЛ 10% и ваучери 7%"), "ДДФЛ 10% и ваучери 7%"),
                (("% ДДФЛ", "ДДФЛ 10%"), "ДДФЛ 10%"),
                (("% ДДФЛ", "Начислен ДДФЛ"), None),
                (("Окончателен ДДФЛ 10%", "Данък върху доходите и ваучерите"), None),
                (("Окончателен ДДФЛ",), None),
                (("ДДФЛ авансово", "Окончателен ДДФЛ"), None),
                (("Начислен ДДФЛ", "Окончателен ДДФЛ"), None),
                (("ДДФЛ от заплати", "Окончателен ДДФЛ"), None),
                (("ДДФЛ авансово", "Данък ваучери 7%", "ДДФЛ 10% и ваучери 7%"), None),
                (("Данък върху доходите и ваучерите", "ДДФЛ 10% и ваучери 7%"), None)):
            sig, sheet = with_tax(*headers)
            check(sheet["known"].get("данък", {}).get("header") == tax
                  and (P.MISSING_REQUIRED in sig) == (tax is None)
                  and P.DUPLICATE_CONCEPT not in sig,
                  f"{headers}: the income tax is „{tax}“, got {sheet['known'].get('данък')}")
        # A file stopped over a name it can be told says where to tell it.
        with_tax("ДДФЛ авансово", "Окончателен ДДФЛ")
        text, stop = P.report(signals_for(os.path.join(tmp, "tax.xlsx"))[1])
        check(stop and "назови я в mapping.yaml, под `columns`" in text,
              "a missing required column: the report names the mapping as the way on")
        real, P.R.load_flat = P.R.load_flat, lambda *a: {}
        try:
            sig, sheet = with_tax("ДДФЛ 10%")
        finally:
            P.R.load_flat = real
        check(P.MISSING_REQUIRED in sig and "данък" not in sheet["known"],
              "with no tax rate in the reference, no rate says which tax it is")
        check(P.classify("Ваучери за храна") is None,
              "the vouchers themselves are not a tax on them")
        for header in ("Данъчно облекчение за деца", "Облекчение за деца"):
            check(P.classify(header) == "облекчение деца",
                  f"„{header}“ is the monthly child relief")
        for header in ("Облекчение за деца с увреждания",
                       "Облекчение за дете с увреждане"):
            check(P.classify(header) == "облекчение дете с увреждане",
                  f"„{header}“ is the second relief, a separate amount")
        # Neighbours of the relief that are other quantities. Claimed by a loose match
        # they made a correct sheet name the relief twice, which blocks.
        for header in ("Брой деца за облекчение", "Основа след облекчение за деца",
                       "Доход след облекчение за деца", "Неизползвано облекчение за деца",
                       "Декларация за облекчение за деца",
                       "Облекчение за деца, натрупано от началото на годината"):
            check(P.classify(header) not in ("облекчение деца",
                                             "облекчение дете с увреждане"),
                  f"„{header}“ is not the relief itself")
        for pair in (("Облекчение за деца", "Облекчение за деца с увреждания"),
                     ("Брой деца за облекчение", "Облекчение за деца"),
                     ("Данък ваучери", "Ваучери за храна"),
                     ("Данък ваучери", "Данък върху разходите (ваучери)"),
                     ("Окончателен данък 7%", "Основа за окончателен данък"),
                     ("Данък ваучери", "Ваучери над 102.26 (за данък)"),
                     ("Данък ваучери", "Данък ваучери за сметка на работодателя"),
                     ("Лични вноски за неплатен отпуск", "ЗО за неплатен отпуск"),
                     ("Осигурителен доход неплатен отпуск",
                      "Удръжка от заплата за неплатен отпуск"),
                     ("Бруто неплатен отпуск", "Вноски работодател общо (неплатен отпуск)"),
                     ("Обезщетение неизползван отпуск - дни",
                      "Обезщетение неизползван отпуск - сума"),
                     ("Обезщетение за неизползван отпуск /сума/",
                      "Обезщетение за неизползван отпуск /дни/"),
                     ("Обезщетение за неизползван отпуск",
                      "Обезщетение за неизползван отпуск (бр.дни)"),
                     ("Данък ваучери", "Данък върху разходите за карти и ваучери"),
                     ("Данък ваучери", "Социални разходи (ваучери) - данък 10%")):
            wb = G.clean()
            ws = wb.active
            end = ws.max_column
            for k, header in enumerate(pair, start=1):
                ws.cell(G.HEADER_ROW, end + k, header)
            path = os.path.join(tmp, "pair.xlsx")
            G.save(wb, path)
            sig, _ = signals_for(path)
            check(not sig & P.BLOCKING,
                  f"„{pair[0]}“ beside „{pair[1]}“ does not stop the audit, "
                  f"got {sorted(sig & P.BLOCKING)}")
        # The compensation for unused leave owes no contributions; paid leave does. The
        # everyday name of the first contains the name of the second.
        check(P.classify("Обезщетение за неизползван платен отпуск")
              == "обезщетение чл. 224", "чл. 224 is recognised by its everyday name")
        # „неплатен отпуск“ beside another quantity makes its column a different one. Claimed
        # as the plain one they blocked a correct sheet, which names both.
        for header in ("Неплатен отпуск", "Неплатен отпуск (дни)", "Дни неплатен отпуск",
                       "Календарни дни без неплатен отпуск",
                       "Вноски работодател (без неплатен отпуск)",
                       "Дни неплатен отпуск (без осигуровки)",
                       "Лични вноски за неплатен отпуск", "Осигурителен доход неплатен отпуск",
                       "Удръжка от заплата за неплатен отпуск", "Бруто неплатен отпуск",
                       "Намаление основна заплата (неплатен отпуск)",
                       "Лични вноски (болничен и неплатен отпуск)"):
            check(P.classify(header) is None, f"„{header}“ is about unpaid leave")
        # Named only to say it is left out, or counted in: the column is still what it says.
        for header, concept in (("Отработени дни (без неплатен отпуск)", "отработени дни"),
                                ("Отработени дни (без непл. отпуск)", "отработени дни"),
                                ("Отработени дни (непл. отпуск изключен)", "отработени дни"),
                                ("Отработени дни (вкл. неплатен отпуск)", "отработени дни"),
                                ("Отработени дни + неплатен отпуск", "отработени дни"),
                                ("Отработени дни с изключение на неплатен отпуск",
                                 "отработени дни"),
                                ("Бруто без неплатен отпуск", "бруто"),
                                ("Основна заплата, намалена с неплатен отпуск", "основна"),
                                ("Осигурителен доход (без платен и неплатен отпуск)",
                                 "осиг. доход"),
                                ("Платен отпуск (без неплатен)", "платен отпуск"),
                                ("Дни отпуск (платен и неплатен)", "дни отпуск")):
            check(P.classify(header) == concept, f"„{header}“ is {concept}")
        # Where no other column of the sheet is the concept, a header that names it and says
        # that unpaid leave is counted in or out is it: refused, a correct file was stopped
        # for a column it has. Beside the plain column, or where the header is about the
        # absence itself, it stays unread. The same for the income tax said to hold the other
        # one, in words too loose to claim it by the name alone.
        def instead(plain, header, beside=False):
            wb = G.clean()
            ws = wb.active
            cell, = [c for c in ws[G.HEADER_ROW] if c.value == plain]
            if beside:
                ws.cell(G.HEADER_ROW, ws.max_column + 1, header)
            else:
                cell.value = header
            path = os.path.join(tmp, "unpaid.xlsx")
            G.save(wb, path)
            sig, data = signals_for(path)
            return sig, {m["header"] for m in data["sheets"][0]["known"].values()}

        for plain, header in (
                ("Отраб. дни", "Отработени дни (в т.ч. неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни с неплатен отпуск"),
                ("Отраб. дни", "Брой отработени дни (в т.ч. неплатен отпуск)"),
                ("Отраб. дни", "Общо отработени дни (в т.ч. неплатен отпуск)"),
                ("Отраб. дни", "Общо отработени дни с неплатен отпуск"),
                ("Отраб. дни", "Отработени дни, в това число неплатен отпуск"),
                ("Отраб. дни", "Отработени дни и неплатен отпуск"),
                ("БРУТО", "Общо бруто (с неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни (неплатен отпуск не се включва)"),
                ("Отраб. дни", "Отработени дни / неплатен отпуск - коригирани"),
                # Read before the list of joints was closed, and stopped by it (round 6).
                ("Отраб. дни", "Отработени дни (в.т.ч. неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни (вт.ч. неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни (в т. ч. неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни (изкл. неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни (от които неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни, от тях неплатен отпуск"),
                ("Отраб. дни", "Отработени дни (плюс неплатен отпуск)"),
                ("Отраб. дни", "Отраб. дни (в т.ч. непл. отпуск)"),
                ("Осигурителен доход", "Осигурителен доход (в.т.ч. неплатен отпуск)"),
                ("Осигурителен доход", "Осигурителен доход (в т.ч. при неплатен отпуск)"),
                ("Лични вноски общо", "Лични вноски (изкл. неплатен отпуск)"),
                ("БРУТО", "Бруто, от които неплатен отпуск"),
                ("БРУТО", "Бруто (с отчетен неплатен отпуск)"),
                ("Основна за отработеното", "Основна заплата (удържан неплатен отпуск)"),
                ("Осигурителен доход", "Осигурителен доход (платен и неплатен отпуск)"),
                # Stopped by the same list a round later (round 7).
                ("Отраб. дни", "Отработени дни (освен неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни (т.ч. неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни (в т-ч неплатен отпуск)"),
                ("Отраб. дни", "Отработени дни (в които е неплатен отпуск)"),
                ("Основна за отработеното", "Основна заплата, в която е неплатен отпуск"),
                ("БРУТО", "Бруто, в което е неплатен отпуск"),
                ("Отраб. дни", "Отработени дни (неплатен отпуск се изключва)"),
                ("Отраб. дни", "Отработени дни (неплатен отпуск се приспада)"),
                ("Отраб. дни", "Отработени дни (неплатен отпуск не е отчетен)"),
                ("Отраб. дни", "Отработени дни (дните неплатен отпуск не се броят)"),
                ("Отраб. дни", "Отработени дни (неплатен отпуск вкл.)"),
                ("Отраб. дни", "Отработени дни (непл. отп. вкл.)"),
                ("Отраб. дни", "Отработени дни (неплатен отпуск изкл.)"),
                ("Отраб. дни", "Отработени дни (неплатен отпуск не се брои)"),
                ("Отраб. дни", "Отработени дни (неплатен отпуск не участва)"),
                ("Отраб. дни", "Отработени дни (неплатен отпуск - отделно)"),
                ("Отраб. дни", "Отработени дни и непл. отпуск"),
                ("Основна за отработеното", "Основна заплата (неплатен отпуск удържан)"),
                ("ДДФЛ", "ДДФЛ 10%"), ("ДДФЛ", "Данък върху доходите и ваучерите"),
                ("ДДФЛ", "Данък върху доходите и ваучерите за храна"),
                ("ДДФЛ", "Данък 10% и данък ваучери 7%"), ("ДДФЛ", "ДДФЛ 10% и ваучери 7%"),
                ("ДДФЛ", "Данък върху доходите и окончателен данък"),
                ("ДДФЛ", "ДДФЛ авансово и ваучери"), ("ДДФЛ", "Данък заплата и ваучери"),
                ("ДДФЛ", "Данък възнаграждения и ваучери"),
                ("ДДФЛ", "Данък трудови правоотношения и ваучери"),
                ("ДДФЛ", "ДДФЛ 10% / ваучери 7%"),
                ("ДДФЛ", "Данък върху заплатата вкл. ваучери")):
            sig, known = instead(plain, header)
            check(not sig and header in known,
                  f"„{header}“ is the column where no other one is, got {sorted(sig)}")
            sig, known = instead(plain, header, beside=True)
            check(not sig & P.BLOCKING and plain in known and header not in known,
                  f"„{header}“ beside „{plain}“ is not a second one, got {sorted(sig)}")
        for plain, header in (
                ("Лични вноски общо", "Лични вноски за неплатен отпуск"),
                ("Лични вноски общо", "Лични вноски (болничен и неплатен отпуск)"),
                ("БРУТО", "Бруто неплатен отпуск"), ("БРУТО", "Бруто (неплатен отпуск)"),
                ("Основна за отработеното", "Удръжка от заплата за неплатен отпуск"),
                ("Отраб. дни", "Дни неплатен отпуск"),
                # The real column may be there under a name nobody has seen: this one is not it.
                ("Лични вноски общо", "Лични вноски при неплатен отпуск"),
                ("Лични вноски общо", "Лични вноски ЗО неплатен отпуск"),
                ("Лични вноски общо", "Лични вноски (ЗО при неплатен отпуск)"),
                ("Лични вноски общо", "Лични вноски със ЗО за неплатен отпуск"),
                ("Лични вноски общо", "Лични вноски за непл. отпуск"),
                ("Лични вноски общо", "Лични вноски, от тях при неплатен отпуск"),
                ("Лични вноски общо", "Лични вноски за неплатен отпуск, удържани"),
                ("Лични вноски общо", "Лични вноски при неплатен отпуск - отделно"),
                # A tax on something else, or at another rate, is not the income tax either.
                ("ДДФЛ", "Общо данък карти и ваучери"), ("ДДФЛ", "Данък 7% и ваучери"),
                ("ДДФЛ", "Окончателен данък доходи в натура и ваучери"),
                ("ДДФЛ", "Данък доходи в натура и ваучери"),
                ("ДДФЛ", "Данък 10% карти и ваучери"),
                ("ДДФЛ", "Нето след данък доход и ваучери"),
                ("ДДФЛ", "Данък карти за храна и ваучери за храна"),
                ("ДДФЛ", "Данък доход от храна и ваучери"),
                ("ДДФЛ", "Данък доходи от социални услуги и ваучери"),
                ("ДДФЛ", "Данък доходи от придобивки и ваучери"),
                ("ДДФЛ", "Данък облагаем доход и ваучери"),
                ("ДДФЛ", "Основа за данък доход и ваучери"),
                ("ДДФЛ", "Основа данък доходи и ваучери"),
                ("ДДФЛ", "Осн. за данък доходи и ваучери"),
                ("ДДФЛ", "Бруто преди данък доход и ваучери"),
                ("ДДФЛ", "Разход за данък доходи и ваучери"),
                ("ДДФЛ", "Данък върху доходите и ваучерите, %"),
                ("ДДФЛ", "Окончателно ДДФЛ")):
            sig, known = instead(plain, header)
            check(P.MISSING_REQUIRED in sig and header not in known,
                  f"„{header}“ is not „{plain}“, whatever else is missing")
        # Nothing is stopped for a column that need not be there, so none is guessed.
        for header in ("Клас сума с неплатен отпуск", "Платен отпуск, в т.ч. неплатен отпуск"):
            check(P.required_beside_unpaid_leave(header) is None,
                  f"„{header}“ is not a column a sheet must have")
        # Whether the days worked hold the unpaid leave too, for audit.py's B1 and B5.
        for header, counted in (("Отработени дни (в т.ч. неплатен отпуск)", True),
                                ("Отработени дни (вкл. неплатен отпуск)", True),
                                ("Отработени дни и неплатен отпуск", True),
                                ("Отработени дни (неплатен отпуск се включва)", True),
                                ("Отраб. дни (вкл. непл. отпуск)", True),
                                ("Отраб. дни (в т.ч. неплат. отпуск)", True),
                                ("Отработени дни (от които неплатен отпуск)", True),
                                ("Отработени дни (плюс неплатен отпуск)", True),
                                ("Отработени дни (изкл. непл. отпуск)", False),
                                ("Отработени дни", False),
                                ("Отработени дни (без неплатен отпуск)", False),
                                ("Отработени дни с изключение на неплатен отпуск", False),
                                ("Отработени дни (неплатен отпуск не е включен)", False),
                                ("Отработени дни (неплатен отпуск не се включва)", False),
                                ("Отработени дни (приспаднат неплатен отпуск)", False)):
            check(P.counts_unpaid_leave(header) == counted,
                  f"„{header}“ {'holds' if counted else 'does not hold'} the unpaid leave")
        # „дни“ after a number or after „неизползвани“ says what the amount is paid for.
        for header in ("Обезщетение чл. 224 за неизползвани дни отпуск",
                       "Обезщетение по чл. 224 за неизползвани дни",
                       "Обезщетение чл. 224 КТ (неползвани дни)",
                       "Обезщетение по чл. 224 за неизползван отпуск, 5 дни",
                       "Обезщетение чл. 224 (20 дни)", "Обезщетение чл. 224 за 12 дни",
                       "Обезщетение чл. 224 за 5 раб. дни", "Обезщетение чл. 224 /5 дни/",
                       "Обезщетение по чл. 224, ал. 1, 5 дни",
                       "Обезщетение за дни неизползван отпуск",
                       "Обезщетение за неизползван отпуск /сума/"):
            check(P.classify(header) == "обезщетение чл. 224",
                  f"„{header}“ is an amount")
        for header in ("Обезщетение по чл. 224 (дни)", "Дни обезщетение неползван отпуск",
                       "Обезщетение чл. 224 - дни", "Обезщетение чл. 224, брой дни",
                       "Обезщетение чл. 224 - дни отпуск", "Обезщетение по чл. 224 дни",
                       "Обезщетение за неизползван отпуск /дни/", "Обезщетение чл.224 [дни]",
                       "Обезщетение за неизползван отпуск (бр.дни)",
                       "Обезщетение за неизползван отпуск, раб.дни",
                       "Обезщетение чл. 224, ал. 1 дни",
                       # A year is not the number of days it is paid for.
                       "Обезщетение неизползван отпуск 2026 г. дни",
                       "Обезщетение неизползван отпуск 2026 дни",
                       "Обезщетение неизползван отпуск 2026г. дни",
                       "Неизползвани дни (обезщетение чл. 224)",
                       "Бр. дни обезщетение чл. 224"):
            check(P.classify(header) is None,
                  f"„{header}“ is a day count, not the compensation")
        check(P.classify("Извънр. часове (раб. дни)") != "отработени дни",
              "an overtime-hours column is not mistaken for days worked")
        check(P.classify("Отработени часове") != "отработени дни",
              "hours worked are not mistaken for days worked")

        # -------------------------------------------------- totals-row label variants
        # Found auditing a real payroll (not by any suite): its export's totals row was
        # labelled "Report Total in EUR (from 24 records):" - "Total" is not the first
        # word, and the old TOTALS_LABEL was anchored to the start of the cell, so the
        # row was silently read as a 25th person. The visible symptom was a B4 finding
        # (insurable-income cap exceeded) on the sum of everyone's insurable income -
        # always "over the cap", for no real person. Every generated fixture's totals
        # row starts with the label word, so this variant is hand-built, not generated.
        for label in ("Общо", "Report Total in EUR (from 24 records):", "Grand Total"):
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "07-2026"
            for c, h in enumerate(["Име", "Отраб. дни", "Основна за отработеното"],
                                  start=1):
                ws.cell(1, c, h)
            for r, name in enumerate(["Иван Иванов", "Мария Петрова"], start=2):
                ws.cell(r, 1, name)
                ws.cell(r, 2, 20)
                ws.cell(r, 3, 1000.00)
            ws.cell(4, 1, label)
            ws.cell(4, 2, 40)
            ws.cell(4, 3, 2000.00)
            path = os.path.join(tmp, "totals-label.xlsx")
            wb.save(path)
            _, data = signals_for(path)
            sheet = data["sheets"][0]
            check(sheet["totals_row"] == 4,
                  f"totals row found for label {label!r}, got {sheet['totals_row']}")
            check(sheet["rows"] == 2,
                  f"only the two people count as data rows for label {label!r}, "
                  f"got {sheet['rows']}")

        # --------------------------------------------------- the clean file is silent
        good = os.path.join(tmp, "clean.xlsx")
        G.save(G.clean(), good)
        sig, data = signals_for(good)
        check(sig == set(), f"a clean workbook raises no signal at all, got {sorted(sig)}")
        text, stop = P.report(data)
        check(not stop, f"and does not block, got {stop}")
        check("не е променян" in text, "the report states the file was not modified")
        check("Лице 1" not in text, "no value from the name column reaches the report")

        # ------------------------------------------------- one planted defect at a time
        print("-" * 78)
        for shape_id, (_, expected, why) in G.SHAPES.items():
            path = G.build(shape_id, os.path.join(tmp, f"{shape_id}.xlsx"))
            sig, _ = signals_for(path)
            extra = sorted(sig - {expected})
            check(expected in sig and not extra,
                  f"{shape_id:22} -> {expected:18} ({why})"
                  + ("" if expected in sig else "  NOT RAISED")
                  + (f"  ALSO RAISED {extra}" if extra else ""))
        print("-" * 78)

        # --------------------------------------------------- missing inputs are signals
        sig, _ = signals_for(good, kid=None, group=None, tzpb=None)
        check(sig == {P.NO_KID, P.NO_TZPB},
              f"КИД and ТЗПБ absent are signals, not guesses, got {sorted(sig)}")

        # ------------------------------------------------------------ phase 2: mapping
        # A file whose columns are named the company's way: unknown without a mapping,
        # clean with one. This is the whole point of declaring the layout once.
        odd = os.path.join(tmp, "odd.xlsx")
        wb = G.clean()
        ws = wb.active
        for c in range(1, ws.max_column + 1):
            if ws.cell(G.HEADER_ROW, c).value == "Осигурителен доход":
                ws.cell(G.HEADER_ROW, c, "Дох.осиг.")
        G.save(wb, odd)
        sig, _ = signals_for(odd)
        check(P.MISSING_REQUIRED in sig,
              "a company-specific header is missing without a mapping")

        m = P.Mapping({"kid": "62", "group": 3, "tzpb": 0.4,
                       "columns": {"осиг. доход": "Дох.осиг."}})
        sig, data = signals_for(odd, mapping=m, kid=None, group=None, tzpb=None)
        check(sig == set(), f"the declared mapping resolves it, got {sorted(sig)}")
        check(data["kid"] == "62" and data["tzpb"] == 0.4,
              "the mapping supplies КИД and ТЗПБ so they need not be retyped monthly")

        typo = P.Mapping({"columns": {"осиг доходд": "Дох.осиг."}})
        sig, _ = signals_for(odd, mapping=typo)
        check(P.MAPPING_UNKNOWN_CONCEPT in sig,
              "a typo in a concept key blocks instead of silently doing nothing")

        stale = P.Mapping({"columns": {"осиг. доход": "Колона, която я няма"}})
        sig, _ = signals_for(odd, mapping=stale)
        check(P.MAPPING_COLUMN_ABSENT in sig,
              "a mapping pointing at an absent column is reported as stale")

        ign = P.Mapping({"columns": {"осиг. доход": "Дох.осиг."}, "ignore": ["Забележка"]})
        wb = G.clean()
        ws = wb.active
        ws.cell(G.HEADER_ROW, ws.max_column + 1, "Забележка")
        for c in range(1, ws.max_column + 1):
            if ws.cell(G.HEADER_ROW, c).value == "Осигурителен доход":
                ws.cell(G.HEADER_ROW, c, "Дох.осиг.")
        noted = os.path.join(tmp, "noted.xlsx")
        G.save(wb, noted)
        sig, _ = signals_for(noted, mapping=ign)
        check(P.UNKNOWN_COLUMNS not in sig,
              "a declared-ignored column stops being reported as unknown")

        # `payments`: what only the company can say of БРУТО - the payments in it that no concept
        # covers, where чл. 224 pay and the benefits stand, which other benefits are insured, and
        # what „Основна“ shows.
        both = os.path.join(tmp, "payments.xlsx")
        wb = G.clean()
        ws = wb.active
        CARD = "Карта (за сметка на работодателя)"
        for h in ("Нощен труд", "Обезщетение чл. 220", "Годишен бонус", "Комп. по чл. 224",
                  "Бонус", "Обезщетение чл. 224", CARD):
            if all(c.value != h for c in ws[G.HEADER_ROW]):
                ws.cell(G.HEADER_ROW, ws.max_column + 1, h)
        G.save(wb, both)
        W, O, PENSION, IN, BESIDE = P.PAYMENT_LISTS
        WHOLE, OVER = P.INSURED_LISTS
        none = {WHOLE: [], OVER: []}
        pays = lambda without=(), with_=(), ignore=(), **more: P.Mapping({  # noqa: E731
            "payments": {"base_salary": "contract", W: without if isinstance(without, str) else
                         list(without), O: ["Годишен бонус", *with_], **none, **more},
            "ignore": ["Комп. по чл. 224", *ignore]})
        listed = pays(["Обезщетение чл. 220"], ["Нощен труд"], in_gross=[CARD],
                      beside_gross=["Обезщетение чл. 224"])
        sig, data = signals_for(both, mapping=listed)
        got = {k: [m["header"] for m in v] for k, v in data["sheets"][0]["payments"].items()}
        check(sig == set() and got == {W: ["Обезщетение чл. 220"], PENSION: [],
                                       O: ["Нощен труд", "Годишен бонус"]},
              f"listed payments are recognised, a second bonus among them, got {sorted(sig)} {got}")
        text, _ = P.report(data)
        for line in ("без осигурителни вноски според описа: „Обезщетение чл. 220“. Твърди го",
                     "с осигурителни вноски според описа: „Нощен труд“, „Годишен бонус“",
                     f"в БРУТО според описа: „{CARD}“",
                     "извън БРУТО според описа: „Обезщетение чл. 224“",
                     "„Основна“ според описа е договорената заплата"):
            check(line in text, f"the report names what the company says: {line}")
        text, _ = P.report(signals_for(both, mapping=P.Mapping({"payments": {
            "base_salary": "accrued", W: ["Обезщетение чл. 220"], **none}, "ignore": [
                "Комп. по чл. 224", "Годишен бонус", "Нощен труд"]}))[1])
        check("„Основна“ според описа е начисленото" in text, "and the other answer too")
        insured = "придобивки извън картата и премията, които дружеството осигурява според описа: "
        check(insured + "няма. Твърди го дружеството" in text, "that no other benefit is insured")
        exact = {spelling: c for c, (_, all_) in P.CONCEPTS.items() for spelling in all_}
        header = {exact[P.norm(c.value)]: c.value for c in ws[G.HEADER_ROW]
                  if P.norm(c.value or "") in exact}
        comp = header[P.COMPENSATION_224]
        for label, mapping, wanted in (
                ("a header in both lists", pays(["Нощен труд"], ["Нощен труд"]), True),
                ("a payment in `ignore` too", pays(["Нощен труд"], ignore=["Нощен труд"]), True),
                ("a bonus without contributions", pays([header["бонус"]]), True),
                ("БРУТО as a payment", pays((), [header["бруто"]]), True),
                ("чл. 224 pay with contributions", pays((), [comp]), True),
                ("a card without contributions", pays([CARD]), True),
                ("a payment beside БРУТО", pays(beside_gross=["Нощен труд"]), True),
                ("a bonus in БРУТО", pays(in_gross=[header["бонус"]]), True),
                ("чл. 224 pay in БРУТО and beside it",
                 pays(in_gross=[comp], beside_gross=[comp]), True),
                ("чл. 224 pay without them", pays([comp]), False),
                ("чл. 224 pay beside БРУТО", pays(beside_gross=[comp]), False),
                ("a card in БРУТО", pays(in_gross=[CARD]), False),
                ("a bonus with contributions", pays((), [header["бонус"]]), False),
                ("a payment with the pension ones", pays(pension_only=["Нощен труд"]), False),
                ("a bonus with the pension ones", pays(pension_only=[header["бонус"]]), True),
                ("чл. 224 pay with the pension ones", pays(pension_only=[comp]), True),
                ("a card with the pension ones", pays(pension_only=[CARD]), True),
                ("a payment with all and with the pension ones",
                 pays((), ["Нощен труд"], pension_only=["Нощен труд"]), True),
                ("one header, not in a list", pays("Обезщетение чл. 220"), False),
                ("an insured benefit", pays(**{WHOLE: ["Нощен труд"]}), False),
                ("one in БРУТО", pays(in_gross=["Нощен труд"], **{WHOLE: ["Нощен труд"]}), False),
                ("one beside it", pays(beside_gross=["Нощен труд"], **{OVER: ["Нощен труд"]}),
                 False),
                ("one in both places", pays(in_gross=["Нощен труд"], beside_gross=["Нощен труд"],
                                            **{OVER: ["Нощен труд"]}), True),
                ("one insured in both ways", pays(**{k: ["Нощен труд"] for k in none}), True),
                ("the same, and in БРУТО", pays(
                    in_gross=["Нощен труд"], **{k: ["Нощен труд"] for k in none}), True),
                ("one in `ignore` too", pays(ignore=["Нощен труд"], **{WHOLE: ["Нощен труд"]}),
                 True),
                ("one that is pay as well", pays((), ["Нощен труд"], **{WHOLE: ["Нощен труд"]}),
                 True),
                ("one that owes nothing", pays(["Нощен труд"], **{OVER: ["Нощен труд"]}), True),
                ("the card among them", pays(**{WHOLE: [CARD]}), True),
                ("the bonus among them", pays(**{WHOLE: [header["бонус"]]}), True)):
            sig, data = signals_for(both, mapping=mapping)
            check((P.MAPPING_PAYMENT_CONFLICT in sig) == wanted
                  and bool(P.blocked(data)) == bool(P.payment_problems(data)) == wanted,
                  f"{label}: {'stops the file' if wanted else 'is fine'}, got {sorted(sig)}")
            if wanted:
                check("Описът си противоречи за плащанията" in P.report(data)[0],
                      f"{label}: the report says so")
        check("мястото му е в `in_gross` или `beside_gross`" in P.report(
            signals_for(both, mapping=pays([CARD]))[1])[0], "and where the card belongs")
        check(f"Придобивка, която дружеството осигурява, е и в `{WHOLE}` или `{OVER}`" in
              P.report(signals_for(both, mapping=pays(beside_gross=["Нощен труд"]))[1])[0],
              "and where an insured benefit that is neither belongs")
        check("се вижда от редовете (F10)" in P.report(
            signals_for(both, mapping=pays(**{WHOLE: [CARD]}))[1])[0],
            "and that the card is not asked about")
        # Each of them once, in its own list and in the one of its place.
        gifts = ("Застраховка „Живот“", "Доброволен пенсионен фонд", "Карта за транспорт")
        given = os.path.join(tmp, "given.xlsx")
        wb = G.clean()
        for h in gifts:
            wb.active.cell(G.HEADER_ROW, wb.active.max_column + 1, h)
        G.save(wb, given)
        sig, data = signals_for(given, mapping=P.Mapping({"payments": {
            "base_salary": "accrued", W: [], IN: [gifts[1]], BESIDE: [gifts[0]],
            WHOLE: [gifts[0], gifts[2]], OVER: [gifts[1]]}}))
        text = P.report(data)[0]
        check(sig == set() and P.listed_payments(data["sheets"][0]) == {
            W: [], O: [], PENSION: [], IN: [gifts[1]], BESIDE: [gifts[0]],
            WHOLE: [gifts[0], gifts[2]], OVER: [gifts[1]]},
            f"the insured benefits and where they stand, got {sorted(sig)}, "
            f"{P.listed_payments(data['sheets'][0])}")
        check(f"{insured}с цялата сума „{gifts[0]}“, „{gifts[2]}“; само над необлагаемия праг "
              f"„{gifts[1]}“. Твърди го" in text, "the report says which and how")
        # Not blocking: the name only resembles something that the list contradicts. The rows
        # with an amount there are left to a person, see audit_test.py.
        guessed = os.path.join(tmp, "guessed.xlsx")
        wb = G.clean()
        ws = wb.active
        names = ("Бонуси 2027", "Болнични от работодателя", "Обезщетение чл. 222, ал. 1",
                 "Обезщетение чл. 222", "Безплатна храна - нощен труд",
                 "Помощ за болнично лечение", "Лечение (болнично)")
        for h in names:
            ws.cell(G.HEADER_ROW, ws.max_column + 1, h)
        G.save(wb, guessed)
        sig, data = signals_for(guessed, mapping=P.Mapping({"payments": {
            "base_salary": "contract", W: list(names), **none}}))
        text, _ = P.report(data)
        check(sig == {P.MAPPING_PAYMENT_DOUBTFUL} and not P.blocked(data)
              and [m["header"] for m in data["sheets"][0]["doubtful"]] == list(names[:3]),
              f"a name against its list is asked about, got {sorted(sig)}, "
              f"{data['sheets'][0]['doubtful']}")
        for line in ("ДЗПО — мястото му е в `pension_only`",
                     "„Бонуси 2027“ е в `without_contributions`, а прилича на „бонус“",
                     "остават за ръчна проверка", "„Обезщетение чл. 222“: по коя алинея е?"):
            check(line in text, f"the report asks: {line}")
        # In its own list the same payment raises nothing, and the report says what it is.
        sig, data = signals_for(guessed, mapping=P.Mapping({"payments": {
            "base_salary": "contract", W: list(names[3:]), O: list(names[:2]),
            PENSION: [names[2]], **none}}))
        text, _ = P.report(data)
        check(sig == set() and [m["header"] for m in data["sheets"][0]["payments"][PENSION]]
              == [names[2]] and f"само с вноски за „Пенсии“ и ДЗПО според описа: „{names[2]}“. "
              "Така е за обезщетението по чл. 222, ал. 1 КТ" in text,
              f"чл. 222, ал. 1 in `pension_only`, got {sorted(sig)}")
        # A benefit that the company calls insured, and the name says something else of it.
        sig, data = signals_for(guessed, mapping=P.Mapping({"payments": {
            "base_salary": "contract", W: [], WHOLE: list(names[:4]), OVER: list(names[4:])}}))
        check(sig == {P.MAPPING_PAYMENT_DOUBTFUL} and [
            (m["header"], m["list"]) for m in data["sheets"][0]["doubtful"]] == [
                (h, WHOLE) for h in (names[0], names[2], names[3])],
              f"the same of an insured benefit, got {data['sheets'][0]['doubtful']}")
        # The only column that may be the bonus, and the only one for чл. 224 pay: listed, they
        # are payments and still those two concepts, which other checks ask for by name.
        only = os.path.join(tmp, "only.xlsx")
        wb = G.clean()
        ws = wb.active
        names = {"бонус": "Годишен бонус", P.COMPENSATION_224: "Обезщетение по чл. 224 за неизползвани дни"}
        for h in names.values():
            ws.cell(G.HEADER_ROW, ws.max_column + 1, h)
        G.save(wb, only)
        for where in (W, IN, BESIDE):
            sig, data = signals_for(only, mapping=P.Mapping({"payments": dict({
                "base_salary": "contract", W: [], **none}, **{
                    where: [names[P.COMPENSATION_224]], O: [names["бонус"]]})}))
            sheet = data["sheets"][0]
            check(sig == set() and {c: sheet["known"].get(c, {}).get("header") for c in names}
                  == names and sheet["payments"] == {W: [], O: [], PENSION: []},
                  f"a listed column stays the concept its name says, got {sorted(sig)}, "
                  f"{sheet['payments']}")
        # `payments` is read whole or not at all.
        whole = {"base_salary": "contract", W: [], **none}
        for label, raw, said in (
                ("a misspelt list", {**whole, "without": ["Х"]}, "непознат ключ `without`"),
                ("no pair of lists", ["Нощен труд"], "се очакват ключове"),
                ("nothing about „Основна“", {**whole, "base_salary": None},
                 "`base_salary` трябва да е contract"),
                ("another word for it", {**whole, "base_salary": "месечна"}, "или accrued"),
                ("no answer on what owes nothing", {**whole, W: None}, f"липсва `{W}`"),
                ("none on what is insured whole", {**whole, WHOLE: None},
                 f"липсва `{WHOLE}` — придобивките, които дружеството осигурява с цялата сума"),
                ("none on what is over the threshold", {**whole, OVER: None},
                 f"липсва `{OVER}` — придобивките, които дружеството осигурява само над"),
                ("„no“ for a list", {**whole, W: False}, "не е списък"),
                ("0 for a list", {**whole, WHOLE: 0}, "не е списък"),
                ("a dash with nothing after it", {**whole, W: [None]}, "не е списък"),
                ("a list in the list", {**whole, OVER: [["Х"]]}, "не е списък"),
                ("a pair in the list", {**whole, W: [{"Х": 1}]}, "не е списък")):
            sig, data = signals_for(both, mapping=P.Mapping({"payments": raw}))
            text, _ = P.report(data)
            check(P.MAPPING_PAYMENTS_UNREADABLE in sig and P.blocked(data) and said in text
                  and P.payment_problems(data) and all(f"`{k}`" in text for k in P.PAYMENT_KEYS),
                  f"{label}: `payments` stops the file and says why, got {sorted(sig)}")
            check(isinstance(raw, list) or len(P.Mapping({"payments": raw}).payment_errors) == 1,
                  f"{label}: one mistake is said once")
        for raw in (None, {}, {"base_salary": None, W: None, O: None, WHOLE: None, OVER: None}):
            m = P.Mapping({"payments": raw})
            check((m.payments, m.insured, m.base_salary, m.payment_errors, m.payment_conflicts)
                  == ({}, {}, None, [], []), f"{raw} answers nothing and stops nothing")
        places = whole
        for more, wanted in (({}, False), ({IN: []}, False), ({BESIDE: []}, False),
                             ({IN: [], BESIDE: None}, False), ({IN: [], BESIDE: []}, True),
                             ({IN: [CARD], BESIDE: []}, True)):
            check(P.Mapping({"payments": {**places, **more}}).places_answered() is wanted,
                  f"{more}: both places are {'' if wanted else 'not '}answered")
        check(P.Mapping({}).places_answered() is False, "and no answer is none")
        sig, data = signals_for(both, mapping=pays(["Обезщ. чл. 220"]))
        check(P.MAPPING_PAYMENT_ABSENT in sig and not P.blocked(data)
              and "„Обезщ. чл. 220“" in P.report(data)[0],
              "a listed payment that is not in the file is named, and does not stop it")
        sig, data = signals_for(both, mapping=pays(
            beside_gross=["Живот"], **{WHOLE: ["Живот"]}, ignore=["Нощен труд",
                                                                 "Обезщетение чл. 220"]))
        check(sig == {P.MAPPING_PAYMENT_ABSENT} and not P.blocked(data)
              and P.report(data)[0].count("„Живот“") == 1,
              f"nor does an insured benefit, named once, got {sorted(sig)}")
        example = P.Mapping.load(os.path.join(
            os.path.dirname(P.__file__), "mapping.example.yaml"))
        check((example.unknown_concepts, example.payment_errors, example.payments,
               example.insured, example.base_salary) == ([], [], {}, {}, None),
              "the template is without a mistake, and answers nothing for the company")

        # ------------------------------------------------------------ phase 3: extract
        out = os.path.join(tmp, "extract.json")
        sig, data = signals_for(good)
        doc = P.extract(data, out)
        check(os.path.exists(out), "the extract is written where asked")
        sheet = doc["sheets"][0]
        check(len(sheet["rows"]) == len(G.ROWS),
              f"every data row is extracted, got {len(sheet['rows'])}")
        check(all(r["row"] != sheet["totals_row"] for r in sheet["rows"]),
              "the totals row is not extracted as a person")
        first = sheet["rows"][0]["cells"]
        check("основна" in first
              and first["основна"]["ref"].endswith(str(sheet["rows"][0]["row"])),
              "each value carries the cell reference it came from")
        # „бруто" is the computed column: it arrives only because the fixture stores the
        # cached results, which is exactly what S10 withholds.
        check("бруто" in first and first["бруто"]["value"] == G.ROWS[0][G.HEADERS.index("БРУТО")],
              "a formula column is extracted from its cached result")
        check(doc["uncached_cells"] == 0,
              "the extract reports how many formulas had no stored result")
        raw = json.dumps(doc, ensure_ascii=False)
        check("име" not in sheet["columns"] and "Лице 1" not in raw,
              "no name is written to the extract, by column or by value")
        check(doc["kid"] == "62" and doc["tzpb"] == "0.4",
              "the extract carries the inputs the workbook does not")

        # ---------------------------------------------------------- it never writes
        before = os.path.getmtime(good), os.path.getsize(good)
        P.analyse(good)
        P.extract(data, os.path.join(tmp, "again.json"))
        check((os.path.getmtime(good), os.path.getsize(good)) == before,
              "neither scanning nor extracting touches the workbook")

        # ----------------------------------------------------- boundaries from stavki
        bounds = P.regime_boundaries()
        check(len(bounds) >= 2,
              f"period boundaries are read from stavki.md, got {len(bounds)}")
        check(any((a.month, a.day) != (1, 1) for a, _ in bounds),
              "at least one mid-year boundary is known, so K8 can be warned")

        print("=" * 78)
        if FAILURES:
            print(f"FAILED: {len(FAILURES)} check(s)")
            return 1
        print("OK: clean is silent, every planted shape defect is found exactly once, "
              "nothing is written")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
