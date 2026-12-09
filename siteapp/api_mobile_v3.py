"""
Bluewave Academy mobile API (v3).

Same data and rules as the website. Endpoints marked PUBLIC work without an
account (guest mode); the others need ``Authorization: Token <key>``.

Mounted under /api/mobile/ (see urls.py).
"""

from __future__ import annotations

from datetime import timedelta

from django.contrib.auth import get_user_model, login
from django.core import signing
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Avg, Count, F, Max, Q
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from . import exam_engine as engine
from . import grading_rules as rules
from .features_views import _ai_reply, _rate_ok, IDE_AI_PROMPTS, tutor_reply, _notify
from .models import (
    Announcement, BlogPost, CodeSnippet, CommunityPost, CommunityReply, CommunityVote, Diagram, DownloadResource,
    Exam, ExamAttempt, LessonRequest, LiveSession, Notification, Question, SpecialPaper, TutorConversation,
    current_streak, record_activity,
)

PUBLIC = [AllowAny]
PRIVATE = [IsAuthenticated]
SIGNER_SALT = "bw-mobile"


def _abs(request, url):
    if not url:
        return None
    return url if url.startswith("http") else request.build_absolute_uri(url)


def _page(request, qs, size=20):
    page = Paginator(qs, size).get_page(request.query_params.get("page"))
    return page, {"page": page.number, "pages": page.paginator.num_pages, "count": page.paginator.count,
                  "has_next": page.has_next()}


