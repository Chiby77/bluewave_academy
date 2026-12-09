"""
Bluewave Exam Engine v3.

Owns the whole life-cycle of an exam attempt:

    policy  ->  start / resume  ->  autosave  ->  proctor events  ->  submit  ->  grade  ->  results

Design rules
------------
* The server is the source of truth for time: every attempt carries a
  ``deadline``; late submissions are accepted but marked ``auto_submitted``
  and answers saved after the deadline (+ grace) are ignored.
* Question order / random pools / option order are frozen per attempt, so a
  refresh never reshuffles a student's paper.
* Grading never fails an attempt: objective types are graded deterministically
  (``grading_rules``), programming questions run hidden test cases on the code
  sandbox, written answers go through the AI provider chain, and when every AI
  provider is down a keyword fallback flags the answer for review.
"""

from __future__ import annotations

import logging
import random
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Iterable, List, Optional

from django.db import transaction
from django.utils import timezone

from . import grading_rules as rules
from .models import Answer, Exam, ExamAttempt, ExamGrading, Question

log = logging.getLogger("siteapp.exam_engine")

GRACE_SECONDS = 30          # network latency allowance after the deadline
MAX_ANSWER_CHARS = 60_000   # hard cap per answer (code / essays)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def client_ip(request) -> Optional[str]:
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR")
    return ip or None


