from __future__ import annotations


SUPPORTED_COMMANDS = frozenset({"tnt", "zombie", "creeper", "skeleton", "wither", "dragon", "jump"})


def parse_chat_command(message: str | None) -> str | None:
    if not message:
        return None
    candidate = message.strip().lower()
    if candidate.startswith("!"):
        candidate = candidate[1:]
    return candidate if candidate in SUPPORTED_COMMANDS else None
