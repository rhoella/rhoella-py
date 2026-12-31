"""The date/time pattern engine over the sealed CLDR calendar symbols
and date-formats data.

Ported from the Ruby reference (``reference/ruby/rhoella/date_format.rb``,
module ``Rhoella::DateFormat``): the CLDR pattern renderer (field letters
→ localized names, day periods, UTC zone names) and its two consumers —
the MF2 :date/:time/:datetime options (spec functions/datetime.md) and
the Fluent DATETIME builtin's Intl.DateTimeFormat-shaped options
(rhoella/rhoella#441, ``format_intl``).
"""
from __future__ import annotations

import datetime as _datetime
import re

from . import Error, FunctionError
from ._inspect import inspect as _inspect
from . import cldr as _cldr
from .cldr import CldrError

# The fields the date functions allow, per kind (spec
# functions/datetime.md): fields / dateFields, length / dateLength,
# precision / timePrecision.
FIELDS = ("weekday", "day-weekday", "month-day", "month-day-weekday",
          "year-month-day", "year-month-day-weekday")
LENGTHS = ("long", "medium", "short")
PRECISIONS = ("hour", "minute", "second")
TIME_ZONE_STYLES = ("long", "short")

DATE_SKELETONS = {
    "weekday": {"short": "E", "medium": "E", "long": "EEEE"},
    "day-weekday": {"short": "Ed", "medium": "Ed", "long": "EEEEd"},
    "month-day": {"short": "Md", "medium": "MMMd", "long": "MMMMd"},
    "month-day-weekday": {"short": "MEd", "medium": "MMMEd", "long": "MMMMd"},
    "year-month-day": {"short": "yMd", "medium": "yMMMd", "long": "yMMMMd"},
    "year-month-day-weekday": {"short": "yMEd", "medium": "yMMMEd", "long": "yMMMMEEEEd"},
}

# The UTC zone whose names the Fluent DATETIME renders (the sealed
# package carries zone names and the zone → metazone map, not
# transition rules, so UTC is the one representable zone).
UTC_ZONE = "Etc/UTC"


def _is_ascii_letter(ch):
    return ("a" <= ch <= "z") or ("A" <= ch <= "Z")


def format(components, kind, options, locale):
    symbols = calendar_symbols(locale)
    if kind == "time":
        return format_time(components, options, locale, symbols)
    if kind == "datetime":
        length = date_length(options)
        separator = _cldr.date_pattern(locale, "datetime", length) or "{1}, {0}"
        d = render(date_pattern(locale, options, symbols), components, symbols)
        t = format_time(components, options, locale, symbols)
        return separator.replace("{1}", d).replace("{0}", t)
    return render(date_pattern(locale, options, symbols), components, symbols)


def date_length(options):
    length = options.get("date_length") or "medium"
    return length if length in LENGTHS else "medium"


def date_pattern(locale, options, symbols):
    fields = options.get("date_fields") or "year-month-day"
    length = date_length(options)
    skeleton = (DATE_SKELETONS.get(fields) or {}).get(length)
    pattern = _cldr.date_skeleton(locale, skeleton) if skeleton else None
    if not pattern:
        pattern = _cldr.date_pattern(locale, "date", length)
    if not pattern:
        pattern = DATE_SKELETONS["year-month-day"].get(length) or "yMMMd"
    return pattern


def format_time(components, options, locale, symbols):
    precision = options.get("time_precision") or "minute"
    if precision not in PRECISIONS:
        precision = "minute"
    hour12 = options.get("hour12")
    if precision == "hour":
        skeleton = "H" if hour12 is False else "h"
    elif precision == "second":
        skeleton = "Hms" if hour12 is False else "hms"
    else:
        skeleton = "Hm" if hour12 is False else "hm"
    pattern = _cldr.date_skeleton(locale, skeleton)
    if not pattern:
        pattern = _cldr.date_pattern(locale, "time", "medium")
    return render(pattern or "h:mm a", components, symbols)


def calendar_symbols(locale):
    return _cldr.calendar_symbols(locale) or _cldr.calendar_symbols("en-US") or {}


