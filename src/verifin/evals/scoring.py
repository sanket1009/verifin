"""Score a model's reply against one row of the gold set."""

import re

UNITS = {"trillion": 1_000_000_000_000, "billion": 1_000_000_000, "million": 1_000_000, "": 1}

DOLLAR_PATTERN = r"(-?)\$([\d.,]*\d) ?(trillion|billion|million)?"

PERCENT_PATTERN = r"-?[\d.,]*\d"

DOLLAR_TOLERANCE = 0.001

PERCENT_TOLERANCE = 0.1

COMPANY_NAMES = {
    "Alphabet": ["Alphabet", "Google"],
    "Berkshire Hathaway": ["Berkshire"],
    "Boeing": ["Boeing"],
    "Coca-Cola": ["Coca-Cola", "Coke"],
    "Goldman Sachs": ["Goldman"],
    "JPMorgan": ["JPMorgan", "J.P. Morgan"],
    "Johnson & Johnson": ["Johnson", "J&J"],
    "Meta": ["Meta"],
    "Netflix": ["Netflix"],
    "Pfizer": ["Pfizer"],
    "Tesla": ["Tesla"],
    "United Parcel Service": ["United Parcel", "UPS"],
    "UnitedHealth Group": ["UnitedHealth"],
}

EXPECTED_PHRASES = {
    "unanswerable": "NOT AVAILABLE",
    "ambiguous": "NEED CLARIFICATION",
}


def read_answer_line(reply: str) -> str | None:
    """Return the text after the last "Answer:", or None if the reply has no such line."""
    pieces = reply.split("Answer:")
    if len(pieces) == 1:
        return None
    return pieces[-1].strip().replace("\u2212", "-")


def read_dollars(text: str) -> float | None:
    """Return the first dollar amount in the text in full dollars, or None if there is none."""
    text = text.lower().replace("$-", "-$")
    matches = re.findall(DOLLAR_PATTERN, text)
    if not matches:
        return None
    sign, number, unit = matches[0]
    result = float(number.replace(",", "")) * UNITS[unit]
    return -result if sign == "-" else result


def read_percent(text: str) -> float | None:
    """Return the first number in the text, or None if there is none."""
    matches = re.findall(PERCENT_PATTERN, text)
    if not matches:
        return None
    number = matches[0]
    return float(number.replace(",", ""))


def dollars_match(model: float, gold: float) -> bool:
    """Return True if the model's dollar amount is within 0.1% of the gold answer."""
    return abs(model - gold) <= DOLLAR_TOLERANCE * abs(gold)


def percent_match(model: float, gold: float) -> bool:
    """Return True if the model's percentage is within 0.1 percentage points of the gold answer."""
    return abs(gold - model) <= PERCENT_TOLERANCE


def company_match(text: str, gold: str) -> bool:
    """Return True if the text contains one of the accepted names for the gold company."""
    if gold not in COMPANY_NAMES:
        raise ValueError(f"Unknown company name: {gold}")
    accepted_names = COMPANY_NAMES[gold]
    text_lower = text.lower()
    return any(name.lower() in text_lower for name in accepted_names)


def phrase_match(text: str, question_type: str) -> bool:
    """Return True if the text contains the phrase expected for this type of question."""
    expected_phrase = EXPECTED_PHRASES.get(question_type)
    if expected_phrase is None:
        raise ValueError(f"Unknown question type: {question_type}")
    return expected_phrase.lower() in text.lower()


def is_correct(reply: str, row: dict) -> bool:
    """Return True if the model's reply gives the right answer for this gold set row."""
    text = read_answer_line(reply)
    if text is None:
        return False
    if row["type"] in EXPECTED_PHRASES:
        return phrase_match(text, row["type"])
    if row["unit"] == "company":
        return company_match(text, row["answer"])
    if row["unit"] == "USD":
        number = read_dollars(text)
        if number is None:
            return False
        return dollars_match(number, float(row["answer"]))
    if row["unit"] in ("percent", "percentage_points"):
        number = read_percent(text)
        if number is None:
            return False
        return percent_match(number, float(row["answer"]))
    raise ValueError(f"Unknown unit: {row['unit']}")
