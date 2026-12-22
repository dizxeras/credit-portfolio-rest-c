#!/usr/bin/env python3
"""Проверка 39 случаев модуля «Система оценки кредитного портфеля банка».

Запуск при работающем сервере:
    python tests/module_tests.py
"""
import json
import math
import sys
import urllib.error
import urllib.request

BASE = "http://localhost:8080"
API = BASE + "/api/v1.1"
CALC = "/works/calc-individual"

results = []


def req(method, path, token=None, body=None):
    url = path if path.startswith("http") else API + path
    data = None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        data = body.encode("utf-8") if isinstance(body, str) else json.dumps(body).encode("utf-8")
    r = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw


def login(user, password):
    c, d = req("POST", "/auth/login", body={"username": user, "password": password})
    return d.get("token", "") if c == 200 else ""


def check(tc_id, name, ok, detail=""):
    results.append((tc_id, name, ok, detail))
    print(f"{tc_id:02d} [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if not ok and detail else ""))


def base_body(**overrides):
    d = {"total_exposure": 1000000.0, "avg_pd": 2.0, "avg_lgd": 45.0,
         "largest_loan": 150000.0, "capital": 60000.0, "stress_multiplier": 3.0}
    d.update(overrides)
    return d


def expected(body):
    ead, pd, lgd = body["total_exposure"], body["avg_pd"], body["avg_lgd"]
    el = ead * (pd / 100.0) * (lgd / 100.0)
    conc = body["largest_loan"] * 100.0 / ead
    stress = el * body["stress_multiplier"]
    adequacy = body["capital"] / stress * 100.0
    return {
        "expected_loss": el,
        "loss_rate_pct": el / ead * 100.0,
        "concentration_pct": conc,
        "concentration_level": "high" if conc >= 25 else ("medium" if conc >= 10 else "low"),
        "stress_loss": stress,
        "capital_adequacy_pct": adequacy,
        "capital_status": "sufficient" if adequacy >= 100 else "insufficient",
    }


def check_valid(tc_id, name, body, token):
    c, d = req("POST", CALC, token, body)
    exp = expected(body)
    ok = c == 200 and isinstance(d, dict)
    if ok:
        for k, v in exp.items():
            if isinstance(v, float):
                if not math.isclose(float(d.get(k, -1)), v, rel_tol=1e-4, abs_tol=1e-4):
                    ok = False
                    break
            elif d.get(k) != v:
                ok = False
                break
    check(tc_id, name, ok, f"code={c}, got={d}, expected={exp}")


def main():
    user = login("user1", "user1")
    admin = login("admin1", "admin1")
    owner = login("owner1", "owner1")
    if not (user and admin and owner):
        print("Не удалось войти под стартовыми пользователями; проверьте сервер и БД")
        sys.exit(1)

    # --- Таблица 8: корректные данные (М01–М09) ---
    valid_cases = [
        ("M01", "Контрольный пример", base_body()),
        ("M02", "Граница достаточности: ровно 100 %",
         base_body(total_exposure=500000, avg_pd=5, avg_lgd=60,
                   largest_loan=200000, capital=30000, stress_multiplier=2)),
        ("M03", "Капитал меньше стрессовых потерь",
         base_body(total_exposure=500000, avg_pd=5, avg_lgd=60,
                   largest_loan=200000, capital=20000, stress_multiplier=2)),
        ("M04", "Низкая концентрация (5 %)",
         base_body(largest_loan=50000)),
        ("M05", "Граница концентрации 10 %",
         base_body(largest_loan=100000)),
        ("M06", "Граница концентрации 25 %",
         base_body(largest_loan=250000)),
        ("M07", "Минимальные допустимые значения",
         base_body(total_exposure=1000, avg_pd=0.01, avg_lgd=1,
                   largest_loan=0.001, capital=0, stress_multiplier=1)),
        ("M08", "Максимальные допустимые значения",
         base_body(total_exposure=1e12, avg_pd=100, avg_lgd=100,
                   largest_loan=1e12, capital=1e15, stress_multiplier=10)),
        ("M09", "Дробные проценты и множитель",
         base_body(total_exposure=2500000, avg_pd=1.25, avg_lgd=40,
                   largest_loan=300000, capital=100000, stress_multiplier=2.5)),
    ]
    for i, (tc_id, name, body) in enumerate(valid_cases, 1):
        check_valid(i, f"{tc_id}: {name}", body, user)

    # --- Таблица 9: некорректные данные (Н01–Н20) ---
    E_TOTAL = "total_exposure must be in [1000.0, 1e12]"
    E_PD = "avg_pd must be in [0.01, 100.0] (percent)"
    E_LGD = "avg_lgd must be in [1.0, 100.0] (percent)"
    E_LOAN = "largest_loan must be > 0 and <= total_exposure"
    E_CAP = "capital must be in [0.0, 1e15]"
    E_MULT = "stress_multiplier must be in [1.0, 10.0]"
    E_REQ = " is required and must be a number"

    invalid_cases = [
        ("N01", "total_exposure = 999.99", base_body(total_exposure=999.99), E_TOTAL),
        ("N02", "total_exposure = 1e12 + 1", base_body(total_exposure=1e12 + 1), E_TOTAL),
        ("N03", "avg_pd = 0", base_body(avg_pd=0), E_PD),
        ("N04", "avg_pd = 100.01", base_body(avg_pd=100.01), E_PD),
        ("N05", "avg_lgd = 0.99", base_body(avg_lgd=0.99), E_LGD),
        ("N06", "avg_lgd = 100.01", base_body(avg_lgd=100.01), E_LGD),
        ("N07", "largest_loan = 0", base_body(largest_loan=0), E_LOAN),
        ("N08", "largest_loan > total_exposure",
         base_body(largest_loan=1000001), E_LOAN),
        ("N09", "capital = -1", base_body(capital=-1), E_CAP),
        ("N10", "stress_multiplier = 0.99", base_body(stress_multiplier=0.99), E_MULT),
        ("N11", "stress_multiplier = 10.01", base_body(stress_multiplier=10.01), E_MULT),
        ("N12", "Нет поля capital",
         {k: v for k, v in base_body().items() if k != "capital"}, "capital" + E_REQ),
        ("N13", "Пустой объект {}", {}, "total_exposure" + E_REQ),
        ("N14", "Пустое тело", "", "total_exposure" + E_REQ),
        ("N15", 'avg_pd - текст "abc"',
         '{"total_exposure":1000000,"avg_pd":"abc","avg_lgd":45,'
         '"largest_loan":150000,"capital":60000,"stress_multiplier":3}',
         "avg_pd" + E_REQ),
        ("N16", 'Число в кавычках "1000000"',
         '{"total_exposure":"1000000","avg_pd":2,"avg_lgd":45,'
         '"largest_loan":150000,"capital":60000,"stress_multiplier":3}',
         "total_exposure" + E_REQ),
        ("N17", "Значение null",
         '{"total_exposure":1000000,"avg_pd":2,"avg_lgd":45,'
         '"largest_loan":150000,"capital":null,"stress_multiplier":3}',
         "capital" + E_REQ),
        ("N18", "Значение 12abc",
         '{"total_exposure":1000000,"avg_pd":12abc,"avg_lgd":45,'
         '"largest_loan":150000,"capital":60000,"stress_multiplier":3}',
         "avg_pd" + E_REQ),
        ("N19", "Переполнение 1e999",
         '{"total_exposure":1e999,"avg_pd":2,"avg_lgd":45,'
         '"largest_loan":150000,"capital":60000,"stress_multiplier":3}',
         "total_exposure" + E_REQ),
        ("N20", "Не JSON: hello", "hello", "total_exposure" + E_REQ),
    ]
    for i, (tc_id, name, body, err) in enumerate(invalid_cases, 10):
        c, d = req("POST", CALC, user, body)
        ok = c == 400 and isinstance(d, dict) and d.get("error") == err
        check(i, f"{tc_id}: {name}", ok, f"code={c}, got={d}")

    # --- Таблица 10: проверка доступа (Т01–Т08) ---
    auth_cases = [
        ("T01", "calc-individual без токена", None, "", 401, None),
        ("T02", "calc-individual с неверным токеном", "BAD_TOKEN", "", 401, None),
        ("T03", "calc-individual после logout", "LOGGED_OUT", "", 401, None),
        ("T04", "history-individual без токена", None, "/works/history-individual", 401, None),
        ("T05", "run-tests-individual без токена", None, "/admin/run-tests-individual", 401, None),
        ("T06", "run-tests-individual, роль user", user, "/admin/run-tests-individual", 403, None),
        ("T07", "run-tests-individual, роль admin", admin, "/admin/run-tests-individual", 200, 20),
        ("T08", "run-tests-individual, роль owner", owner, "/admin/run-tests-individual", 200, 20),
    ]
    # Подготовим токен, который будет отозванlogout-ом
    tmp_token = login("user1", "user1")
    req("POST", "/auth/logout", tmp_token)
    for i, (tc_id, name, token, path, want_code, want_passed) in enumerate(auth_cases, 30):
        tok = tmp_token if token == "LOGGED_OUT" else ("BAD_TOKEN" if token == "BAD_TOKEN" else token)
        is_calc = tc_id in ("T01", "T02", "T03")
        c, d = req("POST" if is_calc else "GET",
                   CALC if is_calc else path,
                   tok, base_body() if is_calc else None)
        ok = c == want_code and (want_passed is None or d.get("passed") == want_passed)
        check(i, f"{tc_id}: {name}", ok, f"code={c}, got={d}")

    # --- Дополнительные проверки (до 39) ---
    req("POST", CALC, user, base_body())
    c, _ = req("POST", "/works/calc", user, [1, 2, 3])
    c, d = req("GET", "/works/history-individual", user)
    ok = (c == 200 and isinstance(d, list) and
          any("capital_status" in x.get("result", {}) for x in d) and
          all(not any(k in x.get("result", {}) for k in ("mean", "median", "mode", "variance"))
              for x in d))
    check(38, "История варианта не содержит записи демо-модуля", ok, f"code={c}")

    c, d = req("GET", "/admin/run-tests-individual", admin)
    ok = (c == 200 and d.get("total_tests") == 20 and d.get("passed") == 20 and
          all(x["status"] == "PASSED" for x in d.get("test_cases", [])))
    check(39, "Встроенные автотесты модуля 20/20", ok, f"code={c}, data={d}")

    failed = [r for r in results if not r[2]]
    print(f"\nИтого: {len(results) - len(failed)}/{len(results)} проверок пройдено")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
