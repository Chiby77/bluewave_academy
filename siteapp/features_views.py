"""
Bluewave Academy v3 — student platform features.

* Live classes (built-in WebRTC rooms + optional Jitsi/JaaS) & private lessons
* Online IDE (30+ languages, saved/shared snippets, AI explain/fix)
* AI Diagram Studio (prompt -> ERD / flowchart / UML via Mermaid)
* Community (Q&A, votes, accepted answers, AI answers)
* AI Tutor page
* Downloads centre (public) + admin bulk upload
"""

from __future__ import annotations

import json
import logging
import os
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Count, F, Q, Sum
from django.http import FileResponse, Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from .admin_views import admin_required
from .models import (
    Classroom, CodeSnippet, CommunityPost, CommunityReply, CommunityVote, Course, CustomUser, Diagram,
    DownloadResource, ExamAttempt, LessonRequest, LiveSession, SessionAttendance, SpecialPaper,
    TutorConversation, TutorMessage, record_activity,
)

log = logging.getLogger("siteapp.features")
LOGIN = "siteapp:login"


def _base(request):
    return "siteapp/student/base_student.html" if request.user.is_authenticated else "siteapp/public_base.html"


def _rate_ok(request, key: str, limit: int, window: int = 3600) -> bool:
    """Simple per-user (or per-IP) fixed-window rate limit."""
    who = request.user.id if request.user.is_authenticated else request.META.get("REMOTE_ADDR", "anon")
    ck = f"rl:{key}:{who}"
    n = cache.get(ck, 0)
    if n >= limit:
        return False
    cache.set(ck, n + 1, window)
    return True


def _notify(user, title, message, url, kind="system"):
    try:
        from .notifications import send_notification_to_user
        send_notification_to_user(user, title, message, notification_type=kind, url=url)
    except Exception as e:  # noqa: BLE001
        log.warning("notify failed: %s", e)


# =============================================================================
# LIVE CLASSES
# =============================================================================

def _visible_sessions(user):
    qs = LiveSession.objects.exclude(status="cancelled").select_related("host", "classroom", "course")
    if user.is_staff:
        return qs
    classrooms = user.enrollments.filter(is_active=True).values_list("classroom_id", flat=True)
    courses = user.course_enrollments.values_list("course_id", flat=True)
    return qs.filter(
        Q(open_to_all_students=True) | Q(invitees=user) | Q(classroom_id__in=classrooms) |
        Q(course_id__in=courses) | Q(host=user)
    ).distinct()


@login_required(login_url=LOGIN)
def live_sessions(request):
    now = timezone.now()
    qs = _visible_sessions(request.user)
    upcoming = [s for s in qs.filter(scheduled_start__gte=now - timedelta(hours=6)).exclude(status="ended")
                .order_by("scheduled_start")[:40] if s.scheduled_end + timedelta(minutes=30) >= now or s.status == "live"]
    past = qs.filter(Q(status="ended") | Q(scheduled_start__lt=now - timedelta(hours=6))).order_by("-scheduled_start")[:20]
    my_requests = LessonRequest.objects.filter(student=request.user).select_related("session")[:10]
    return render(request, "siteapp/live/list.html", {
        "upcoming": upcoming, "past": past, "my_requests": my_requests,
        "live_now": [s for s in upcoming if s.is_joinable_now()],
    })


@login_required(login_url=LOGIN)
def live_room(request, room_code):
    session = get_object_or_404(LiveSession, room_code=room_code)
    if not session.can_join(request.user):
        return HttpResponseForbidden("You are not invited to this session.")
    if session.status == "cancelled":
        messages.error(request, "This session was cancelled.")
        return redirect("siteapp:live_sessions")
    is_host = session.is_host(request.user)
    if not session.is_joinable_now() and not is_host:
        messages.info(request, f"This room opens 15 minutes before {session.scheduled_start:%d %b %H:%M}.")
        return redirect("siteapp:live_sessions")
    if is_host and session.status == "scheduled":
        session.status = "live"
        session.started_at = timezone.now()
        session.save(update_fields=["status", "started_at"])
    att, created = SessionAttendance.objects.get_or_create(session=session, user=request.user)
    if not created:
        SessionAttendance.objects.filter(pk=att.pk).update(joins=F("joins") + 1, last_seen=timezone.now())
    record_activity(request.user, "live")

    jitsi_domain = os.environ.get("JITSI_DOMAIN", "").strip() or ("8x8.vc" if os.environ.get("JAAS_APP_ID") else "")
    jaas_app = os.environ.get("JAAS_APP_ID", "").strip()
    jitsi_room = f"{jaas_app}/{session.room_code}" if jaas_app else session.room_code
    ice = [{"urls": ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]}]
    if os.environ.get("TURN_URL"):
        ice.append({"urls": [u.strip() for u in os.environ["TURN_URL"].split(",")],
                    "username": os.environ.get("TURN_USERNAME", ""), "credential": os.environ.get("TURN_PASSWORD", "")})
    config = {
        "room": session.room_code,
        "provider": "jitsi" if session.provider == "jitsi" and jitsi_domain else "builtin",
        "jitsiDomain": jitsi_domain,
        "jitsiRoom": jitsi_room,
        "jaasJwt": _jaas_jwt(request.user, session, is_host) if jaas_app else "",
        "isHost": is_host,
        "userId": request.user.id,
        "name": request.user.get_full_name() or request.user.username,
        "maxParticipants": session.max_participants,
        "allowChat": session.allow_chat,
        "allowStudentShare": session.allow_student_screen_share,
        "iceServers": ice,
        "endUrl": reverse("siteapp:live_end", args=[session.room_code]),
        "leaveUrl": reverse("siteapp:live_sessions"),
        "ideUrl": reverse("siteapp:ide"),
    }
    return render(request, "siteapp/live/room.html", {"session": session, "config": config, "is_host": is_host})


