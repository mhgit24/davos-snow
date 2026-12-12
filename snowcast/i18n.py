"""Language switch for the page text (English and German).

Text is written in English in the code and wrapped in _(). For German the
English text is looked up in de.py; anything without a translation stays
English (tools/check_i18n.py lists those). Placeholders use {name}, filled
from the keyword arguments.
"""

import re

LANGS = ("en", "de")
LANG = "en"

DAYS_DE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
DAYS_DE_LONG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONTHS_DE = ["Jan", "Feb", "März", "Apr", "Mai", "Juni", "Juli", "Aug", "Sep", "Okt", "Nov", "Dez"]
MONTHS_DE_LONG = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
                  "September", "Oktober", "November", "Dezember"]
ASPECTS_DE = {"N": "N", "NE": "NO", "E": "O", "SE": "SO", "S": "S", "SW": "SW", "W": "W", "NW": "NW"}


def set_lang(lang):
    global LANG
    LANG = lang if lang in LANGS else "en"


def _(text, **kw):
    if LANG == "de":
        from .de import DE
        text = DE.get(text, text)
    return text.format(**kw) if kw else text


def fd(d, fmt):
    """strftime with German weekday and month names when the page is German."""
    if LANG != "de":
        return d.strftime(fmt)
    fmt = fmt.replace("%d", "%d.")
    for code, names, idx in (("%A", DAYS_DE_LONG, d.weekday()), ("%a", DAYS_DE, d.weekday()),
                             ("%B", MONTHS_DE_LONG, d.month - 1), ("%b", MONTHS_DE, d.month - 1)):
        fmt = fmt.replace(code, names[idx].replace("%", "%%"))
    return d.strftime(fmt)


def aspect(a):
    """Compass direction (N, NE, ...) in the page language."""
    return ASPECTS_DE.get(a, a) if LANG == "de" else a


def aspects(lst):
    return ", ".join(aspect(a) for a in lst)


def nbsp(text):
    """Keep a number and its unit together on one line (2660 m, 16–36 cm)."""
    return re.sub(r"(\d) (cm|m|mm|km/h|°C|hPa)(?![\w/])", "\\1\u00a0\\2", text)
