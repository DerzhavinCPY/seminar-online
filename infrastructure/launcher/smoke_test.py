"""Испытание готового комплекта с отдельными вымышленными данными."""
import argparse
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import re
import secrets
import signal
import sqlite3
import subprocess
import time
import urllib.parse
import urllib.request


def wait_state(data, processes):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            state = json.loads((data / "instance.json").read_text(encoding="utf-8"))
            with urllib.request.urlopen(f'http://127.0.0.1:{state["port"]}/health/', timeout=1) as response:
                result = json.load(response)
            if result.get("ready") and result.get("nonce") == state["nonce"]:
                return state
        except (OSError, ValueError):
            pass
        if all(process.poll() is not None for process in processes):
            raise RuntimeError("Запускаемые процессы завершились до готовности.")
        time.sleep(0.2)
    raise RuntimeError("Не подтверждена готовность за 60 секунд.")


def verify(bundle, data):
    python = bundle / "runtime/python/python.exe"
    data.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, SEMINAR_DATA_DIR=str(data), PYTHONIOENCODING="utf-8")
    processes = []
    logs = []

    def start():
        log = (data / f"launch-{len(processes)}.log").open("wb")
        logs.append(log)
        process = subprocess.Popen([str(python), "-B", "-m", "infrastructure.launcher.start", "--no-browser"],
                                   cwd=bundle, env=env, stdout=log, stderr=log,
                                   creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        processes.append(process)
        return process

    try:
        first, second = start(), start()
        state = wait_state(data, processes)
        base = f'http://127.0.0.1:{state["port"]}'
        # Один из одновременно запущенных экземпляров должен открыть существующий и завершиться.
        deadline = time.monotonic() + 10
        while all(p.poll() is None for p in (first, second)) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert sum(p.poll() is None for p in (first, second)) == 1, "Запущено больше одного владельца"
        assert any(p.returncode == 0 for p in (first, second)), "Повторный запуск завершился ошибкой"
        active = next(p for p in (first, second) if p.poll() is None)
        print("Одновременный запуск: один сервер, повторный экземпляр завершился успешно", flush=True)
        jar = http.cookiejar.CookieJar()
        client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

        def get(path):
            return client.open(base + path, timeout=5).read().decode("utf-8")

        def post(path, values):
            token = next(c.value for c in jar if c.name == "csrftoken")
            payload = urllib.parse.urlencode(dict(values, csrfmiddlewaretoken=token)).encode()
            return client.open(urllib.request.Request(base + path, data=payload,
                               headers={"Referer": base + path}), timeout=5).read().decode("utf-8")

        get("/register/")
        username = "Test" + secrets.token_hex(4)
        post("/register/", {"username": username, "password": "Example12345", "full_name": "Тестовый пользователь",
                            "phone": "+1 555 0100", "email": "test@example.invalid"})
        get("/login/")
        account = post("/login/", {"username": username, "password": "Example12345"})
        assert "Личный кабинет" in account
        assets = re.findall(r'(?:href|src)="(/static/[^\"]+)"', account)
        assert len(set(p for p in assets if "/images/" in p)) == 4
        for path in set(assets):
            with client.open(base + path, timeout=5) as response:
                assert response.status == 200 and response.read()
        print("Регистрация, вход, кабинет и все PNG/CSS/JS: OK", flush=True)
        get("/bookings/new/")
        post("/bookings/new/", {"room": "1", "seminar_date": "27.12.2026", "seminar_time": "12:00", "payment_method": "cash"})
        account = get("/account/")
        assert "27.12.2026" in account, "Заявка отсутствует в кабинете"
        review_path = re.search(r'action="(/bookings/\d+/review/)"', account)
        assert review_path is None, "Отзыв преждевременно доступен"
        user_client, user_jar = client, jar
        jar = http.cookiejar.CookieJar()
        client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        get("/login/")
        post("/login/", {"username": "Admin2026", "password": "Admin2026"})
        control = get("/control/bookings/")
        status_path = re.search(r'action="(/control/bookings/\d+/status/)"', control)
        assert status_path, "Заявка отсутствует в административном списке"
        post(status_path[1], {"status": "scheduled"})
        client, jar = user_client, user_jar
        account = get("/account/")
        review_path = re.search(r'action="(/bookings/\d+/review/)"', account)
        assert review_path, "Отзыв не открылся после изменения статуса"
        post(review_path[1], {"text": "Тестовый отзыв для проверки сохранности."})
        assert "Тестовый отзыв для проверки сохранности." in get("/account/")
        with sqlite3.connect(f'{(data / "seminar.sqlite3").as_uri()}?mode=ro', uri=True) as db:
            admin_hash = db.execute("SELECT password FROM identity_user WHERE username='Admin2026'").fetchone()[0]
        print("Административный переход и сохранение отзыва по HTTP: OK", flush=True)
        secret_before = (data / "secret.key").read_bytes()
        # Проверяем .cmd как повторный запуск уже работающего экземпляра.
        command = f'cmd.exe /d /s /c ""{bundle / "Запуск семинара.cmd"}" --no-browser"'
        result = subprocess.run(command, cwd=bundle,
                                env=env, capture_output=True, timeout=15)
        assert result.returncode == 0, result.stdout.decode("utf-8", errors="replace") + result.stderr.decode("utf-8", errors="replace")
        active.terminate()  # авария владельца: Windows Job обязан остановить именно его сервер
        active.wait(timeout=10)
        replacement = start()
        new_state = wait_state(data, [replacement])
        assert new_state["nonce"] != state["nonce"], "Устаревший nonce принят за новый экземпляр"
        base = f'http://127.0.0.1:{new_state["port"]}'
        account = get("/account/")
        assert "27.12.2026" in account and "Тестовый отзыв для проверки сохранности." in account
        assert (data / "secret.key").read_bytes() == secret_before
        with sqlite3.connect(f'{(data / "seminar.sqlite3").as_uri()}?mode=ro', uri=True) as db:
            assert db.execute("SELECT password FROM identity_user WHERE username='Admin2026'").fetchone()[0] == admin_hash
        print(".cmd, восстановление после аварии, сохранность сессии, секрета, заявки, отзыва и администратора: OK", flush=True)
        replacement.send_signal(signal.CTRL_BREAK_EVENT)
        replacement.wait(timeout=15)
        assert replacement.returncode == 0, "Штатная остановка завершилась ошибкой"
        print("Штатная остановка по Ctrl+Break: OK", flush=True)
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
        for log in logs:
            log.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("data", type=Path)
    args = parser.parse_args()
    verify(args.bundle.resolve(), args.data.resolve())
