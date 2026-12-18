"""Normalization: a raw row's text fields become a typed NormalizedTransaction. Pure: no I/O.

Bump NORMALIZER_VERSION whenever some input would normalize differently. Each normalized row keeps
the version that produced it, so re-normalizing adds a row instead of editing one.
"""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from pydantic import ValidationError

from flag_it.contracts.transactions import NormalizedTransaction, RawTransaction

# 2: item_descr is carried over. 3: processor prefixes without "*", JOURNYHSE, possessive S.
NORMALIZER_VERSION = "3"

DATE_FORMATS = ("%d-%b-%y", "%Y-%m-%d")  # the state export, and ISO for API clients
CENT = Decimal("0.01")
_PLAIN_DECIMAL = re.compile(r"[+-]?\d+(\.\d+)?")  # no exponents ("1e30"), no NaN or Infinity

# Merchant cleanup, first ported from canon_merchant in data_exploration/ok_pcard_exploration.ipynb.
# A card processor's descriptor comes before the merchant's own name. The OSU export drops the
# "*" that usually follows it ("SQ *CAFE" arrives as "SQ  CAFE"), so spaces also count as the
# separator. IN (Intuit) and PY also begin real names ("IN N OUT BURGER"), so without a "*" they
# need the two spaces the export leaves. GOOGLE without "*" is Google itself ("GOOGLE ADS").
PROCESSOR_PREFIX = re.compile(
    r"^(?:(?P<any>SQ|TST|PP|PAYPAL|SP|FSP|WPY|CKE|SPO|PAR|EB)(?:\s*\*\s*|\s+)"
    r"|(?P<two>IN|PY)(?:\s*\*\s*|\s{2,})"
    r"|(?P<star>GOOGLE)\s*\*\s*)"
)
_WEB_PREFIX = re.compile(r"^WWW[.\s]+")
_DOMAIN_WORDS = {"COM", "ORG", "NET"}
_POSSESSIVE = re.compile(
    r"\b([A-Z]+) S\b"
)  # the export has no apostrophes: "DOMINO S" -> "DOMINOS"
_AIRLINES = {
    "AMERICAN": ("AMERICAN AIRLINES", "AMERICAN AIR"),
    "UNITED": ("UNITED AIRLINES", "UNITED AIR"),
}
_BRANDS = [
    (r"^(AMAZON|AMZN)", "AMAZON"),
    (r"^(WAL-?MART|WM SUPERCENTER|WALMART|WM )", "WALMART"),
    (r"^LOWES", "LOWES"),
    (r"^(THE )?HOME DEPOT", "HOME DEPOT"),
    (r"^SAMS ?CLUB|^SAMSCLUB", "SAMS CLUB"),
    (r"^(AT&T|ATT )", "ATT"),
    (r"^SOUTHWES", "SOUTHWEST AIR"),
    (r"^DELTA AIR", "DELTA AIR"),
    (r"^HOLIDAY INN", "HOLIDAY INN"),
    (r"^HAMPTON", "HAMPTON INN"),
    (r"^HILTON", "HILTON"),
    (r"^MARRIOTT|^COURTYARD|^RESIDENCE INN|^FAIRFIELD", "MARRIOTT"),
    (r"^UBER", "UBER"),
    (r"^OFFICE DEPOT", "OFFICE DEPOT"),
    (r"^(TFS|FISHER)", "FISHER SCI"),
    (r"^FEDEX|^FED EX", "FEDEX"),
    (r"^JOURNYHSE", "JOURNYHSE"),  # a travel agency; the second word is the traveler
]


class NormalizationError(ValueError):
    """A raw row that can't be normalized. `errors` holds one (field, message) pair per problem."""

    def __init__(self, errors: list[tuple[str, str]]):
        self.errors = tuple(errors)
        super().__init__("; ".join(f"{field}: {message}" for field, message in self.errors))