def _jaas_jwt(user, session, is_host):
    """Sign a JaaS JWT (RS256) when JAAS_PRIVATE_KEY + JAAS_KEY_ID are configured. Returns '' otherwise."""
    key = os.environ.get("JAAS_PRIVATE_KEY", "").replace("\\n", "\n").strip()
    kid = os.environ.get("JAAS_KEY_ID", "").strip()
    app = os.environ.get("JAAS_APP_ID", "").strip()
    if not (key and kid and app):
        return ""
    try:
        import jwt  # PyJWT (optional dependency)
    except ImportError:
        log.warning("PyJWT not installed — JaaS rooms will open without moderator rights.")
        return ""
    now = int(timezone.now().timestamp())
    payload = {
        "aud": "jitsi", "iss": "chat", "sub": app, "room": "*", "iat": now, "nbf": now - 10, "exp": now + 4 * 3600,
        "context": {
            "user": {"id": str(user.id), "name": user.get_full_name() or user.username, "email": user.email or "",
                     "moderator": "true" if is_host else "false"},
            "features": {"livestreaming": "false", "recording": "true" if is_host else "false",
                         "transcription": "false", "outbound-call": "false"},
        },
    }
    try:
        return jwt.encode(payload, key, algorithm="RS256", headers={"kid": kid, "typ": "JWT"})
    except Exception as e:  # noqa: BLE001
        log.warning("JaaS JWT signing failed: %s", e)
        return ""


@login_required(login_url=LOGIN)
@require_POST
def live_end(request, room_code):
    session = get_object_or_404(LiveSession, room_code=room_code)
    if not session.is_host(request.user):
        return JsonResponse({"error": "Only the host can end the session."}, status=403)
    session.status = "ended"
    session.ended_at = timezone.now()
    session.save(update_fields=["status", "ended_at"])
    try:
        from channels.layers import get_channel_layer
        from asgiref.sync import async_to_sync
        async_to_sync(get_channel_layer().group_send)(f"live_{session.room_code}", {"type": "room.ended"})
    except Exception:  # noqa: BLE001
        pass
    return JsonResponse({"ok": True, "redirect_url": reverse("siteapp:live_sessions")})


@admin_required
def live_session_form(request, session_id=None):
    session = get_object_or_404(LiveSession, id=session_id) if session_id else None
    if request.method == "POST":
        p = request.POST
        s = session or LiveSession(host=request.user)
        s.title = (p.get("title") or "Live class").strip()[:200]
        s.description = p.get("description", "")
        s.session_type = p.get("session_type") if p.get("session_type") in dict(LiveSession.TYPE_CHOICES) else "lecture"
        s.provider = p.get("provider") if p.get("provider") in dict(LiveSession.PROVIDER_CHOICES) else "builtin"
        start = parse_datetime(p.get("scheduled_start") or "")
        if start and timezone.is_naive(start):
            start = timezone.make_aware(start)
        s.scheduled_start = start or timezone.now()
        s.duration_minutes = max(10, min(600, int(p.get("duration_minutes") or 60)))
        s.max_participants = max(2, min(50, int(p.get("max_participants") or 8)))
        s.open_to_all_students = p.get("open_to_all_students") == "on"
        s.allow_chat = p.get("allow_chat") == "on"
        s.allow_student_screen_share = p.get("allow_student_screen_share") == "on"
        s.classroom_id = int(p["classroom"]) if (p.get("classroom") or "").isdigit() else None
        s.course_id = int(p["course"]) if (p.get("course") or "").isdigit() else None
        s.recording_url = p.get("recording_url", "")
        s.notes = p.get("notes", "")
        if p.get("status") in dict(LiveSession.STATUS_CHOICES):
            s.status = p.get("status")
        s.save()
        invitee_ids = [int(x) for x in p.getlist("invitees") if x.isdigit()]
        s.invitees.set(CustomUser.objects.filter(id__in=invitee_ids))
        if not session:
            url = reverse("siteapp:live_room", args=[s.room_code])
            for u in s.invitees.all():
                _notify(u, "Live class scheduled", f"{s.title} — {timezone.localtime(s.scheduled_start):%a %d %b, %H:%M}", url, "announcement")
        messages.success(request, "Live session saved.")
        return redirect("siteapp:live_sessions")
    return render(request, "siteapp/live/form.html", {
        "session": session,
        "types": LiveSession.TYPE_CHOICES,
        "providers": LiveSession.PROVIDER_CHOICES,
        "statuses": LiveSession.STATUS_CHOICES,
        "classrooms": Classroom.objects.filter(is_active=True).order_by("name"),
        "courses": Course.objects.order_by("title"),
        "students": CustomUser.objects.filter(is_active=True, is_staff=False).order_by("first_name", "last_name")[:2000],
        "invited": set(session.invitees.values_list("id", flat=True)) if session else set(),
        "jitsi_ready": bool(os.environ.get("JITSI_DOMAIN") or os.environ.get("JAAS_APP_ID")),
        "prefill_student": request.GET.get("student", ""),
        "prefill_request": request.GET.get("request", ""),
    })


@admin_required
def live_attendance(request, room_code):
    session = get_object_or_404(LiveSession, room_code=room_code)
    rows = session.attendance.select_related("user").order_by("first_joined")
    return render(request, "siteapp/live/attendance.html", {"session": session, "rows": rows})


# ---- Private lesson requests ------------------------------------------------

