"""
Deterministic grading rules for the v3 exam engine.

Pure Python — no Django imports — so the rules can be unit tested anywhere
(``python -m unittest siteapp.tests.test_grading_rules``) and reused by the
web exam engine, the mobile API and the classroom assignments.

Every function returns a *fraction* in [0, 1] (or a dict that contains one);
the caller multiplies by the question's marks.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, List, Optional, Sequence

LETTERS = "ABCDEF"


# --------------------------------------------------------------------------
# Normalisation helpers
# --------------------------------------------------------------------------

def normalize(text: Optional[str], case_sensitive: bool = False) -> str:
    """Trim, collapse whitespace, strip accents & trailing punctuation."""
    if text is None:
        return ""
    t = unicodedata.normalize("NFKC", str(text)).strip()
    t = re.sub(r"\s+", " ", t)
    t = t.rstrip(".;,")
    return t if case_sensitive else t.lower()


def split_lines(text: Optional[str]) -> List[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def parse_letters(value: Optional[str]) -> List[str]:
    """'a, C' / 'A|c' / '["A","C"]' / 'AC' -> ['A', 'C'] (sorted, unique)."""
    if not value:
        return []
    raw = str(value).upper()
    found = re.findall(r"[A-F]", raw)
    # Only accept if the string is made of letters + separators (avoid
    # treating option *text* such as "CPU" as letters C,P,U).
    leftover = re.sub(r"[A-F\s,;|\[\]\"'/]", "", raw)
    if leftover:
        return []
    return sorted(set(found))


# --------------------------------------------------------------------------
# Objective question types
# --------------------------------------------------------------------------

def grade_mcq(answer: str, correct: str, options: Optional[dict] = None) -> float:
    """
    Single choice. ``answer`` is the chosen letter (a-f). ``correct`` may be a
    letter or the full text of the correct option (legacy data).
    ``options`` maps letters -> option text, used for the text fallback.
    """
    a = normalize(answer)
    c = normalize(correct)
    if not a or not c:
        return 0.0
    if len(c) == 1 and c.upper() in LETTERS:
        return 1.0 if a == c else 0.0
    # correct stored as option text
    if options:
        chosen_text = normalize(options.get(a.upper(), ""))
        if chosen_text and chosen_text == c:
            return 1.0
    return 1.0 if a == c else 0.0


def grade_true_false(answer: str, correct: str) -> float:
    truthy = {"true", "t", "yes", "1"}
    falsy = {"false", "f", "no", "0"}
    a, c = normalize(answer), normalize(correct)
    if a in truthy and c in truthy:
        return 1.0
    if a in falsy and c in falsy:
        return 1.0
    return 0.0


def grade_multi_select(answer: str, correct: str, option_count: int = 4) -> float:
    """
    Choose-all-that-apply with partial credit:
    score = max(0, (right picks - wrong picks) / number of correct options).
    """
    chosen = set(parse_letters(answer))
    right = set(parse_letters(correct))
    if not right or not chosen:
        return 0.0
    hits = len(chosen & right)
    misses = len(chosen - right)
    return max(0.0, min(1.0, (hits - misses) / len(right)))


def grade_fill_blank(answer: str, correct: str, accepted: Iterable[str] = (),
                     case_sensitive: bool = False) -> float:
    """
    Exact (normalised) match against the key or any accepted alternative.
    Multiple blanks: separate answers with '||' in both key and response;
    each blank is worth an equal share. Alternatives for a blank use '|'.
    """
    if "||" in (correct or ""):
        keys = [k.strip() for k in correct.split("||")]
        parts = [p.strip() for p in (answer or "").split("||")]
        if not keys:
            return 0.0
        got = 0
        for i, key in enumerate(keys):
            given = parts[i] if i < len(parts) else ""
            options = [normalize(x, case_sensitive) for x in key.split("|") if x.strip()]
            if normalize(given, case_sensitive) in options:
                got += 1
        return got / len(keys)

    given = normalize(answer, case_sensitive)
    if not given:
        return 0.0
    candidates = [correct or ""] + list(accepted or [])
    expanded = []
    for cand in candidates:
        expanded.extend(cand.split("|"))
    return 1.0 if given in {normalize(x, case_sensitive) for x in expanded if x.strip()} else 0.0


_NUM_RE = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def parse_number(value) -> Optional[float]:
    if value is None:
        return None
    s = str(value).replace(",", "").strip()
    if "/" in s:  # simple fractions like 3/4
        try:
            num, den = s.split("/", 1)
            return float(num) / float(den)
        except (ValueError, ZeroDivisionError):
            pass
    m = _NUM_RE.search(s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def grade_numeric(answer, correct, tolerance: float = 0.0, accepted: Iterable[str] = ()) -> float:
    given = parse_number(answer)
    if given is None:
        return 0.0
    tol = abs(float(tolerance or 0)) or 1e-9
    for key in [correct] + list(accepted or []):
        target = parse_number(key)
        if target is not None and abs(given - target) <= tol:
            return 1.0
    return 0.0


# --------------------------------------------------------------------------
# Code output comparison (test cases)
# --------------------------------------------------------------------------

def outputs_match(actual: Optional[str], expected: Optional[str]) -> bool:
    """Compare program output ignoring trailing spaces / blank lines / CRLF."""
    def clean(s):
        lines = [ln.rstrip() for ln in (s or "").replace("\r\n", "\n").split("\n")]
        while lines and not lines[-1]:
            lines.pop()
        while lines and not lines[0]:
            lines.pop(0)
        return "\n".join(lines)
    a, e = clean(actual), clean(expected)
    if a == e:
        return True
    # numeric tolerance for single-number outputs (e.g. 3.0 vs 3)
    na, ne = parse_number(a), parse_number(e)
    if na is not None and ne is not None and _NUM_RE.fullmatch(a.strip() or "x") and _NUM_RE.fullmatch(e.strip() or "x"):
        return abs(na - ne) <= 1e-6
    return False


def score_test_results(results: Sequence[dict]) -> float:
    """results: [{"passed": bool, "weight": number}] -> weighted fraction."""
    if not results:
        return 0.0
    total = sum(float(r.get("weight", 1) or 1) for r in results)
    if total <= 0:
        return 0.0
    got = sum(float(r.get("weight", 1) or 1) for r in results if r.get("passed"))
    return got / total


# --------------------------------------------------------------------------
# Offline subjective fallback (no AI available)
# --------------------------------------------------------------------------

_STOP = {
    "the", "and", "for", "that", "this", "with", "are", "was", "were", "from", "into",
    "have", "has", "its", "it's", "you", "your", "can", "will", "which", "when", "what",
    "there", "their", "they", "them", "then", "than", "also", "such", "used", "use",
}


def keyword_overlap(student: str, reference: str) -> float:
    """Share of the reference's key terms that appear in the student answer."""
    s = normalize(student)
    r = normalize(reference)
    if not s or not r:
        return 0.0
    if s == r:
        return 1.0
    ref_words = {w for w in re.findall(r"[a-z0-9_#+]+", r) if len(w) > 2 and w not in _STOP}
    if not ref_words:
        return 1.0 if r in s else 0.0
    stu_words = set(re.findall(r"[a-z0-9_#+]+", s))
    # light stemming: treat 'loops' ~ 'loop'
    def stem(w):
        return w[:-1] if len(w) > 4 and w.endswith("s") else w
    ref_st = {stem(w) for w in ref_words}
    stu_st = {stem(w) for w in stu_words}
    return len(ref_st & stu_st) / len(ref_st)


