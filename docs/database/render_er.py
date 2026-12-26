"""Рендер ER-диаграммы из метаданных SQLite без чтения записей.

Запуск: python -B docs/database/render_er.py --database <путь к SQLite>
Требуется установленный Pillow. База открывается исключительно через mode=ro.
Результат записывается рядом с этим исходником; схема и данные не изменяются.
"""

import argparse
import math
import sqlite3
import struct
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


EXPECTED = {
    "identity_user", "catalog_roomoption", "bookings_booking", "reviews_review",
    "identity_user_groups", "identity_user_user_permissions",
    "auth_group", "auth_permission", "auth_group_permissions",
    "django_content_type", "django_session", "django_migrations", "sqlite_sequence",
}
MAIN = {"identity_user", "catalog_roomoption", "bookings_booking", "reviews_review"}
SIZE = (3440, 3100)
INK = "#172b42"
MUTED = "#465b70"
LINE = "#557389"
BLUE = "#194f77"
TEAL = "#136b70"


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def read_schema(database):
    database = database.resolve(strict=True)
    with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        schema = {}
        for name, sql in db.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall():
            columns = db.execute("PRAGMA table_info(" + quote(name) + ")").fetchall()
            foreign = db.execute("PRAGMA foreign_key_list(" + quote(name) + ")").fetchall()
            unique = []
            for idx in db.execute("PRAGMA index_list(" + quote(name) + ")").fetchall():
                if idx[2] and idx[3] != "pk":
                    unique.append(tuple(row[2] for row in db.execute(
                        "PRAGMA index_info(" + quote(idx[1]) + ")"
                    )))
            schema[name] = dict(columns=columns, foreign=foreign, unique=unique, sql=sql)
        if set(schema) != EXPECTED:
            raise ValueError("Состав таблиц изменился; требуется пересмотр расположения диаграммы.")
        for name, table in schema.items():
            for fk in table["foreign"]:
                if fk[2] not in schema:
                    raise ValueError("Неизвестная целевая таблица: " + fk[2])
                if fk[4] not in {c[1] for c in schema[fk[2]]["columns"]}:
                    raise ValueError("Неизвестный целевой столбец: " + fk[4])
        if sum(len(t["foreign"]) for t in schema.values()) != 11:
            raise ValueError("Количество внешних ключей изменилось.")
        links = {
            "bookings_booking": {"user_id": "identity_user", "room_id": "catalog_roomoption"},
            "reviews_review": {"author_id": "identity_user", "booking_id": "bookings_booking"},
        }
        for name, targets in links.items():
            if {fk[3]: fk[2] for fk in schema[name]["foreign"]} != targets:
                raise ValueError("Изменились основные связи: " + name)
            if any(not c[3] for c in schema[name]["columns"] if c[1] in targets):
                raise ValueError("Изменилась обязательность основной связи: " + name)
        if schema["reviews_review"]["unique"]:
            raise ValueError("Добавлена уникальность отзывов; требуется обновить подписи.")
        return schema