@login_required(login_url=LOGIN)
def lesson_request(request):
    if request.method == "POST":
        topic = (request.POST.get("topic") or "").strip()
        if not topic:
            messages.error(request, "Tell us what you'd like help with.")
        elif not _rate_ok(request, "lesson_req", 5, 86400):
            messages.error(request, "You've sent several requests today — we'll get back to you soon.")
        else:
            req = LessonRequest.objects.create(
                student=request.user, topic=topic[:200], details=request.POST.get("details", "")[:4000],
                preferred_times=request.POST.get("preferred_times", "")[:255],
                mode=request.POST.get("mode") if request.POST.get("mode") in ("online", "physical") else "online",
            )
            for admin in CustomUser.objects.filter(is_staff=True, is_active=True)[:10]:
                _notify(admin, "New private lesson request", f"{request.user.get_full_name()}: {req.topic}",
                        reverse("siteapp:admin_lesson_requests"))
            messages.success(request, "Request sent! You'll be notified when your lesson is scheduled.")
            return redirect("siteapp:lesson_request")
    return render(request, "siteapp/live/request.html", {
        "requests": LessonRequest.objects.filter(student=request.user).select_related("session"),
    })


@admin_required
def admin_lesson_requests(request):
    if request.method == "POST":
        req = get_object_or_404(LessonRequest, id=request.POST.get("request_id"))
        action = request.POST.get("action")
        req.admin_note = request.POST.get("admin_note", req.admin_note)
        if action == "schedule":
            start = parse_datetime(request.POST.get("scheduled_start") or "")
            if start and timezone.is_naive(start):
                start = timezone.make_aware(start)
            session = LiveSession.objects.create(
                title=f"Private lesson: {req.topic}"[:200], description=req.details, session_type="private",
                provider="builtin", host=request.user, scheduled_start=start or timezone.now() + timedelta(days=1),
                duration_minutes=int(request.POST.get("duration_minutes") or 60), max_participants=2,
            )
            session.invitees.add(req.student)
            req.session, req.status = session, "scheduled"
            _notify(req.student, "Private lesson scheduled",
                    f"{req.topic} — {timezone.localtime(session.scheduled_start):%a %d %b, %H:%M}",
                    reverse("siteapp:live_room", args=[session.room_code]), "announcement")
        elif action in ("declined", "completed", "pending"):
            req.status = action
            if action == "declined":
                _notify(req.student, "Private lesson request update", req.admin_note or "We can't take this request right now.",
                        reverse("siteapp:lesson_request"))
        req.save()
        messages.success(request, "Request updated.")
        return redirect("siteapp:admin_lesson_requests")
    status = request.GET.get("status", "pending")
    qs = LessonRequest.objects.select_related("student", "session")
    if status != "all":
        qs = qs.filter(status=status)
    return render(request, "siteapp/live/admin_requests.html", {"requests": qs[:200], "status": status,
                                                                 "statuses": LessonRequest.STATUS_CHOICES})


# =============================================================================
# ONLINE IDE
# =============================================================================

def ide(request, share_id=None):
    from .code_runner import backend_name, public_language_list
    snippet = None
    if share_id:
        snippet = get_object_or_404(CodeSnippet, share_id=share_id)
        if not snippet.is_public and snippet.owner_id != getattr(request.user, "id", None):
            raise Http404
    mine = []
    if request.user.is_authenticated:
        mine = list(CodeSnippet.objects.filter(owner=request.user).values("id", "title", "language", "share_id", "updated_at")[:60])
        for m in mine:
            m["updated_at"] = m["updated_at"].isoformat()
        record_activity(request.user, "ide")
    config = {
        "languages": public_language_list(),
        "serverRunner": bool(backend_name()),
        "authenticated": request.user.is_authenticated,
        "runUrl": reverse("siteapp:ide_run"),
        "saveUrl": reverse("siteapp:ide_save"),
        "aiUrl": reverse("siteapp:ide_ai"),
        "loginUrl": reverse("siteapp:login") + "?next=" + reverse("siteapp:ide"),
        "shareBase": request.build_absolute_uri(reverse("siteapp:ide")),
        "snippet": {
            "id": snippet.id if snippet and snippet.owner_id == getattr(request.user, "id", None) else None,
            "title": snippet.title, "language": snippet.language, "code": snippet.code, "stdin": snippet.stdin,
            "share_id": snippet.share_id, "is_public": snippet.is_public,
            "owner": snippet.owner.get_full_name() or snippet.owner.username,
        } if snippet else None,
        "mine": mine,
        "initialLanguage": request.GET.get("lang", ""),
    }
    return render(request, "siteapp/ide/ide.html", {"config": config, "snippet": snippet})


@require_POST
def ide_run(request):
    from .code_runner import run_code
    if not request.user.is_authenticated:
        return JsonResponse({"ok": False, "error": "Sign in to run this language on our servers (JavaScript, Python, HTML and SQL run in your browser without an account)."}, status=401)
    if not _rate_ok(request, "ide_run", 120, 3600):
        return JsonResponse({"ok": False, "error": "Run limit reached (120 per hour). Take a short break!"}, status=429)
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"ok": False, "error": "Bad request"}, status=400)
    res = run_code(data.get("language", ""), data.get("code", ""), data.get("stdin", ""), timeout_ms=6000)
    if data.get("snippet_id"):
        CodeSnippet.objects.filter(id=data["snippet_id"], owner=request.user).update(run_count=F("run_count") + 1)
    return JsonResponse(res)


