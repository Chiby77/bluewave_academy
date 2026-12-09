"""
Prompt -> diagram engine (Mermaid).

``generate_diagram(prompt, kind)`` asks the AI chain for Mermaid source and
validates it; when no AI provider answers (or the answer is unusable) it falls
back to a deterministic generator so students always get a diagram.

Pure Python except for the lazy ``ai_engine`` import.
"""

from __future__ import annotations

import re
from typing import List, Tuple

HEADERS = {
    "erd": "erDiagram",
    "flowchart": "flowchart TD",
    "dfd": "flowchart LR",
    "sequence": "sequenceDiagram",
    "class": "classDiagram",
    "state": "stateDiagram-v2",
    "mindmap": "mindmap",
    "gantt": "gantt",
}

VALID_STARTS = (
    "erDiagram", "flowchart", "graph", "sequenceDiagram", "classDiagram", "stateDiagram",
    "mindmap", "gantt", "timeline", "journey", "pie",
)

GUIDES = {
    "erd": (
        "Produce a Mermaid erDiagram. Use UPPER_SNAKE entity names, list attributes as `type name PK|FK` "
        "(e.g. `int student_id PK`), include every primary and foreign key, and use correct crow's-foot "
        "cardinalities (||--o{, }o--o{, ||--||) with a short verb label in quotes. Resolve many-to-many "
        "relationships with an associative entity."
    ),
    "flowchart": (
        "Produce a Mermaid `flowchart TD`. Use standard flowchart symbols: ([Start]) / ([End]) terminators, "
        "[/Input or Output/] parallelograms, [Process] rectangles, {Decision?} diamonds with Yes/No labelled "
        "edges, and [[Subroutine]] for predefined processes. Node ids must be short alphanumerics."
    ),
    "dfd": (
        "Produce a Mermaid `flowchart LR` data-flow diagram: external entities as [Entity], processes as "
        "((1.0 Process)), data stores as [(D1 Store)], and label every arrow with the data that flows."
    ),
    "sequence": "Produce a Mermaid sequenceDiagram with participants/actors, ->> calls, -->> returns, alt/loop blocks where useful.",
    "class": "Produce a Mermaid classDiagram with attributes (+/-/# visibility, types), methods and relationships (<|--, *--, o--, -->) with multiplicities.",
    "state": "Produce a Mermaid stateDiagram-v2 with [*] start/end, labelled transitions and composite states where useful.",
    "mindmap": "Produce a Mermaid mindmap with a single root((Topic)) and 2-3 levels of concise branches.",
    "gantt": "Produce a Mermaid gantt chart with dateFormat YYYY-MM-DD, sections and tasks with ids, dates and durations.",
}


def clean_source(text: str) -> str:
    """Strip markdown fences / chatter and return bare Mermaid."""
    if not text:
        return ""
    t = text.strip()
    fence = re.search(r"```(?:mermaid)?\s*([\s\S]*?)```", t)
    if fence:
        t = fence.group(1).strip()
    lines = t.splitlines()
    # drop leading prose until a valid diagram keyword
    for i, line in enumerate(lines):
        if line.strip().startswith(VALID_STARTS):
            lines = lines[i:]
            break
    else:
        return ""
    return "\n".join(line.rstrip() for line in lines).strip()


def looks_valid(src: str, kind: str) -> bool:
    if not src or len(src) < 12:
        return False
    head = src.lstrip().split("\n", 1)[0].strip()
    if not head.startswith(VALID_STARTS):
        return False
    want = HEADERS.get(kind, "").split(" ")[0]
    if kind in ("flowchart", "dfd"):
        return head.startswith(("flowchart", "graph"))
    return head.startswith(want) if want else True


# ---------------------------------------------------------------------------
# Deterministic fallbacks
# ---------------------------------------------------------------------------

_STOP = {
    "a", "an", "the", "and", "or", "of", "for", "to", "in", "on", "with", "by", "is", "are", "be", "that",
    "this", "each", "every", "can", "may", "must", "has", "have", "many", "one", "system", "database",
    "diagram", "erd", "draw", "create", "make", "design", "show", "model", "entity", "entities",
    "relationship", "relationships", "which", "who", "where", "their", "its", "also", "into", "from",
    "at", "as", "it", "they", "them", "should", "will", "need", "needs", "using", "use", "simple",
    "school", "management", "manage", "flowchart", "flow", "chart", "please", "me", "i", "we",
}

