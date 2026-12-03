import re

_WORD = re.compile(r"[^\W\d_]+")
_CONNECTORS = {"de", "del", "la", "las", "los", "el", "y"}  # las palabras de enlace van en minúscula (menos al inicio)


def format_domicilio(text: str) -> str:
    """'JR. MIGUEL GRAU - N 345' pasa a 'Jr. Miguel Grau - N 345': cada palabra empieza en mayúscula y sigue en minúscula."""

    def fix(match: re.Match) -> str:
        word = match.group(0).lower()
        if match.start() > 0 and word in _CONNECTORS:
            return word
        return word[0].upper() + word[1:]

    return _WORD.sub(fix, text)