@login_required(login_url=LOGIN)
@require_POST
def ide_save(request):
    try:
        data = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"ok": False}, status=400)
    if data.get("delete") and data.get("id"):
        CodeSnippet.objects.filter(id=data["id"], owner=request.user).delete()
        return JsonResponse({"ok": True, "deleted": True})
    snippet = CodeSnippet.objects.filter(id=data.get("id"), owner=request.user).first() if data.get("id") else None
    if not snippet:
        if CodeSnippet.objects.filter(owner=request.user).count() >= 300:
            return JsonResponse({"ok": False, "error": "You have 300 saved snippets — delete some first."}, status=400)
        snippet = CodeSnippet(owner=request.user)
    snippet.title = (data.get("title") or "Untitled")[:150]
    snippet.language = (data.get("language") or "python")[:30]
    snippet.code = (data.get("code") or "")[:200_000]
    snippet.stdin = (data.get("stdin") or "")[:20_000]
    snippet.is_public = bool(data.get("is_public"))
    snippet.save()
    return JsonResponse({"ok": True, "id": snippet.id, "share_id": snippet.share_id,
                         "share_url": request.build_absolute_uri(reverse("siteapp:ide_share", args=[snippet.share_id]))})


IDE_AI_PROMPTS = {
    "explain": "Explain what this {lang} code does, step by step, for a student. Mention any bugs you notice.",
    "fix": "Find and fix the bugs in this {lang} code. Return the corrected full program in a single code block, then a short list of what you changed and why.",
    "optimize": "Suggest how to improve this {lang} code (readability, efficiency, best practice). Show the improved version in a code block.",
    "comment": "Add clear, helpful comments to this {lang} code. Return only the commented code in one code block.",
    "tests": "Write a few test inputs with expected outputs for this {lang} program, and explain edge cases.",
    "convert": "Convert this {lang} program to {target}. Return the full program in one code block and note any differences.",
}


@login_required(login_url=LOGIN)
@require_POST
def ide_ai(request):
    from .ai_engine import ai_chat
    if not _rate_ok(request, "ide_ai", 40, 3600):
        return JsonResponse({"ok": False, "error": "AI limit reached (40 per hour)."}, status=429)
    data = json.loads(request.body or b"{}")
    action = data.get("action", "explain")
    code = (data.get("code") or "")[:24_000]
    lang = data.get("language", "code")
    instruction = IDE_AI_PROMPTS.get(action, IDE_AI_PROMPTS["explain"]).format(lang=lang, target=data.get("target", "Python"))
    if data.get("error"):
        instruction += f"\nThe program produced this error/output:\n{data['error'][:4000]}"
    if data.get("question"):
        instruction = data["question"][:2000]
    res = ai_chat([
        {"role": "system", "content": "You are Bluewave Academy's coding mentor. Be accurate, concise and encouraging. Use Markdown with fenced code blocks."},
        {"role": "user", "content": f"{instruction}\n\n```{lang}\n{code}\n```"},
    ], temperature=0.3, max_tokens=2200)
    if not res:
        return JsonResponse({"ok": False, "error": "The AI assistant is unavailable right now. Please try again shortly."}, status=503)
    return JsonResponse({"ok": True, "text": res.text, "provider": res.label})


# =============================================================================
# AI DIAGRAM STUDIO
# =============================================================================

def diagram_studio(request, share_id=None):
    diagram = None
    if share_id:
        diagram = get_object_or_404(Diagram, share_id=share_id)
        if not diagram.is_public and diagram.owner_id != getattr(request.user, "id", None):
            raise Http404
    mine = []
    if request.user.is_authenticated:
        mine = list(Diagram.objects.filter(owner=request.user).values("id", "title", "diagram_type", "share_id")[:60])
        record_activity(request.user, "diagram")
    config = {
        "authenticated": request.user.is_authenticated,
        "generateUrl": reverse("siteapp:diagram_generate"),
        "saveUrl": reverse("siteapp:diagram_save"),
        "loginUrl": reverse("siteapp:login") + "?next=" + reverse("siteapp:diagram_studio"),
        "shareBase": request.build_absolute_uri(reverse("siteapp:diagram_studio")),
        "types": [{"key": k, "label": v} for k, v in Diagram.TYPE_CHOICES],
        "mine": mine,
        "diagram": {
            "id": diagram.id if diagram and diagram.owner_id == getattr(request.user, "id", None) else None,
            "title": diagram.title, "type": diagram.diagram_type, "source": diagram.source, "prompt": diagram.prompt,
            "share_id": diagram.share_id, "is_public": diagram.is_public,
        } if diagram else None,
    }
    return render(request, "siteapp/diagrams/studio.html", {"config": config})


@require_POST
def diagram_generate(request):
    from .diagram_engine import fallback, generate_diagram
    data = json.loads(request.body or b"{}")
    prompt = (data.get("prompt") or "").strip()
    kind = data.get("type", "flowchart")
    if not prompt:
        return JsonResponse({"ok": False, "error": "Describe the diagram you want."}, status=400)
    if not request.user.is_authenticated:
        # Anonymous visitors get the instant offline generator (no AI cost).
        return JsonResponse({"ok": True, "source": fallback(prompt, kind), "engine": "offline-template",
                             "note": "Sign in for AI-quality diagrams."})
    if not _rate_ok(request, "diagram_ai", 60, 3600):
        return JsonResponse({"ok": False, "error": "Diagram limit reached (60 per hour)."}, status=429)
    source, engine = generate_diagram(prompt, kind, current=(data.get("current") or "") if data.get("refine") else "")
    return JsonResponse({"ok": True, "source": source, "engine": engine})


@login_required(login_url=LOGIN)
@require_POST
def diagram_save(request):
    data = json.loads(request.body or b"{}")
    if data.get("delete") and data.get("id"):
        Diagram.objects.filter(id=data["id"], owner=request.user).delete()
        return JsonResponse({"ok": True, "deleted": True})
    d = Diagram.objects.filter(id=data.get("id"), owner=request.user).first() if data.get("id") else Diagram(owner=request.user)
    if d is None:
        d = Diagram(owner=request.user)
    d.title = (data.get("title") or "Untitled diagram")[:150]
    d.diagram_type = data.get("type") if data.get("type") in dict(Diagram.TYPE_CHOICES) else "flowchart"
    d.source = (data.get("source") or "")[:100_000]
    d.prompt = (data.get("prompt") or "")[:4000]
    d.engine = (data.get("engine") or "")[:40]
    d.is_public = bool(data.get("is_public"))
    d.save()
    return JsonResponse({"ok": True, "id": d.id, "share_id": d.share_id,
                         "share_url": request.build_absolute_uri(reverse("siteapp:diagram_share", args=[d.share_id]))})


