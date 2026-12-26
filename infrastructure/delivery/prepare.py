"""Подготовка локальных компонентов без системной установки и pip."""
import hashlib
import json
from pathlib import Path
import urllib.request
import zipfile

AREA = Path(__file__).resolve().parent
ROOT = AREA.parents[1]


def download(url, target, digest):
    if not target.exists():
        temporary = target.with_suffix(target.suffix + ".download")
        with urllib.request.urlopen(url, timeout=60) as response, temporary.open("wb") as stream:
            while block := response.read(1024 * 1024):
                stream.write(block)
        temporary.replace(target)
    if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
        raise RuntimeError(f"Не совпала контрольная сумма: {target.name}")


def unpack(archive, destination):
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as source:
        for item in source.infolist():
            path = (destination / item.filename).resolve()
            if not path.is_relative_to(destination.resolve()):
                raise RuntimeError("Архив содержит путь вне каталога назначения.")
        source.extractall(destination)


def prepare():
    cache = AREA / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    sources = json.loads((AREA / "sources.json").read_text(encoding="utf-8"))
    python = sources["python"]
    archive = cache / python["url"].rsplit("/", 1)[-1]
    download(python["url"], archive, python["sha256"])
    unpack(archive, AREA / "runtime/python")
    (AREA / "runtime/python/python314._pth").write_text(
        "python314.zip\n.\n../../vendor\n../../../../\n", encoding="ascii")
    for line in (ROOT / "requirements.lock").read_text(encoding="ascii").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        requirement, expected = line.split(" --hash=sha256:")
        name, version = requirement.split("==")
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as response:
            metadata = json.load(response)
        matches = [item for item in metadata["urls"]
                   if item["filename"].endswith("py3-none-any.whl") and item["digests"]["sha256"] == expected]
        if len(matches) != 1:
            raise RuntimeError(f"Не найден зафиксированный wheel: {name}")
        wheel = matches[0]
        archive = cache / wheel["filename"]
        download(wheel["url"], archive, expected)
        unpack(archive, AREA / "vendor")
    print("Компоненты подготовлены. Системные установки не изменены.")


if __name__ == "__main__":
    prepare()
