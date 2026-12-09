"""
Admin exam tooling (v3): AI question generator, CSV/JSON import, live exam
monitor (proctoring, extend time, force submit), result release, duplicate and
bulk re-grade.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import exam_engine as engine
from .admin_views import admin_required
from .models import Exam, ExamAttempt, Question

TYPE_ALIASES = {
    "mcq": "mcq", "multiple_choice": "mcq", "single": "mcq",
    "multi": "multi_select", "multi_select": "multi_select", "multiple_select": "multi_select", "checkbox": "multi_select",
    "tf": "true_false", "true_false": "true_false", "truefalse": "true_false", "boolean": "true_false",
    "fill": "fill_blank", "fill_blank": "fill_blank", "blank": "fill_blank", "cloze": "fill_blank",
    "numeric": "numeric", "number": "numeric", "calculation": "numeric",
    "short": "short_answer", "short_answer": "short_answer", "structured": "short_answer",
    "essay": "essay", "long": "essay",
    "code": "code", "programming": "code", "coding": "code",
}
LETTERS = "ABCDEF"


def _to_letters(ans, options):
    """Accept 'B', 1, ['A','C'], or the option text -> 'B' / 'A,C'."""
    vals = ans if isinstance(ans, list) else [ans]
    out = []
    for v in vals:
        if v is None:
            continue
        if isinstance(v, int) and 0 <= v < len(LETTERS):
            out.append(LETTERS[v])
            continue
        s = str(v).strip()
        if len(s) == 1 and s.upper() in LETTERS:
            out.append(s.upper())
            continue
        for i, opt in enumerate(options):
            if opt.strip().lower() == s.lower():
                out.append(LETTERS[i])
                break
        else:
            for part in s.replace(";", ",").split(","):
                p = part.strip().upper()
                if len(p) == 1 and p in LETTERS:
                    out.append(p)
    return ",".join(sorted(set(out)))


def question_from_dict(exam, d, order):
    qtype = TYPE_ALIASES.get(str(d.get("type", "mcq")).strip().lower().replace(" ", "_"), "mcq")
    text = (d.get("question") or d.get("question_text") or d.get("text") or "").strip()
    if not text:
        raise ValueError("missing question text")
    options = d.get("options") or [d.get(f"option_{L.lower()}", "") for L in LETTERS]
    options = [str(o).strip() for o in options if str(o or "").strip()][:6]
    answer = d.get("answer", d.get("correct_answer", ""))
    q = Question(exam=exam, order=order, question_text=text, question_type=qtype)
    try:
        q.marks = max(0, int(float(d.get("marks", 1) or 1)))
    except (TypeError, ValueError):
        q.marks = 1
    q.explanation = str(d.get("explanation", "") or "")
    q.topic = str(d.get("topic", "") or "")[:120]
    diff = str(d.get("difficulty", "medium") or "medium").lower()
    q.difficulty = diff if diff in dict(Question.DIFFICULTY_CHOICES) else "medium"
    q.rubric = str(d.get("rubric", "") or "")
    if qtype in ("mcq", "multi_select"):
        if len(options) < 2:
            raise ValueError("needs at least two options")
        for i, opt in enumerate(options):
            setattr(q, f"option_{LETTERS[i].lower()}", opt)
        q.correct_answer = _to_letters(answer, options)
        if qtype == "mcq":
            q.correct_answer = q.correct_answer[:1]
        if not q.correct_answer:
            raise ValueError("answer must match an option")
    elif qtype == "true_false":
        q.correct_answer = "true" if str(answer).strip().lower() in ("true", "t", "yes", "1") else "false"
    elif isinstance(answer, list):
        q.correct_answer = (" || " if qtype == "fill_blank" else "\n").join(map(str, answer))
    else:
        q.correct_answer = str(answer if answer is not None else "")
    accepted = d.get("accepted") or d.get("accepted_answers") or []
    q.accepted_answers = "\n".join(map(str, accepted)) if isinstance(accepted, list) else str(accepted)
    try:
        q.numeric_tolerance = float(d.get("tolerance", 0) or 0)
    except (TypeError, ValueError):
        q.numeric_tolerance = 0
    if qtype == "code":
        q.code_language = str(d.get("language", "") or "python").lower()
        q.starter_code = str(d.get("starter_code", "") or "")
        tests = d.get("tests") or d.get("test_cases") or []
        q.test_cases = [
            {"input": str(t.get("input", "")), "expected": str(t.get("expected", t.get("output", ""))),
             "hidden": bool(t.get("hidden", False)), "weight": int(t.get("weight", 1) or 1)}
            for t in tests if isinstance(t, dict)
        ][:20]
    return q


# ---------------------------------------------------------------------------
# AI question generator
# ---------------------------------------------------------------------------

GEN_SYSTEM = """You are a senior Computer Science examiner (ZIMSEC / Cambridge O & A-Level and university level).
Write high quality, unambiguous exam questions with a correct answer key.
Return JSON: {"questions": [ {
  "type": "mcq|multi_select|true_false|fill_blank|numeric|short_answer|essay|code",
  "question": "...", "options": ["...", "..."] (mcq/multi_select only, 4 options),
  "answer": "B" | ["A","C"] | "true" | "text" | number | model answer,
  "accepted": ["alternative answers"], "tolerance": 0,
  "marks": 1-10, "topic": "...", "difficulty": "easy|medium|hard",
  "explanation": "why the answer is correct",
  "rubric": "marking points for short_answer/essay/code",
  "language": "python" (code only), "starter_code": "", "tests": [{"input": "stdin", "expected": "stdout"}]
} ] }
Programming questions must read from stdin / print to stdout so the tests can run. Use ___ for blanks."""


@admin_required
def exam_ai_generate(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    session_key = f"ai_questions_{exam.id}"
    from .ai_engine import ai_json, provider_status

    if request.method == "POST" and request.POST.get("action") == "import":
        pending = request.session.get(session_key) or []
        chosen = {int(i) for i in request.POST.getlist("pick") if i.isdigit()}
        created, errors = 0, []
        order = exam.questions.count()
        with transaction.atomic():
            for i, d in enumerate(pending):
                if i not in chosen:
                    continue
                try:
                    order += 1
                    question_from_dict(exam, d, order).save()
                    created += 1
                except Exception as e:  # noqa: BLE001
                    errors.append(f"#{i + 1}: {e}")
        request.session.pop(session_key, None)
        messages.success(request, f"Imported {created} AI-generated question{'s' if created != 1 else ''}.")
        for err in errors[:5]:
            messages.warning(request, f"Skipped {err}")
        return redirect("siteapp:edit_exam", exam_id=exam.id)

    preview, engine_label = None, ""
    form = {"topic": exam.title, "count": 10, "types": ["mcq", "short_answer"], "difficulty": "mixed",
            "level": exam.get_level_display(), "notes": ""}
    if request.method == "POST":
        form = {
            "topic": (request.POST.get("topic") or exam.title)[:300],
            "count": max(1, min(30, int(request.POST.get("count") or 10))),
            "types": request.POST.getlist("types") or ["mcq"],
            "difficulty": request.POST.get("difficulty", "mixed"),
            "level": request.POST.get("level", ""),
            "notes": (request.POST.get("notes") or "")[:12000],
        }
        upload = request.FILES.get("source_pdf")
        if upload:
            try:
                import pypdf
                reader = pypdf.PdfReader(upload)
                text = "\n".join((p.extract_text() or "") for p in reader.pages[:30])
                form["notes"] = (form["notes"] + "\n" + text)[:15000]
            except Exception as e:  # noqa: BLE001
                messages.warning(request, f"Could not read the PDF ({e}); generating from the topic only.")
        prompt = (
            f"Exam: {exam.title} ({exam.get_category_display()}, {form['level']}).\n"
            f"Topic / syllabus area: {form['topic']}\n"
            f"Write exactly {form['count']} questions using only these types: {', '.join(form['types'])}.\n"
            f"Difficulty: {form['difficulty']}.\n"
        )
        if form["notes"].strip():
            prompt += f"\nBase the questions strictly on this source material:\n{form['notes']}\n"
        data, res = ai_json(GEN_SYSTEM, prompt, temperature=0.5, max_tokens=7000)
        questions = (data or {}).get("questions") if isinstance(data, dict) else (data if isinstance(data, list) else None)
        if not questions:
            messages.error(request, "No AI provider produced usable questions. Check the AI keys under Settings, or try a narrower topic.")
        else:
            valid = []
            for d in questions:
                try:
                    question_from_dict(exam, d, 0)
                    valid.append(d)
                except Exception:  # noqa: BLE001
                    continue
            request.session[session_key] = valid
            preview, engine_label = valid, res.label if res else ""
            if len(valid) < len(questions):
                messages.info(request, f"{len(questions) - len(valid)} malformed question(s) were dropped.")

    return render(request, "siteapp/admin/exam_ai_generate.html", {
        "exam": exam, "form": form, "preview": preview, "engine_label": engine_label,
        "providers": provider_status(),
        "all_types": [t for t in Question.QUESTION_TYPE_CHOICES],
    })


# ---------------------------------------------------------------------------
# CSV / JSON import
# ---------------------------------------------------------------------------

CSV_HEADERS = ["type", "question", "marks", "option_a", "option_b", "option_c", "option_d", "option_e",
               "option_f", "answer", "accepted", "tolerance", "explanation", "topic", "difficulty", "language",
               "rubric"]


@admin_required
def exam_import_questions(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    if request.GET.get("template") == "csv":
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="bluewave_questions_template.csv"'
        w = csv.writer(resp)
        w.writerow(CSV_HEADERS)
        w.writerow(["mcq", "What does CPU stand for?", 1, "Central Processing Unit", "Computer Personal Unit",
                    "Central Program Utility", "Control Processing Unit", "", "", "A", "", "", "", "Hardware", "easy", "", ""])
        w.writerow(["multi_select", "Which are input devices?", 2, "Keyboard", "Monitor", "Mouse", "Printer", "", "",
                    "A,C", "", "", "Keyboards and mice send data in.", "Hardware", "easy", "", ""])
        w.writerow(["fill_blank", "___ is volatile memory.", 1, "", "", "", "", "", "", "RAM", "main memory", "", "", "Memory", "easy", "", ""])
        w.writerow(["numeric", "How many bits are in 3 bytes?", 1, "", "", "", "", "", "", "24", "", "0", "", "Data", "easy", "", ""])
        w.writerow(["essay", "Compare compilers and interpreters.", 6, "", "", "", "", "", "", "A compiler translates…",
                    "", "", "", "Translators", "medium", "", "2 marks each for: translation unit, error reporting, speed"])
        return resp

    if request.method == "POST" and request.FILES.get("file"):
        upload = request.FILES["file"]
        raw = upload.read().decode("utf-8-sig", errors="replace")
        rows = []
        try:
            if upload.name.lower().endswith(".json"):
                data = json.loads(raw)
                rows = data.get("questions", data) if isinstance(data, dict) else data
            else:
                reader = csv.DictReader(io.StringIO(raw))
                for r in reader:
                    r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
                    if r.get("accepted"):
                        r["accepted"] = [x.strip() for x in r["accepted"].split("|") if x.strip()]
                    rows.append(r)
        except Exception as e:  # noqa: BLE001
            messages.error(request, f"Could not read file: {e}")
            return redirect("siteapp:exam_import_questions", exam_id=exam.id)
        created, errors = 0, []
        order = exam.questions.count()
        with transaction.atomic():
            for i, d in enumerate(rows, start=1):
                try:
                    order += 1
                    question_from_dict(exam, d, order).save()
                    created += 1
                except Exception as e:  # noqa: BLE001
                    order -= 1
                    errors.append(f"row {i}: {e}")
        messages.success(request, f"Imported {created} question{'s' if created != 1 else ''}.")
        for err in errors[:8]:
            messages.warning(request, f"Skipped {err}")
        return redirect("siteapp:edit_exam", exam_id=exam.id)

    return render(request, "siteapp/admin/exam_import.html", {"exam": exam, "headers": CSV_HEADERS})


# ---------------------------------------------------------------------------
# Live monitor
# ---------------------------------------------------------------------------

@admin_required
def exam_monitor(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    return render(request, "siteapp/admin/exam_monitor.html", {"exam": exam})


@admin_required
def exam_monitor_data(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    now = timezone.now()
    live = []
    for a in ExamAttempt.objects.filter(exam=exam, status="in_progress").select_related("student"):
        total = len(a.question_order or []) or exam.questions.count()
        live.append({
            "id": a.id,
            "student": a.student.get_full_name() or a.student.username,
            "student_id": a.student.student_id,
            "started": a.start_time.isoformat() if a.start_time else "",
            "remaining": a.seconds_remaining(),
            "answered": a.answers.count(),
            "total": total,
            "tab_switches": a.tab_switches,
            "flags": len(a.flagged or []),
            "events": (a.proctor_log or [])[-4:],
            "ip": a.ip_address or "",
        })
    done = ExamAttempt.objects.filter(exam=exam, status__in=["submitted", "graded"])
    recent = [{
        "id": a.id, "student": a.student.get_full_name() or a.student.username,
        "score": str(a.score or 0), "pct": str(a.percentage or 0), "auto": a.auto_submitted,
        "tab_switches": a.tab_switches, "when": a.end_time.isoformat() if a.end_time else "",
    } for a in done.select_related("student").order_by("-end_time")[:25]]
    return JsonResponse({
        "now": now.isoformat(), "live": live, "recent": recent,
        "submitted": done.count(), "in_progress": len(live),
        "released": exam.results_released, "visibility": exam.results_visibility,
    })


@admin_required
@require_POST
def exam_attempt_action(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt, id=attempt_id)
    action = request.POST.get("action")
    if action == "extend" and attempt.status == "in_progress":
        minutes = max(1, min(240, int(request.POST.get("minutes") or 10)))
        base = max(attempt.deadline or timezone.now(), timezone.now())
        attempt.deadline = base + timedelta(minutes=minutes)
        attempt.save(update_fields=["deadline"])
        return JsonResponse({"ok": True, "remaining": attempt.seconds_remaining()})
    if action == "submit" and attempt.status == "in_progress":
        engine.submit(attempt, auto=True)
        return JsonResponse({"ok": True})
    if action == "regrade" and attempt.status in ("submitted", "graded"):
        engine.grade_attempt(attempt, notify=False)
        return JsonResponse({"ok": True, "score": str(attempt.score)})
    return JsonResponse({"ok": False, "error": "Unsupported action"}, status=400)


@admin_required
@require_POST
def exam_release_results(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    exam.results_released = not exam.results_released
    exam.save(update_fields=["results_released"])
    if exam.results_released:
        from .notifications import send_notification_to_user
        notified = set()
        for a in ExamAttempt.objects.filter(exam=exam, status="graded").select_related("student"):
            if a.student_id in notified:
                continue
            notified.add(a.student_id)
            try:
                send_notification_to_user(a.student, "Results released", f"Your results for '{exam.title}' are now available.",
                                          notification_type="grading", url=f"/student/exam/results/{a.id}/")
            except Exception:  # noqa: BLE001
                pass
    messages.success(request, "Results released to students." if exam.results_released else "Results hidden again.")
    nxt = request.POST.get("next", "")
    if nxt.startswith("/") and not nxt.startswith("//"):
        return redirect(nxt)
    return redirect("siteapp:edit_exam", exam_id=exam.id)


@admin_required
@require_POST
def exam_duplicate(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    questions = list(exam.questions.all())
    with transaction.atomic():
        exam.pk = None
        exam.id = None
        exam.title = f"{exam.title} (copy)"[:200]
        exam.is_active = False
        exam.results_released = False
        exam.created_by = request.user
        exam.save()
        for q in questions:
            q.pk = None
            q.id = None
            q.exam = exam
        Question.objects.bulk_create(questions)
    messages.success(request, "Exam duplicated (inactive until you publish it).")
    return redirect("siteapp:edit_exam", exam_id=exam.id)


@admin_required
@require_POST
def exam_regrade_all(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    count = 0
    for a in ExamAttempt.objects.filter(exam=exam, status__in=["submitted", "graded"])[:300]:
        engine.grade_attempt(a, notify=False)
        count += 1
    messages.success(request, f"Re-graded {count} attempt{'s' if count != 1 else ''}.")
    return redirect("siteapp:exam_monitor", exam_id=exam.id)
