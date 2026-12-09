"""
Bluewave Academy v3 — platform models.

Live classes (built-in WebRTC + optional Jitsi/JaaS), private lesson requests,
the online IDE (saved snippets), the AI diagram studio, the student community
and daily study activity (streaks).

Imported at the bottom of ``siteapp/models.py`` so Django registers every model
under the ``siteapp`` app label (Railway runs ``makemigrations siteapp``).
"""

import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

USER = settings.AUTH_USER_MODEL


def _token(n=10):
    return secrets.token_urlsafe(n).replace("-", "").replace("_", "")[:n].lower()


# =============================================
# LIVE CLASSES & PRIVATE LESSONS
# =============================================

class LiveSession(models.Model):
    TYPE_CHOICES = [
        ("lecture", "Online Lecture"),
        ("private", "Private Lesson (1-on-1)"),
        ("group", "Small Group Tutorial"),
        ("office_hours", "Office Hours / Q&A"),
    ]
    PROVIDER_CHOICES = [
        ("builtin", "Bluewave built-in video (best for 1-on-1 and small groups)"),
        ("jitsi", "Jitsi / JaaS conference (large lectures)"),
    ]
    STATUS_CHOICES = [
        ("scheduled", "Scheduled"),
        ("live", "Live now"),
        ("ended", "Ended"),
        ("cancelled", "Cancelled"),
    ]

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    session_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="lecture")
    provider = models.CharField(max_length=20, choices=PROVIDER_CHOICES, default="builtin")
    host = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="hosted_sessions")
    classroom = models.ForeignKey(
        "Classroom", on_delete=models.SET_NULL, null=True, blank=True, related_name="live_sessions"
    )
    course = models.ForeignKey(
        "Course", on_delete=models.SET_NULL, null=True, blank=True, related_name="live_sessions"
    )
    invitees = models.ManyToManyField(USER, blank=True, related_name="invited_sessions")
    open_to_all_students = models.BooleanField(
        default=False, help_text="Any logged-in student can join (otherwise: invitees / classroom / course only)"
    )
    scheduled_start = models.DateTimeField(db_index=True)
    duration_minutes = models.PositiveIntegerField(default=60)
    room_code = models.CharField(max_length=40, unique=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="scheduled", db_index=True)
    max_participants = models.PositiveIntegerField(
        default=8, help_text="Built-in video is peer-to-peer; keep this small (≤ 8) for good quality"
    )
    allow_student_screen_share = models.BooleanField(default=True)
    allow_chat = models.BooleanField(default=True)
    recording_url = models.URLField(blank=True, help_text="Link to a recording / replay after the class")
    notes = models.TextField(blank=True, help_text="Lesson notes / resources shared after the class")
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["scheduled_start"]
        verbose_name = "Live Session"
        verbose_name_plural = "Live Sessions"

    def __str__(self):
        return f"{self.title} ({self.scheduled_start:%d %b %H:%M})"

    def save(self, *args, **kwargs):
        if not self.room_code:
            self.room_code = f"bw-{slugify(self.title)[:18]}-{_token(8)}".strip("-")
        super().save(*args, **kwargs)

    @property
    def scheduled_end(self):
        return self.scheduled_start + timedelta(minutes=self.duration_minutes)

    def is_joinable_now(self):
        if self.status in ("ended", "cancelled"):
            return False
        if self.status == "live":
            return True
        now = timezone.now()
        return self.scheduled_start - timedelta(minutes=15) <= now <= self.scheduled_end + timedelta(minutes=30)

    def can_join(self, user):
        if not user.is_authenticated:
            return False
        if user.is_staff or user.id == self.host_id:
            return True
        if self.open_to_all_students:
            return True
        if self.invitees.filter(id=user.id).exists():
            return True
        if self.classroom_id and self.classroom.enrollments.filter(student=user, is_active=True).exists():
            return True
        if self.course_id and self.course.enrollments.filter(student=user).exists():
            return True
        return False

    def is_host(self, user):
        return user.is_authenticated and (user.id == self.host_id or user.is_staff)


class SessionAttendance(models.Model):
    session = models.ForeignKey(LiveSession, on_delete=models.CASCADE, related_name="attendance")
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="session_attendance")
    first_joined = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)
    joins = models.PositiveIntegerField(default=1)

    class Meta:
        unique_together = [("session", "user")]
        verbose_name = "Session Attendance"
        verbose_name_plural = "Session Attendance"

    def __str__(self):
        return f"{self.user} @ {self.session}"


class LessonRequest(models.Model):
    MODE_CHOICES = [("online", "Online (video call)"), ("physical", "In person")]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("scheduled", "Scheduled"),
        ("declined", "Declined"),
        ("completed", "Completed"),
    ]
    student = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="lesson_requests")
    topic = models.CharField(max_length=200)
    details = models.TextField(blank=True)
    preferred_times = models.CharField(max_length=255, blank=True)
    mode = models.CharField(max_length=10, choices=MODE_CHOICES, default="online")
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="pending", db_index=True)
    session = models.ForeignKey(
        LiveSession, on_delete=models.SET_NULL, null=True, blank=True, related_name="requests"
    )
    admin_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Private Lesson Request"
        verbose_name_plural = "Private Lesson Requests"

    def __str__(self):
        return f"{self.student} — {self.topic}"


# =============================================
# ONLINE IDE
# =============================================

class CodeSnippet(models.Model):
    owner = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="code_snippets")
    title = models.CharField(max_length=150, default="Untitled")
    language = models.CharField(max_length=30, default="python")
    code = models.TextField(blank=True)
    stdin = models.TextField(blank=True)
    is_public = models.BooleanField(default=False)
    share_id = models.CharField(max_length=16, unique=True, blank=True)
    run_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "Code Snippet"
        verbose_name_plural = "Code Snippets"

    def __str__(self):
        return f"{self.title} ({self.language})"

    def save(self, *args, **kwargs):
        if not self.share_id:
            self.share_id = _token(10)
        super().save(*args, **kwargs)