# =============================================================================
# COMMUNITY
# =============================================================================

def community(request):
    qs = CommunityPost.objects.select_related("author").annotate(reply_count=Count("replies"))
    cat = request.GET.get("category", "")
    tag = request.GET.get("tag", "")
    q = (request.GET.get("q") or "").strip()
    sort = request.GET.get("sort", "active")
    if cat in dict(CommunityPost.CATEGORY_CHOICES):
        qs = qs.filter(category=cat)
    if tag:
        qs = qs.filter(tags__icontains=tag)
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(body__icontains=q) | Q(tags__icontains=q))
    if request.GET.get("filter") == "unanswered":
        qs = qs.filter(reply_count=0)
    if request.GET.get("filter") == "solved":
        qs = qs.filter(is_solved=True)
    order = {"new": ["-is_pinned", "-created_at"], "top": ["-is_pinned", "-score", "-created_at"]}.get(sort, ["-is_pinned", "-last_activity"])
    page = Paginator(qs.order_by(*order), 20).get_page(request.GET.get("page"))
    tags = {}
    for t in CommunityPost.objects.order_by("-created_at").values_list("tags", flat=True)[:300]:
        for x in (t or "").split(","):
            x = x.strip().lower()
            if x:
                tags[x] = tags.get(x, 0) + 1
    top_members = (CustomUser.objects.annotate(n=Count("community_replies")).filter(n__gt=0).order_by("-n")[:6])
    return render(request, "siteapp/community/list.html", {
        "base_template": _base(request), "page": page, "categories": CommunityPost.CATEGORY_CHOICES,
        "filters": {"category": cat, "tag": tag, "q": q, "sort": sort, "filter": request.GET.get("filter", "")},
        "top_tags": sorted(tags.items(), key=lambda kv: -kv[1])[:16], "top_members": top_members,
        "stats": {"posts": CommunityPost.objects.count(), "replies": CommunityReply.objects.count(),
                  "solved": CommunityPost.objects.filter(is_solved=True).count()},
    })


def community_post(request, slug):
    post = get_object_or_404(CommunityPost.objects.select_related("author", "accepted_reply"), slug=slug)
    viewed_key = f"cp_viewed_{post.id}"
    if not request.session.get(viewed_key):
        CommunityPost.objects.filter(pk=post.pk).update(views=F("views") + 1)
        request.session[viewed_key] = True
    replies = list(post.replies.select_related("author").order_by("-score", "created_at"))
    if post.accepted_reply_id:
        replies.sort(key=lambda r: r.id != post.accepted_reply_id)
    my_votes = {}
    if request.user.is_authenticated:
        for v in CommunityVote.objects.filter(user=request.user).filter(Q(post=post) | Q(reply__post=post)):
            my_votes[f"p{v.post_id}" if v.post_id else f"r{v.reply_id}"] = v.value
    related = CommunityPost.objects.filter(category=post.category).exclude(pk=post.pk).order_by("-last_activity")[:5]
    return render(request, "siteapp/community/post.html", {
        "base_template": _base(request), "post": post, "replies": replies, "my_votes": my_votes, "related": related,
        "can_moderate": request.user.is_authenticated and (request.user.is_staff or request.user.id == post.author_id),
        "has_ai_reply": any(r.is_ai for r in replies),
    })


@login_required(login_url=LOGIN)
def community_new(request):
    from .code_runner import language_choices
    if request.method == "POST":
        title = (request.POST.get("title") or "").strip()
        body = (request.POST.get("body") or "").strip()
        if len(title) < 8 or len(body) < 15:
            messages.error(request, "Please give a clear title (8+ characters) and some detail (15+ characters).")
        elif not _rate_ok(request, "community_post", 15, 86400):
            messages.error(request, "You've posted a lot today — please try again tomorrow.")
        else:
            cat = request.POST.get("category")
            post = CommunityPost.objects.create(
                author=request.user, title=title[:200], body=body[:20_000],
                category=cat if cat in dict(CommunityPost.CATEGORY_CHOICES) else "question",
                tags=",".join(t.strip().lower()[:30] for t in (request.POST.get("tags") or "").split(",") if t.strip())[:200],
                code=(request.POST.get("code") or "")[:20_000], code_language=request.POST.get("code_language", "")[:30],
            )
            record_activity(request.user, "community")
            if request.POST.get("ask_ai") == "on":
                _ai_reply(post)
            messages.success(request, "Posted! You'll be notified when someone replies.")
            return redirect(post.get_absolute_url())
    return render(request, "siteapp/community/new.html", {
        "base_template": _base(request), "categories": CommunityPost.CATEGORY_CHOICES, "languages": language_choices(),
        "prefill": {"title": request.GET.get("title", ""), "category": request.GET.get("category", "question")},
    })