def offline_subjective_fraction(student: str, reference: str) -> float:
    """Generous-but-bounded keyword score used only when every AI provider fails."""
    ratio = keyword_overlap(student, reference)
    if not (student or "").strip():
        return 0.0
    # Very short answers to long references can't be complete.
    s_len, r_len = len((student or "").split()), max(1, len((reference or "").split()))
    if s_len < r_len * 0.25:
        ratio *= 0.6
    return round(min(1.0, ratio), 3)


# --------------------------------------------------------------------------
# Dispatcher + marks
# --------------------------------------------------------------------------

def grade_objective(qtype: str, answer: str, correct: str, *, options: Optional[dict] = None,
                    accepted: Iterable[str] = (), case_sensitive: bool = False,
                    tolerance: float = 0.0) -> Optional[float]:
    """Return a fraction for objective types, or None for subjective types."""
    if qtype == "mcq":
        return grade_mcq(answer, correct, options)
    if qtype == "true_false":
        return grade_true_false(answer, correct)
    if qtype == "multi_select":
        return grade_multi_select(answer, correct)
    if qtype == "fill_blank":
        return grade_fill_blank(answer, correct, accepted, case_sensitive)
    if qtype == "numeric":
        return grade_numeric(answer, correct, tolerance, accepted)
    return None


def marks_for(fraction: float, marks: float, *, answered: bool,
              negative_pct: float = 0.0, objective: bool = True) -> float:
    """Convert a fraction to marks, applying negative marking to wrong objective answers."""
    fraction = max(0.0, min(1.0, float(fraction or 0)))
    earned = round(fraction * float(marks), 2)
    if objective and answered and fraction == 0 and negative_pct:
        earned = -round(float(marks) * float(negative_pct) / 100.0, 2)
    return earned