def render(pattern, c, symbols, locale=None, options=None):
    """Render a CLDR date/time pattern. ``locale`` and ``options`` extend
    the renderer for the Fluent DATETIME contract: the hour cycle
    ("h11"/"h12"/"h23"/"h24") picks the 12/24-hour mapping, fractional
    seconds ("fractional_second_digits"), flexible day periods (B) and
    the UTC zone names (z v O) resolve against the package. Without them
    the MF2 behavior is unchanged."""
    options = options or {}
    out = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "'":
            if i + 1 < len(pattern) and pattern[i + 1] == "'":
                out.append("'")
                i += 2
            else:
                j = pattern.find("'", i + 1)
                if j == -1:
                    j = len(pattern)
                out.append(pattern[i + 1:j])
                i = j + 1
        elif _is_ascii_letter(ch):
            j = i
            while j < len(pattern) and pattern[j] == ch:
                j += 1
            out.append(field(ch, j - i, c, symbols, locale=locale, options=options))
            i = j
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def field(letter, count, c, symbols, locale=None, options=None):
    options = options or {}
    if letter == "y":
        year = int(c["y"])
        return pad("%02d", year % 100) if count == 2 else str(year)
    if letter in ("M", "L"):
        return (month_name(symbols, int(c["mo"]), count)
                or (pad(f"%0{count}d", c["mo"]) if count <= 2 else str(c["mo"])))
    if letter == "d":
        return pad("%02d", c["d"]) if count >= 2 else str(c["d"])
    if letter in ("E", "e", "c"):
        return weekday_name(symbols, c, "wide" if count >= 4 else "abbreviated")
    if letter == "H":
        return hour_digits(c["h"], count, options.get("hour_cycle") or "h23")
    if letter == "h":
        return hour_digits(c["h"], count, options.get("hour_cycle") or "h12")
    if letter == "K":
        return pad(f"%0{count}d", c["h"] % 12)
    if letter == "k":
        return pad(f"%0{count}d", 24 if c["h"] == 0 else c["h"])
    if letter == "m":
        return pad(f"%0{count}d", c["mi"])
    if letter == "s":
        return second_text(c, count, locale, options)
    if letter == "S":
        return fractional_second(c, count)
    if letter == "a":
        return day_period(symbols, c["h"], options.get("hour_cycle"))
    if letter in ("B", "b"):
        return flexible_day_period(symbols, c, locale)
    if letter == "G":
        era = symbols.get("eras") or {}
        if count == 5:
            table = era.get("narrow") or era.get("abbreviated")
        elif count == 4:
            table = era.get("wide")
        else:
            table = era.get("abbreviated")
        return (table or {}).get("0" if int(c["y"]) < 0 else "1") or ""
    if letter in ("Q", "q"):
        quarter = ((c["mo"] - 1) // 3) + 1
        if count <= 2:
            return str(quarter)
        return (((symbols.get("quarters") or {}).get("abbreviated") or {})
                .get(str(quarter)) or "")
    if letter == "z":
        return time_zone_name(locale, "long" if count >= 4 else "short")
    if letter == "v":
        return time_zone_generic(locale, "long" if count >= 4 else "short")
    if letter == "O":
        return time_zone_offset(locale, "long" if count >= 4 else "short")
    return ""


def hour_digits(hour, count, cycle):
    """The 12/24-hour mapping per hour cycle (Fluent DATETIME): h11 is
    0-11, h12 is 1-12, h23 is 0-23, h24 is 1-24."""
    if cycle == "h11":
        value = hour % 12
    elif cycle == "h24":
        value = 24 if hour == 0 else hour
    elif cycle == "h23":
        value = hour
    else:
        h = hour % 12
        value = 12 if h == 0 else h
    return pad(f"%0{count}d", value)


def second_text(c, count, locale, options):
    text = pad(f"%0{count}d", c["s"])
    digits = options.get("fractional_second_digits")
    if digits is None:
        return text
    symbols = _cldr.number_symbols(locale or "en-US")
    decimal = (((symbols or {}).get("symbols") or {}).get("decimal")) or "."
    return f"{text}{decimal}{fractional_second(c, digits)}"


def fractional_second(c, count):
    """Fractional seconds from the millisecond field (:ms, 0-999)."""
    ms = int(c.get("ms") or 0)
    text = "%03d" % (ms % 1000)
    if count <= 3:
        return text[:count]
    return text + ("0" * (count - 3))


def day_period(symbols, hour, cycle=None):
    """The day-period marker: "am"/"pm" for the hour cycle (h11: 0-10
    am, 11-23 pm; otherwise 0-11 am, 12-23 pm)."""
    periods = (symbols.get("dayPeriods") or {}).get("format") or {}
    table = periods.get("wide") or periods.get("abbreviated") or {}
    if cycle == "h11":
        key = "am" if hour < 11 else "pm"
    else:
        key = "am" if hour < 12 else "pm"
    return table.get(key) or ""


def flexible_day_period(symbols, c, locale):
    """The flexible day period (pattern letter B): the locale's rule
    table (day-period-rules.json) names the period ("afternoon1" …),
    and the calendar symbols' wide table supplies its text. The sealed
    package bakes only the wide table, so every requested width renders
    it."""
    time = "%02d:%02d" % (int(c["h"]), int(c["mi"]))
    try:
        name = _cldr.day_period(time, locale or "en-US")
    except Error:
        name = "am" if int(c["h"]) < 12 else "pm"
    periods = (symbols.get("dayPeriods") or {}).get("format") or {}
    table = periods.get("wide") or periods.get("abbreviated") or {}
    return table.get(name) or table.get("am" if int(c["h"]) < 12 else "pm") or ""


# ---- the UTC zone names (Fluent DATETIME timeZoneName and the z / v / O
# pattern letters) --------------------------------------------------------

def time_zone_name(locale, width):
    loc = locale or "en-US"
    return (_cldr.time_zone_name(UTC_ZONE, loc, width=width, kind="standard")
            or _cldr.time_zone_name(UTC_ZONE, "en-US", width=width, kind="standard")
            or ("Coordinated Universal Time" if width == "long" else "UTC"))


def time_zone_generic(locale, width):
    """Generic names (pattern letter v / the *Generic timeZoneName
    values): the package has no generic name for Etc/UTC, so the CLDR
    offset form is the fallback (short "GMT+0", long "GMT+00:00")."""
    loc = locale or "en-US"
    return (_cldr.time_zone_name(UTC_ZONE, loc, width=width, kind="generic")
            or _cldr.time_zone_name(UTC_ZONE, "en-US", width=width, kind="generic")
            or time_zone_offset(locale, width))


def time_zone_offset(locale, width):
    """The zero-offset GMT form built from the locale's time-zone
    templates: gmt_format ("GMT{0}") over hour_format ("+HH:mm;-HH:mm")
    — long zeroes every field ("GMT+00:00"), short collapses the hour
    run to one zero and drops the minutes ("GMT+0")."""
    loc = locale or "en-US"
    formats = _cldr.time_zone_formats(loc) or _cldr.time_zone_formats("en-US") or {}
    gmt = formats.get("gmt_format") or "GMT{0}"
    hour_format = formats.get("hour_format") or "+HH:mm;-HH:mm"
    pos = hour_format.split(";", 1)[0]
    if width == "long":
        offset = re.sub(r"H+", lambda m: "0" * len(m.group(0)), pos)
        offset = re.sub(r"m+", lambda m: "0" * len(m.group(0)), offset)
    else:
        short = re.sub(r"[^HhKk]*[mM]+\Z", "", pos)
        offset = re.sub(r"H+", "0", short)
    return gmt.replace("{0}", offset)


def zone_text(locale, style):
    if style == "short":
        return time_zone_name(locale, "short")
    if style == "long":
        return time_zone_name(locale, "long")
    if style == "shortOffset":
        return time_zone_offset(locale, "short")
    if style == "longOffset":
        return time_zone_offset(locale, "long")
    if style == "shortGeneric":
        return time_zone_generic(locale, "short")
    if style == "longGeneric":
        return time_zone_generic(locale, "long")
    return ""


# ---- the Fluent DATETIME contract (rhoella/rhoella#441) ------------------

def format_intl(components, options, locale):
    """Render a UTC instant for the Fluent DATETIME builtin. ``options``
    is the validated dict from Rhoella's datetime_options: date_style /
    time_style, the component options (weekday era year month day hour
    minute second fractional_second_digits day_period hour_cycle
    time_zone_name), locale passed separately.

      * dateStyle / timeStyle render the locale's CLDR date/time pattern
        for the style (date-formats artifacts); both together compose
        through the locale's datetime glue pattern for the date style
        ("{1}, {0}"; {1} date, {0} time).
      * Component options build a CLDR skeleton in canonical order
        (G y M E d B h/H m s), look it up in the locale's
        availableFormats (exact, then width-normalised, then en-US),
        adjust the matched pattern's field widths to the requested ones,
        and render it. A skeleton the package cannot express raises
        FunctionError (the DATETIME() fallback).
      * With no date/time option at all the shape is Intl's default:
        year, month and day numeric (skeleton "yMd").
      * timeZoneName appends the UTC zone text after the time part."""
    symbols = calendar_symbols(locale)
    if options.get("date_style") or options.get("time_style"):
        date = None
        time = None
        if options.get("date_style"):
            pattern = style_pattern(locale, "date", options["date_style"])
            date = render(pattern, components, symbols, locale=locale, options=options)
        if options.get("time_style"):
            pattern = style_pattern(locale, "time", options["time_style"])
            time = render(pattern, components, symbols, locale=locale, options=options)
        if time is None:
            return date
        if date is None:
            return time
        glue = style_pattern(locale, "datetime", options.get("date_style") or "short")
        return glue.replace("{1}", date).replace("{0}", time)

    skeleton = intl_skeleton(options, locale)
    pattern = intl_pattern(locale, skeleton)
    if pattern:
        text = render(adjust_intl_pattern(pattern, options, locale), components,
                      symbols, locale=locale, options=options)
    else:
        split = intl_split_datetime(components, options, locale, symbols)
        if split is not None:
            text = split
        else:
            raise FunctionError(
                f"DATETIME cannot express the requested options in locale {_inspect(locale)} "
                f"(no {_inspect(skeleton)} skeleton)")
    zone = options.get("time_zone_name")
    if zone:
        text = f"{text} {zone_text(locale, zone)}"
    return text


def intl_split_datetime(components, options, locale, symbols):
    """The availableFormats skeletons are single-purpose (date "yMMMd" or
    time "hms"); a component request mixing date and time fields has no
    combined key. When that happens the date and time parts are looked
    up as their own skeletons and joined through the locale's medium
    datetime glue pattern ("{1}, {0}"; {1} date, {0} time) — None when
    either half has no skeleton, so the caller falls back."""
    date_keys = ("weekday", "era", "year", "month", "day")
    time_keys = ("hour", "minute", "second", "day_period")
    if not any(options.get(k) for k in date_keys):
        return None
    if not any(options.get(k) for k in time_keys):
        return None
    date_options = {k: v for k, v in options.items()
                    if k not in time_keys and k not in ("time_zone_name", "fractional_second_digits")}
    time_options = {k: v for k, v in options.items()
                    if k not in date_keys and k != "time_zone_name"}
    date_pattern = intl_pattern(locale, intl_skeleton(date_options, locale))
    if not date_pattern:
        return None
    if time_options.get("fractional_second_digits") and time_options.get("second") is None:
        return None
    time_pattern = intl_pattern(locale, intl_skeleton(time_options, locale))
    if not time_pattern:
        return None
    date_text = render(adjust_intl_pattern(date_pattern, date_options, locale),
                       components, symbols, locale=locale, options=date_options)
    time_text = render(adjust_intl_pattern(time_pattern, time_options, locale),
                       components, symbols, locale=locale, options=time_options)
    glue = style_pattern(locale, "datetime", "medium")
    return glue.replace("{1}", date_text).replace("{0}", time_text)


def style_pattern(locale, kind, style):
    pattern = (_cldr.date_pattern(locale, kind, style)
               or _cldr.date_pattern("en-US", kind, style))
    if not pattern:
        raise CldrError(f"no baked {kind} pattern for {_inspect(style)}")
    return pattern


def intl_skeleton(options, locale):
    """The lookup skeleton for the requested component options, in CLDR
    skeleton order (G y M E d B h m s)."""
    skeleton = ""
    if options.get("era"):
        skeleton += intl_era(options["era"])
    if options.get("year"):
        skeleton += "y"
    if options.get("month"):
        skeleton += intl_skeleton_month(options["month"])
    if options.get("weekday"):
        skeleton += intl_weekday(options["weekday"])
    if options.get("day"):
        skeleton += "d"
    if options.get("day_period"):
        skeleton += "B"
    if options.get("hour"):
        skeleton += "h" if twelve_hour(options, locale) else "H"
    if options.get("minute"):
        skeleton += "m"
    if options.get("second"):
        skeleton += "s"
    return skeleton


def intl_era(value):
    return {"long": "GGGG", "short": "G", "narrow": "GGGGG"}.get(value) or "G"


def intl_skeleton_month(value):
    if value == "long":
        return "MMMM"
    if value in ("short", "narrow"):
        return "MMM"
    return "M"


def intl_month(value):
    if value == "2-digit":
        return "MM"
    if value == "long":
        return "MMMM"
    if value in ("short", "narrow"):
        return "MMM"
    return "M"


def intl_weekday(value):
    return "EEEE" if value == "long" else "E"


def twelve_hour(options, locale):
    cycle = options.get("hour_cycle")
    if cycle in ("h11", "h12"):
        return True
    if cycle in ("h23", "h24"):
        return False
    return default_twelve_hour(locale)


def default_twelve_hour(locale):
    """The locale's default hour cycle from its short time pattern: h/K
    is 12-hour, H/k is 24-hour."""
    pattern = (_cldr.date_pattern(locale, "time", "short")
               or _cldr.date_pattern(locale, "time", "medium") or "")
    scan = re.sub(r"'[^']*'", "", pattern)
    return re.search(r"[hK]", scan) is not None


def intl_pattern(locale, skeleton):
    """The skeleton lookup: the skeleton itself, then width-normalised
    variants (MMMM→MMM, EEEE→E, G-run→G, and the same with the day-period
    B dropped — the am/pm skeleton), the locale first, then en-US."""
    variants = [skeleton]
    norm = normalize_skeleton(skeleton)
    if norm != skeleton:
        variants.append(norm)
    if "B" in norm:
        without = norm.replace("B", "")
        if without != "" and without not in variants:
            variants.append(without)
    locales = []
    for loc in (locale, "en-US"):
        if loc not in locales:
            locales.append(loc)
    for loc in locales:
        for variant in variants:
            if variant == "":
                continue
            pattern = _cldr.date_skeleton(loc, variant)
            if pattern:
                return pattern
    return None


def normalize_skeleton(skeleton):
    text = re.sub(r"G{4,5}", "G", skeleton)
    text = re.sub(r"M{4}(?!M)", "MMM", text)
    text = re.sub(r"E{4,5}", "E", text)
    text = re.sub(r"h{3,}", "hh", text)
    text = re.sub(r"H{3,}", "HH", text)
    text = re.sub(r"m{3,}", "mm", text)
    text = re.sub(r"s{3,}", "ss", text)
    return text


def adjust_intl_pattern(pattern, options, locale):
    """Apply the requested field widths to the matched skeleton pattern
    (the pattern's literals, separators and day-period markers stay)."""
    out = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "'":
            if i + 1 < len(pattern) and pattern[i + 1] == "'":
                out.append("''")
                i += 2
            else:
                j = pattern.find("'", i + 1)
                if j == -1:
                    j = len(pattern)
                out.append(pattern[i:j + 1])
                i = j + 1
        elif _is_ascii_letter(ch):
            j = i
            while j < len(pattern) and pattern[j] == ch:
                j += 1
            out.append(adjust_field(ch, j - i, options, locale))
            i = j
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def adjust_field(letter, count, options, locale):
    if letter in ("y", "Y"):
        if not options.get("year"):
            return str(count)
        return "yy" if options["year"] == "2-digit" else "y"
    if letter in ("M", "L"):
        if not options.get("month"):
            return letter * count
        # A numeric-width pattern field is kept even for a name-width
        # request: ja/zh availableFormats map the name skeletons to the
        # same "y年M月d日" pattern (the month name there already carries
        # the 月 literal, and the wide name "1月" would double it).
        if count < 3 and options["month"] in ("long", "short", "narrow"):
            return letter * count
        return intl_month(options["month"])
    if letter == "d":
        if not options.get("day"):
            return "d" * count
        return "dd" if options["day"] == "2-digit" else "d"
    if letter in ("E", "e", "c"):
        if not options.get("weekday"):
            return letter * count
        return "EEEE" if options["weekday"] == "long" else "E"
    if letter == "G":
        if not options.get("era"):
            return "G" * count
        return intl_era(options["era"])
    if letter in ("h", "H", "K", "k"):
        # The skeleton's hour letter picks the family (h/K 12-hour,
        # H/k 24-hour); "2-digit" doubles it, "numeric" keeps the
        # matched pattern's width (Intl's rule: de "Hm" → "HH:mm"
        # renders 05:04; en "hm" → "h:mm a" renders 5:04 AM).
        if not options.get("hour"):
            return letter * count
        return letter * 2 if options["hour"] == "2-digit" else letter * count
    if letter == "m":
        if not options.get("minute"):
            return "m" * count
        return "mm" if options["minute"] == "2-digit" else "m" * count
    if letter == "s":
        if not options.get("second"):
            return "s" * count
        return "ss" if options["second"] == "2-digit" else "s" * count
    return letter * count


def pad(template, value):
    return template % value


def month_name(symbols, month, count):
    if count <= 2:
        return None
    table = (symbols.get("months") or {}).get("format") or {}
    key = "wide" if count >= 4 else "abbreviated"
    return ((table.get(key) or {}).get(str(month))
            or (table.get("wide") or {}).get(str(month)))


def weekday_name(symbols, c, width):
    try:
        wday = _datetime.date(int(c["y"]), int(c["mo"]), int(c["d"])).weekday()
    except ValueError:
        wday = 0  # Monday = 0 in Python
    name = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")[(wday + 1) % 7]
    table = ((symbols.get("days") or {}).get("format") or {}).get(width) or {}
    return table.get(name) or ""
