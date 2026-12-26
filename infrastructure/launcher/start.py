"""Управление единственным локальным экземпляром Windows."""
import json
import msvcrt
import os
from pathlib import Path
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
import webbrowser
from infrastructure.launcher.windows_job import ServerJob

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("SEMINAR_DATA_DIR", ROOT / "data")).resolve()


def ready(state):
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{state["port"]}/health/', timeout=1) as response:
            result = json.load(response)
        return result.get("ready") is True and secrets.compare_digest(result.get("nonce", ""), state["nonce"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def main():
    import django
    import waitress
    import whitenoise
    if sys.maxsize <= 2**32 or sqlite3.sqlite_version_info < (3, 31):
        raise RuntimeError("Требуется Python x64 и SQLite не ниже 3.31.")
    if not (ROOT / "static/staticfiles.json").is_file():
        raise RuntimeError("Отсутствует собранная статика. Нужен полный комплект.")
    DATA.mkdir(parents=True, exist_ok=True)
    state_file = DATA / "instance.json"
    with (DATA / "instance.lock").open("a+b") as lock:
        lock.seek(0)
        if os.fstat(lock.fileno()).st_size == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            for _ in range(60):
                try:
                    state = json.loads(state_file.read_text(encoding="utf-8"))
                    if state.get("root") == str(ROOT) and ready(state):
                        if "--no-browser" not in sys.argv:
                            webbrowser.open(f'http://127.0.0.1:{state["port"]}/')
                        return
                except (OSError, ValueError):
                    pass
                time.sleep(1)
            raise RuntimeError("Другой экземпляр запускается или не отвечает. База не изменена.")
        child = None
        job = None
        try:
            secret_file = DATA / "secret.key"
            if not secret_file.exists():
                with secret_file.open("x", encoding="ascii") as stream:
                    stream.write(secrets.token_urlsafe(64))
            os.environ["SEMINAR_DATA_DIR"] = str(DATA)
            # Автономный сервер использует постоянные данные комплекта, а не среду тестов.
            os.environ.pop("SEMINAR_SECRET_KEY", None)
            os.environ.pop("SEMINAR_DB", None)
            os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
            db = DATA / "seminar.sqlite3"
            if db.exists():
                with sqlite3.connect(f'{db.as_uri()}?mode=ro', uri=True) as connection:
                    if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise RuntimeError("Проверка существующей базы не пройдена. База сохранена.")
            django.setup()
            from django.core.management import call_command
            from modules.catalog.services import ensure_initial_rooms
            from modules.identity.services import ensure_initial_admin
            call_command("migrate", interactive=False, verbosity=0)
            ensure_initial_rooms()
            ensure_initial_admin()
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            nonce = secrets.token_urlsafe(32)
            env = dict(os.environ, SEMINAR_PORT=str(port), SEMINAR_NONCE=nonce)
            with (DATA / "server.log").open("ab") as log:
                job = ServerJob()
                child = subprocess.Popen([sys.executable, "-B", "-m", "infrastructure.launcher.server"],
                                         cwd=ROOT, env=env, stdout=log, stderr=log,
                                         creationflags=subprocess.CREATE_NO_WINDOW)
                job.assign(child)
                state = {"port": port, "pid": child.pid, "root": str(ROOT), "nonce": nonce}
                pending = state_file.with_suffix(".pending")
                pending.write_text(json.dumps(state), encoding="utf-8")
                pending.replace(state_file)
                deadline = time.monotonic() + 60
                while not ready(state):
                    if child.poll() is not None:
                        raise RuntimeError("Сервер завершился до готовности. Проверьте server.log.")
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Сервер не подтвердил готовность за 60 секунд.")
                    time.sleep(0.25)
                print(f"Сайт готов: http://127.0.0.1:{port}/\nДля остановки нажмите Ctrl+C.", flush=True)
                if "--no-browser" not in sys.argv:
                    webbrowser.open(f"http://127.0.0.1:{port}/")
                # Ограниченное ожидание позволяет Windows обработать Ctrl+C/Ctrl+Break.
                while child.poll() is None:
                    time.sleep(0.25)
                if child.returncode:
                    raise RuntimeError("Сервер остановился с ошибкой. Проверьте server.log.")
        finally:
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
            if job is not None:
                job.close()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


if __name__ == "__main__":
    def stop(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGBREAK, stop)
    try:
        main()
    except KeyboardInterrupt:
        print("Приложение остановлено. Данные сохранены.")
    except Exception as exc:
        print(f"Ошибка запуска: {exc}", file=sys.stderr)
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            with (DATA / "launcher.log").open("a", encoding="utf-8") as log:
                # Текст исключения может содержать значения формы; сохраняется только тип.
                log.write(f"Ошибка запуска: {type(exc).__name__}\n")
        except OSError:
            pass
        sys.exit(1)