def _ai_reply(post):
    from .ai_engine import ai_chat
    content = f"# {post.title}\n\n{post.body}"
    if post.code:
        content += f"\n\n```{post.code_language}\n{post.code}\n```"
    res = ai_chat([
        {"role": "system", "content": (
            "You are Bluewave AI, a friendly Computer Science teaching assistant replying on a student forum in Zimbabwe. "
            "Give a correct, well-structured answer with examples. Use Markdown and fenced code blocks. "
            "If the question is about an exam, explain the concept rather than just giving the answer. "
            "End with one follow-up question or tip.")},
        {"role": "user", "content": content[:16000]},
    ], temperature=0.4, max_tokens=1800)
    if not res:
        return None
    reply = CommunityReply.objects.create(post=post, author=None, body=res.text, is_ai=True, ai_provider=res.label)
    CommunityPost.objects.filter(pk=post.pk).update(last_activity=timezone.now())
    _notify(post.author, "Bluewave AI answered your post", post.title[:120], post.get_absolute_url(), "chat")
    return reply


@login_required(login_url=LOGIN)
@require_POST
def community_reply(request, slug):
    post = get_object_or_404(CommunityPost, slug=slug)
    if post.is_locked and not request.user.is_staff:
        messages.error(request, "This thread is locked.")
        return redirect(post.get_absolute_url())
    body = (request.POST.get("body") or "").strip()
    if len(body) < 2:
        messages.error(request, "Write a reply first.")
    elif not _rate_ok(request, "community_reply", 60, 3600):
        messages.error(request, "Slow down a little — too many replies this hour.")
    else:
        reply = CommunityReply.objects.create(post=post, author=request.user, body=body[:20_000])
        CommunityPost.objects.filter(pk=post.pk).update(last_activity=timezone.now())
        record_activity(request.user, "community")
        if post.author_id != request.user.id:
            _notify(post.author, "New reply on your post", f"{request.user.get_full_name()}: {body[:80]}",
                    post.get_absolute_url() + f"#r{reply.id}", "chat")
    return redirect(post.get_absolute_url())


@login_required(login_url=LOGIN)
@require_POST
def community_ai_answer(request, slug):
    post = get_object_or_404(CommunityPost, slug=slug)
    if post.replies.filter(is_ai=True).exists():
        messages.info(request, "Bluewave AI has already answered this thread.")
    elif not _rate_ok(request, "community_ai", 20, 3600):
        messages.error(request, "AI limit reached — try again later.")
    elif not _ai_reply(post):
        messages.error(request, "The AI assistant is unavailable right now.")
    return redirect(post.get_absolute_url())


@login_required(login_url=LOGIN)
@require_POST
def community_vote(request):
    kind, oid = request.POST.get("kind"), request.POST.get("id")
    try:
        value = 1 if int(request.POST.get("value", 1)) > 0 else -1
    except ValueError:
        value = 1
    target = None
    if kind == "post":
        target = get_object_or_404(CommunityPost, id=oid)
        vote = CommunityVote.objects.filter(user=request.user, post=target).first()
        owner_id = target.author_id
    else:
        target = get_object_or_404(CommunityReply, id=oid)
        vote = CommunityVote.objects.filter(user=request.user, reply=target).first()
        owner_id = target.author_id
    if owner_id == request.user.id:
        return JsonResponse({"ok": False, "error": "You can't vote on your own post."}, status=400)
    delta = 0
    if vote and vote.value == value:
        vote.delete()
        delta, mine = -value, 0
    elif vote:
        delta = value - vote.value
        vote.value = value
        vote.save(update_fields=["value"])
        mine = value
    else:
        CommunityVote.objects.create(user=request.user, value=value,
                                     post=target if kind == "post" else None,
                                     reply=target if kind != "post" else None)
        delta, mine = value, value
    type(target).objects.filter(pk=target.pk).update(score=F("score") + delta)
    target.refresh_from_db(fields=["score"])
    return JsonResponse({"ok": True, "score": target.score, "mine": mine})


@login_required(login_url=LOGIN)
@require_POST
def community_accept(request, reply_id):
    reply = get_object_or_404(CommunityReply.objects.select_related("post"), id=reply_id)
    post = reply.post
    if request.user.id != post.author_id and not request.user.is_staff:
        return HttpResponseForbidden()
    if post.accepted_reply_id == reply.id:
        post.accepted_reply, post.is_solved = None, False
    else:
        post.accepted_reply, post.is_solved = reply, True
        if reply.author_id and reply.author_id != request.user.id:
            _notify(reply.author, "Your answer was accepted ✔", post.title[:120], post.get_absolute_url(), "chat")
    post.save(update_fields=["accepted_reply", "is_solved"])
    return redirect(post.get_absolute_url())


@login_required(login_url=LOGIN)
@require_POST
def community_moderate(request, slug):
    post = get_object_or_404(CommunityPost, slug=slug)
    action = request.POST.get("action")
    is_owner = request.user.id == post.author_id
    if action == "delete" and (is_owner or request.user.is_staff):
        post.delete()
        messages.success(request, "Post deleted.")
        return redirect("siteapp:community")
    if action == "delete_reply":
        reply = get_object_or_404(CommunityReply, id=request.POST.get("reply_id"), post=post)
        if request.user.is_staff or reply.author_id == request.user.id:
            reply.delete()
            messages.success(request, "Reply deleted.")
    if request.user.is_staff and action in ("pin", "lock"):
        field = "is_pinned" if action == "pin" else "is_locked"
        setattr(post, field, not getattr(post, field))
        post.save(update_fields=[field])
    return redirect(post.get_absolute_url())


# =============================================================================
# AI TUTOR
# =============================================================================

def _tutor_context(user):
    weak = []
    try:
        from .models import Answer
        rows = (Answer.objects.filter(attempt__student=user, attempt__status="graded", is_correct=False)
                .exclude(question__topic="").values("question__topic").annotate(n=Count("id")).order_by("-n")[:5])
        weak = [r["question__topic"] for r in rows]
    except Exception:  # noqa: BLE001
        pass
    recent = list(ExamAttempt.objects.filter(student=user, status="graded").select_related("exam")
                  .order_by("-created_at").values_list("exam__title", "percentage")[:5])
    lines = [f"Student: {user.get_full_name() or user.username}, level: {getattr(user, 'current_level', '')}, school: {getattr(user, 'school', '')}."]
    if recent:
        lines.append("Recent results: " + "; ".join(f"{t} {p}%" for t, p in recent))
    if weak:
        lines.append("Topics they often get wrong: " + ", ".join(weak))
    return "\n".join(lines), weak


