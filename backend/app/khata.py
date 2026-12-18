"""Owner-scoped SQLite storage for reviewed paper khata imports."""
import hashlib
import re
import secrets
import sqlite3
import unicodedata
import uuid
from contextlib import closing
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field


class KhataEntry(BaseModel):
    party: str = Field(default="", max_length=160)
    entry_date: str = Field(default="", max_length=40)
    details: str = Field(default="", max_length=1000)
    amount: str = Field(default="", max_length=30)
    direction: str = Field(default="", max_length=30)


class KhataPage(BaseModel):
    page_id: uuid.UUID
    text: str = Field(max_length=16000)
    entries: list[KhataEntry] = Field(max_length=100)


def normal_digits(value):
    return "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in value)


def search_text(value):
    text = normal_digits(value).casefold().replace("₹", " ")
    return re.sub(r"(?<=\d),(?=\d)", "", text)


def suggest_entries(text):
    entries = []
    for original in text.splitlines():
        line = normal_digits(original.strip())
        if re.match(r"^(?:opening balance|closing balance|credit sales\b.*\breceipts\b.*\b(?:Rs|INR)\b|folios?\b|grand total\b|total\b|carry forward\b)", line, re.I):
            continue
        # Keep source wording when the OCR gives us a plausible transaction row.
        day = re.search(r"(?<!\d)\d{1,4}([./-])\d{1,2}\1\d{2,4}(?!\d)", line)
        detail = line if day is None else line[:day.start()] + line[day.end():]
        money = re.search(r"(?:(?P<currency>₹|\b(?:INR|Rs)\.?)[ \t]*|[ \t])"
                          r"(?P<amount>[\dOoSs][\d,OoSs]*(?:\.[\dOoSs]{1,2})?)[ \t]*(?:/-)?\s*$", detail, re.I)
        if not money:
            continue
        raw_amount = money.group("amount")
        if not any(char.isdecimal() for char in raw_amount):
            continue
        details = detail[:money.start()].strip(" |:-\t")
        if not details:
            continue
        transaction = re.search(r"(?:^|[\s|])(?:type\s*[:=]\s*)?(debit|credit|due|paid|dr\.?|cr\.?|उधार|जमा)\s*$",
                                details, re.I)
        direction = ""
        if transaction:
            kind = transaction.group(1).casefold().rstrip(".")
            direction = {"dr": "Debit", "cr": "Credit", "उधार": "Due", "जमा": "Credit"}.get(kind, kind.title())
            details = details[:transaction.start()].strip(" |:-\t")
        if not (day or direction or money.group("currency")):
            continue
        columns = re.split(r"\s*\|\s*|\t+", details, maxsplit=1)
        party = ""
        name = re.match(r"(?:customer|party|name|नाम)\s*[:=]\s*(.+)", columns[0], re.I)
        if name:
            party = name.group(1).strip()[:160]
            details = columns[1] if len(columns) == 2 else ""
        elif len(columns) == 2:
            party, details = columns[0][:160], columns[1]
        entries.append(KhataEntry(party=party, entry_date=day.group() if day else "", details=details[:1000],
                                  amount=raw_amount.lower().translate(str.maketrans("os", "05")).replace(",", ""),
                                  direction=direction))
        if len(entries) == 100:
            break
    return entries


class KhataStore:
    def __init__(self, path):
        self.path = path

    def connect(self):
        database = sqlite3.connect(self.path)
        database.row_factory = sqlite3.Row
        database.execute("PRAGMA foreign_keys=ON")
        database.executescript("""
            CREATE TABLE IF NOT EXISTS shops (token_hash TEXT PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS pages (
                shop TEXT NOT NULL REFERENCES shops(token_hash), id TEXT NOT NULL, text TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (shop, id)
            );
            CREATE TABLE IF NOT EXISTS entries (
                shop TEXT NOT NULL, page_id TEXT NOT NULL, position INTEGER NOT NULL,
                party TEXT NOT NULL, entry_date TEXT NOT NULL, details TEXT NOT NULL,
                amount TEXT NOT NULL, direction TEXT NOT NULL, searchable TEXT NOT NULL,
                PRIMARY KEY (shop, page_id, position),
                FOREIGN KEY (shop, page_id) REFERENCES pages(shop, id)
            );
        """)
        return database

    @staticmethod
    def token_hash(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def create_shop(self, name):
        token = secrets.token_urlsafe(32)
        with closing(self.connect()) as database, database:
            database.execute("INSERT INTO shops VALUES (?, ?)", (self.token_hash(token), name))
        return {"name": name, "token": token}

    def shop(self, database, token):
        digest = self.token_hash(token)
        if not database.execute("SELECT 1 FROM shops WHERE token_hash = ?", (digest,)).fetchone():
            raise PermissionError("Open an onboarded shop first.")
        return digest

    def save(self, token, page):
        rows = []
        for entry in page.entries:
            party, day, details, amount, direction = (part.strip() for part in
                (entry.party, entry.entry_date, entry.details, entry.amount, entry.direction))
            if not any((party, day, details, amount, direction)):
                continue
            if amount:
                try:
                    decimal = Decimal(normal_digits(amount).replace(",", ""))
                    if not decimal.is_finite() or decimal < 0 or decimal > 10**14 or decimal.as_tuple().exponent < -2:
                        raise InvalidOperation
                    amount = format(decimal, ".2f")
                except (InvalidOperation, ValueError) as exc:
                    raise ValueError("Enter amounts in rupees with up to two decimal places.") from exc
            if direction not in {"", "Debit", "Credit", "Due", "Paid"}:
                raise ValueError("Choose a valid transaction type.")
            rows.append((party, day, details, amount, direction))
        if not rows and not page.text.strip():
            raise ValueError("Add page text or a transaction before saving.")
        page_id = str(page.page_id)
        with closing(self.connect()) as database, database:
            shop = self.shop(database, token)
            inserted = database.execute("INSERT OR IGNORE INTO pages (shop, id, text) VALUES (?, ?, ?)",
                                        (shop, page_id, page.text.strip())).rowcount
            if inserted:
                database.executemany("INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
                    (shop, page_id, position, *row, search_text(" ".join(row)))
                    for position, row in enumerate(rows)
                ])
            return {"saved": True}

    def search(self, token, query):
        terms = search_text(query).split()[:16]
        # instr treats wildcard characters in ledger names or identifiers literally.
        def clause(column):
            return "".join(f" AND instr({column}, ?) > 0" for _ in terms)

        with closing(self.connect()) as database:
            database.create_function("search_text", 1, search_text)
            shop = self.shop(database, token)
            entries = database.execute(
                "SELECT party, entry_date, details, amount, direction FROM entries JOIN pages"
                " ON entries.shop = pages.shop AND entries.page_id = pages.id WHERE entries.shop = ?"
                + clause("entries.searchable") + " ORDER BY pages.created_at DESC, entries.position LIMIT 50",
                (shop, *terms)
            ).fetchall()
            pages = database.execute(
                "SELECT text, created_at FROM pages WHERE shop = ? AND text != ''"
                + clause("search_text(text)") + " ORDER BY created_at DESC LIMIT 10", (shop, *terms)
            ).fetchall()
        return {"entries": [dict(entry) for entry in entries], "pages": [dict(page) for page in pages]}