# =============================================
# AI DIAGRAM STUDIO
# =============================================

class Diagram(models.Model):
    TYPE_CHOICES = [
        ("erd", "Entity Relationship Diagram"),
        ("flowchart", "Flowchart"),
        ("sequence", "Sequence Diagram"),
        ("class", "UML Class Diagram"),
        ("state", "State Diagram"),
        ("dfd", "Data Flow Diagram"),
        ("mindmap", "Mind Map"),
        ("gantt", "Gantt / Timeline"),
    ]
    owner = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="diagrams")
    title = models.CharField(max_length=150, default="Untitled diagram")
    prompt = models.TextField(blank=True)
    diagram_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="flowchart")
    source = models.TextField(help_text="Mermaid source")
    engine = models.CharField(max_length=40, blank=True, help_text="Which AI provider / template produced it")
    is_public = models.BooleanField(default=False)
    share_id = models.CharField(max_length=16, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.share_id:
            self.share_id = _token(10)
        super().save(*args, **kwargs)


# =============================================
# COMMUNITY
# =============================================

class CommunityPost(models.Model):
    CATEGORY_CHOICES = [
        ("question", "Question / Help"),
        ("discussion", "Discussion"),
        ("showcase", "Project Showcase"),
        ("resources", "Resources & Tips"),
        ("exams", "Exams & Revision"),
        ("careers", "Careers"),
    ]
    author = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="community_posts")
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=230, unique=True, blank=True)
    body = models.TextField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="question", db_index=True)
    tags = models.CharField(max_length=200, blank=True, help_text="Comma separated")
    code = models.TextField(blank=True, help_text="Optional code attached to the post")
    code_language = models.CharField(max_length=30, blank=True)
    is_pinned = models.BooleanField(default=False)
    is_locked = models.BooleanField(default=False)
    is_solved = models.BooleanField(default=False)
    accepted_reply = models.ForeignKey(
        "CommunityReply", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    views = models.PositiveIntegerField(default=0)
    score = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_activity = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-is_pinned", "-last_activity"]
        verbose_name = "Community Post"
        verbose_name_plural = "Community Posts"

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = f"{slugify(self.title)[:200] or 'post'}-{_token(6)}"
        super().save(*args, **kwargs)

    def tag_list(self):
        return [t.strip() for t in (self.tags or "").split(",") if t.strip()]

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("siteapp:community_post", kwargs={"slug": self.slug})


class CommunityReply(models.Model):
    post = models.ForeignKey(CommunityPost, on_delete=models.CASCADE, related_name="replies")
    author = models.ForeignKey(
        USER, on_delete=models.CASCADE, null=True, blank=True, related_name="community_replies"
    )
    body = models.TextField()
    is_ai = models.BooleanField(default=False)
    ai_provider = models.CharField(max_length=40, blank=True)
    score = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "Community Reply"
        verbose_name_plural = "Community Replies"

    def __str__(self):
        who = "Bluewave AI" if self.is_ai else (self.author.get_full_name() if self.author else "deleted")
        return f"{who} on {self.post}"


class CommunityVote(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="community_votes")
    post = models.ForeignKey(CommunityPost, on_delete=models.CASCADE, null=True, blank=True, related_name="votes")
    reply = models.ForeignKey(CommunityReply, on_delete=models.CASCADE, null=True, blank=True, related_name="votes")
    value = models.SmallIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "post"], condition=models.Q(post__isnull=False),
                                    name="uniq_vote_user_post"),
            models.UniqueConstraint(fields=["user", "reply"], condition=models.Q(reply__isnull=False),
                                    name="uniq_vote_user_reply"),
        ]


# =============================================
# STUDY ACTIVITY (streaks)
# =============================================

class StudyActivity(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="study_activity")
    date = models.DateField(default=timezone.localdate, db_index=True)
    actions = models.PositiveIntegerField(default=0)
    kinds = models.JSONField(default=dict, blank=True)

    class Meta:
        unique_together = [("user", "date")]
        ordering = ["-date"]
        verbose_name = "Study Activity"
        verbose_name_plural = "Study Activity"

    def __str__(self):
        return f"{self.user} {self.date} ({self.actions})"


def record_activity(user, kind="visit"):
    """Best-effort daily activity counter used for streaks. Never raises."""
    try:
        if not getattr(user, "is_authenticated", False):
            return
        obj, _ = StudyActivity.objects.get_or_create(user=user, date=timezone.localdate())
        kinds = dict(obj.kinds or {})
        kinds[kind] = kinds.get(kind, 0) + 1
        StudyActivity.objects.filter(pk=obj.pk).update(actions=models.F("actions") + 1, kinds=kinds)
    except Exception:
        pass


def current_streak(user):
    """Consecutive days (ending today or yesterday) with any activity."""
    try:
        dates = list(
            StudyActivity.objects.filter(user=user).order_by("-date").values_list("date", flat=True)[:120]
        )
    except Exception:
        return 0
    if not dates:
        return 0
    today = timezone.localdate()
    if dates[0] < today - timedelta(days=1):
        return 0
    streak, expected = 0, dates[0]
    for d in dates:
        if d == expected:
            streak += 1
            expected = d - timedelta(days=1)
        elif d < expected:
            break
    return streak


__all__ = [
    "LiveSession", "SessionAttendance", "LessonRequest", "CodeSnippet", "Diagram",
    "CommunityPost", "CommunityReply", "CommunityVote", "StudyActivity",
    "record_activity", "current_streak",
]