_ATTRS = {
    "student": ["string name", "string email", "date date_of_birth"],
    "course": ["string title", "int credits"],
    "lecturer": ["string name", "string department"],
    "teacher": ["string name", "string subject"],
    "book": ["string title", "string isbn", "int year"],
    "member": ["string name", "string phone"],
    "loan": ["date loan_date", "date due_date"],
    "customer": ["string name", "string email", "string phone"],
    "order": ["date order_date", "decimal total"],
    "product": ["string name", "decimal price", "int stock"],
    "payment": ["decimal amount", "date paid_on", "string method"],
    "employee": ["string name", "string role", "decimal salary"],
    "department": ["string name"],
    "patient": ["string name", "date date_of_birth"],
    "doctor": ["string name", "string specialty"],
    "appointment": ["datetime scheduled_for", "string status"],
    "room": ["string number", "int capacity"],
    "exam": ["string title", "date exam_date", "int total_marks"],
    "result": ["int score", "string grade"],
    "enrollment": ["date enrolled_on", "string status"],
    "supplier": ["string name", "string contact"],
    "invoice": ["date issued_on", "decimal amount"],
}


def _singular(word: str) -> str:
    w = word.lower()
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith(("sses", "xes", "ches", "shes")):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def _entities(prompt: str) -> List[str]:
    words = re.findall(r"[A-Za-z][A-Za-z_]+", prompt)
    seen, out = set(), []
    for w in words:
        s = _singular(w)
        if s in _STOP or len(s) < 3 or s in seen:
            continue
        # prefer nouns we know, but accept capitalised words and anything after 'entities:'
        if s in _ATTRS or w[0].isupper() or len(out) < 2:
            seen.add(s)
            out.append(s)
        if len(out) >= 7:
            break
    return out or ["entity_a", "entity_b"]


def _rels(prompt: str, ents: List[str]) -> List[Tuple[str, str, str, str]]:
    p = prompt.lower()

    def one_to_many(a, b):
        m = re.search(rf"\b{a}s?\b\s+(?:can\s+)?(\w+)\s+(?:many|multiple|several|one or more|zero or more)\s+{b}s?\b", p)
        return m.group(1) if m else None

    def one_to_one(a, b):
        return re.search(rf"\b{a}s?\b\s+(?:has|have)\s+(?:one|a|an|exactly one)\s+{b}\b", p)

    rels, pairs = [], set()
    for a in ents:
        for b in ents:
            if a == b or tuple(sorted((a, b))) in pairs:
                continue
            ab, ba = one_to_many(a, b), one_to_many(b, a)
            if ab and ba:
                rels.append((a, "}o--o{", b, ab))
            elif ab:
                rels.append((a, "||--o{", b, ab))
            elif ba:
                rels.append((b, "||--o{", a, ba))
            elif one_to_one(a, b):
                rels.append((a, "||--||", b, "has"))
            else:
                continue
            pairs.add(tuple(sorted((a, b))))
    linked = {x for r in rels for x in (r[0], r[2])}
    for i, e in enumerate(ents):
        if e not in linked:
            anchor = ents[i - 1] if i > 0 else (ents[1] if len(ents) > 1 else None)
            if anchor:
                rels.append((anchor, "||--o{", e, "has"))
                linked.update({anchor, e})
    return rels


def fallback_erd(prompt: str) -> str:
    ents = _entities(prompt)
    rels = _rels(prompt, ents)
    fks = {}
    for a, card, b, _ in rels:
        if card == "||--o{":
            fks.setdefault(b, []).append(a)
        elif card == "||--||":
            fks.setdefault(b, []).append(a)
    lines = ["erDiagram"]
    for a, card, b, label in rels:
        if card == "}o--o{":
            link = f"{a}_{b}"
            lines.append(f'    {a.upper()} ||--o{{ {link.upper()} : "has"')
            lines.append(f'    {b.upper()} ||--o{{ {link.upper()} : "has"')
        else:
            lines.append(f'    {a.upper()} {card} {b.upper()} : "{label}"')
    for e in ents:
        lines.append(f"    {e.upper()} {{")
        lines.append(f"        int {e}_id PK")
        for attr in _ATTRS.get(e, ["string name"]):
            lines.append(f"        {attr}")
        for parent in fks.get(e, []):
            lines.append(f"        int {parent}_id FK")
        lines.append("    }")
    for a, card, b, _ in rels:
        if card == "}o--o{":
            link = f"{a}_{b}".upper()
            lines += [f"    {link} {{", f"        int {a}_id FK", f"        int {b}_id FK", "    }"]
    return "\n".join(lines)


def _label(text: str) -> str:
    t = re.sub(r'["\[\]{}()|<>]', "", text).strip().rstrip(".")
    return (t[:1].upper() + t[1:])[:60] if t else "Step"