def get_font(size, mono=False, bold=False):
    names = (["consolab.ttf" if bold else "consola.ttf", "DejaVuSansMono.ttf"] if mono
             else ["arialbd.ttf" if bold else "arial.ttf", "DejaVuSans.ttf"])
    for folder in (Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")):
        for name in names:
            try:
                return ImageFont.truetype(str(folder / name), size)
            except OSError:
                pass
    raise RuntimeError("Не найден шрифт с поддержкой кириллицы.")


def render(schema, destination):
    image = Image.new("RGB", SIZE, "#f5f8fb")
    draw = ImageDraw.Draw(image)
    fonts = {
        "title": get_font(62, bold=True), "section": get_font(37, bold=True),
        "head": get_font(31, mono=True, bold=True), "body": get_font(28, mono=True),
        "note": get_font(28), "small": get_font(26), "smallmono": get_font(26, mono=True),
    }

    def text(x, y, value, font="note", fill=INK):
        if draw.textbbox((x, y), value, font=fonts[font])[2] > SIZE[0] - 45:
            raise ValueError("Текст выходит за пределы изображения: " + value)
        draw.text((x, y), value, font=fonts[font], fill=fill)

    def badge(x, y, value):
        box = draw.textbbox((0, 0), value, font=fonts["small"])
        draw.rounded_rectangle((x - 9, y - 5, x + box[2] + 9, y + 34), radius=7, fill="#f5f8fb")
        text(x, y, value, "small", BLUE)

    def connector(points, labels):
        draw.line(points, fill=BLUE, width=4, joint="curve")
        x, y = points[-1]
        px, py = points[-2]
        angle = math.atan2(y - py, x - px)
        arrow = [(x, y)] + [
            (x - 15 * math.cos(angle + a), y - 15 * math.sin(angle + a))
            for a in (-0.5, 0.5)
        ]
        draw.polygon(arrow, fill=BLUE)
        for lx, ly, label in labels:
            badge(lx, ly, label)

    def card(name, x, y, width, notes=(), subtitle=None):
        table = schema[name]
        small = name not in MAIN
        row_height = 40
        header = 92 if subtitle else 74
        auto_notes = []
        if small:
            for fk in table["foreign"]:
                auto_notes.append(f"{fk[3]} → {fk[2]}.{fk[4]}")
        for cols in table["unique"]:
            if len(cols) > 1:
                auto_notes.append("UQ(" + ", ".join(cols) + ")")
        bottom_notes = list(notes) + auto_notes
        height = header + len(table["columns"]) * row_height + 24 + len(bottom_notes) * 35
        draw.rounded_rectangle((x, y, x + width, y + height), radius=16,
                               fill="white", outline="#c6d5e0", width=2)
        draw.rounded_rectangle((x, y, x + width, y + header), radius=16,
                               fill=TEAL if small else BLUE)
        draw.rectangle((x, y + header - 16, x + width, y + header), fill=TEAL if small else BLUE)
        text(x + 24, y + 15, name, "head", "white")
        if subtitle:
            text(x + 24, y + 54, subtitle, "small", "#e4f0f8")
        singles = {u[0] for u in table["unique"] if len(u) == 1}
        foreign = {f[3] for f in table["foreign"]}
        for i, c in enumerate(table["columns"]):
            cy = y + header + i * row_height
            if i % 2 == 0:
                draw.rectangle((x + 2, cy, x + width - 2, cy + row_height), fill="#f0f5f9")
            flags = []
            if c[5]:
                flags.append("PK")
            if c[1] in foreign:
                flags.append("FK")
            if c[1] in singles:
                flags.append("UQ")
            flags.append("NN" if c[3] or c[5] else "NULL")
            name_width = width - 380
            if draw.textlength(c[1], font=fonts["body"]) > name_width:
                raise ValueError("Имя поля не помещается: " + c[1])
            text(x + 24, cy + 6, c[1], "body")
            text(x + width - 348, cy + 7, (c[2] or "—").upper(), "smallmono", MUTED)
            text(x + width - 152, cy + 7, " ".join(flags), "smallmono", BLUE)
        ny = y + header + len(table["columns"]) * row_height + 10
        for note in bottom_notes:
            if draw.textlength(note, font=fonts["small"]) > width - 48:
                raise ValueError("Примечание не помещается: " + note)
            text(x + 24, ny, note, "small", MUTED)
            ny += 35
        return (x, y, x + width, y + height)

    text(70, 48, "Семинар.Онлайн · ER-диаграмма", "title")
    text(73, 132, "Физическая схема SQLite: 12 таблиц приложения и Django + sqlite_sequence. Только структура, без записей.", fill=MUTED)
    text(70, 203, "01  Основные сущности", "section")

    connector([(970, 372), (1100, 372), (1100, 692), (1240, 692)],
              [(990, 330, "1"), (1136, 667, "0..N")])
    connector([(2560, 372), (2460, 372), (2460, 240), (1800, 240), (1800, 260)],
              [(2495, 330, "1"), (1870, 205, "room_id · 0..N")])
    connector([(2340, 372), (2400, 372), (2400, 942), (2560, 942)],
              [(2352, 325, "1"), (2465, 894, "0..N")])
    connector([(970, 372), (1030, 372), (1030, 1050), (2910, 1050), (2910, 986)],
              [(980, 1000, "1"), (2720, 1000, "author_id · 0..N")])

    card("identity_user", 70, 260, 900, subtitle="identity.User · пользователь")
    card("bookings_booking", 1240, 260, 1100, subtitle="bookings.Booking · заявка")
    card("catalog_roomoption", 2560, 260, 810, subtitle="catalog.RoomOption · помещение")
    card("reviews_review", 2560, 670, 810, subtitle="reviews.Review · отзыв")

    text(70, 1112, "Каждая заявка имеет ровно одного пользователя и одно помещение; каждый отзыв — одну заявку и одного автора.")
    text(70, 1154, "У пользователя, помещения и заявки может быть 0..N зависимых записей. Уникальности booking_id в отзывах нет.")
    text(70, 1196, "CHECK в SQLite: status IN (new, scheduled, completed); payment_method IN (cash, card).")
    text(70, 1238, "PROTECT в ORM: Booking.user, Booking.room, Review.booking, Review.author. SQL FK: NO ACTION, отложенная проверка.")
    text(70, 1280, "Правила приложения: автор = владелец заявки; отзыв после первого изменения статуса. Это не CHECK базы данных.")
    text(70, 1322, "Индексы Booking: (user_id, created_at), (status, seminar_date), (room_id, seminar_date); FK также индексированы.")

    text(70, 1410, "02  Стандартные группы, разрешения и типы Django", "section")
    card("identity_user_groups", 70, 1490, 1030)
    card("identity_user_user_permissions", 1205, 1490, 1030)
    card("auth_group_permissions", 2340, 1490, 1030)
    text(70, 1862, "Три таблицы M2M: обе связи обязательны; каждая пара уникальна. С обеих сторон допускается 0..N связей.")
    card("auth_group", 70, 1930, 1030)
    card("auth_permission", 1205, 1930, 1030)
    card("django_content_type", 2340, 1930, 1030)
    text(70, 2280, "Каждое permission имеет 1 content_type; одному content_type соответствует 0..N permissions. Служебные связи: CASCADE в ORM.")

    text(70, 2350, "03  Сессии и учёт схемы", "section")
    card("django_session", 70, 2430, 1030)
    card("django_migrations", 1205, 2430, 1030)
    card("sqlite_sequence", 2340, 2430, 1030,
         notes=("Внутренняя таблица SQLite AUTOINCREMENT.", "PK, FK и UNIQUE отсутствуют; типы не объявлены."))
    text(70, 2746, "У django_session, django_migrations и sqlite_sequence нет объявленных FK. Связь сессии с User не является SQL FK.")
    draw.line((70, 2810, 3370, 2810), fill="#c6d5e0", width=2)
    text(70, 2840, "PK — первичный ключ; FK — внешний ключ; UQ — уникальность; NN — NOT NULL; NULL — допускается отсутствие значения.")
    text(70, 2883, "Типы и NULL показаны по SQLite. NN не запрещает пустую строку; first_name и last_name допускают blank в Django.")
    text(70, 2926, "VARCHAR(n) и предел 4000 для Review.text проверяются Django; SQLite не ограничивает длину только объявлением типа.")
    text(70, 2969, "Основание: models.py, начальные миграции и PRAGMA SQLite. Поля групп и разрешений User представлены отдельными M2M-таблицами.")
    image.save(destination, format="PNG", optimize=True)
    verify_png(destination)


def verify_png(path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Некорректная сигнатура PNG.")
    offset, kinds = 8, []
    while offset < len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        kind = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        crc = struct.unpack(">I", data[offset + 8 + length:offset + 12 + length])[0]
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != crc:
            raise ValueError("Ошибка CRC в PNG.")
        kinds.append(kind.decode("ascii"))
        offset += length + 12
        if kind == b"IEND":
            break
    if offset != len(data) or set(kinds) != {"IHDR", "IDAT", "IEND"}:
        raise ValueError("В PNG присутствуют дополнительные блоки или данные.")
    with Image.open(path) as check:
        check.load()
        if check.size != SIZE or check.mode != "RGB" or check.info:
            raise ValueError("Неверные параметры или дополнительные метаданные PNG.")
    return kinds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    args = parser.parse_args()
    schema = read_schema(args.database)
    output = Path(__file__).resolve().with_name("ER_Семинар_Онлайн.png")
    render(schema, output)
    print(f"PNG: {SIZE[0]} x {SIZE[1]}, {output.stat().st_size} bytes")
    print(f"Tables: {len(schema)}; foreign keys: 11; PNG chunks: {', '.join(verify_png(output))}")


if __name__ == "__main__":
    main()