def _err(msg, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": msg}, status=code)


# =============================================================================
# WEB BRIDGE — open a website page already signed in (live rooms, papers…)
# =============================================================================

def _bridge_url(request, user, next_path):
    token = signing.dumps({"u": user.id, "n": next_path}, salt=SIGNER_SALT)
    return request.build_absolute_uri(reverse("siteapp:mobile_web_login", args=[token]))


@api_view(["POST"])
@permission_classes(PRIVATE)
def web_link(request):
    """Returns a one-time URL (2 min) that signs the browser in and opens ``next``."""
    nxt = request.data.get("next") or "/student/dashboard/"
    if not nxt.startswith("/") or nxt.startswith("//"):
        return _err("Invalid path")
    return Response({"url": _bridge_url(request, request.user, nxt)})


def mobile_web_login(request, token):
    """Plain Django view (not DRF): consume a bridge token, log in, redirect."""
    try:
        data = signing.loads(token, salt=SIGNER_SALT, max_age=120)
    except signing.BadSignature:
        return redirect("siteapp:login")
    used_key = f"bw-bridge-used:{token[-40:]}"
    if cache.get(used_key):
        return redirect("siteapp:login")
    cache.set(used_key, 1, 300)
    user = get_user_model().objects.filter(id=data.get("u"), is_active=True).first()
    if not user:
        return redirect("siteapp:login")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    nxt = data.get("n") or "/"
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = "/"
    return HttpResponseRedirect(nxt)


# =============================================================================
# HOME (PUBLIC, richer when signed in)
# =============================================================================

def _exam_card(e, user=None, attempts=None):
    d = {
        "id": e.id, "title": e.title, "type": e.exam_type, "type_label": e.get_exam_type_display(),
        "category": e.get_category_display(), "level": e.get_level_display(),
        "duration_minutes": e.duration_minutes, "total_marks": e.total_marks, "passing_marks": e.passing_marks,
        "question_count": e.question_count(), "end_date": e.end_date.isoformat(), "has_code": bool(e.access_code),
        "practice": e.is_practice,
    }
    if attempts is not None:
        mine = attempts.get(e.id, [])
        finished = [a for a in mine if a.status in ("submitted", "graded")]
        allowed = e.attempts_allowed()
        d.update({
            "in_progress": next((a.id for a in mine if a.status == "in_progress"), None),
            "attempts_used": len(finished), "attempts_allowed": allowed,
            "best": max((float(a.percentage) for a in finished if a.percentage is not None), default=None),
            "can_start": allowed is None or len(finished) < allowed,
            "last_attempt": finished[0].id if finished else None,
        })
    return d


def _open_exams(user=None):
    now = timezone.now()
    qs = Exam.objects.filter(is_active=True, is_held=False, start_date__lte=now, end_date__gte=now)
    if user is not None and user.is_authenticated and not user.is_staff:
        classes = user.enrollments.filter(is_active=True).values_list("classroom_id", flat=True)
        qs = qs.filter(Q(classroom__isnull=True) | Q(classroom_id__in=classes))
    elif user is None or not user.is_authenticated:
        qs = qs.filter(classroom__isnull=True)
    return qs.order_by("end_date")


def _attempt_map(user, exam_ids):
    out = {}
    for a in ExamAttempt.objects.filter(student=user, exam_id__in=exam_ids).order_by("-attempt_number"):
        out.setdefault(a.exam_id, []).append(a)
    return out


@api_view(["GET"])
@permission_classes(PUBLIC)
def home(request):
    user = request.user
    stats = cache.get("home_stats_v3")
    if stats is None:
        stats = {
            "students": get_user_model().objects.filter(is_staff=False, is_active=True).count(),
            "attempts": ExamAttempt.objects.filter(status="graded").count(),
            "resources": DownloadResource.objects.filter(is_active=True).count(),
            "discussions": CommunityPost.objects.count(),
        }
        cache.set("home_stats_v3", stats, 600)
    exams = list(_open_exams(user)[:6])
    data = {
        "stats": stats,
        "announcements": [{"id": a.id, "title": a.title, "content": a.content, "date": a.created_at.isoformat()}
                          for a in Announcement.objects.filter(is_active=True).order_by("-priority", "-created_at")[:5]],
        "blog": [{"slug": b.slug, "title": b.title, "category": b.category, "date": b.created_at.isoformat(),
                  "image": _abs(request, b.image.url) if b.image else None, "excerpt": b.content[:180]}
                 for b in BlogPost.objects.order_by("-created_at")[:4]],
        "community": [_post_card(p) for p in CommunityPost.objects.select_related("author")
                      .annotate(reply_count=Count("replies")).order_by("-last_activity")[:4]],
        "open_exams": [_exam_card(e) for e in exams],
        "signed_in": user.is_authenticated,
    }
    if user.is_authenticated:
        record_activity(user, "mobile")
        att = ExamAttempt.objects.filter(student=user)
        graded = att.filter(status="graded")
        data["me"] = {
            "streak": current_streak(user),
            "completed": att.filter(status__in=["submitted", "graded"]).count(),
            "avg": float(graded.aggregate(v=Avg("percentage"))["v"] or 0) if graded.exists() else None,
            "best": float(graded.aggregate(v=Max("percentage"))["v"] or 0) if graded.exists() else None,
            "in_progress": [{"attempt_id": a.id, "exam_id": a.exam_id, "title": a.exam.title,
                             "seconds_remaining": a.seconds_remaining()}
                            for a in att.filter(status="in_progress").select_related("exam")[:3]],
            "recent": [{"attempt_id": a.id, "title": a.exam.title, "pct": float(a.percentage or 0),
                        "passed": a.is_passed(), "date": a.created_at.isoformat()}
                       for a in graded.select_related("exam").order_by("-created_at")[:6]],
            "unread": Notification.objects.filter(user=user, is_read=False).count(),
            "live": [_live_card(s, user) for s in _visible_live(user)[:3]],
        }
        data["open_exams"] = [_exam_card(e, user, _attempt_map(user, [x.id for x in exams])) for e in exams]
    return Response(data)


# =============================================================================
# EXAMS
# =============================================================================

@api_view(["GET"])
@permission_classes(PUBLIC)
def exams(request):
    qs = _open_exams(request.user)
    kind = request.query_params.get("type")
    if kind:
        qs = qs.filter(exam_type=kind)
    q = (request.query_params.get("q") or "").strip()
    if q:
        qs = qs.filter(title__icontains=q)
    items = list(qs[:100])
    amap = _attempt_map(request.user, [e.id for e in items]) if request.user.is_authenticated else None
    return Response({"results": [_exam_card(e, request.user, amap) for e in items],
                     "types": [{"key": k, "label": v} for k, v in Exam.EXAM_TYPE_CHOICES]})


@api_view(["GET"])
@permission_classes(PUBLIC)
def exam_detail(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id, is_active=True)
    data = _exam_card(exam)
    data.update({
        "description": exam.description, "instructions": exam.instructions,
        "start_date": exam.start_date.isoformat(), "available": exam.is_available(),
        "rules": {
            "track_tabs": exam.track_tab_switches, "max_tab_switches": exam.max_tab_switches,
            "negative_marking_pct": exam.negative_marking_pct, "allow_back": exam.allow_back_navigation,
            "one_per_page": exam.one_question_per_page, "pool": exam.question_pool_size,
        },
        "types": dict(exam.questions.values_list("question_type").annotate(n=Count("id"))),
    })
    if request.user.is_authenticated:
        info = engine.policy(exam, request.user)
        data["policy"] = {
            "can_start": info["can_start"], "remaining": info["remaining"], "allowed": info["allowed"],
            "in_progress": info["in_progress"].id if info["in_progress"] else None,
            "last_finished": info["last_finished"].id if info["last_finished"] else None,
            "classroom_ok": info["classroom_ok"],
        }
    return Response(data)


def _question_payload(q, saved=""):
    d = {
        "id": q.id, "number": getattr(q, "display_number", None), "type": q.question_type,
        "type_label": q.get_question_type_display(), "text": q.question_text, "marks": q.marks,
        "topic": q.topic, "image": q.image.url if q.image else None,
        "options": [{"key": k, "text": t} for k, t in getattr(q, "display_choices", q.get_choices)]
        if q.question_type in ("mcq", "multi_select") else [],
        "saved": saved,
    }
    if q.question_type == "fill_blank":
        d["blanks"] = max(1, (q.correct_answer or "").count("||") + 1)
    if q.question_type == "code":
        d.update({"language": q.code_language or "python", "starter_code": q.starter_code,
                  "examples": [{"input": t.get("input", ""), "expected": t.get("expected", "")} for t in q.visible_test_cases()]})
    return d


@api_view(["POST"])
@permission_classes(PRIVATE)
def exam_start(request, exam_id):
    exam = get_object_or_404(Exam, id=exam_id)
    existing = ExamAttempt.objects.filter(student=request.user, exam=exam, status="in_progress").exists()
    if exam.access_code and not existing and (request.data.get("access_code") or "").strip() != exam.access_code:
        return _err("This paper needs an access code from your instructor.", status.HTTP_403_FORBIDDEN)
    attempt, reason = engine.start_or_resume(exam, request.user, request)
    if not attempt:
        msg = {"no_attempts_left": "You've used all your attempts for this paper.",
               "not_enrolled": "This paper is only for students in its classroom.",
               "unavailable": "This paper is not open right now."}.get(reason, "Unavailable")
        return _err(msg, status.HTTP_403_FORBIDDEN)
    if engine.is_past_deadline(attempt):
        attempt = engine.submit(attempt, auto=True)
        return Response({"submitted": True, "attempt_id": attempt.id})
    saved = engine.answers_map(attempt)
    qs = engine.ordered_questions(attempt)
    record_activity(request.user, "exam")
    return Response({
        "attempt_id": attempt.id, "attempt_number": attempt.attempt_number,
        "seconds_remaining": attempt.seconds_remaining(), "flagged": attempt.flagged or [],
        "exam": {"id": exam.id, "title": exam.title, "type": exam.exam_type, "practice": exam.is_practice,
                 "allow_back": exam.allow_back_navigation, "track_tabs": exam.track_tab_switches,
                 "max_tab_switches": exam.max_tab_switches, "negative_marking_pct": exam.negative_marking_pct},
        "questions": [_question_payload(q, saved.get(q.id, "")) for q in qs],
    })


def _my_open_attempt(request, attempt_id):
    return get_object_or_404(ExamAttempt.objects.select_related("exam"), id=attempt_id, student=request.user)


@api_view(["POST"])
@permission_classes(PRIVATE)
def attempt_save(request, attempt_id):
    attempt = _my_open_attempt(request, attempt_id)
    if attempt.status != "in_progress":
        return Response({"expired": True, "attempt_id": attempt.id})
    if engine.is_past_deadline(attempt):
        engine.submit(attempt, auto=True)
        return Response({"expired": True, "attempt_id": attempt.id})
    answers = {}
    for k, v in (request.data.get("answers") or {}).items():
        if str(k).isdigit():
            answers[int(k)] = ",".join(v) if isinstance(v, list) else str(v)
    n = engine.save_answers(attempt, answers)
    if isinstance(request.data.get("flagged"), list):
        attempt.flagged = [int(x) for x in request.data["flagged"] if str(x).isdigit()][:500]
        attempt.save(update_fields=["flagged"])
    return Response({"saved": True, "count": n, "seconds_remaining": attempt.seconds_remaining()})


@api_view(["POST"])
@permission_classes(PRIVATE)
def attempt_submit(request, attempt_id):
    attempt = _my_open_attempt(request, attempt_id)
    if attempt.status == "in_progress":
        answers = {}
        for k, v in (request.data.get("answers") or {}).items():
            if str(k).isdigit():
                answers[int(k)] = ",".join(v) if isinstance(v, list) else str(v)
        attempt = engine.submit(attempt, answers, auto=bool(request.data.get("auto")))
        record_activity(request.user, "exam_submit")
    return Response({"attempt_id": attempt.id, "status": attempt.status})


@api_view(["POST"])
@permission_classes(PRIVATE)
def attempt_proctor(request, attempt_id):
    attempt = _my_open_attempt(request, attempt_id)
    if attempt.status != "in_progress" or not attempt.exam.track_tab_switches:
        return Response({"ok": True, "force_submit": False, "tab_switches": attempt.tab_switches})
    return Response({"ok": True, **engine.log_proctor_event(attempt, request.data.get("kind", "app_background"),
                                                             request.data.get("detail", ""))})


@api_view(["POST"])
@permission_classes(PRIVATE)
def attempt_run(request, attempt_id):
    from .code_runner import run_code
    attempt = _my_open_attempt(request, attempt_id)
    if attempt.status != "in_progress":
        return _err("This attempt is closed.")
    q = get_object_or_404(Question, id=request.data.get("question_id"), exam=attempt.exam, question_type="code")
    key = f"exam_runs:{attempt.id}:{q.id}"
    if cache.get(key, 0) >= 40:
        return _err("Run limit reached for this question (40).", status.HTTP_429_TOO_MANY_REQUESTS)
    cache.set(key, cache.get(key, 0) + 1, 6 * 3600)
    code, lang = request.data.get("code", ""), q.code_language or "python"
    results = []
    for t in q.visible_test_cases()[:10]:
        res = run_code(lang, code, t.get("input", ""))
        if res.get("browser_only") or (res.get("error") and "stdout" not in res):
            return Response({"unavailable": True, "error": res.get("error")})
        results.append({"input": t.get("input", ""), "expected": t.get("expected", ""), "actual": res.get("stdout", ""),
                        "stderr": res.get("compile_output") or res.get("stderr", ""),
                        "passed": rules.outputs_match(res.get("stdout", ""), t.get("expected", "")) and not res.get("compile_output")})
    if not results:
        return Response({"custom": run_code(lang, code, request.data.get("stdin", ""))})
    return Response({"results": results})


@api_view(["POST"])
@permission_classes(PRIVATE)
def attempt_check(request, attempt_id):
    attempt = _my_open_attempt(request, attempt_id)
    if not attempt.exam.is_practice:
        return _err("Instant feedback is only for practice papers.", status.HTTP_403_FORBIDDEN)
    q = get_object_or_404(Question, id=request.data.get("question_id"), exam=attempt.exam)
    frac = rules.grade_objective(q.question_type, request.data.get("answer", ""), q.correct_answer,
                                 options={k: t for k, t in q.get_choices}, accepted=rules.split_lines(q.accepted_answers),
                                 case_sensitive=q.case_sensitive, tolerance=q.numeric_tolerance)
    if frac is None:
        return Response({"objective": False, "model_answer": q.correct_answer, "explanation": q.explanation})
    return Response({"objective": True, "correct": frac >= 0.999, "answer": q.correct_answer, "explanation": q.explanation})


@api_view(["GET"])
@permission_classes(PRIVATE)
def attempt_result(request, attempt_id):
    attempt = _my_open_attempt(request, attempt_id)
    exam = attempt.exam
    if attempt.status == "in_progress":
        return Response({"status": "in_progress"})
    if attempt.status == "submitted":
        try:
            attempt = engine.grade_attempt(attempt, notify=False)
        except Exception:  # noqa: BLE001
            return Response({"status": "grading"})
    base = {"attempt_id": attempt.id, "exam": {"id": exam.id, "title": exam.title, "total_marks": exam.total_marks,
                                               "passing_marks": exam.passing_marks},
            "status": attempt.status, "attempt_number": attempt.attempt_number,
            "submitted_at": attempt.end_time.isoformat() if attempt.end_time else None,
            "auto_submitted": attempt.auto_submitted, "time_taken_minutes": attempt.time_taken_minutes}
    if not exam.results_visible():
        return Response({**base, "hidden": True})
    reveal = exam.show_answers_after_submit or exam.is_practice
    rows = engine.result_rows(attempt, reveal)
    best = list(ExamAttempt.objects.filter(exam=exam, status="graded", percentage__isnull=False)
                .values("student").annotate(b=Max("percentage")).values_list("b", flat=True))
    rank = 1 + sum(1 for b in best if attempt.percentage is not None and b > attempt.percentage) if best else None
    allowed = exam.attempts_allowed()
    return Response({
        **base, "hidden": False, "score": float(attempt.score or 0), "percentage": float(attempt.percentage or 0),
        "passed": attempt.is_passed(), "rank": rank, "cohort": len(best), "reveal": reveal,
        "can_retake": exam.is_available() and (allowed is None or engine.finished_attempts(exam, request.user).count() < allowed),
        "topics": [{"topic": t["topic"], "pct": t["pct"]} for t in engine.topic_breakdown(rows)],
        "questions": [{
            "number": i + 1, "type": r["q"].question_type, "type_label": r["q"].get_question_type_display(),
            "text": r["q"].question_text, "marks": r["q"].marks, "earned": float(r["marks"] or 0),
            "given": r["given"], "correct": r["correct"], "is_correct": r["is_correct"], "partial": r["partial"],
            "unanswered": r["unanswered"], "feedback": r["feedback"], "explanation": r["q"].explanation if reveal else "",
            "tests": [{"passed": t.get("passed"), "expected": t.get("expected", ""), "actual": t.get("actual", "")} for t in r["tests"]],
            "hidden_tests": [bool(t.get("passed")) for t in r["hidden_tests"]],
        } for i, r in enumerate(rows)],
    })


@api_view(["GET"])
@permission_classes(PRIVATE)
def results(request):
    qs = ExamAttempt.objects.filter(student=request.user).exclude(status="in_progress").select_related("exam").order_by("-created_at")
    graded = qs.filter(status="graded")
    return Response({
        "avg": float(graded.aggregate(v=Avg("percentage"))["v"] or 0) if graded.exists() else None,
        "best": float(graded.aggregate(v=Max("percentage"))["v"] or 0) if graded.exists() else None,
        "results": [{"attempt_id": a.id, "title": a.exam.title, "status": a.status, "attempt_number": a.attempt_number,
                     "pct": float(a.percentage) if a.percentage is not None and a.exam.results_visible() else None,
                     "passed": a.is_passed() if a.exam.results_visible() else None, "date": a.created_at.isoformat()}
                    for a in qs[:100]],
    })


# =============================================================================
# DOWNLOADS (PUBLIC)
# =============================================================================

@api_view(["GET"])
@permission_classes(PUBLIC)
def downloads(request):
    p = request.query_params
    qs = DownloadResource.objects.filter(is_active=True)
    q = (p.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(tags__icontains=q))
    if p.get("category"):
        qs = qs.filter(category=p["category"])
    if p.get("level"):
        qs = qs.filter(level=p["level"])
    if (p.get("year") or "").isdigit():
        qs = qs.filter(year=int(p["year"]))
    page, meta = _page(request, qs.order_by("-featured", "-created_at"), 30)
    papers = SpecialPaper.objects.filter(is_active=True)
    if q:
        papers = papers.filter(title__icontains=q)
    counts = dict(DownloadResource.objects.filter(is_active=True).values_list("category").annotate(n=Count("id")))
    from .download_links import FREE_LINKS, MATH_PAPER1, MATH_PAPER2
    return Response({
        **meta,
        "results": [{"id": r.id, "title": r.title, "description": r.description, "category": r.get_category_display(),
                     "category_key": r.category, "level": r.get_level_display() if r.level else "", "year": r.year,
                     "size": r.file_size, "ext": r.extension, "downloads": r.download_count,
                     "requires_login": r.requires_login, "featured": r.featured} for r in page],
        "papers": [{"id": s.id, "title": s.title, "paper": s.paper_number, "year": s.year, "public": s.is_public,
                    "category": s.get_category_display()} for s in papers[:50]] if not p.get("category") and page.number == 1 else [],
        "categories": [{"key": k, "label": v, "count": counts.get(k, 0)} for k, v in DownloadResource.CATEGORY_CHOICES if counts.get(k)],
        "math": {"paper1": MATH_PAPER1, "paper2": MATH_PAPER2}, "links": FREE_LINKS,
    })


@api_view(["POST"])
@permission_classes(PUBLIC)
def download_link(request, resource_id):
    """Short-lived public URL for a file (opens in the phone's browser / PDF viewer)."""
    r = get_object_or_404(DownloadResource, id=resource_id, is_active=True)
    if r.requires_login and not request.user.is_authenticated:
        return _err("Sign in (free) to download this file.", status.HTTP_401_UNAUTHORIZED)
    DownloadResource.objects.filter(pk=r.pk).update(download_count=F("download_count") + 1)
    try:
        url = r.file.url
        if url.startswith("http"):
            return Response({"url": url})
    except Exception:  # noqa: BLE001
        pass
    token = signing.dumps({"r": r.id}, salt=SIGNER_SALT + "-dl")
    return Response({"url": request.build_absolute_uri(reverse("siteapp:mobile_file", args=[token]))})


def mobile_file(request, token):
    try:
        data = signing.loads(token, salt=SIGNER_SALT + "-dl", max_age=600)
    except signing.BadSignature:
        raise Http404
    r = get_object_or_404(DownloadResource, id=data.get("r"), is_active=True)
    import os
    return FileResponse(r.file.open("rb"), as_attachment=not r.is_pdf, filename=os.path.basename(r.file.name),
                        content_type="application/pdf" if r.is_pdf else None)


@api_view(["POST"])
@permission_classes(PUBLIC)
def paper_link(request, paper_id):
    from django.conf import settings
    from siteproject.storage_backends import get_signed_url
    paper = get_object_or_404(SpecialPaper, id=paper_id, is_active=True)
    if not paper.is_public and not request.user.is_authenticated:
        return _err("Sign in (free) to download this paper.", status.HTTP_401_UNAUTHORIZED)
    url = get_signed_url(bucket_name=settings.SUPABASE_PAPERS_BUCKET, path=paper.supabase_path, expiry_seconds=300)
    if not url:
        return _err("Download unavailable right now.", status.HTTP_503_SERVICE_UNAVAILABLE)
    SpecialPaper.objects.filter(pk=paper.pk).update(download_count=F("download_count") + 1)
    return Response({"url": url})


# =============================================================================
# BLOG (PUBLIC)
# =============================================================================

@api_view(["GET"])
@permission_classes(PUBLIC)
def blog(request):
    qs = BlogPost.objects.order_by("-created_at")
    q = (request.query_params.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(content__icontains=q))
    page, meta = _page(request, qs, 20)
    return Response({**meta, "results": [{"slug": b.slug, "title": b.title, "category": b.category,
                                          "date": b.created_at.isoformat(), "excerpt": b.content[:200],
                                          "image": _abs(request, b.image.url) if b.image else None} for b in page]})


@api_view(["GET"])
@permission_classes(PUBLIC)
def blog_post(request, slug):
    b = get_object_or_404(BlogPost, slug=slug)
    return Response({"slug": b.slug, "title": b.title, "category": b.category, "date": b.created_at.isoformat(),
                     "content": b.content, "image": _abs(request, b.image.url) if b.image else None,
                     "author": b.author.get_full_name() if b.author_id else "Bluewave Academy",
                     "url": request.build_absolute_uri(reverse("siteapp:blog_detail", args=[b.slug]))})


# =============================================================================
# COMMUNITY (read PUBLIC, write signed in)
# =============================================================================

def _post_card(p):
    return {"slug": p.slug, "title": p.title, "excerpt": p.body[:160], "category": p.get_category_display(),
            "category_key": p.category, "tags": p.tag_list(), "author": p.author.get_full_name() or p.author.username,
            "score": p.score, "views": p.views, "replies": getattr(p, "reply_count", None), "solved": p.is_solved,
            "pinned": p.is_pinned, "last_activity": p.last_activity.isoformat()}


@api_view(["GET", "POST"])
@permission_classes(PUBLIC)
def community(request):
    if request.method == "POST":
        if not request.user.is_authenticated:
            return _err("Sign in to post.", status.HTTP_401_UNAUTHORIZED)
        d = request.data
        title, body = (d.get("title") or "").strip(), (d.get("body") or "").strip()
        if len(title) < 8 or len(body) < 15:
            return _err("Give a clear title (8+ characters) and some detail (15+ characters).")
        if not _rate_ok(request, "community_post", 15, 86400):
            return _err("You've posted a lot today — try again tomorrow.", status.HTTP_429_TOO_MANY_REQUESTS)
        cat = d.get("category") if d.get("category") in dict(CommunityPost.CATEGORY_CHOICES) else "question"
        post = CommunityPost.objects.create(
            author=request.user, title=title[:200], body=body[:20000], category=cat,
            tags=",".join(t.strip().lower()[:30] for t in str(d.get("tags") or "").split(",") if t.strip())[:200],
            code=(d.get("code") or "")[:20000], code_language=(d.get("code_language") or "")[:30],
        )
        record_activity(request.user, "community")
        if d.get("ask_ai"):
            _ai_reply(post)
        return Response({"slug": post.slug}, status=status.HTTP_201_CREATED)

    qs = CommunityPost.objects.select_related("author").annotate(reply_count=Count("replies"))
    p = request.query_params
    if p.get("category") in dict(CommunityPost.CATEGORY_CHOICES):
        qs = qs.filter(category=p["category"])
    q = (p.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(body__icontains=q) | Q(tags__icontains=q))
    if p.get("filter") == "unanswered":
        qs = qs.filter(reply_count=0)
    order = {"new": ["-is_pinned", "-created_at"], "top": ["-is_pinned", "-score"]}.get(p.get("sort"), ["-is_pinned", "-last_activity"])
    page, meta = _page(request, qs.order_by(*order), 20)
    return Response({**meta, "results": [_post_card(x) for x in page],
                     "categories": [{"key": k, "label": v} for k, v in CommunityPost.CATEGORY_CHOICES]})


@api_view(["GET"])
@permission_classes(PUBLIC)
def community_post(request, slug):
    post = get_object_or_404(CommunityPost.objects.select_related("author"), slug=slug)
    CommunityPost.objects.filter(pk=post.pk).update(views=F("views") + 1)
    votes = {}
    if request.user.is_authenticated:
        for v in CommunityVote.objects.filter(user=request.user).filter(Q(post=post) | Q(reply__post=post)):
            votes[f"p{v.post_id}" if v.post_id else f"r{v.reply_id}"] = v.value
    replies = list(post.replies.select_related("author").order_by("-score", "created_at"))
    if post.accepted_reply_id:
        replies.sort(key=lambda r: r.id != post.accepted_reply_id)
    me = request.user if request.user.is_authenticated else None
    return Response({
        **_post_card(post), "id": post.id, "body": post.body, "code": post.code, "code_language": post.code_language,
        "created_at": post.created_at.isoformat(), "locked": post.is_locked, "my_vote": votes.get(f"p{post.id}", 0),
        "can_accept": bool(me and (me.id == post.author_id or me.is_staff)),
        "url": request.build_absolute_uri(post.get_absolute_url()),
        "replies": [{"id": r.id, "body": r.body, "ai": r.is_ai, "score": r.score, "created_at": r.created_at.isoformat(),
                     "author": "Bluewave AI" if r.is_ai else (r.author.get_full_name() or r.author.username if r.author else "deleted"),
                     "tutor": bool(r.author and r.author.is_staff), "accepted": r.id == post.accepted_reply_id,
                     "my_vote": votes.get(f"r{r.id}", 0)} for r in replies],
        "has_ai": any(r.is_ai for r in replies),
    })


@api_view(["POST"])
@permission_classes(PRIVATE)
def community_reply(request, slug):
    post = get_object_or_404(CommunityPost, slug=slug)
    if post.is_locked and not request.user.is_staff:
        return _err("This thread is locked.")
    body = (request.data.get("body") or "").strip()
    if len(body) < 2:
        return _err("Write a reply first.")
    if not _rate_ok(request, "community_reply", 60, 3600):
        return _err("Slow down a little.", status.HTTP_429_TOO_MANY_REQUESTS)
    reply = CommunityReply.objects.create(post=post, author=request.user, body=body[:20000])
    CommunityPost.objects.filter(pk=post.pk).update(last_activity=timezone.now())
    if post.author_id != request.user.id:
        _notify(post.author, "New reply on your post", f"{request.user.get_full_name()}: {body[:80]}",
                post.get_absolute_url(), "chat")
    return Response({"id": reply.id}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes(PRIVATE)
def community_ai(request, slug):
    post = get_object_or_404(CommunityPost, slug=slug)
    if post.replies.filter(is_ai=True).exists():
        return Response({"ok": True})
    if not _rate_ok(request, "community_ai", 20, 3600):
        return _err("AI limit reached — try later.", status.HTTP_429_TOO_MANY_REQUESTS)
    return Response({"ok": bool(_ai_reply(post))})


@api_view(["POST"])
@permission_classes(PRIVATE)
def community_vote(request):
    kind, oid = request.data.get("kind"), request.data.get("id")
    value = 1 if int(request.data.get("value", 1)) > 0 else -1
    target = get_object_or_404(CommunityPost if kind == "post" else CommunityReply, id=oid)
    if target.author_id == request.user.id:
        return _err("You can't vote on your own post.")
    flt = {"post": target} if kind == "post" else {"reply": target}
    vote = CommunityVote.objects.filter(user=request.user, **flt).first()
    if vote and vote.value == value:
        vote.delete()
        delta, mine = -value, 0
    elif vote:
        delta, mine = value - vote.value, value
        vote.value = value
        vote.save(update_fields=["value"])
    else:
        CommunityVote.objects.create(user=request.user, value=value, **flt)
        delta, mine = value, value
    type(target).objects.filter(pk=target.pk).update(score=F("score") + delta)
    target.refresh_from_db(fields=["score"])
    return Response({"score": target.score, "mine": mine})


@api_view(["POST"])
@permission_classes(PRIVATE)
def community_accept(request, reply_id):
    reply = get_object_or_404(CommunityReply.objects.select_related("post"), id=reply_id)
    post = reply.post
    if request.user.id != post.author_id and not request.user.is_staff:
        return _err("Only the author can accept an answer.", status.HTTP_403_FORBIDDEN)
    if post.accepted_reply_id == reply.id:
        post.accepted_reply, post.is_solved = None, False
    else:
        post.accepted_reply, post.is_solved = reply, True
    post.save(update_fields=["accepted_reply", "is_solved"])
    return Response({"accepted": post.accepted_reply_id == reply.id})


# =============================================================================
# CODE IDE (PUBLIC run with IP limits; save/AI signed in)
# =============================================================================

@api_view(["GET"])
@permission_classes(PUBLIC)
def ide_languages(request):
    from .code_runner import backend_name, public_language_list
    return Response({"languages": public_language_list(), "server": bool(backend_name())})


@api_view(["POST"])
@permission_classes(PUBLIC)
def ide_run(request):
    from .code_runner import run_code
    limit = 120 if request.user.is_authenticated else 30
    if not _rate_ok(request, "m_ide_run", limit, 3600):
        return _err(f"Run limit reached ({limit} per hour)." + ("" if request.user.is_authenticated else " Sign in for more."),
                    status.HTTP_429_TOO_MANY_REQUESTS)
    res = run_code(request.data.get("language", ""), request.data.get("code", ""), request.data.get("stdin", ""), timeout_ms=6000)
    return Response(res)


@api_view(["POST"])
@permission_classes(PRIVATE)
def ide_ai(request):
    from .ai_engine import ai_chat
    if not _rate_ok(request, "ide_ai", 40, 3600):
        return _err("AI limit reached (40 per hour).", status.HTTP_429_TOO_MANY_REQUESTS)
    action = request.data.get("action", "explain")
    lang = request.data.get("language", "code")
    instruction = IDE_AI_PROMPTS.get(action, IDE_AI_PROMPTS["explain"]).format(lang=lang, target=request.data.get("target", "Python"))
    if request.data.get("error"):
        instruction += f"\nThe program produced this error/output:\n{str(request.data['error'])[:4000]}"
    if request.data.get("question"):
        instruction = str(request.data["question"])[:2000]
    res = ai_chat([
        {"role": "system", "content": "You are Bluewave Academy's coding mentor. Be accurate, concise and encouraging. Use Markdown with fenced code blocks."},
        {"role": "user", "content": f"{instruction}\n\n```{lang}\n{str(request.data.get('code', ''))[:24000]}\n```"},
    ], temperature=0.3, max_tokens=2200)
    if not res:
        return _err("The AI assistant is unavailable right now.", status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"text": res.text, "provider": res.label})


@api_view(["GET", "POST"])
@permission_classes(PRIVATE)
def snippets(request):
    if request.method == "POST":
        d = request.data
        s = CodeSnippet.objects.filter(id=d.get("id"), owner=request.user).first() if d.get("id") else None
        s = s or CodeSnippet(owner=request.user)
        s.title = (d.get("title") or "Untitled")[:150]
        s.language = (d.get("language") or "python")[:30]
        s.code = (d.get("code") or "")[:200000]
        s.stdin = (d.get("stdin") or "")[:20000]
        s.is_public = bool(d.get("is_public"))
        s.save()
        return Response({"id": s.id, "share_url": request.build_absolute_uri(reverse("siteapp:ide_share", args=[s.share_id]))})
    return Response({"results": [{"id": s.id, "title": s.title, "language": s.language, "code": s.code, "stdin": s.stdin,
                                  "updated_at": s.updated_at.isoformat(), "is_public": s.is_public,
                                  "share_url": request.build_absolute_uri(reverse("siteapp:ide_share", args=[s.share_id]))}
                                 for s in CodeSnippet.objects.filter(owner=request.user)[:100]]})


@api_view(["DELETE"])
@permission_classes(PRIVATE)
def snippet_delete(request, snippet_id):
    CodeSnippet.objects.filter(id=snippet_id, owner=request.user).delete()
    return Response({"ok": True})


# =============================================================================
# DIAGRAMS (generate PUBLIC — offline templates for guests)
# =============================================================================

@api_view(["POST"])
@permission_classes(PUBLIC)
def diagram_generate(request):
    from .diagram_engine import fallback, generate_diagram
    prompt = (request.data.get("prompt") or "").strip()
    kind = request.data.get("type", "flowchart")
    if not prompt:
        return _err("Describe the diagram you want.")
    if not request.user.is_authenticated:
        return Response({"source": fallback(prompt, kind), "engine": "offline-template",
                         "note": "Sign in for AI-quality diagrams."})
    if not _rate_ok(request, "diagram_ai", 60, 3600):
        return _err("Diagram limit reached (60 per hour).", status.HTTP_429_TOO_MANY_REQUESTS)
    current = request.data.get("current") if request.data.get("refine") else ""
    source, eng = generate_diagram(prompt, kind, current=current or "")
    return Response({"source": source, "engine": eng})


@api_view(["GET", "POST"])
@permission_classes(PRIVATE)
def diagrams(request):
    if request.method == "POST":
        d = request.data
        g = Diagram.objects.filter(id=d.get("id"), owner=request.user).first() if d.get("id") else None
        g = g or Diagram(owner=request.user)
        g.title = (d.get("title") or "Untitled diagram")[:150]
        g.diagram_type = d.get("type") if d.get("type") in dict(Diagram.TYPE_CHOICES) else "flowchart"
        g.source = (d.get("source") or "")[:100000]
        g.prompt = (d.get("prompt") or "")[:4000]
        g.engine = (d.get("engine") or "")[:40]
        g.is_public = bool(d.get("is_public"))
        g.save()
        return Response({"id": g.id, "share_url": request.build_absolute_uri(reverse("siteapp:diagram_share", args=[g.share_id]))})
    return Response({"results": [{"id": g.id, "title": g.title, "type": g.diagram_type, "source": g.source, "prompt": g.prompt,
                                  "updated_at": g.updated_at.isoformat(),
                                  "share_url": request.build_absolute_uri(reverse("siteapp:diagram_share", args=[g.share_id]))}
                                 for g in Diagram.objects.filter(owner=request.user)[:100]],
                     "types": [{"key": k, "label": v} for k, v in Diagram.TYPE_CHOICES]})


@api_view(["DELETE"])
@permission_classes(PRIVATE)
def diagram_delete(request, diagram_id):
    Diagram.objects.filter(id=diagram_id, owner=request.user).delete()
    return Response({"ok": True})


# =============================================================================
# AI TUTOR
# =============================================================================

@api_view(["GET"])
@permission_classes(PRIVATE)
def tutor_history(request):
    convo = TutorConversation.objects.filter(user=request.user).order_by("-updated_at").first()
    msgs = list(convo.messages.order_by("timestamp").values("role", "content", "timestamp")[:200]) if convo else []
    return Response({"messages": [{"role": m["role"], "content": m["content"], "ts": m["timestamp"].isoformat()} for m in msgs]})


@api_view(["POST"])
@permission_classes(PRIVATE)
def tutor_chat(request):
    message = (request.data.get("message") or "").strip()[:6000]
    if not message:
        return _err("Type a question.")
    if not _rate_ok(request, "tutor", 80, 3600):
        return _err("Hourly tutor limit reached (80). Take a break and come back!", status.HTTP_429_TOO_MANY_REQUESTS)
    text, provider = tutor_reply(request.user, message, request.data.get("mode", "tutor"))
    return Response({"reply": text, "provider": provider})


@api_view(["POST"])
@permission_classes(PRIVATE)
def tutor_reset(request):
    TutorConversation.objects.create(user=request.user)
    return Response({"ok": True})


# =============================================================================
# LIVE CLASSES & PRIVATE LESSONS
# =============================================================================

def _visible_live(user):
    now = timezone.now()
    qs = LiveSession.objects.exclude(status__in=["ended", "cancelled"]).filter(
        scheduled_start__gte=now - timedelta(hours=6)).select_related("host")
    if not user.is_staff:
        classes = user.enrollments.filter(is_active=True).values_list("classroom_id", flat=True)
        courses = user.course_enrollments.values_list("course_id", flat=True)
        qs = qs.filter(Q(open_to_all_students=True) | Q(invitees=user) | Q(classroom_id__in=classes) |
                       Q(course_id__in=courses) | Q(host=user)).distinct()
    return [s for s in qs.order_by("scheduled_start")[:30] if s.status == "live" or s.scheduled_end + timedelta(minutes=30) >= now]


def _live_card(s, user):
    return {"room": s.room_code, "title": s.title, "description": s.description, "type": s.get_session_type_display(),
            "host": s.host.get_full_name() or s.host.username, "start": s.scheduled_start.isoformat(),
            "duration": s.duration_minutes, "status": s.status, "joinable": s.is_joinable_now(),
            "is_host": s.is_host(user)}


@api_view(["GET"])
@permission_classes(PRIVATE)
def live(request):
    past = (LiveSession.objects.filter(Q(invitees=request.user) | Q(open_to_all_students=True), status="ended")
            .exclude(recording_url="").distinct().order_by("-scheduled_start")[:10])
    return Response({
        "upcoming": [_live_card(s, request.user) for s in _visible_live(request.user)],
        "recordings": [{"title": s.title, "date": s.scheduled_start.isoformat(), "url": s.recording_url} for s in past],
    })


@api_view(["POST"])
@permission_classes(PRIVATE)
def live_join(request, room_code):
    s = get_object_or_404(LiveSession, room_code=room_code)
    if not s.can_join(request.user):
        return _err("You're not invited to this class.", status.HTTP_403_FORBIDDEN)
    if not s.is_joinable_now() and not s.is_host(request.user):
        return _err("The room opens 15 minutes before the class starts.", status.HTTP_403_FORBIDDEN)
    return Response({"url": _bridge_url(request, request.user, reverse("siteapp:live_room", args=[s.room_code]))})


@api_view(["GET", "POST"])
@permission_classes(PRIVATE)
def lessons(request):
    if request.method == "POST":
        topic = (request.data.get("topic") or "").strip()
        if not topic:
            return _err("Tell us what you'd like help with.")
        if not _rate_ok(request, "lesson_req", 5, 86400):
            return _err("You've sent several requests today.", status.HTTP_429_TOO_MANY_REQUESTS)
        r = LessonRequest.objects.create(
            student=request.user, topic=topic[:200], details=(request.data.get("details") or "")[:4000],
            preferred_times=(request.data.get("preferred_times") or "")[:255],
            mode="physical" if request.data.get("mode") == "physical" else "online")
        for admin in get_user_model().objects.filter(is_staff=True, is_active=True)[:10]:
            _notify(admin, "New private lesson request", f"{request.user.get_full_name()}: {r.topic}",
                    reverse("siteapp:admin_lesson_requests"))
        return Response({"id": r.id}, status=status.HTTP_201_CREATED)
    return Response({"results": [{"id": r.id, "topic": r.topic, "status": r.status, "status_label": r.get_status_display(),
                                  "mode": r.get_mode_display(), "created_at": r.created_at.isoformat(), "note": r.admin_note,
                                  "room": r.session.room_code if r.session else None,
                                  "start": r.session.scheduled_start.isoformat() if r.session else None}
                                 for r in LessonRequest.objects.filter(student=request.user).select_related("session")[:30]]})


# =============================================================================
# NOTIFICATIONS
# =============================================================================

@api_view(["GET"])
@permission_classes(PRIVATE)
def notifications(request):
    qs = Notification.objects.filter(user=request.user).order_by("-created_at")[:50]
    return Response({"results": [{"id": n.id, "title": n.title, "message": n.message, "type": n.notification_type,
                                  "url": n.url, "read": n.is_read, "date": n.created_at.isoformat()} for n in qs]})


@api_view(["POST"])
@permission_classes(PRIVATE)
def notifications_read(request):
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    return Response({"ok": True})