@login_required(login_url=LOGIN)
def tutor(request):
    convo = TutorConversation.objects.filter(user=request.user).order_by("-updated_at").first()
    history = list(convo.messages.order_by("timestamp").values("role", "content")[:200]) if convo else []
    _, weak = _tutor_context(request.user)
    record_activity(request.user, "tutor")
    return render(request, "siteapp/tutor/tutor.html", {
        "history": history, "weak": weak, "topic": request.GET.get("topic", ""),
        "config": {"chatUrl": reverse("siteapp:tutor_chat"), "resetUrl": reverse("siteapp:tutor_reset")},
    })


def tutor_reply(user, message, mode="tutor"):
    """Shared by the web tutor page and the mobile API. Returns (text, provider)."""
    from .ai_engine import ai_chat
    convo = TutorConversation.objects.filter(user=user).order_by("-updated_at").first() or \
        TutorConversation.objects.create(user=user)
    TutorMessage.objects.create(conversation=convo, role="user", content=message)
    ctx, _ = _tutor_context(user)
    modes = {
        "tutor": "Teach step by step using the Socratic method where helpful; check understanding with a short question at the end.",
        "quiz": "Quiz the student: ask ONE exam-style question at a time on the topic, wait for their answer, then mark it and explain.",
        "explain": "Explain the concept simply with an everyday analogy, then a precise technical definition and a worked example.",
        "exam": "Answer like a model exam answer (ZIMSEC/Cambridge style): point-marked, concise, with key terms in bold.",
        "code": "Act as a coding mentor. Prefer hints over full solutions unless asked; show code in fenced blocks.",
    }
    system = (
        "You are Bluewave Tutor, the AI tutor of Bluewave Academy (Harare, Zimbabwe), expert in Computer Science "
        "(programming in Python, Java, VB.NET, C, C++, C#, JavaScript, SQL; databases, networks, algorithms, "
        "data representation, systems analysis, ERDs and flowcharts) and supporting maths. Be accurate, warm and concise. "
        "Use Markdown and fenced code blocks. Never invent facts; say when unsure.\n"
        f"{modes.get(mode, modes['tutor'])}\n\nAbout this student:\n{ctx}"
    )
    past = list(convo.messages.order_by("-timestamp").values("role", "content")[:16])[::-1]
    msgs = [{"role": "system", "content": system}] + [{"role": m["role"], "content": m["content"][:4000]} for m in past]
    res = ai_chat(msgs, temperature=0.5, max_tokens=1800)
    if res:
        text, provider = res.text, res.label
    else:
        text = ("I can't reach my AI brain right now 😕. While I reconnect, try the **Community** for help from classmates, "
                "or look through the **Downloads** notes on this topic. Please ask me again in a minute.")
        provider = "offline"
    TutorMessage.objects.create(conversation=convo, role="assistant", content=text)
    TutorConversation.objects.filter(pk=convo.pk).update(updated_at=timezone.now())
    return text, provider


@login_required(login_url=LOGIN)
@require_POST
def tutor_chat(request):
    data = json.loads(request.body or b"{}")
    message = (data.get("message") or "").strip()[:6000]
    mode = data.get("mode", "tutor")
    if not message:
        return JsonResponse({"ok": False, "error": "Type a question."}, status=400)
    if not _rate_ok(request, "tutor", 80, 3600):
        return JsonResponse({"ok": False, "error": "You've reached the hourly tutor limit (80). Take a break and come back!"}, status=429)
    text, provider = tutor_reply(request.user, message, mode)
    return JsonResponse({"ok": True, "reply": text, "provider": provider})


@login_required(login_url=LOGIN)
@require_POST
def tutor_reset(request):
    TutorConversation.objects.create(user=request.user)
    return JsonResponse({"ok": True})


# =============================================================================
# DOWNLOADS CENTRE
# =============================================================================

def downloads(request):
    q = (request.GET.get("q") or "").strip()
    cat = request.GET.get("category", "")
    level = request.GET.get("level", "")
    year = request.GET.get("year", "")
    resources = DownloadResource.objects.filter(is_active=True)
    if q:
        resources = resources.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(tags__icontains=q) | Q(subject__icontains=q))
    if cat:
        resources = resources.filter(category=cat)
    if level:
        resources = resources.filter(level=level)
    if year.isdigit():
        resources = resources.filter(year=int(year))
    resources = resources.order_by("-featured", "-created_at")
    papers = SpecialPaper.objects.filter(is_active=True)
    if q:
        papers = papers.filter(Q(title__icontains=q) | Q(description__icontains=q))
    if year.isdigit():
        papers = papers.filter(year=int(year))
    counts = dict(DownloadResource.objects.filter(is_active=True).values_list("category").annotate(n=Count("id")))
    years = sorted({y for y in DownloadResource.objects.filter(is_active=True).exclude(year=None).values_list("year", flat=True)}
                   | {y for y in SpecialPaper.objects.filter(is_active=True).exclude(year=None).values_list("year", flat=True)},
                   reverse=True)
    page = Paginator(resources, 24).get_page(request.GET.get("page"))
    from .download_links import FREE_LINKS, MATH_PAPER1, MATH_PAPER2
    return render(request, "siteapp/downloads.html", {
        "base_template": _base(request),
        "free_links": FREE_LINKS, "math_paper1": MATH_PAPER1, "math_paper2": MATH_PAPER2,
        "page": page,
        "papers": papers if not cat else papers.none(),
        "categories": [(k, v, counts.get(k, 0)) for k, v in DownloadResource.CATEGORY_CHOICES],
        "levels": [lv for lv in DownloadResource.LEVEL_CHOICES if lv[0]],
        "years": years,
        "filters": {"q": q, "category": cat, "level": level, "year": year},
        "total": DownloadResource.objects.filter(is_active=True).count() + SpecialPaper.objects.filter(is_active=True).count(),
        "total_downloads": (DownloadResource.objects.aggregate(n=Sum("download_count"))["n"] or 0),
    })


