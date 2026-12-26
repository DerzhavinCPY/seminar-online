"""Сборка отдельного автономного комплекта из канонических исходников."""
import hashlib
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[2]
AREA = Path(__file__).resolve().parent


def write_manifest(output):
    def describe(path):
        return {"path": path.relative_to(output).as_posix(), "size": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    paths = sorted(p for p in output.rglob("*") if p.is_file() and p != output / "files.json")
    with ThreadPoolExecutor(max_workers=8) as pool:
        manifest = list(pool.map(describe, paths))
    (output / "files.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def build(name="seminar-online"):
    if not name or Path(name).name != name or name in (".", "..") or ":" in name:
        raise ValueError("Имя сборки должно быть именем одного каталога.")
    output = AREA / "output" / name
    if not (ROOT / "docs/database/ER_Семинар_Онлайн.png").is_file():
        raise RuntimeError("Для полного комплекта требуется фактическая ER-диаграмма docs/database/ER_Семинар_Онлайн.png.")
    if output.exists():
        raise RuntimeError("Каталог результата уже существует; прежняя версия не перезаписывается.")
    output.mkdir(parents=True)
    for name in ("config", "modules", "infrastructure/launcher", "docs/architecture", "docs/database", "docs/operations", "licenses"):
        shutil.copytree(ROOT / name, output / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("manage.py", "requirements.txt", "requirements.lock", "Запуск семинара.cmd", "infrastructure/__init__.py"):
        shutil.copy2(ROOT / name, output / name)
    batch = output / "Запуск семинара.cmd"
    batch.write_bytes(batch.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    shutil.copytree(AREA / "runtime", output / "runtime")
    shutil.copytree(AREA / "vendor", output / "vendor", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (output / "runtime/python/python314._pth").write_text("python314.zip\n.\n../../vendor\n../../\n", encoding="ascii")
    env = dict(os.environ, SEMINAR_SECRET_KEY="static-build-only-not-used-for-server")
    subprocess.run([str(output / "runtime/python/python.exe"), "-B", str(output / "manage.py"),
                    "collectstatic", "--noinput", "--verbosity", "0"], cwd=output, env=env, check=True)
    write_manifest(output)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="seminar-online")
    build(parser.parse_args().name)
