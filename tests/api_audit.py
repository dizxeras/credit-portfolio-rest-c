#!/usr/bin/env python3
"""Проверка 35 запросов к REST-серверу по таблице 3 курсовой работы.

Запуск на чистой базе (удалите data/rest.db перед стартом сервера):
    python tests/api_audit.py
"""
import json
import sys
import urllib.error
import urllib.request

BASE = "http://localhost:8080"
API = BASE + "/api/v1.1"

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
    code, data = req("POST", "/auth/login", body={"username": user, "password": password})
    return data.get("token", "") if code == 200 else ""


def check(tc_id, name, ok, detail=""):
    results.append((tc_id, name, ok, detail))
    print(f"{tc_id:02d} [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if not ok and detail else ""))


def main():
    owner = login("owner1", "owner1")
    admin = login("admin1", "admin1")
    user = login("user1", "user1")
    if not (owner and admin and user):
        print("Не удалось войти под стартовыми пользователями; проверьте сервер и БД")
        sys.exit(1)

    # 4. Регистрация нового пользователя
    c, _ = req("POST", "/auth/register", body={"username": "tmp1", "password": "tmp1pass"})
    check(4, "POST register новый", c == 200, f"code={c}")
    tmp = login("tmp1", "tmp1pass")

    # 5, 6
    c, _ = req("POST", "/auth/register", body={"username": "tmp1", "password": "tmp1pass"})
    check(5, "POST register повтор", c == 409, f"code={c}")
    c, _ = req("POST", "/auth/register", body={"username": "short", "password": "ab"})
    check(6, "POST register короткий пароль", c == 400, f"code={c}")

    # 7
    c, _ = req("POST", "/auth/login", body={"username": "user1", "password": "wrong"})
    check(7, "POST login неверный пароль", c == 401, f"code={c}")

    # 8, 9, 10
    c, d = req("GET", "/auth/profile", user)
    check(8, "GET profile", c == 200 and d.get("username") == "user1", f"code={c}")
    c, _ = req("GET", "/auth/profile")
    check(9, "GET profile без токена", c == 401, f"code={c}")
    c, _ = req("POST", "/auth/refresh", user)
    check(10, "POST refresh", c == 200, f"code={c}")

    # 11, 12, 13
    c, _ = req("GET", "/auth/users")
    check(11, "GET users без токена", c == 401, f"code={c}")
    c, _ = req("GET", "/auth/users", user)
    check(12, "GET users (user)", c == 403, f"code={c}")
    c, d = req("GET", "/auth/users", admin)
    check(13, "GET users (admin)", c == 200 and isinstance(d, list), f"code={c}")

    # 14, 15, 16, 17, 18, 19
    c, _ = req("PUT", "/auth/users/password", tmp,
               {"username": "tmp1", "new_password": "selfpass123"})
    check(14, "PUT пароль себе (user)", c == 200, f"code={c}")
    c, _ = req("PUT", "/auth/users/password", tmp,
               {"username": "admin1", "new_password": "hack12345"})
    check(15, "PUT пароль admin1 (user)", c == 403, f"code={c}")
    c, _ = req("PUT", "/auth/users/password", admin,
               {"username": "tmp1", "new_password": "tmp12345"})
    check(16, "PUT пароль tmp1 (admin)", c == 200, f"code={c}")
    c, _ = req("PUT", "/auth/users/password", admin,
               {"username": "owner1", "new_password": "hack12345"})
    check(17, "PUT пароль owner1 (admin)", c == 403, f"code={c}")
    c, _ = req("PUT", "/auth/users/password", admin,
               {"username": "ghost", "new_password": "ghost1234"})
    check(18, "PUT пароль ghost (admin)", c == 404, f"code={c}")
    c, _ = req("PUT", "/auth/users/password", owner,
               {"username": "admin1", "new_password": "admin1234"})
    check(19, "PUT пароль admin1 (owner)", c == 200, f"code={c}")
    admin = login("admin1", "admin1234")

    # 20..24
    c, _ = req("DELETE", "/auth/users", None, {"username": "tmp1"})
    check(20, "DELETE без токена", c == 401, f"code={c}")
    c, _ = req("DELETE", "/auth/users", tmp, {"username": "tmp1"})
    check(21, "DELETE tmp1 (user)", c == 403, f"code={c}")
    c, _ = req("DELETE", "/auth/users", owner, {"username": "owner1"})
    check(22, "DELETE owner1 (owner)", c == 403, f"code={c}")
    c, _ = req("DELETE", "/auth/users", admin, {"username": "admin1"})
    check(23, "DELETE admin1 (admin)", c == 403, f"code={c}")
    c, _ = req("DELETE", "/auth/users", admin, {"username": "ghost"})
    check(24, "DELETE ghost (admin)", c == 404, f"code={c}")

    # 25..29
    c, _ = req("GET", "/admin/stats")
    check(25, "GET admin/stats без токена", c == 401, f"code={c}")
    c, _ = req("GET", "/admin/stats", user)
    check(26, "GET admin/stats (user)", c == 403, f"code={c}")
    c, d = req("GET", "/admin/stats", admin)
    ok = c == 200 and isinstance(d, list) and d and all(x.get("datetime") for x in d)
    check(27, "GET admin/stats (admin), datetime заполнен", ok, f"code={c}")
    c, d = req("GET", "/admin/run-tests", admin)
    check(28, "GET admin/run-tests (admin)",
          c == 200 and d.get("passed") == 20 and d.get("failed") == 0, f"code={c}, data={d}")
    c, _ = req("GET", "/admin/run-tests", user)
    check(29, "GET admin/run-tests (user)", c == 403, f"code={c}")

    # 30..33
    c, d = req("POST", "/works/calc", user, [15, 25, 35, 7, 7])
    check(30, "POST calc [15,25,35,7,7]", c == 200 and d.get("count") == 5, f"code={c}")
    c, _ = req("POST", "/works/calc", None, [1, 2, 3])
    check(31, "POST calc без токена", c == 401, f"code={c}")
    c, _ = req("POST", "/works/calc", user, [])
    check(32, "POST calc пустой массив", c == 400, f"code={c}")
    c, d = req("GET", "/counters")
    check(33, "counters.failed_validations > 0 после 400",
          c == 200 and d.get("failed_validations", 0) > 0, f"code={c}, data={d}")

    # 34, 35
    body = {"total_exposure": 1000000, "avg_pd": 2, "avg_lgd": 45,
            "largest_loan": 150000, "capital": 60000, "stress_multiplier": 3}
    c, d = req("POST", "/works/calc-individual", user, body)
    check(34, "POST calc-individual", c == 200 and d.get("expected_loss") == 9000,
          f"code={c}, data={d}")
    c, d = req("GET", "/works/history-individual", user)
    ok = (c == 200 and isinstance(d, list) and len(d) >= 1 and
          all("capital_status" in x.get("result", {}) for x in d))
    check(35, "history-individual только записи варианта", ok, f"code={c}, data={d}")

    # 1..3 (гостевые)
    c, d = req("GET", BASE + "/health")
    check(1, "GET /health", c == 200 and d.get("status") == "ok", f"code={c}")
    c, d = req("GET", "/counters")
    check(2, "GET /counters (гость)", c == 200 and "total_accounts" in d, f"code={c}")
    c, d = req("GET", "/history?limit=10")
    check(3, "GET /history (гость)", c == 200 and isinstance(d, list), f"code={c}")

    failed = [r for r in results if not r[2]]
    print(f"\nИтого: {len(results) - len(failed)}/{len(results)} проверок пройдено")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