@xframe_options_sameorigin
def download_file(request, resource_id):
    """Serve (or redirect to) a resource. ?inline=1 opens PDFs in the browser for preview."""
    resource = get_object_or_404(DownloadResource, id=resource_id, is_active=True)
    if resource.requires_login and not request.user.is_authenticated:
        messages.info(request, "Sign in (free) to download this resource.")
        return redirect(f"{reverse('siteapp:login')}?next={reverse('siteapp:downloads')}")
    inline = request.GET.get("inline") == "1" and resource.is_pdf
    if not inline:
        DownloadResource.objects.filter(pk=resource.pk).update(download_count=F("download_count") + 1)
        if request.user.is_authenticated:
            record_activity(request.user, "download")
    try:
        url = resource.file.url
        if url.startswith("http"):
            return redirect(url)
    except Exception:  # noqa: BLE001
        pass
    try:
        fh = resource.file.open("rb")
    except Exception:  # noqa: BLE001
        messages.error(request, "That file is missing — please let us know.")
        return redirect("siteapp:downloads")
    name = os.path.basename(resource.file.name)
    return FileResponse(fh, as_attachment=not inline, filename=name,
                        content_type="application/pdf" if resource.is_pdf else None)


def _human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


ALLOWED_UPLOADS = {"pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "zip", "txt", "py", "java", "vb", "sql",
                   "png", "jpg", "jpeg", "csv", "md"}


@admin_required
def admin_downloads(request):
    """Upload centre: drag & drop many files at once; title, year and level inferred from file names."""
    import re
    if request.method == "POST" and request.FILES.getlist("files"):
        created, skipped = 0, []
        cat = request.POST.get("category") if request.POST.get("category") in dict(DownloadResource.CATEGORY_CHOICES) else "programming_notes"
        level = request.POST.get("level", "") if request.POST.get("level", "") in dict(DownloadResource.LEVEL_CHOICES) else ""
        for f in request.FILES.getlist("files")[:50]:
            ext = f.name.rsplit(".", 1)[-1].lower() if "." in f.name else ""
            if ext not in ALLOWED_UPLOADS:
                skipped.append(f"{f.name} (type .{ext} not allowed)")
                continue
            if f.size > 50 * 1024 * 1024:
                skipped.append(f"{f.name} (over 50 MB)")
                continue
            stem = f.name.rsplit(".", 1)[0]
            ym = re.search(r"(19|20)\d{2}", stem)
            title = request.POST.get("title_prefix", "").strip()
            pretty = re.sub(r"[_\-]+", " ", stem).strip().title()
            DownloadResource.objects.create(
                title=(f"{title} — {pretty}" if title and len(request.FILES.getlist('files')) > 1 else (title or pretty))[:200],
                description=request.POST.get("description", "")[:2000],
                category=cat, file=f, file_size=_human_size(f.size), uploaded_by=request.user,
                subject=(request.POST.get("subject") or "Computer Science")[:80], level=level,
                year=int(request.POST["year"]) if (request.POST.get("year") or "").isdigit() else (int(ym.group(0)) if ym else None),
                tags=(request.POST.get("tags") or "")[:200],
                requires_login=request.POST.get("requires_login") == "on",
                featured=request.POST.get("featured") == "on",
            )
            created += 1
        messages.success(request, f"Uploaded {created} file{'s' if created != 1 else ''}.")
        for s in skipped[:10]:
            messages.warning(request, f"Skipped {s}")
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"ok": True, "created": created, "skipped": skipped})
        return redirect("siteapp:admin_downloads")

    if request.method == "POST" and request.POST.get("action"):
        res = get_object_or_404(DownloadResource, id=request.POST.get("id"))
        action = request.POST["action"]
        if action == "toggle":
            res.is_active = not res.is_active
            res.save(update_fields=["is_active"])
        elif action == "feature":
            res.featured = not res.featured
            res.save(update_fields=["featured"])
        elif action == "delete":
            try:
                res.file.delete(save=False)
            except Exception:  # noqa: BLE001
                pass
            res.delete()
        elif action == "edit":
            res.title = request.POST.get("title", res.title)[:200]
            res.category = request.POST.get("category", res.category)
            res.year = int(request.POST["year"]) if (request.POST.get("year") or "").isdigit() else None
            res.tags = request.POST.get("tags", res.tags)[:200]
            res.save()
        messages.success(request, "Updated.")
        return redirect(request.get_full_path())

    q = request.GET.get("q", "")
    items = DownloadResource.objects.select_related("uploaded_by").order_by("-created_at")
    if q:
        items = items.filter(Q(title__icontains=q) | Q(tags__icontains=q))
    return render(request, "siteapp/admin/downloads_center.html", {
        "items": Paginator(items, 40).get_page(request.GET.get("page")), "q": q,
        "categories": DownloadResource.CATEGORY_CHOICES, "levels": DownloadResource.LEVEL_CHOICES,
        "stats": {"files": DownloadResource.objects.count(),
                  "downloads": DownloadResource.objects.aggregate(n=Sum("download_count"))["n"] or 0},
    })
