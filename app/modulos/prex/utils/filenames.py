import re


def sanitize_filename(name: str | None, default: str = "DOCUMENTO") -> str:
    r"""Quito los caracteres que Windows no acepta (\ / : * ? " < > |) para que no dé error."""
    if not name:
        return default
    clean = re.sub(r'[\/:*?"<>|\r\n\t]', "_", str(name))
    clean = re.sub(r"_+", "_", clean).strip(" ._")
    return clean or default