def _dec(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def finished_attempts(exam: Exam, student):
    return ExamAttempt.objects.filter(student=student, exam=exam, status__in=["submitted", "graded"])


def policy(exam: Exam, student) -> Dict:
    """Everything the UI needs to decide what a student may do with an exam."""
    finished = list(finished_attempts(exam, student).order_by("-attempt_number"))
    in_progress = ExamAttempt.objects.filter(student=student, exam=exam, status="in_progress").first()
    allowed = exam.attempts_allowed()
    remaining = None if allowed is None else max(0, allowed - len(finished))
    classroom_ok = True
    if exam.classroom_id and not (student.is_staff or exam.classroom.enrollments.filter(
            student=student, is_active=True).exists()):
        classroom_ok = False
    return {
        "finished_count": len(finished),
        "last_finished": finished[0] if finished else None,
        "in_progress": in_progress,
        "allowed": allowed,
        "remaining": remaining,
        "classroom_ok": classroom_ok,
        "can_start": bool(in_progress) or (classroom_ok and exam.is_available() and (remaining is None or remaining > 0)),
    }


# ---------------------------------------------------------------------------
# Starting / resuming
# ---------------------------------------------------------------------------

def _freeze_paper(exam: Exam) -> (List[int], Dict[str, List[str]]):
    questions = list(exam.questions.all().order_by("order", "id"))
    ids = [q.id for q in questions]
    if exam.question_pool_size and exam.question_pool_size < len(ids):
        ids = random.sample(ids, exam.question_pool_size)
        # keep the author's order inside the pool unless shuffling is on
        if not exam.shuffle_questions:
            pos = {q.id: i for i, q in enumerate(questions)}
            ids.sort(key=lambda i: pos[i])
    if exam.shuffle_questions:
        random.shuffle(ids)
    option_orders = {}
    if exam.shuffle_options:
        by_id = {q.id: q for q in questions}
        for qid in ids:
            q = by_id[qid]
            if q.question_type in ("mcq", "multi_select"):
                letters = [letter for letter, _ in q.get_choices]
                random.shuffle(letters)
                option_orders[str(qid)] = letters
    return ids, option_orders


def ensure_paper(attempt: ExamAttempt) -> ExamAttempt:
    """Backfill engine state for attempts created by the old system."""
    changed = []
    if not attempt.question_order:
        ids, opts = _freeze_paper(attempt.exam)
        attempt.question_order, attempt.option_orders = ids, opts
        changed += ["question_order", "option_orders"]
    if attempt.deadline is None and attempt.exam.duration_minutes and not attempt.exam.is_practice:
        start = attempt.start_time or timezone.now()
        attempt.deadline = start + timedelta(minutes=attempt.exam.duration_minutes)
        changed.append("deadline")
    if changed:
        attempt.save(update_fields=changed)
    return attempt


def start_or_resume(exam: Exam, student, request=None):
    """
    Return (attempt, None) or (None, reason). ``reason`` is one of
    'unavailable', 'no_attempts_left', 'not_enrolled'.
    """
    with transaction.atomic():
        existing = (ExamAttempt.objects.select_for_update()
                    .filter(student=student, exam=exam, status="in_progress").first())
        if existing:
            return ensure_paper(existing), None
        info = policy(exam, student)
        if not info["classroom_ok"]:
            return None, "not_enrolled"
        if not exam.is_available():
            return None, "unavailable"
        if info["remaining"] is not None and info["remaining"] <= 0:
            return None, "no_attempts_left"
        last_number = (ExamAttempt.objects.filter(student=student, exam=exam)
                       .order_by("-attempt_number").values_list("attempt_number", flat=True).first()) or 0
        ids, opts = _freeze_paper(exam)
        now = timezone.now()
        deadline = None
        if exam.duration_minutes and not exam.is_practice:
            deadline = now + timedelta(minutes=exam.duration_minutes)
            # never run past the exam window
            if exam.end_date and deadline > exam.end_date:
                deadline = exam.end_date
        attempt = ExamAttempt.objects.create(
            student=student, exam=exam, attempt_number=last_number + 1, status="in_progress",
            question_order=ids, option_orders=opts, deadline=deadline,
            ip_address=client_ip(request) if request else None,
        )
    return attempt, None


def ordered_questions(attempt: ExamAttempt) -> List[Question]:
    qs = {q.id: q for q in attempt.exam.questions.all()}
    order = attempt.question_order or sorted(qs, key=lambda i: (qs[i].order, i))
    result = []
    for i, qid in enumerate(order, start=1):
        q = qs.get(qid)
        if not q:
            continue
        q.display_number = i
        letters = (attempt.option_orders or {}).get(str(qid))
        choices = dict(q.get_choices)
        q.display_choices = [(L, choices[L]) for L in letters if L in choices] if letters else q.get_choices
        result.append(q)
    return result


def answers_map(attempt: ExamAttempt) -> Dict[int, str]:
    return dict(attempt.answers.values_list("question_id", "answer_text"))


def is_past_deadline(attempt: ExamAttempt, grace: int = GRACE_SECONDS) -> bool:
    return bool(attempt.deadline and timezone.now() > attempt.deadline + timedelta(seconds=grace))


# ---------------------------------------------------------------------------
# Saving answers
# ---------------------------------------------------------------------------

def save_answers(attempt: ExamAttempt, data: Dict[int, str], allowed_ids: Optional[Iterable[int]] = None) -> int:
    """Upsert many answers at once. Empty strings delete the stored answer."""
    allowed = set(allowed_ids or attempt.question_order or attempt.exam.questions.values_list("id", flat=True))
    existing = {a.question_id: a for a in Answer.objects.filter(attempt=attempt)}
    to_create, to_update, to_delete = [], [], []
    for qid, text in data.items():
        if qid not in allowed:
            continue
        text = (text or "")[:MAX_ANSWER_CHARS]
        if not text.strip():
            if qid in existing:
                to_delete.append(existing[qid].id)
            continue
        if qid in existing:
            if existing[qid].answer_text != text:
                existing[qid].answer_text = text
                to_update.append(existing[qid])
        else:
            to_create.append(Answer(attempt=attempt, question_id=qid, answer_text=text))
    if to_create:
        Answer.objects.bulk_create(to_create, ignore_conflicts=True)
    if to_update:
        Answer.objects.bulk_update(to_update, ["answer_text"])
    if to_delete:
        Answer.objects.filter(id__in=to_delete).delete()
    return len(to_create) + len(to_update)


def extract_answers_from_post(post, question_ids: Iterable[int]) -> Dict[int, str]:
    """Read question_<id> fields; multi-select inputs arrive as repeated keys."""
    out = {}
    for qid in question_ids:
        key = f"question_{qid}"
        values = post.getlist(key) if hasattr(post, "getlist") else [post.get(key, "")]
        values = [v for v in values if v is not None]
        if not values:
            continue
        out[qid] = ",".join(v.strip().upper() for v in values) if len(values) > 1 else values[0]
    return out


# ---------------------------------------------------------------------------
# Proctoring
# ---------------------------------------------------------------------------

def log_proctor_event(attempt: ExamAttempt, kind: str, detail: str = "") -> Dict:
    """Record focus/fullscreen/copy events. Returns {'tab_switches', 'force_submit'}."""
    kind = (kind or "")[:30]
    event = {"t": timezone.now().isoformat(timespec="seconds"), "k": kind, "d": (detail or "")[:200]}
    log_list = list(attempt.proctor_log or [])[-300:]
    log_list.append(event)
    fields = ["proctor_log"]
    attempt.proctor_log = log_list
    if kind in ("blur", "hidden", "tab_switch"):
        attempt.tab_switches += 1
        fields.append("tab_switches")
    attempt.save(update_fields=fields)
    exam = attempt.exam
    force = bool(exam.max_tab_switches and attempt.tab_switches >= exam.max_tab_switches)
    return {"tab_switches": attempt.tab_switches, "force_submit": force}


# ---------------------------------------------------------------------------
# Grading
# ---------------------------------------------------------------------------

def _grade_code(q: Question, answer: Answer, svc) -> Dict:
    """Run test cases when available; blend with AI review for partial credit."""
    language = q.code_language or "python"
    tests = q.test_cases or []
    if tests and (answer.answer_text or "").strip():
        from .code_runner import run_tests
        results = run_tests(language, answer.answer_text, tests)
        if results and not all(r.get("unavailable") for r in results):
            frac = rules.score_test_results(results)
            passed = sum(1 for r in results if r.get("passed"))
            feedback = f"Passed {passed}/{len(results)} test cases."
            if frac < 1:
                # Tests decide the mark; an AI review of the logic can recover up to
                # 30% of the marks lost on failing tests (method marks).
                ai = svc.grade_code_submission(
                    question=q.question_text, rubric=q.rubric or "",
                    expected_output=q.correct_answer or "", student_code=answer.answer_text,
                    language=language, total_marks=int(q.marks),
                )
                ai_frac = max(0.0, min(1.0, float(ai["score"]) / float(q.marks or 1)))
                frac = frac + (1 - frac) * ai_frac * 0.3
                feedback += " " + (ai.get("feedback") or "")
            return {"fraction": frac, "feedback": feedback.strip(), "tests": results,
                    "reasoning": "Automated test cases" + (" + AI review" if frac < 1 else "")}
    ai = svc.grade_code_submission(
        question=q.question_text, rubric=q.rubric or "", expected_output=q.correct_answer or "",
        student_code=answer.answer_text or "", language=language, total_marks=int(q.marks),
    )
    return {"fraction": float(ai["score"]) / float(q.marks or 1), "feedback": ai.get("feedback", ""),
            "reasoning": ai.get("reasoning", ""), "tests": []}


def grade_attempt(attempt: ExamAttempt, notify: bool = True) -> ExamAttempt:
    """Grade every answer of an attempt and finalise the score. Safe to re-run."""
    from .examinator_service import get_grading_service
    svc = get_grading_service()
    exam = attempt.exam
    ensure_paper(attempt)
    served_ids = list(attempt.question_order or [])
    questions = {q.id: q for q in exam.questions.filter(id__in=served_ids)} if served_ids \
        else {q.id: q for q in exam.questions.all()}
    answers = {a.question_id: a for a in attempt.answers.select_related("question")}
    neg = float(exam.negative_marking_pct or 0)
    total = Decimal("0")
    possible = Decimal("0")
    any_ai = False

    for qid, q in questions.items():
        possible += Decimal(q.marks)
        a = answers.get(qid)
        if not a:
            continue
        objective = q.question_type in Question.OBJECTIVE_TYPES
        try:
            if objective:
                frac = rules.grade_objective(
                    q.question_type, a.answer_text, q.correct_answer,
                    options={L: t for L, t in q.get_choices},
                    accepted=rules.split_lines(q.accepted_answers),
                    case_sensitive=q.case_sensitive, tolerance=q.numeric_tolerance,
                ) or 0.0
                marks = rules.marks_for(frac, q.marks, answered=True, negative_pct=neg, objective=True)
                a.is_correct = frac >= 0.999
                a.marks_obtained = _dec(marks)
                a.ai_graded = False
                if q.question_type == "multi_select" and 0 < frac < 1:
                    a.ai_feedback = f"Partially correct ({round(frac * 100)}%)."
                a.save(update_fields=["is_correct", "marks_obtained", "ai_graded", "ai_feedback", "updated_at"])
            else:
                any_ai = True
                if q.question_type == "code":
                    res = _grade_code(q, a, svc)
                    frac = max(0.0, min(1.0, res["fraction"]))
                    feedback, reasoning = res["feedback"], res.get("reasoning", "")
                    a.test_results = res.get("tests", [])
                else:
                    ai = svc.grade_text_submission(
                        question=q.question_text, rubric=q.rubric or "", answer_key=q.correct_answer or "",
                        student_answer=a.answer_text or "", total_marks=int(q.marks),
                    )
                    frac = float(ai["score"]) / float(q.marks or 1)
                    feedback, reasoning = ai.get("feedback", ""), ai.get("reasoning", "")
                marks = _dec(max(0.0, min(1.0, frac)) * float(q.marks))
                # keep instructor overrides
                override = ExamGrading.objects.filter(attempt=attempt, question=q, admin_overridden=True).first()
                if override and override.admin_score is not None:
                    marks = _dec(override.admin_score)
                a.marks_obtained = marks
                a.is_correct = frac >= 0.8
                a.ai_graded = True
                a.ai_feedback = feedback
                a.save(update_fields=["is_correct", "marks_obtained", "ai_graded", "ai_feedback",
                                      "test_results", "updated_at"])
                ExamGrading.objects.update_or_create(
                    attempt=attempt, question=q,
                    defaults={"student_answer": a.answer_text, "groq_score": marks,
                              "groq_feedback": feedback, "groq_reasoning": reasoning},
                )
        except Exception as e:  # noqa: BLE001 — one bad answer must not sink the attempt
            log.exception("Grading failed for attempt %s question %s: %s", attempt.id, qid, e)
            a.ai_feedback = "Automatic grading failed for this answer — your instructor will mark it."
            a.save(update_fields=["ai_feedback", "updated_at"])
        total += Decimal(a.marks_obtained or 0)

    total = max(Decimal("0"), total)
    denominator = possible if possible > 0 else Decimal(exam.total_marks or 0)
    # Scale to the exam's declared total when a random pool changes the paper size
    if exam.question_pool_size and possible > 0 and exam.total_marks:
        total = _dec(total / possible * Decimal(exam.total_marks))
        denominator = Decimal(exam.total_marks)
    pct = _dec(total / denominator * 100) if denominator > 0 else Decimal("0")
    ExamAttempt.objects.filter(pk=attempt.pk).update(
        score=_dec(total), percentage=pct, status="graded", ai_graded=any_ai,
    )
    attempt.score, attempt.percentage, attempt.status, attempt.ai_graded = _dec(total), pct, "graded", any_ai

    if notify:
        try:
            from .notifications import send_notification_to_user
            body = (f"Your '{exam.title}' result is ready. Score: {attempt.score}/{exam.total_marks}"
                    if exam.results_visible() else f"Your '{exam.title}' submission was received.")
            send_notification_to_user(user=attempt.student, title="Exam submitted", message=body,
                                      notification_type="grading", url=f"/student/exam/results/{attempt.id}/")
        except Exception as e:  # noqa: BLE001
            log.warning("notify failed: %s", e)
    return attempt


def submit(attempt: ExamAttempt, post_answers: Optional[Dict[int, str]] = None, auto: bool = False) -> ExamAttempt:
    """Lock, save final answers (unless past the deadline), mark submitted, grade."""
    with transaction.atomic():
        locked = ExamAttempt.objects.select_for_update().select_related("exam").get(pk=attempt.pk)
        if locked.status in ("submitted", "graded"):
            return locked
        late = is_past_deadline(locked)
        if post_answers and not late:
            save_answers(locked, post_answers)
        now = timezone.now()
        locked.end_time = now
        start = locked.start_time or locked.created_at or now
        locked.time_taken_minutes = max(0, int((now - start).total_seconds() // 60))
        locked.status = "submitted"
        locked.auto_submitted = auto or late
        locked.save(update_fields=["end_time", "time_taken_minutes", "status", "auto_submitted"])
    try:
        return grade_attempt(locked)
    except Exception as e:  # noqa: BLE001
        log.exception("grade_attempt crashed for %s: %s", locked.pk, e)
        ExamAttempt.objects.filter(pk=locked.pk, status="submitted").update(status="graded", ai_graded=False)
        locked.status = "graded"
        return locked


def expire_overdue_attempts(student=None, limit: int = 200) -> int:
    """Auto-submit attempts whose deadline passed (Celery beat, or per-student on page loads)."""
    cutoff = timezone.now() - timedelta(seconds=GRACE_SECONDS * 4)
    count = 0
    qs = ExamAttempt.objects.filter(status="in_progress", deadline__lt=cutoff).select_related("exam")
    if student is not None:
        qs = qs.filter(student=student)
    for att in qs[:limit]:
        submit(att, auto=True)
        count += 1
    return count


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

def result_rows(attempt: ExamAttempt, reveal: bool) -> List[Dict]:
    answers = {a.question_id: a for a in attempt.answers.all()}
    rows = []
    for q in ordered_questions(attempt):
        a = answers.get(q.id)
        given = a.answer_text if a else ""
        choices = dict(q.get_choices)
        if q.question_type == "multi_select":
            given_display = ", ".join(f"{L}. {choices.get(L, '')}" for L in rules.parse_letters(given)) or given
            correct_display = ", ".join(f"{L}. {choices.get(L, '')}" for L in rules.parse_letters(q.correct_answer))
        elif q.question_type == "mcq":
            gl = (given or "").strip().upper()
            given_display = f"{gl}. {choices.get(gl, '')}" if gl in choices else given
            cl = (q.correct_answer or "").strip().upper()
            correct_display = f"{cl}. {choices.get(cl, '')}" if cl in choices else q.correct_answer
        else:
            given_display, correct_display = given, q.correct_answer
        rows.append({
            "q": q,
            "answer": a,
            "given": given_display,
            "correct": correct_display if reveal else "",
            "marks": a.marks_obtained if a else Decimal("0"),
            "is_correct": bool(a and a.is_correct),
            "partial": bool(a and not a.is_correct and (a.marks_obtained or 0) > 0),
            "unanswered": a is None,
            "feedback": a.ai_feedback if a else "",
            "tests": [t for t in (a.test_results or []) if not t.get("hidden")] if a else [],
            "hidden_tests": [t for t in (a.test_results or []) if t.get("hidden")] if a else [],
        })
    return rows


def topic_breakdown(rows: List[Dict]) -> List[Dict]:
    agg: Dict[str, Dict] = {}
    for r in rows:
        topic = r["q"].topic or r["q"].get_question_type_display()
        d = agg.setdefault(topic, {"topic": topic, "got": Decimal("0"), "max": Decimal("0")})
        d["got"] += Decimal(r["marks"] or 0)
        d["max"] += Decimal(r["q"].marks)
    out = []
    for d in agg.values():
        d["pct"] = int(max(0, d["got"]) / d["max"] * 100) if d["max"] else 0
        out.append(d)
    return sorted(out, key=lambda d: d["pct"])
