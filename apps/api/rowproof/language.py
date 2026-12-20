"""Read a claim or an objection with fixed rules, and say plainly what was not understood.

This has two jobs. Without a model it is the interpreter. With a model it is the independent guard:
a proposed plan is only accepted if it agrees with every number, scope word, direction and group found
here. It never guesses. Anything ambiguous becomes a question for the reader.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from fractions import Fraction

from .engine.wording import assertion_text
from .errors import RowproofError
from .registry import Dataset, Dimension, apply_change, omission_filter, strata_in_scope, validate_plan
from .schemas import SHARED_SCOPES, Change, Filter, Magnitude, Plan, Rational

MAX_OPTIONS = 6
_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_WORDS |= {w: 10 * i for i, w in enumerate("thirty forty fifty sixty seventy eighty ninety".split(), start=3)}
_NUM = r"(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|" + "|".join(sorted(_WORDS, key=len, reverse=True)) + r")(?![\w.,]*\d)"
_PCT = r"\s*(?:%|per\s?cent\b|percent\b)"
_PTS = r"(?:\s*(?:%|per\s?cent|percentage|percent)?[\s-]*points?\b|\s*pp\b)"
_LT = r"(?:lower|less|fewer|smaller|below)"
_GT = r"(?:higher|more|greater|larger|bigger|above|exceed(?:s|ed)?|topped)"
_APPROX = r"(?:about|around|roughly|approximately|nearly|almost|over|more than|less than|under|up to|close to|some|~)"
_MIX = r"(?:mix(?:es|ture|tures)?|blends?|weights?|weightings?|distributions?|proportions?|compositions?)"
# Scope words that were not used up by a rule. Each would change what is being claimed.
_SCOPE_LEFT = (r"\b(?:every|each|all|any|both|only|exactly|least|most|equally|evenly|weight(?:s|ed)?|mix(?:es)?|floor|minimum|"
               r"possible|possibly|ever)\b")
_MODAL = r"\b(?:can|could|may|might|must|should|would|will)\b"
# Questions about who is being compared. No direction can be assumed for them.
UNNAMED = ("unknown_name", "missing_subject", "missing_reference", "missing_groups")
_STARTERS = set(
    "a an the who which what when where why how did do does was were is are am be been can could would will should may might must "
    "has have had in at on of for from to by with without among across overall if and or but so then than that this these those it its "
    "they their he she we you i now make set let give try excluding exclude remove drop leave omit ignoring only same even compare "
    "compared considering every each all any both suppose assume what's there percent percentage rate number total still say use".split())

# Words that carry no constraint of their own. Any other leftover word becomes a question, because
# quietly dropping "morning" from "morning flights" would check a weaker claim than the one written.
_FILLER = _STARTERS | set(
    "as out up down with get gets got given give gives keep keeps hold holds held stay stays remain remains come comes came fly flies flown "
    "flying had having being into onto about after before while between amid across sample samples data dataset table records recorded record "
    "carrier carriers headline claim claims result results comparison comparisons conclusion ranking still too also just really actually true "
    "everything else whole full group groups side sides version time show shows showed see saw look looks find found tell me us our your my "
    "please okay ok well hmm yes right there here new one ones other others question answer test tests fair fairly equally evenly apart "
    "possible possibly ever proportional proportionally proportionately kind type at least most exactly floor minimum weight weights weighted share shares mix mixes allowed change "
    "changed changes go went take takes took want need think know s t d ll re ve per under count counts counted happen happens happened apply applied used using exclude excluded "
    "excluding omitted removed dropped left but".split())


@dataclass(frozen=True)
class Issue:
    code: str
    message: str


@dataclass
class Reading:
    subject: str | None = None
    reference: str | None = None
    metrics: list[str] = field(default_factory=list)  # more than one means the wording is ambiguous
    operator: str | None = None
    win: bool = False  # "win", "lead": resolved through the metric's desirable direction
    neutral: bool = False
    scopes: list[str] = field(default_factory=list)
    magnitude: Magnitude | None = None
    floor: Fraction | None = None
    filters: list[Filter] = field(default_factory=list)
    omit: str | None = None
    issues: list[Issue] = field(default_factory=list)
    bindings: list[dict] = field(default_factory=list)

    def ask(self, code: str, message: str) -> None:
        if all(i.code != code for i in self.issues):
            self.issues.append(Issue(code, message))


class _Text:
    """Lowercased text with the same offsets as the original. Matched spans are masked as they are used."""

    def __init__(self, original: str) -> None:
        self.original = original
        table = {"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u00a0": " "}
        chars = (table.get(c, c.lower() if len(c.lower()) == 1 else c) for c in original)
        self.low = "".join(chars)

    def find(self, pattern: str) -> re.Match | None:
        return re.search(pattern, self.low)

    def take(self, pattern: str, mark: str = "\x02") -> list[re.Match]:
        found = list(re.finditer(pattern, self.low))
        for m in found:
            self.mask(m.start(), m.end(), mark)
        return found

    def mask(self, start: int, end: int, mark: str = "\x02") -> None:
        self.low = self.low[:start] + mark * (end - start) + self.low[end:]


def _phrase(words: list[str]) -> str:
    options = sorted({re.escape(w.lower()).replace(r"\ ", r"\s+") for w in words if w}, key=len, reverse=True)
    return r"(?<!\w)(?:" + "|".join(options) + r")(?!\w)"


def _number(text: str) -> Fraction:
    return Fraction(_WORDS[text]) if text in _WORDS else Fraction(text.replace(",", ""))


def _literal(text: str) -> str:
    return str(_WORDS[text]) if text in _WORDS else text.replace(",", "")


def _mentions(text: _Text, dimension: Dimension, mark: str, *, bare_values: bool) -> list[tuple[str, int, int]]:
    out = []
    names = []
    for c in dimension.categories:
        words = [c.label, *c.aliases] + ([c.value] if bare_values or len(c.value) > 2 else [])
        names += [(w, c.value) for w in words]
    for word, value in sorted(names, key=lambda n: -len(n[0])):
        for m in re.finditer(_phrase([word]), text.low):
            # A group called "A" is not the article in "a higher rate".
            if len(word) > 1 or text.original[m.start()] == word:
                text.mask(m.start(), m.end(), mark)
                out.append((value, m.start(), m.end()))
    return sorted(out, key=lambda x: x[1])


def _bind(r: Reading, text: _Text, name: str, start: int, end: int) -> None:
    raw = text.original[start:end]
    lead = len(raw) - len(raw.lstrip())
    r.bindings.append({"field": name, "start": start + lead, "end": start + len(raw.rstrip()), "text": raw.strip()})


def _nouns(d: Dimension) -> str:
    return _phrase([d.noun, d.noun_plural])


def _same_stem(a: str, b: str) -> bool:
    """True for "renewal" and "renewals", or "resolution" and "resolved"."""
    if a.removesuffix("s") == b.removesuffix("s"):
        return True
    shared = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
    return shared >= 4 and shared >= 0.6 * min(len(a), len(b))


def _with_rate_names(claim: str, dataset: Dataset) -> Dataset:
    """Let "renewal rate" name the rate of a table whose events are "renewals".

    Only words that match the event label count, reading back from "rate". Any other word before
    them stays unexplained and still becomes a question. "Delivery rate" alone does not name the rate of
    "late deliveries", and a label such as "not renewed" is never matched by "renewal rate".
    """
    m, concepts = dataset.manifest, []
    unit = re.findall(r"[^\W\d_]+", m.represented_unit.lower())
    words = re.findall(r"[^\W\d_]+", claim.lower())
    for concept in m.concepts:
        extra = []
        negated = any(re.search(r"\b(?:no|not|non|never|without|un\w+|in(?:complete|valid|active)\w*)\b", t.lower()) for t in concept.terms)
        stems = [] if negated else [w for term in concept.terms for w in re.findall(r"[^\W\d_]+", term.lower()) if len(w) > 2]
        for i, word in enumerate(words):
            if concept.rate and word in ("rate", "rates", "percentage", "proportion"):
                start = i
                while start and any(_same_stem(words[start - 1], s) for s in stems):
                    start -= 1
                if any(not any(_same_stem(w, u) for u in unit) for w in words[start:i]):
                    extra.append(" ".join(words[start:i]))
        concepts.append(concept.model_copy(update={"terms": [*concept.terms, *extra]}))
    return replace(dataset, manifest=m.model_copy(update={"concepts": concepts}))


def read(claim: str, dataset: Dataset, base: Plan | None = None) -> Reading:
    """Extract every material phrase. `base` is the approved plan when this is a challenge."""
    dataset = _with_rate_names(claim, dataset)
    r, t, m = Reading(), _Text(claim), dataset.manifest
    noun = _nouns(m.stratum)

    # In the carrier table airport means departure airport. Do not silently
    # discard "departure" on tables where the category means something else.
    if m.dataset_id == "carriers" and m.origin == "bundled":
        noun = _phrase(["departure airport", "departure airports", m.stratum.noun, m.stratum.noun_plural])

    groups = _mentions(t, m.group, "\x01", bare_values=True)
    strata = _mentions(t, m.stratum, "\x03", bare_values=m.origin == "user_supplied")
    if m.origin == "bundled" and m.dataset_id in {"airlines", "carriers"}:
        # The airport spans have just been marked. A route is not the union of its endpoints.
        route = t.find(r"\x03+\s*(?:to\b|[-→/])\s*\x03+|\bbetween\s+\x03+\s*(?:and|&)\s*\x03+")
        destination = t.find(
            r"\b(?:into|bound\s+for|via|connect(?:ing|ions?)(?:\s+flights?)?\s+through|(?:end(?:s|ing|ed)?|arriv(?:e|ing|als?)|land(?:s|ing|ed)?|connect(?:s|ing|ed)?)\s+(?:at|in))\s+\x03+"
            r"|\x03+[- ]bound\b|\b(?:flights?|fly|flying|travel(?:ing)?|headed|routes?)\s+to\s+\x03+"
        )
        # In flight descriptions, leaving an airport is a departure. "Leaving X out" still omits X.
        for departure in re.finditer(r"\bflights?\s+(?:(?:that|which)\s+)?(leav(?:e|es|ing)|left|depart(?:s|ing|ed)?)\s+(?=\x03+(?!\x03)(?!\s+out\b))", t.low):
            t.mask(*departure.span(1))
        departure_only = m.dataset_id == "carriers" and t.find(r"\bthrough\s+\x03+")
        if route or destination or departure_only:
            r.ask("unsupported_route", "This table groups flights by airport. It cannot identify a route or destination.")
    for _, start, end in groups:
        _bind(r, t, "group", start, end)
    # Mask only explicit framing phrases, preserving unknown names and qualifiers.
    unit = re.escape(m.represented_unit.lower())
    t.take(rf"^\s*(?:taking|looking\s+at)(?=\s+all\s+(?:(?:the|those|these)\s+)?(?:{_NUM}\s+)?(?:{noun}|{unit})\s+(?:together|combined|pooled|rolled\s+up)\b)")
    t.take(r"^\s*(?:(?:here(?:'s|\s+is)\s+)?(?:my|our|the)\s+(?:fact[ -]check|headline|caption|draft|lead))\s*(?:says?|reads?|[.:])\s+")
    t.take(r"^\s*(?:can|could|may)\s+(?:i|we)\s+(?:say|write|report|publish|print)\s+(?:that\s+)?")
    t.take(r"^\s*(?:someone|we|i)\s+(?:reported|wrote|pencill?ed\s+in|claimed)\s+(?=(?:a\s+)?lead\s+of\b)")
    _unknown_names(r, t, dataset)
    _subjects(r, t, groups, dataset, base)

    # Numbers with a job, most specific first. Whatever is left over has no meaning we can check.
    k = len(strata_in_scope(dataset, base)) if base else len(m.stratum.categories)
    if t.find(rf"\b(?:between\s+{_NUM}\s+and\s+|{_NUM}\s*(?:to\b|-)\s*){_NUM}(?:{_PCT}|{_PTS})"):
        r.ask("unsupported_interval", "A range has two endpoints. Check one explicit threshold at a time.")
    _signs(r, t)
    _magnitude(r, t)
    _floor(r, t, noun, k, challenge=base is not None)
    _scope(r, t, noun, m, k, challenge=base is not None)
    _metric(r, t, dataset, base)
    _direction(r, t)
    _strata(r, t, strata, dataset, base)
    _blockers(r, t, dataset, challenge=base is not None)
    _leftover_numbers(r, t, dataset)
    if base is None:
        _leftover_scope(r, t, noun, dataset)
    _leftover_words(r, t, dataset)
    r.bindings.sort(key=lambda b: (b["start"], b["end"]))
    return r


def _signs(r: Reading, t: _Text) -> None:
    """A minus sign is part of the number. Reading -20% as 20% would check a different statement."""
    found = t.take(rf"(?<![\w.%)\x01\x03])(?<![\x01\x03]\s)-\s?{_NUM}(?:{_PTS}|{_PCT})?|\b(?:minus|negative)\s+{_NUM}(?:{_PTS}|{_PCT})")
    if found:
        r.ask("negative_number", "A size or a share cannot be negative. Write it without a minus sign and say lower or higher.")


def _leftover_scope(r: Reading, t: _Text, noun: str, dataset: Dataset) -> None:
    """A scope word nobody used means the claim says more than the plan would check."""
    if any(i.code in ("ambiguous_any", "unsupported_qualifier", "multiple_assertions", "ambiguous_quantifier") for i in r.issues):
        return
    unit = re.escape(dataset.manifest.represented_unit.lower().removesuffix("s"))
    t.take(rf"\b(?:of\s+)?all\s+(?:the\s+)?(?:recorded\s+)?{unit}s?\b|\b(?:per|for\s+each)\s+{unit}\b")
    t.take(r"(?<=\x03)\s+only\b|\bonly\s+(?:(?:at|in|for|on)\s+)?(?=\x03)")  # "in Phoenix only" is a filter, already read
    if t.find(rf"{_SCOPE_LEFT}|\bone\s+(?:of\s+the\s+)?{noun}"):
        r.ask("unbound_scope", "Part of the wording limits where or how the claim applies, and it cannot be checked as written. "
                               "Pick the comparison you mean.")


def _vocabulary(dataset: Dataset) -> set[str]:
    m = dataset.manifest
    known: set[str] = set()
    phrases = [m.group.noun, m.group.noun_plural, m.stratum.noun, m.stratum.noun_plural, *(x.label for x in m.metrics.values())]
    phrases += [w for c in m.concepts for w in c.terms]
    phrases += [m.represented_unit, m.represented_unit.removesuffix("s")]
    for phrase in phrases:
        known.update(re.findall(r"\w+", phrase.lower()))
    return known


def _leftover_words(r: Reading, t: _Text, dataset: Dataset) -> None:
    known = _FILLER | _vocabulary(dataset) | set(_WORDS)
    # A word already explained by a more specific question does not need a second one.
    if any(i.code in ("unknown_name", "causal", "negation", "unsupported_qualifier", "unknown_period", "multiple_assertions",
                      "ambiguous_any", "unsupported_magnitude", "unbound_scope", "negative_number") for i in r.issues):
        return
    extra = [w for w in re.findall(r"[^\W\d_]+", t.low) if w not in known]
    if extra:
        words = ", ".join(f"\u201c{w}\u201d" for w in list(dict.fromkeys(extra))[:3])
        r.ask("unbound_phrase", f"It is not clear how {words} should change the comparison. Pick the one you mean.")


def _unknown_names(r: Reading, t: _Text, dataset: Dataset) -> None:
    m = dataset.manifest
    known = _FILLER | _vocabulary(dataset) | set(_WORDS)
    for match in re.finditer(r"(?<![\w'])[A-Z][\w]*", t.original):
        word = match.group().lower()
        if t.low[match.start()] in "\x01\x02\x03" or word in known or re.fullmatch(rf"{_LT}|{_GT}|better|worse", word):
            continue
        if word == "strike" and re.match(r"strike\s+\x03+\s+from\b", t.low[match.start():]):
            continue
        # An imperative or question at a sentence boundary can introduce a
        # request. Keep unfamiliar words for confirmation instead of treating
        # the first capital letter as evidence of another group.
        opening = not t.original[:match.start()].strip() or bool(re.search(r"[?!.]\s*$", t.original[:match.start()]))
        if opening and word in {"check", "verify", "recheck", "explain", "show", "consider", "ignore", "picture",
                                 "exclude", "cut", "forget", "zoom", "skip", "focus", "discard", "keep", "retain",
                                 "split", "separate", "counting", "tallying", "no", "neither", "pool", "combine", "concentrate", "strip", "imagine"}:
            continue
        if opening and word in m.source_period.casefold().split() and word in {
            "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
            "november", "december"
        }:
            continue
        article = "an" if m.group.noun[:1].lower() in "aeiou" else "a"
        r.ask("unknown_name", f"\u201c{match.group()}\u201d is not {article} {m.group.noun} or {m.stratum.noun} in this dataset.")
        return


def _subjects(r: Reading, t: _Text, groups: list, dataset: Dataset, base: Plan | None) -> None:
    m = dataset.manifest
    names = list(dict.fromkeys(g[0] for g in groups))
    marker = r"(?:than|versus|vs\.?|compared\s+(?:with|to)|relative\s+to|against|over|beats?)\s+(?:(?:that|those)\s+of\s+|for\s+|the\s+|at\s+)*$"
    marked = [bool(re.search(marker, t.low[: g[1]])) for g in groups]
    r.neutral = bool(t.find(r"^\W*(?:who|which|whose)\b")) or bool(t.find(r"\x01\s*,?\s+or\s+(?:the\s+)?\x01"))
    if len(groups) > len(names):
        r.ask("repeated_group", "A group is named more than once. Check one comparison at a time.")
    if len(names) > 2:
        r.ask("too_many_groups", f"Compare exactly two {m.group.noun_plural}.")
    elif len(names) == 2:
        first_is_reference = marked[0] and not marked[[g[0] for g in groups].index(names[1])]
        r.subject, r.reference = names[::-1] if first_is_reference else names
        # In a conditional premise both groups may be listed before the actual
        # subject. Keep the repeat issue so this reading must still be approved.
        if len(groups) > 2 and re.match(r"\s*(?:if|suppose|assuming|when|given)\b", t.low):
            boundary = t.low.find(",")
            before = {v for v, i, _ in groups if i < boundary}
            after = [(v, flag) for (v, i, _), flag in zip(groups, marked, strict=True) if i > boundary]
            if len(before) == 2 and len(after) == 1:
                subject, is_reference = after[0]
                other = next(v for v in names if v != subject)
                r.subject, r.reference = (other, subject) if is_reference else (subject, other)
    elif len(names) == 1:
        everyone = [c.value for c in m.group.categories]
        others = [v for v in everyone if v != names[0]]
        dangling = t.find(r"\b(?:than|versus|vs)\b(?!\s+(?:the\s+other|\d|\x01))")
        if marked[0] and base is None:
            r.ask("missing_subject", f"Name the {m.group.noun} being compared with {m.group.by_value(names[0]).label}.")
        elif len(others) == 1 and not dangling and (m.origin != "user_supplied" or base is not None):
            r.subject, r.reference = names[0], others[0]
        else:
            r.ask("missing_reference", f"Name the other {m.group.noun} in the comparison.")
    elif base is None:
        if r.neutral and len(m.group.categories) == 2:
            r.subject, r.reference = (c.value for c in m.group.categories)
        else:
            r.ask("missing_groups", f"Name the two {m.group.noun_plural} to compare.")


def _magnitude(r: Reading, t: _Text) -> None:
    number, pct, pts = f"(?P<n>{_NUM})", f"(?P<pct>{_PCT})", f"(?P<pts>{_PTS})"
    lead = rf"(?:(?P<lead>exactly|at\s+least|at\s+most|{_APPROX})\s+)?(?:an?\s+)?"
    way = rf"(?P<way>{_LT}|{_GT})"
    patterns = (
        rf"(?<![\w.]){lead}{number}(?:{pts}|{pct})[\s-]+(?={way}\b)",
        rf"\s+by\s+{lead}{number}(?:{pts}|{pct})",
        rf"(?<=lead\sof)\s+{lead}{number}{pts}(?=\s+for\s+\x01+\s+over\s+\x01+)",
    )
    found = [x for p in patterns for x in re.finditer(p, t.low)]
    if not found:
        if t.find(r"\b(?:twice|double|triple|half|third|quarter|times)\b"):
            r.ask("unsupported_magnitude", "State the size as a percentage or in percentage points.")
        return
    if len(found) > 1:
        r.ask("multiple_numbers", "Check one stated size at a time.")
    match = found[0]
    raw, word = match["n"], re.sub(r"\s+", " ", match["lead"] or "")
    kind = "percentage_points" if match["pts"] else "relative_percent"
    comparator = {"exactly": "exact", "at least": "at_least", "at most": "at_most"}.get(word, "rounded")
    if word and comparator == "rounded":
        r.ask("approximate_size", "Approximate sizes cannot be checked. Use an exact figure, \u201cat least\u201d or \u201cat most\u201d.")
    try:
        literal = re.sub(r"^0+(?=\d)", "", _literal(raw))
        r.magnitude = Magnitude(kind=kind, value=literal, comparator=comparator)  # type: ignore[arg-type]
    except ValueError:
        r.ask("unsupported_precision", "Use a size with no more than four decimal places.")
    for x in found:
        _bind(r, t, "magnitude", x.start(), x.end())
        t.mask(x.start(), x.end())


def _floor(r: Reading, t: _Text, noun: str, k: int, *, challenge: bool) -> None:
    each = rf"(?:each|every|apiece|per\s+{noun}|minimum|floor|or\s+more)"
    patterns = [
        rf"\b(?:no|neither)\s+{noun}\s+(?:(?:can|may|should|would)\s+)?(?:gets?|receives?|has|have|takes?|accounts?\s+for)\s+(?:less|fewer)\s+than\s+(?P<n>{_NUM}){_PCT}",
        rf"(?:at\s+least|minimum(?:\s+share)?(?:\s+of)?|no\s+less\s+than|floor\s+(?:of|to))\s+(?P<n>{_NUM}){_PCT}",
        rf"(?P<n>{_NUM}){_PCT}\s+(?:(?:for|in|at|of|to|from)\s+)?(?:an?\s+)?{each}",
    ]
    if challenge:
        patterns.append(rf"(?P<n>{_NUM}){_PCT}")
    for pattern in patterns:
        found = list(re.finditer(pattern, t.low))
        if not found:
            continue
        if len(found) > 1:
            r.ask("multiple_numbers", "Give one minimum share.")
        if found[0].group().startswith("neither") and k != 2:
            r.ask("wrong_level_count", f"This selection has {k} levels. A two-level floor cannot be assumed.")
        if re.search(rf"(?:exactly|at\s+most|below|{_APPROX})\s+$", t.low[: found[0].start()]):
            r.ask("floor_qualifier", "Only a minimum share can be set, as in \u201cat least 5% each\u201d.")
        try:
            r.floor = Rational.of(_number(found[0]["n"]) / 100).fraction()
        except ValueError:
            r.ask("unsupported_precision", "The minimum share has too many digits. Use a shorter percentage.")
        for x in found:
            _bind(r, t, "minimum_share", x.start(), x.end())
            t.mask(x.start(), x.end())
        # "for every department" here qualifies the share. It is not a claim about every department.
        # Do not consume the quantifier of "for every possible mix".
        t.take(rf"(?:for|in|at|of|to|from|per)\s+(?:each|every)\s+{noun}\b|\beach\b")
        t.take(rf"\b(?:every|each|all)\s+{noun}(?=[^.?!]*\x02)")
        return


def _scope(r: Reading, t: _Text, noun: str, m, k: int, *, challenge: bool) -> None:
    shared = t.find(rf"\b(?:same|shared|common|identical)\s+(?:(?:kind\s+of|{noun})\s+)?{_MIX}\b") or t.find(
        rf"\b(?:every|all|any|some|one)\s+(?:(?:allowed|possible|permitted|shared|common|{noun})\s+)*{_MIX}\b"
    )
    # Identical shares describe a shared mix, but do not determine its quantifier.
    shared = shared or t.find(r"\b(?:identical|common|shared|same)\s+shares\s+(?:of|for)\b")
    shared = shared or t.find(r"\b(?:one|the same|a shared|a common)\s+split\s+(?:for|across)\s+both\b")
    if shared or r.floor is not None:
        every = t.find(rf"\b(?:every|all)\s+(?:(?:allowed|possible|permitted|shared|common|{noun})\s+)*{_MIX}\b") or t.find(
            r"\b(?:must|always|necessarily|guaranteed?|no\s+matter|regardless)\b")
        every = every or t.find(r"\b(?:for\s+)?every\s+(?:possible\s+)?(?:choice|set|combination)\s+of\s+(?:(?:the|those|these|common|shared)\s+)?weights\b")
        every = every or t.find(r"\b(?:whatever|every|all)\s+(?:possible\s+)?splits?\b")
        every = every or t.find(r"\bhowever\s+(?:we|you|they)\s+(?:divide[ds]?|distribute[ds]?|allocate[ds]?|split|weight)\b")
        either = t.find(rf"\bany\s+(?:\w+\s+){{0,2}}{_MIX}\b") or t.find(r"\bin\s+any\s+case\b")
        some = t.find(r"\b(?:can|could|might|possible|possibly|ever|some|is\s+there|at\s+least\s+one)\b")
        if every and t.find(rf"\b(?:some|one)\s+(?:\w+\s+){{0,2}}{_MIX}\b"):
            r.scopes = ["exists_shared", "every_shared"]
            r.ask("ambiguous_quantifier", "Should it hold for at least one shared mix, or for all of them?")
        elif either and not every:
            r.scopes = ["exists_shared", "every_shared"]
            r.ask("ambiguous_any", "Could it happen for at least one mix, or must it happen for all mixes?")
        elif every:
            r.scopes = ["every_shared"]
        elif some:
            r.scopes = ["exists_shared"]
        elif shared or not challenge:
            r.scopes = ["exists_shared", "every_shared"]
            r.ask("ambiguous_quantifier", "Should it hold for at least one shared mix, or for all of them?")
        for x in (shared, every, some):
            if x:
                _bind(r, t, "scope", x.start(), x.end())
        t.take(rf"(?:\bat\s+least\s+)?\b(?:same|shared|common|identical|every|all|any|some|one)\s+(?:\w+\s+){{0,3}}{_MIX}"
               rf"(?:\s+(?:of|across|over)\s+(?:(?:all|every|the)\s+)*{noun})?")
        t.take(r"\b(?:possible|possibly|ever)\b")
        t.take(r"\b(?:must|always|no\s+matter|regardless)\b")
        return

    prep = r"(?:(?:at|in|for|across|within|during|on|by)\s+)?"
    # A pooled comparison and a comparison at each level can give opposite answers.
    # "Across all" without a qualifier is not enough to choose for the editor.
    levels = rf"all(?:\s+of)?(?:\s+the)?(?:\s+(?P<n>{_NUM}))?\s+{noun}"
    aggregate = r"(?:together|combined|pooled|rolled\s+up)"
    pooled = t.take(rf"{prep}\b{levels}\s+(?:taken\s+)?{aggregate}\b")
    across = t.take(rf"\bacross\s+{levels}")
    for x in (*pooled, *across):
        if x.groupdict().get("n") and _number(x["n"]) != k:
            r.ask("wrong_level_count", f"This selection has {k} {m.stratum.noun_plural}.")
    every = t.take(
        rf"{prep}\b(?:every(?:\s+single)?(?:\s+one\s+of\s+the)?|each(?:\s+and\s+every)?(?:\s+of)?(?:\s+the)?|all(?:\s+of)?(?:\s+the)?)"
        rf"(?:\s+(?P<n>{_NUM}))?\s+{noun}"
    )
    separate = r"(?:separately|individually|one\s+by\s+one|in\s+turn)"
    both = t.take(rf"\bboth\s+{noun}\s*,?\s*(?:taken\s+)?{separate}\b")
    if both and k != 2:
        r.ask("wrong_level_count", f"This selection has {k} {m.stratum.noun_plural}.")
    every.extend(both)
    if challenge and t.find(rf"\b{noun}\b"):
        every.extend(t.take(rf"\ball\s+(?P<n>{_NUM})\s+of\s+them\s+{separate}\b"))
    overall = t.take(r"\b(?:overall|in\s+aggregate|on\s+aggregate|in\s+total|all\s+together|altogether)\b")
    overall.extend(t.take(rf"\ball\s+(?:(?:these|those|the)\s+)?{re.escape(m.represented_unit.lower())}\s+{aggregate}\b"))
    overall.extend(t.take(r"\b(?:for|in|across)\s+(?:the\s+)?sample\s+as\s+a\s+whole\b"))
    # Repeated category nouns are a per-level claim, even as a follow-up.
    singular = re.escape(m.stratum.noun.lower())
    every.extend(t.take(rf"\b{singular}[- ]by[- ]{singular}\b"))
    for x in every:
        _bind(r, t, "scope", x.start(), x.end())
        if x.groupdict().get("n") and _number(x["n"]) != k:
            r.ask("wrong_level_count", f"This selection has {k} {m.stratum.noun_plural}.")
    overall.extend(pooled)
    for x in (*overall, *across):
        _bind(r, t, "scope", x.start(), x.end())
    if every and overall:
        r.ask("multiple_assertions", "That makes two claims, one overall and one for every level. Check them one at a time.")
    r.scopes = (["overall"] if overall else []) + (["every_stratum"] if every else [])
    if across and not r.scopes:
        r.scopes = ["overall", "every_stratum"]
        r.ask("ambiguous_scope", f"Combine the counts for all {m.stratum.noun_plural}, or check each {m.stratum.noun} separately?")
    if not challenge and t.take(_MODAL):
        # "Could A be lower?" asks about a possibility. The observed result alone does not answer that.
        r.ask("modal_wording", "Do you mean what the records show, or whether it could happen if both had the same mix?")
        if not every and not across:
            r.scopes = ["overall", "exists_shared"]
    if t.find(rf"\bany\s+{noun}"):
        r.ask("ambiguous_any", f"Say whether you mean at least one {m.stratum.noun} or every {m.stratum.noun}.")


def _plain_rate(t: _Text, cue: re.Match) -> bool:
    """True for "a higher rate". In "on-time rate" the word before names a measure, and it is not one we know."""
    before = re.search(r"([^\W\d_]+)[\s-]+$", t.low[: cue.start()])
    return before is None or bool(re.fullmatch(rf"{_LT}|{_GT}|a|an|the|s|its|their|same|overall|better|worse|best|worst|of|in|had|has|with", before[1]))


def _metric(r: Reading, t: _Text, dataset: Dataset, base: Plan | None) -> None:
    m = dataset.manifest
    unit = re.escape(m.represented_unit.lower().removesuffix("s"))
    rate_cue = t.find(rf"\b(?:rates?|percentages?|fractions?|proportions?|proportional(?:ly)?|proportionately|shares?|likel(?:y|ihood))\b|\b(?:per|for\s+each)\s+{unit}\b")
    # "Count all levels together" describes aggregation, not the outcome unit.
    if r.scopes == ["overall"] and rate_cue:
        t.take(r"\b(?:count|counting|tally|tallying)\s+(?=\x02)")
    count_cue = t.take(r"\b(?:total\s+)?(?:raw\s+)?(?:number|count|counts|tally)(?:\s+of)?\b|\bhow\s+many\b")
    hits = []
    for concept in m.concepts:
        match = t.find(_phrase(concept.terms))
        if match and (base is None or concept.rate):  # an objection may mention traffic without changing measure
            hits.append((concept, match))
    # "delayed flights" names delays. The plain total only counts when nothing more specific is there.
    specific = [h for h in hits if h[0].rate] or hits
    if len(specific) > 1:
        r.metrics = [x for c, _ in specific for x in (c.rate, c.count) if x]
        r.ask("multiple_metrics", "That mentions more than one measure. Pick one.")
    elif specific:
        concept, match = specific[0]
        _bind(r, t, "metric", match.start(), match.end())
        in_points = r.magnitude is not None and r.magnitude.kind == "percentage_points"
        # "fewer delayed flights" says what is counted. "fewer delays" does not.
        names_count = m.origin != "user_supplied" and concept.count and t.find(rf"\b{re.escape(m.metrics[concept.count].label.lower())}\b")
        if rate_cue and count_cue:
            r.metrics = [x for x in (concept.rate, concept.count) if x]
            r.ask("ambiguous_metric", "Do you mean the number or the rate?")
        elif (rate_cue or in_points) and concept.rate:
            r.metrics = [concept.rate]
        elif (count_cue or names_count) and concept.count:
            r.metrics = [concept.count]
            if r.magnitude:  # sizes are only checked on rates, and one is never dropped quietly
                r.metrics = [x for x in (concept.rate, concept.count) if x]
                r.ask("count_magnitude", "Stated sizes can only be checked on rates. Pick the rate, or the count without a size.")
        else:
            r.metrics = [x for x in (concept.rate, concept.count) if x]
            if len(r.metrics) > 1 and base is None:
                r.ask("ambiguous_metric", "Do you mean the number or the rate?")
    elif rate_cue and base is None and _plain_rate(t, rate_cue):
        rates = {c.rate for c in m.concepts if c.rate}
        if len(rates) == 1:
            r.metrics = [rates.pop()]
            _bind(r, t, "metric", rate_cue.start(), rate_cue.end())
    if rate_cue:
        _bind(r, t, "metric", rate_cue.start(), rate_cue.end())
    for x in count_cue:
        _bind(r, t, "metric", x.start(), x.end())
    if not hits and rate_cue and not _plain_rate(t, rate_cue) and re.fullmatch(r"rates?", rate_cue.group()):
        r.ask("unknown_measure", "That rate is not a measure in this table. Check the column definitions or use a different table.")
    if not r.metrics and base is None:
        r.ask("missing_metric", "Say which measure to compare.")
    if base is not None:
        if r.metrics and base.metric not in r.metrics:
            r.ask("changes_metric", "A challenge keeps the same measure. Start a new investigation to change it.")
        r.metrics = []


def _direction(r: Reading, t: _Text) -> None:
    low, high = t.take(rf"\b{_LT}\b"), t.take(rf"\b{_GT}\b")
    for x in (*low, *high):
        _bind(r, t, "operator", x.start(), x.end())
    if low and high:
        r.ask("multiple_assertions", "That points in two directions. Check one comparison at a time.")
    elif len(low) + len(high) > 1:
        r.ask("multiple_assertions", "Check one comparison at a time.")
    elif low or high:
        r.operator = "lt" if low else "gt"
    # "win rate" names a measure. It is only known when the table says what it is.
    win = t.take(r"\b(?!(?:wins?|lead)\s+(?:rates?|percentages?|proportions?)\b)(?:wins?|won|leads?|led|beats?|ahead|better|best|outperform(?:s|ed)?)\b")
    win.extend(t.take(r"\b(?:have|has|had|hold|holds|held)\s+(?:an?|the)\s+(?:edge|advantage)\s+over\b"))
    lose = t.take(r"\b(?:loses?|lost|trails?|trailed|worse|worst)\b")
    if (win and lose) or (r.operator and (win or lose) and t.find(r"\b(?:and|or|but|while)\b|[.;:] +\S")):
        r.ask("multiple_assertions", "Check the numerical comparison and the claim about who won separately.")
    if (win or lose) and r.operator is None:
        r.win = True
        for x in (*win, *lose):
            _bind(r, t, "operator", x.start(), x.end())
        if lose:
            r.ask("ambiguous_direction", "Say whether the value should be higher or lower.")


def _strata(r: Reading, t: _Text, strata: list, dataset: Dataset, base: Plan | None) -> None:
    dimension = dataset.manifest.stratum
    leaving = r"\b(?:apart\s+from|other\s+than|exclud(?:ing|ed?|es)|without|except(?:\s+for)?|remov(?:ed?|ing)|drop(?:ped|ping)?|leav(?:e|ing)(?:\s+out)?|left\s+out|omit(?:ted|ting)?|ignor(?:ed?|ing)|minus|take\s+out)\b"
    # The level names have already been marked. Scope the phrasal verb to
    # those spans so "take a look at Seattle" never becomes an exclusion.
    marked = r"\x03+(?:(?:,\s*|\s+)(?:and\s+)?\x03+)*"
    phrasal = rf"\b(?:(?:take|took|taking|leave|leaving|left)\s+{marked}\s+out|set\s+{marked}\s+aside|strike\s+{marked}\s+from)\b"
    passive = rf"{marked}\s+(?:were\s+|was\s+)?(?:taken|left)\s+out\b"
    # Imperatives with a named level express exclusion. A question to cut a
    # rate or limit activity to one level must never silently drop the level.
    imperative = rf"^\s*(?:please\s+)?(?:forget|skip|discard|ignore|eliminate|exclude|disregard|cut)\s+(?:the\s+)?{marked}(?=\s+(?:from|out|for\s+(?:now|a\s+moment))\b|[.,?!]|$)"
    if not strata:
        if t.find(leaving):
            r.ask("missing_omission", f"Name the {dimension.noun} to leave out.")
        return
    values = list(dict.fromkeys(s[0] for s in strata))
    for _, start, end in strata:
        _bind(r, t, "filter", start, end)
    gone = t.take(imperative) or t.take(phrasal) or t.take(passive) or t.take(leaving)
    if gone and len(values) == 1:
        r.omit = values[0]
    elif gone:
        r.ask("multiple_omissions", f"Leave out one {dimension.noun} at a time.")
    elif base is not None:
        r.ask("changes_population", f"To look at one {dimension.noun} alone, start a new investigation with that filter.")
    else:
        if len(values) > 1 and re.search(r"\bor\b", t.low[strata[0][2]:strata[-1][1]]):
            r.ask("ambiguous_filter", "Do you want those levels pooled together? To test one alone, name just that level.")
        r.filters = [Filter(column=dimension.column, op="eq" if len(values) == 1 else "in", values=values)]


def _blockers(r: Reading, t: _Text, dataset: Dataset, *, challenge: bool) -> None:
    rules = [
        (r"[<>≤≥≠≈≲≳=~±]", "unsupported_comparator",
         "Write the comparison in words. Use exactly, at least or at most for a size."),
        (r"\b(?:before|after|until|since|outside)\s+\d{4}\b", "unknown_period",
         f"This dataset covers: {dataset.manifest.source_period}."),
        (r"(?<!\d)\.\d+", "unbound_number", "Use a leading zero for a decimal size, such as 0.5%."),
        (rf"\b{re.escape(dataset.manifest.stratum.noun_plural)}\s+[a-z]\b", "unbound_scope",
         "Select the named levels in the comparison editor."),
        (r"\b(?:because|causes?|caused|causing|due\s+to|why|reasons?|discriminat\w*|bias(?:ed)?|thanks\s+to|led\s+to|(?:switching|changing)\s+to\b.+?\bwill)\b", "causal",
         "The sample can show a difference, not why it happened. Pick a descriptive comparison."),
        (r"\b(?:not|never|no|none|neither|nor|cannot)\b|n't\b", "negation",
         "Negative wording can be read more than one way. Pick the comparison you mean."),
        (r"\b(?:most|many|several|majority|usually|typically|generally|sometimes|almost|nearly|consistently|on\s+average|always|some|significant(?:ly)?)\b",
         "unsupported_qualifier", "That qualifier cannot be checked here. Choose overall or every level."),
    ]
    if not challenge:
        rules.append((r"\b(?:but|while|although|though|whereas|however|yet)\b|;", "multiple_assertions",
                      "That makes more than one claim. Check them one at a time."))
        rules.append((r"\b(?:today|now|currently|current|(?:this|last|next)\s+(?:year|month|week|quarter))\b", "unknown_period",
                      f"This dataset covers: {dataset.manifest.source_period}."))
    for pattern, code, message in rules:
        if t.find(pattern):
            r.ask(code, message)


def _leftover_numbers(r: Reading, t: _Text, dataset: Dataset) -> None:
    group = _nouns(dataset.manifest.group)
    t.take(rf"\b(?:both|two|2)\s+{group}")
    for match in re.finditer(rf"(?<![\w.]){_NUM}", t.low):
        token = match.group()
        if token in dataset.manifest.period_tokens:
            _bind(r, t, "period", match.start(), match.end())
        elif re.fullmatch(r"1[5-9]\d\d|20\d\d", token):
            r.ask("unknown_period", f"This dataset covers: {dataset.manifest.source_period}.")
        elif token != "one":  # noqa: S105
            r.ask("unbound_number", f"It is not clear what \u201c{token}\u201d refers to.")


# --- from a reading to plans -----------------------------------------------------------------


def _operator(r: Reading, dataset: Dataset, metric: str) -> str | None:
    if r.neutral:
        return "compare"
    if r.operator:
        return r.operator
    if r.win:
        return {"lower": "lt", "higher": "gt"}.get(dataset.manifest.metrics[metric].desirable or "")
    return None


def _plan(r: Reading, dataset: Dataset, metric: str, scope: str, operator: str) -> Plan | None:
    m = dataset.manifest
    first, second = m.group.categories[0].value, m.group.categories[1].value
    shared = scope in SHARED_SCOPES
    try:
        plan = Plan(
            dataset_id=m.dataset_id, dimension=m.group.column, stratify_by=m.stratum.column,
            group_a=r.subject or first, group_b=r.reference or second, metric=metric, operator=operator,  # type: ignore[arg-type]
            scope=scope, filters=r.filters,  # type: ignore[arg-type]
            magnitude=r.magnitude if scope == "overall" and operator != "compare" and m.metrics[metric].kind == "rate" else None,
            minimum_share=Rational.of(r.floor or Fraction(0)) if shared else None,
        )
        if r.omit:
            plan = plan.replace(filters=[omission_filter(dataset, plan, r.omit)])
        return validate_plan(plan, dataset)
    except (RowproofError, ValueError):
        return None


@dataclass(frozen=True)
class Interpretation:
    plan: Plan | None
    issues: list[Issue]
    options: list[Plan]


def needs_rewrite(issues: list[Issue]) -> bool:
    """An alternative comparison would discard an explicit part of the request."""
    return any(i.code in {"unsupported_interval", "unknown_measure", "unsupported_route", "ambiguous_direction"} for i in issues)


def interpret(r: Reading, dataset: Dataset) -> Interpretation:
    """A single plan when the wording settles it, otherwise the issues and plans to choose from."""
    m = dataset.manifest
    issues = list(r.issues)
    if needs_rewrite(issues):
        return Interpretation(None, issues, [])
    metrics = r.metrics or list(dict.fromkeys(x for c in m.concepts for x in (c.rate, c.count) if x))
    scopes = r.scopes or ["overall"]
    operators = {metric: _operator(r, dataset, metric) for metric in metrics}
    if any(i.code in UNNAMED for i in issues):
        # The named comparison does not exist here. Offer a neutral one, never a direction nobody asserted.
        operators = dict.fromkeys(metrics, "compare")
    if not issues and len(metrics) == len(scopes) == 1:
        operator = operators[metrics[0]]
        if operator is None:
            issues.append(Issue("missing_direction", "Say whether the value is lower or higher."))
        else:
            plan = _plan(r, dataset, metrics[0], scopes[0], operator)
            if plan is None or (r.magnitude and plan.magnitude is None):
                issues.append(Issue("unsupported_combination", "That combination cannot be checked. Pick one of these instead."))
            else:
                return Interpretation(plan, [], [])
    options: list[Plan] = []
    for scope in scopes:
        for metric in metrics:
            chosen = operators[metric]
            directions = [chosen] if chosen else ["lt", "gt"] if scope in SHARED_SCOPES else ["compare"]
            for operator in directions:
                plan = _plan(r, dataset, metric, scope, operator)
                if plan and plan not in options:
                    options.append(plan)
    return Interpretation(None, issues, options[:MAX_OPTIONS])


def conflicts(r: Reading, plan: Plan, dataset: Dataset) -> list[Issue]:
    """Why a proposed plan disagrees with the words. Empty means every phrase we can read is honoured."""
    out = list(r.issues)

    def check(ok: bool, code: str, message: str) -> None:
        if not ok:
            out.append(Issue(code, message))

    if r.subject and r.reference:
        pair = (plan.group_a, plan.group_b)
        same = {*pair} == {r.subject, r.reference} if plan.operator == "compare" else pair == (r.subject, r.reference)
        check(same, "group_mismatch", "The plan compares different groups.")
    if r.metrics:
        check(plan.metric in r.metrics, "metric_mismatch", "The plan uses a different measure.")
    expected = _operator(r, dataset, plan.metric) if plan.metric in dataset.manifest.metrics else None
    if expected:
        check(plan.operator == expected, "direction_mismatch", "The plan changes the direction.")
    check(plan.scope in (r.scopes or ["overall"]), "scope_mismatch", "The plan changes the scope.")
    check(plan.magnitude == r.magnitude, "magnitude_mismatch", "The plan changes or drops a stated size.")
    if plan.minimum_share is not None:
        check(plan.minimum_share.fraction() == (r.floor or 0), "floor_mismatch", "The plan changes the minimum share.")
    else:
        check(r.floor is None, "floor_mismatch", "The plan drops the minimum share.")
    wanted = r.filters
    if r.omit:
        wanted = [omission_filter(dataset, plan.replace(filters=[]), r.omit)]
    ours = {v for f in wanted for v in f.values}
    theirs = {v for f in plan.filters for v in f.values}
    check(ours == theirs, "filter_mismatch", "The plan changes which records are included.")
    return out


@dataclass(frozen=True)
class ChallengeReading:
    change: Change | None
    issues: list[Issue]
    options: list[Change]


def read_challenge(text: str, dataset: Dataset, base: Plan) -> tuple[Reading, ChallengeReading]:
    """Resolve an objection against the approved plan into one permitted change, or a question."""
    r = read(text, dataset, base)
    issues = list(r.issues)
    if needs_rewrite(issues):
        return r, ChallengeReading(None, issues, [])
    operator = r.operator
    if operator is None and (r.win or r.neutral):
        operator = {"lower": "lt", "higher": "gt"}.get(dataset.manifest.metrics[base.metric].desirable or "")
        if operator is None and base.operator == "compare":
            issues.append(Issue("missing_direction", "Say whether the value should be lower or higher."))
    if operator and r.subject == base.group_b:
        operator = {"lt": "gt", "gt": "lt"}[operator]  # B lower is the same as A higher
    if operator is None and base.operator != "compare":
        operator = base.operator
    floor = Rational.of(r.floor) if r.floor is not None else None

    if r.magnitude is not None:
        issues.append(Issue("challenge_magnitude", "A challenge cannot set a size. Edit the claim to check a size separately."))
    if operator and operator != base.operator and (r.omit is not None or (floor is not None and not r.scopes)):
        issues.append(Issue("changed_direction", "This change keeps the original direction. Edit the claim to change direction first."))
    changes: list[Change] = []
    if r.omit is not None:
        if r.floor is not None or r.scopes:
            issues.append(Issue("combined_change", "Test an omission and a shared mix separately."))
        changes = [Change(omit_stratum=r.omit)]
    elif r.scopes:
        changes = [
            Change(scope=scope, operator=operator, minimum_share=floor if scope in SHARED_SCOPES else None)  # type: ignore[arg-type]
            for scope in r.scopes
        ]
    elif floor is not None:
        if base.scope in SHARED_SCOPES:
            changes = [Change(minimum_share=floor)]
        else:
            issues.append(Issue("floor_without_mix", "Ask about a shared mix first, then set its minimum share."))
            if operator:
                changes = [Change(scope=s, operator=operator, minimum_share=floor) for s in ("exists_shared", "every_shared")]  # type: ignore
    elif operator and any(i.code == "unsupported_precision" for i in issues) and dataset.metric(base).kind == "rate":
        # A minimum share was requested, but could not be represented. Offer the two
        # unrestricted questions explicitly, without applying an invented threshold.
        changes = [Change(scope=s, operator=operator) for s in ("exists_shared", "every_shared")]  # type: ignore[arg-type]
    else:
        issues.append(Issue("no_change_found", "Ask about a shared mix, a minimum share or leaving one level out."))

    usable, refusals = [], []
    for change in changes:
        try:
            apply_change(dataset, base, change)
            usable.append(change)
        except RowproofError as exc:
            if exc.code == "magnitude_would_be_dropped":
                usable.append(change.model_copy(update={"drop_magnitude": True}))
            refusals.append(Issue(exc.code, exc.message))
    issues += refusals
    if not issues and len(usable) == 1:
        return r, ChallengeReading(usable[0], [], [])
    return r, ChallengeReading(None, issues, usable)


def challenge_conflicts(local: ChallengeReading, r: Reading, change: Change, dataset: Dataset, base: Plan) -> list[Issue]:
    """A model's change must lead to the same plan the words do, whenever the words settle it."""
    if local.issues:
        return list(local.issues)
    if local.change is None:
        return [Issue("unresolved", "The objection could not be confirmed.")]
    try:
        same = apply_change(dataset, base, change) == apply_change(dataset, base, local.change)
    except RowproofError as exc:
        return [Issue(exc.code, exc.message)]
    return [] if same else [Issue("change_mismatch", "The proposed change does not match the objection.")]


def option_label(dataset: Dataset, plan: Plan) -> str:
    metric = dataset.manifest.metrics[plan.metric]
    unit = "compares rates" if metric.kind == "rate" else "compares raw counts"
    return f"{assertion_text(dataset.manifest, plan)} ({unit})"


__all__ = ["Issue", "Reading", "challenge_conflicts", "conflicts", "interpret", "option_label", "read", "read_challenge"]