def fallback_flowchart(prompt: str) -> str:
    raw = re.split(r"(?:\.\s+|;|\n|,\s*then\s+|\bthen\b|\bafter that\b|\bfinally\b|->)", prompt, flags=re.I)
    steps = [s.strip(" ,") for s in raw if s and len(s.strip(" ,")) > 2]
    steps = [s for s in steps if not re.match(r"^(draw|create|make|design)\b.*\bflow ?chart\b", s, re.I)] or steps
    if not steps:
        steps = ["Process input"]
    lines = ["flowchart TD", "    S([Start])"]
    prev = "S"
    n = 0
    for step in steps[:12]:
        n += 1
        nid = f"N{n}"
        cond = re.match(r"^(?:if|check if|check whether|whether)\s+(.+?)(?:\s*,?\s*(?:otherwise|else)\s+(.+))?$", step, re.I)
        io = re.match(r"^(?:input|enter|read|get|accept|output|print|display|show)\b", step, re.I)
        if cond:
            lines.append(f"    {nid}{{{_label(cond.group(1))}?}}")
            lines.append(f"    {prev} --> {nid}")
            if cond.group(2):
                alt = f"A{n}"
                lines.append(f"    {alt}[{_label(cond.group(2))}]")
                lines.append(f"    {nid} -- No --> {alt}")
                lines.append(f"    {alt} --> E([End])")
            prev = nid + " -- Yes"
            continue
        shape = f"[/{_label(step)}/]" if io else f"[{_label(step)}]"
        lines.append(f"    {nid}{shape}")
        lines.append(f"    {prev} --> {nid}")
        prev = nid
    lines.append("    E([End])")
    lines.append(f"    {prev} --> E")
    return "\n".join(lines)


def fallback_generic(prompt: str, kind: str) -> str:
    topic = _label(prompt)[:40] or "Topic"
    if kind == "mindmap":
        parts = [p.strip() for p in re.split(r",|\band\b", prompt) if p.strip()][:6]
        body = "\n".join(f"    {_label(p)}" for p in parts[1:]) or "    Idea"
        return f"mindmap\n  root(({topic}))\n{body}"
    if kind == "sequence":
        return ("sequenceDiagram\n    actor Student\n    participant System\n    participant Database\n"
                "    Student->>System: Request\n    System->>Database: Query\n    Database-->>System: Data\n"
                "    System-->>Student: Response")
    if kind == "class":
        ents = _entities(prompt)[:4]
        lines = ["classDiagram"]
        for e in ents:
            name = e.title().replace("_", "")
            lines += [f"    class {name} {{", f"        +int id", f"        +String name", f"        +save()", "    }"]
        for a, b in zip(ents, ents[1:]):
            lines.append(f'    {a.title().replace("_", "")} "1" --> "*" {b.title().replace("_", "")}')
        return "\n".join(lines)
    if kind == "state":
        return "stateDiagram-v2\n    [*] --> Idle\n    Idle --> Active: start\n    Active --> Idle: stop\n    Active --> [*]: finish"
    if kind == "gantt":
        return ("gantt\n    title " + topic + "\n    dateFormat YYYY-MM-DD\n    section Plan\n"
                "    Research      :a1, 2026-01-05, 7d\n    Design        :a2, after a1, 5d\n"
                "    section Build\n    Implement     :a3, after a2, 14d\n    Test          :a4, after a3, 5d")
    return fallback_flowchart(prompt)


def fallback(prompt: str, kind: str) -> str:
    if kind == "erd":
        return fallback_erd(prompt)
    if kind in ("flowchart", "dfd"):
        src = fallback_flowchart(prompt)
        return src.replace("flowchart TD", "flowchart LR", 1) if kind == "dfd" else src
    return fallback_generic(prompt, kind)


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------

def generate_diagram(prompt: str, kind: str = "flowchart", current: str = "") -> Tuple[str, str]:
    """Return (mermaid_source, engine_label)."""
    kind = kind if kind in HEADERS else "flowchart"
    prompt = (prompt or "").strip()[:4000]
    system = (
        "You are an expert systems analyst and diagram designer for a computer science academy. "
        "You output ONLY Mermaid diagram source code — no markdown fences, no explanations. "
        "Diagrams must be syntactically valid for Mermaid v11, complete, well-labelled and textbook-correct "
        "(as expected in O-Level / A-Level / university Computer Science). "
        + GUIDES.get(kind, "")
    )
    user = f"Diagram type: {kind}\nRequirement:\n{prompt}"
    if current:
        user += f"\n\nModify this existing diagram according to the requirement (keep what still applies):\n{current[:6000]}"
    try:
        from .ai_engine import ai_chat
        res = ai_chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.2, max_tokens=2500,
        )
        if res:
            src = clean_source(res.text)
            if looks_valid(src, kind):
                return src, res.label
    except Exception:  # noqa: BLE001
        pass
    return fallback(prompt, kind), "offline-template"