def parse_amount(text: str) -> Decimal:
    text = text.strip()
    if not _PLAIN_DECIMAL.fullmatch(text):
        raise ValueError("not a number")
    value = Decimal(text)
    try:
        rounded = value.quantize(CENT)
    except InvalidOperation:  # more digits than Decimal's precision: no real charge is that large
        raise ValueError("too large") from None
    if value != rounded:
        raise ValueError("has fractions of a cent")
    return rounded


def parse_date(text: str) -> date:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError("not a date (expected dd-MON-yy or YYYY-MM-DD)")


def split_processor(merchant: str) -> tuple[str | None, str]:
    """The upper-cased name split into its card processor's descriptor (None if there is none) and
    the merchant's own name, with a leading "WWW." removed. A descriptor with nothing after it is
    kept as the name."""
    name = merchant.strip().upper()
    processor = None
    found = PROCESSOR_PREFIX.match(name)
    if found and name[found.end() :].strip():
        processor = next(g for g in found.groupdict().values() if g)
        name = name[found.end() :]
    rest = _WEB_PREFIX.sub("", name)
    return processor, rest if rest.strip() else name


def merchant_norm(merchant: str, mcc_description: str) -> str:
    """A cleaned merchant name, used to group charges: processor prefixes and reference numbers
    removed, big brands collapsed to one name, otherwise the first two words."""
    _, name = split_processor(merchant)
    mcc = " ".join(mcc_description.upper().split())
    for first_word, (airline_mcc, canonical) in _AIRLINES.items():
        if name.startswith(first_word) and mcc == airline_mcc:
            return canonical
    for pattern, canonical in _BRANDS:
        if re.match(pattern, name):
            return canonical
    letters = _POSSESSIVE.sub(r"\1S", " ".join(re.sub(r"[^A-Z0-9& ]", " ", name).split()))
    words = [
        w for w in letters.split() if not any(c.isdigit() for c in w) and w not in _DOMAIN_WORDS
    ]
    if words:
        return " ".join(words[:2])
    return " ".join(name.split()) or merchant.strip()


def normalize(raw: RawTransaction, txn_id: UUID) -> NormalizedTransaction:
    """Raises NormalizationError listing every field that is missing or can't be read."""
    errors: list[tuple[str, str]] = []

    def text(field: str, *, required: bool = True) -> str | None:
        value = getattr(raw, field)
        if value is None or not value.strip():
            if required:
                errors.append((field, "required"))
            return None
        return value.strip()

    def parsed(field: str, parse):
        value = text(field)
        if value is None:
            return None
        try:
            return parse(value)
        except ValueError as error:
            errors.append((field, str(error)))
            return None

    agency = text("agencynbr")
    last_name = text("last_name")
    last_letters = re.sub(r"[^A-Z]", "", last_name.upper()) if last_name else ""
    if last_name and not last_letters:
        errors.append(("last_name", "has no letters"))
    initial = (raw.first_initial or "").strip().upper()
    merchant = text("merchant_name")
    mcc_description = text("mcc_description")
    amount = parsed("amount", parse_amount)
    transaction_date = parsed("transaction_date", parse_date)
    post_date = parsed("post_date", parse_date)
    mcc_code = text("mcc_code", required=False)
    if mcc_code is not None and not re.fullmatch(r"\d{4}", mcc_code):
        errors.append(("mcc_code", "not a 4-digit code"))
    if errors:
        raise NormalizationError(errors)

    try:
        return NormalizedTransaction(
            txn_id=txn_id,
            raw_id=raw.raw_id,
            agency_id=agency,
            cardholder_id=f"{agency}|{last_letters}|{initial}",
            merchant_norm=merchant_norm(merchant, mcc_description),
            mcc_description=mcc_description,
            mcc_code=mcc_code,
            amount=amount,
            transaction_date=transaction_date,
            post_date=post_date,
            business_purpose=text("business_purpose", required=False),
            item_descr=text("item_descr", required=False),
            normalizer_version=NORMALIZER_VERSION,
        )
    except ValidationError as error:
        raise NormalizationError(
            [(str(e["loc"][0]) if e["loc"] else "item", e["msg"]) for e in error.errors()]
        ) from None
