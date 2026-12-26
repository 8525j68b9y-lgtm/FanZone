BANNED_WORDS = {
    "дурак", "идиот", "тупой", "дебил",
    "spam", "спам", "лох", "ублюдок",
}
MAX_LEN = 1000


def check_text(text: str):
    """Возвращает (ok, причина_отказа)."""
    if not text or not text.strip():
        return False, "Пустое сообщение"
    if len(text) > MAX_LEN:
        return False, "Слишком длинное сообщение"
    low = text.lower()
    for w in BANNED_WORDS:
        if w in low:
            return False, f"Запрещённое слово: {w}"
    return True, ""