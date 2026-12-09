"""
Student-facing exam views (v3 engine).

URL names are unchanged from v2 (exam_list, exam_detail, take_exam, submit_exam,
autosave_exam, exam_results) so existing links, the mobile app and tests keep
working; new endpoints add proctoring, code execution and practice feedback.
"""

from __future__ import annotations

import json
from collections import defaultdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db.models import Avg, Max
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import exam_engine as engine
from . import grading_rules as rules
from .models import Exam, ExamAttempt, Question, record_activity

LOGIN = "siteapp:login"


def _wants_json(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest" or \
        "application/json" in request.headers.get("Accept", "")


def _results_url(attempt):
    return reverse("siteapp:exam_results", args=[attempt.id])


# ---------------------------------------------------------------------------
# Listing & start screen
# ---------------------------------------------------------------------------

@login_required(login_url=LOGIN)
def exam_list(request):
    student = request.user
    now = timezone.now()
    engine.expire_overdue_attempts(student=student, limit=10)

    category = request.GET.get("category", "")
    status_filter = request.GET.get("status", "")
    kind = request.GET.get("type", "")
    q = (request.GET.get("q") or "").strip()

    qs = Exam.objects.filter(is_active=True, is_held=False, start_date__lte=now, end_date__gte=now)
    if category:
        qs = qs.filter(category=category)
    if kind:
        qs = qs.filter(exam_type=kind)
    if q:
        qs = qs.filter(title__icontains=q)
    exams = list(qs.select_related("classroom").order_by("end_date"))

    attempts = ExamAttempt.objects.filter(student=student, exam_id__in=[e.id for e in exams]).order_by("-attempt_number")
    by_exam = defaultdict(list)
    for a in attempts:
        by_exam[a.exam_id].append(a)

    enrolled_classrooms = set(student.enrollments.filter(is_active=True).values_list("classroom_id", flat=True))
    items = []
    for exam in exams:
        if exam.classroom_id and exam.classroom_id not in enrolled_classrooms and not student.is_staff:
            continue
        mine = by_exam[exam.id]
        finished = [a for a in mine if a.status in ("submitted", "graded")]
        in_progress = next((a for a in mine if a.status == "in_progress"), None)
        allowed = exam.attempts_allowed()
        can_retake = allowed is None or len(finished) < allowed
        best = max((a.percentage for a in finished if a.percentage is not None), default=None)
        if status_filter == "available" and not (in_progress or can_retake):
            continue
        if status_filter == "completed" and not finished:
            continue
        hours_left = (exam.end_date - now).total_seconds() / 3600
        items.append({
            "exam": exam,
            "attempt": mine[0] if mine else None,
            "in_progress": in_progress,
            "attempt_count": len(finished),
            "allowed": allowed,
            "can_retake": can_retake,
            "best": best,
            "closing_soon": hours_left < 48,
            "question_count": exam.question_count(),
        })

    history = (ExamAttempt.objects.filter(student=student, status="graded")
               .select_related("exam").order_by("-created_at")[:6])
    stats = ExamAttempt.objects.filter(student=student, status="graded").aggregate(avg=Avg("percentage"), best=Max("percentage"))
    return render(request, "siteapp/student/exam_list.html", {
        "exams": items,
        "categories": Exam.CATEGORY_CHOICES,
        "types": Exam.EXAM_TYPE_CHOICES,
        "history": history,
        "stats": stats,
        "filters": {"category": category, "status": status_filter, "type": kind, "q": q},
    })


@login_required(login_url=LOGIN)
def exam_detail(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    info = engine.policy(exam, request.user)
    attempts = ExamAttempt.objects.filter(student=request.user, exam=exam).order_by("-attempt_number")
    code_ok = not exam.access_code or request.session.get(f"exam_code_{exam.id}") == exam.access_code

    if request.method == "POST" and exam.access_code:
        if (request.POST.get("access_code") or "").strip() == exam.access_code:
            request.session[f"exam_code_{exam.id}"] = exam.access_code
            return redirect("siteapp:take_exam", exam_id=exam.id)
        messages.error(request, "That access code is not correct.")

    type_counts = defaultdict(int)
    for t in exam.questions.values_list("question_type", flat=True):
        type_counts[dict(Question.QUESTION_TYPE_CHOICES).get(t, t)] += 1

    return render(request, "siteapp/exams/exam_detail.html", {
        "exam": exam,
        "info": info,
        "attempts": attempts,
        "attempt": attempts.first(),
        "attempt_count": info["finished_count"],
        "can_retake": info["can_start"],
        "question_count": exam.question_count(),
        "type_counts": dict(type_counts),
        "code_ok": code_ok,
    })


# ---------------------------------------------------------------------------
# Taking the exam
# ---------------------------------------------------------------------------

@login_required(login_url=LOGIN)
def take_exam(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    student = request.user

    existing = ExamAttempt.objects.filter(student=student, exam=exam, status="in_progress").first()
    if exam.access_code and not existing and request.session.get(f"exam_code_{exam.id}") != exam.access_code:
        messages.info(request, "Enter the access code to start this exam.")
        return redirect("siteapp:exam_detail", exam_id=exam.id)

    attempt, reason = engine.start_or_resume(exam, student, request)
    if not attempt:
        if reason == "no_attempts_left":
            last = engine.finished_attempts(exam, student).order_by("-attempt_number").first()
            messages.warning(request, "You have used all your attempts for this exam.")
            if last:
                return redirect("siteapp:exam_results", attempt_id=last.id)
        elif reason == "not_enrolled":
            messages.error(request, "This exam is only open to students in its classroom.")
        else:
            messages.error(request, "This exam is not currently available.")
        return redirect("siteapp:exam_list")

    if engine.is_past_deadline(attempt):
        attempt = engine.submit(attempt, auto=True)
        messages.info(request, "Time was up — your exam was submitted automatically.")
        return redirect("siteapp:exam_results", attempt_id=attempt.id)

    questions = engine.ordered_questions(attempt)

    # Legacy non-JS form post
    if request.method == "POST" and request.POST.get("submit") == "true":
        data = engine.extract_answers_from_post(request.POST, [q.id for q in questions])
        attempt = engine.submit(attempt, data)
        if _wants_json(request):
            return JsonResponse({"success": True, "redirect_url": _results_url(attempt)})
        messages.success(request, "Exam submitted!")
        return redirect("siteapp:exam_results", attempt_id=attempt.id)

    record_activity(student, "exam")
    saved = engine.answers_map(attempt)
    for q in questions:
        q.saved_answer = saved.get(q.id, "")
        q.saved_letters = rules.parse_letters(q.saved_answer) if q.question_type == "multi_select" else []
        q.public_tests = q.visible_test_cases()
        if q.question_type == "fill_blank":
            q.blank_count = max(1, (q.correct_answer or "").count("||") + 1)

    config = {
        "examId": exam.id,
        "attemptId": attempt.id,
        "secondsRemaining": attempt.seconds_remaining(),
        "autosaveUrl": reverse("siteapp:autosave_exam", args=[exam.id]),
        "submitUrl": reverse("siteapp:submit_exam", args=[exam.id]),
        "proctorUrl": reverse("siteapp:exam_proctor", args=[attempt.id]),
        "runUrl": reverse("siteapp:exam_run_code", args=[attempt.id]),
        "checkUrl": reverse("siteapp:exam_check_answer", args=[attempt.id]),
        "requireFullscreen": exam.require_fullscreen,
        "trackTabs": exam.track_tab_switches,
        "maxTabSwitches": exam.max_tab_switches,
        "tabSwitches": attempt.tab_switches,
        "onePerPage": exam.one_question_per_page,
        "allowBack": exam.allow_back_navigation,
        "practice": exam.is_practice,
        "flagged": attempt.flagged or [],
        "total": len(questions),
    }
    return render(request, "siteapp/exams/take_exam.html", {
        "exam": exam,
        "attempt": attempt,
        "attempt_number": attempt.attempt_number,
        "questions": questions,
        "config": config,
        "answered_count": len([q for q in questions if q.saved_answer]),
    })


@login_required(login_url=LOGIN)
def submit_exam(request, exam_id):
    if request.method != "POST":
        return JsonResponse({"error": "Invalid request"}, status=400)
    exam = get_object_or_404(Exam, id=exam_id)
    attempt = ExamAttempt.objects.filter(student=request.user, exam=exam, status="in_progress").first()
    if not attempt:
        existing = engine.finished_attempts(exam, request.user).order_by("-created_at").first()
        if existing:
            return JsonResponse({"success": True, "redirect_url": _results_url(existing)})
        return JsonResponse({"error": "No active attempt found."}, status=400)
    engine.ensure_paper(attempt)
    ids = attempt.question_order or list(exam.questions.values_list("id", flat=True))
    data = engine.extract_answers_from_post(request.POST, ids)
    auto = request.POST.get("auto") == "1"
    attempt = engine.submit(attempt, data, auto=auto)
    record_activity(request.user, "exam_submit")
    return JsonResponse({"success": True, "redirect_url": _results_url(attempt)})


@login_required(login_url=LOGIN)
def autosave_exam(request, exam_id):
    """
    Batch autosave. Accepts JSON {"attempt_id", "answers": {qid: text}, "flagged": [qid]}
    or the legacy form fields (question_id, answer_text, attempt_id).
    """
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    try:
        if request.content_type == "application/json":
            body = json.loads(request.body or b"{}")
            attempt_id = int(body.get("attempt_id", 0))
            answers = {int(k): str(v) for k, v in (body.get("answers") or {}).items()}
            flagged = body.get("flagged")
        else:
            attempt_id = int(request.POST.get("attempt_id", 0))
            answers = {int(request.POST.get("question_id", 0)): request.POST.get("answer_text", "")}
            flagged = None
    except (TypeError, ValueError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid parameters"}, status=400)

    attempt = ExamAttempt.objects.filter(id=attempt_id, student=request.user, exam_id=exam_id,
                                         status="in_progress").select_related("exam").first()
    if not attempt:
        done = ExamAttempt.objects.filter(id=attempt_id, student=request.user).first()
        if done:
            return JsonResponse({"expired": True, "redirect_url": _results_url(done)})
        return JsonResponse({"error": "No active attempt found"}, status=404)

    if engine.is_past_deadline(attempt):
        attempt = engine.submit(attempt, auto=True)
        return JsonResponse({"expired": True, "redirect_url": _results_url(attempt)})

    saved = engine.save_answers(attempt, answers)
    if isinstance(flagged, list):
        ids = set(attempt.question_order or [])
        attempt.flagged = [int(x) for x in flagged if str(x).isdigit() and (not ids or int(x) in ids)][:500]
        attempt.save(update_fields=["flagged"])
    return JsonResponse({
        "saved": True,
        "count": saved,
        "seconds_remaining": attempt.seconds_remaining(),
        "server_time": timezone.now().isoformat(),
    })


def _own_open_attempt(request, attempt_id):
    return get_object_or_404(ExamAttempt.objects.select_related("exam"), id=attempt_id,
                             student=request.user, status="in_progress")


@login_required(login_url=LOGIN)
@require_POST
def exam_proctor(request, attempt_id):
    attempt = _own_open_attempt(request, attempt_id)
    if not attempt.exam.track_tab_switches:
        return JsonResponse({"ok": True, "tab_switches": attempt.tab_switches, "force_submit": False})
    result = engine.log_proctor_event(attempt, request.POST.get("kind", ""), request.POST.get("detail", ""))
    return JsonResponse({"ok": True, **result})


@login_required(login_url=LOGIN)
@require_POST
def exam_run_code(request, attempt_id):
    """Run a programming answer against the *visible* test cases (or custom input)."""
    from .code_runner import run_code
    from .grading_rules import outputs_match

    attempt = _own_open_attempt(request, attempt_id)
    try:
        qid = int(request.POST.get("question_id", 0))
    except ValueError:
        return JsonResponse({"error": "bad question"}, status=400)
    q = get_object_or_404(Question, id=qid, exam=attempt.exam, question_type="code")
    key = f"exam_runs:{attempt.id}:{qid}"
    runs = cache.get(key, 0)
    if runs >= 40:
        return JsonResponse({"error": "Run limit reached for this question (40)."}, status=429)
    cache.set(key, runs + 1, 6 * 3600)

    code = request.POST.get("code", "")
    custom = request.POST.get("stdin")
    language = q.code_language or "python"
    if custom is not None and request.POST.get("mode") == "custom":
        return JsonResponse({"mode": "custom", "result": run_code(language, code, custom)})
    results = []
    for t in q.visible_test_cases()[:10]:
        res = run_code(language, code, t.get("input", ""))
        if res.get("browser_only") or res.get("error") and "stdout" not in res:
            return JsonResponse({"mode": "tests", "unavailable": True, "error": res.get("error")})
        results.append({
            "input": t.get("input", ""), "expected": t.get("expected", ""),
            "actual": res.get("stdout", ""), "stderr": res.get("compile_output") or res.get("stderr", ""),
            "passed": outputs_match(res.get("stdout", ""), t.get("expected", "")) and not res.get("compile_output"),
        })
    if not results:
        return JsonResponse({"mode": "custom", "result": run_code(language, code, custom or "")})
    return JsonResponse({"mode": "tests", "results": results})


@login_required(login_url=LOGIN)
@require_POST
def exam_check_answer(request, attempt_id):
    """Practice mode only: instant feedback on an objective question."""
    attempt = _own_open_attempt(request, attempt_id)
    if not attempt.exam.is_practice:
        return JsonResponse({"error": "Instant feedback is only available in practice mode."}, status=403)
    q = get_object_or_404(Question, id=request.POST.get("question_id"), exam=attempt.exam)
    answer = request.POST.get("answer", "")
    frac = rules.grade_objective(
        q.question_type, answer, q.correct_answer, options={L: t for L, t in q.get_choices},
        accepted=rules.split_lines(q.accepted_answers), case_sensitive=q.case_sensitive,
        tolerance=q.numeric_tolerance,
    )
    if frac is None:
        return JsonResponse({"objective": False, "explanation": q.explanation,
                             "model_answer": q.correct_answer})
    return JsonResponse({"objective": True, "correct": frac >= 0.999, "fraction": frac,
                         "answer": q.correct_answer, "explanation": q.explanation})


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

@login_required(login_url=LOGIN)
def exam_results(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt.objects.select_related("exam"), id=attempt_id, student=request.user)
    exam = attempt.exam

    if attempt.status == "in_progress":
        if engine.is_past_deadline(attempt):
            attempt = engine.submit(attempt, auto=True)
        else:
            messages.info(request, "Your exam is still in progress.")
            return redirect("siteapp:take_exam", exam_id=exam.id)

    if attempt.status == "submitted":
        try:
            attempt = engine.grade_attempt(attempt, notify=False)
        except Exception:  # noqa: BLE001
            pass
        if attempt.status != "graded":
            return render(request, "siteapp/exams/exam_results.html", {"attempt": attempt, "grading_pending": True})

    if not exam.results_visible():
        return render(request, "siteapp/exams/exam_results.html", {
            "attempt": attempt, "results_hidden": True,
        })

    reveal = exam.show_answers_after_submit or exam.is_practice
    rows = engine.result_rows(attempt, reveal)
    correct = sum(1 for r in rows if r["is_correct"])
    partial = sum(1 for r in rows if r["partial"])
    unanswered = sum(1 for r in rows if r["unanswered"])

    # class standing: best graded percentage per student
    best = (ExamAttempt.objects.filter(exam=exam, status="graded", percentage__isnull=False)
            .values("student").annotate(best=Max("percentage")).values_list("best", flat=True))
    best = list(best)
    rank = None
    if attempt.percentage is not None and best:
        rank = 1 + sum(1 for b in best if b > attempt.percentage)
    allowed = exam.attempts_allowed()
    finished = engine.finished_attempts(exam, request.user).count()

    return render(request, "siteapp/exams/exam_results.html", {
        "attempt": attempt,
        "exam": exam,
        "rows": rows,
        "answers": attempt.answers.select_related("question").all(),
        "topics": engine.topic_breakdown(rows),
        "total_questions": len(rows),
        "correct_answers": correct,
        "partial_answers": partial,
        "incorrect_answers": len(rows) - correct - partial - unanswered,
        "unanswered": unanswered,
        "passed": attempt.is_passed(),
        "marks_needed": max(0, exam.passing_marks - float(attempt.score or 0)),
        "reveal": reveal,
        "rank": rank,
        "cohort": len(best),
        "class_avg": round(sum(best) / len(best), 1) if best else None,
        "can_retake": exam.is_available() and (allowed is None or finished < allowed),
        "grading_pending": False,
    })
