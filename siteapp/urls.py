from django.urls import path
from django.contrib.auth import views as auth_views
from . import views
from . import admin_views
from . import examinator_views
from . import zuri_views
from . import tutorial_views
from . import api_views
from . import api_auth
from . import api_mobile
from . import exam_views
from . import features_views
from . import admin_exam_tools
from . import api_mobile_v3 as m3
from .forms import CustomPasswordResetForm, CustomSetPasswordForm

app_name = "siteapp"

urlpatterns = [
    # Zuri AI assistant
    path("zuri/chat/", zuri_views.zuri_chat, name="zuri_chat"),
    # Public pages
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("terms-of-service/", views.terms_of_service, name="terms_of_service"),
    path("privacy-policy/", views.privacy_policy, name="privacy_policy"),
    path("downloads/", features_views.downloads, name="downloads"),
    path("contact/", views.contact, name="contact"),
    # Blog Pages
    path("blog/", views.blog_list, name="blog"),
    path("blog/<slug:slug>/", views.blog_detail, name="blog_detail"),
    # AJAX Like Endpoint
    path("blog/like/<slug:slug>/", views.like_post, name="like_post"),
    # Authentication
    path("register/", views.register, name="register"),
    path("login/", views.student_login, name="login"),
    path("logout/", views.student_logout, name="logout"),
    # Password Reset
    path(
        "password-reset/",
        views.CustomPasswordResetView.as_view(),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="siteapp/password_reset_done.html"
        ),
        name="password_reset_done",
    ),
    path(
        "password-reset-confirm/<uidb64>/<token>/",
        views.CustomPasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "password-reset-complete/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="siteapp/password_reset_complete.html"
        ),
        name="password_reset_complete",
    ),
    # Student Portal
    path("portal/", views.student_dashboard, name="portal"),
    path("student/dashboard/", views.student_dashboard, name="dashboard"),
    path("student/results/", views.student_results, name="student_results"),
    path("student/announcements/", views.student_announcements, name="student_announcements"),
    path("student/analytics/", views.analytics, name="analytics"),
    path("student/profile/", views.profile, name="profile"),
    path("student/profile/edit/", views.edit_profile, name="edit_profile"),
    path("student/logout-page/", views.logout_page, name="logout_page"),
    # Exams
    path("student/exams/", exam_views.exam_list, name="exam_list"),  # Main exam list
    path("student/exam/<int:exam_id>/", exam_views.exam_detail, name="exam_detail"),
    path("student/exam/<int:exam_id>/take/", exam_views.take_exam, name="take_exam"),
    path("student/exam/<int:exam_id>/submit/", exam_views.submit_exam, name="submit_exam"),
    path("student/exam/<int:exam_id>/autosave/", exam_views.autosave_exam, name="autosave_exam"),
    path("student/exam/attempt/<int:attempt_id>/proctor/", exam_views.exam_proctor, name="exam_proctor"),
    path("student/exam/attempt/<int:attempt_id>/run/", exam_views.exam_run_code, name="exam_run_code"),
    path("student/exam/attempt/<int:attempt_id>/check/", exam_views.exam_check_answer, name="exam_check_answer"),
    path(
        "student/exam/results/<int:attempt_id>/",
        exam_views.exam_results,
        name="exam_results",
    ),
    path(
        "student/exam/results/<int:attempt_id>/report/",
        views.download_exam_report,
        name="student_download_report",
    ),
    # Downloads
    path(
        "student/download/<int:resource_id>/",
        features_views.download_file,
        name="download_resource",
    ),
    # Announcements (AJAX partial endpoint kept for backward compatibility)
    path("student/announcements/ajax/", views.announcements, name="announcements"),
    # Special Papers (Supabase)
    path(
        "downloads/special/<int:paper_id>/",
        examinator_views.special_paper_download,
        name="special_paper_download",
    ),
    # ==================== THE EXAMINATOR ====================
    # Student-facing
    path("examinator/", examinator_views.examinator_home, name="examinator_home"),
    path("examinator/browse/", examinator_views.browse_classrooms, name="browse_classrooms"),
    path("examinator/classroom/<slug:slug>/", examinator_views.classroom_detail, name="classroom_detail"),
    path("examinator/classroom/<slug:slug>/enroll/", examinator_views.enroll_classroom, name="enroll_classroom"),
    path("examinator/classroom/<slug:slug>/payment-required/", examinator_views.payment_required, name="payment_required"),
    path("examinator/assignment/<int:assignment_id>/take/", examinator_views.take_assignment, name="take_assignment"),
    path("examinator/submission/<int:submission_id>/result/", examinator_views.submission_result, name="submission_result"),
    # Admin Examinator
    path("administration/examinator/classrooms/", examinator_views.admin_classrooms, name="admin_classrooms"),
    path("administration/examinator/classrooms/create/", examinator_views.admin_create_classroom, name="admin_create_classroom"),
    path("administration/examinator/classrooms/<slug:slug>/", examinator_views.admin_classroom_detail, name="admin_classroom_detail"),
    path("administration/examinator/classrooms/<slug:slug>/assignment/create/", examinator_views.admin_create_assignment, name="admin_create_assignment"),
    path("administration/examinator/classrooms/<slug:slug>/material/upload/", examinator_views.admin_upload_material, name="admin_upload_material"),
    path("administration/examinator/material/<int:material_id>/delete/", examinator_views.admin_delete_material, name="admin_delete_material"),
    path("administration/examinator/enrollment/<int:enrollment_id>/fee/", examinator_views.admin_set_enrollment_fee, name="admin_set_enrollment_fee"),
    path("administration/examinator/assignment/<int:assignment_id>/submissions/", examinator_views.admin_submissions, name="admin_submissions"),
    path("administration/examinator/submission/<int:submission_id>/grade/", examinator_views.admin_grade_submission, name="admin_grade_submission"),
    path("administration/examinator/submission/<int:submission_id>/regrade/", examinator_views.admin_regrade_submission, name="admin_regrade_submission"),
    # ==================== VIDEO TUTORIALS (Student) ====================
    path("student/tutorials/", tutorial_views.tutorial_list, name="tutorial_list"),
    path("student/tutorials/progress/update/", tutorial_views.update_video_progress, name="update_video_progress"),
    path("student/tutorials/<slug:slug>/", tutorial_views.tutorial_detail, name="tutorial_detail"),

    # ==================== API ENDPOINTS ====================
    # Notifications
    path("api/notifications/", api_views.api_notifications_list, name="api_notifications"),
    path("api/notifications/<int:notification_id>/read/", api_views.api_notification_mark_read, name="api_notification_read"),
    path("api/notifications/mark-all-read/", api_views.api_notifications_mark_all_read, name="api_notifications_mark_all_read"),
    # AI Tutor
    path("api/tutor/conversation/", api_views.api_tutor_get_conversation, name="api_tutor_conversation"),
    path("api/tutor/send-message/", api_views.api_tutor_send_message, name="api_tutor_send_message"),
    # Video Tutorials (API)
    path("api/tutorials/", api_views.api_tutorials_list, name="api_tutorials_list"),
    path("api/tutorials/<slug:slug>/", api_views.api_tutorial_detail, name="api_tutorial_detail"),
    path("api/tutorials/progress/update/", api_views.api_tutorial_update_progress, name="api_tutorial_update_progress"),
    # Exams (API)
    path("api/exams/", api_views.api_exams_list, name="api_exams_list"),

    # ==================== ADMIN ROUTES ====================
    # Blog Management
    path("administration/blog/", admin_views.admin_blog_list, name="admin_blog_list"),
    path("administration/blog/create/", admin_views.admin_blog_create, name="admin_blog_create"),
    path("administration/blog/<int:post_id>/edit/", admin_views.admin_blog_edit, name="admin_blog_edit"),
    path("administration/blog/<int:post_id>/delete/", admin_views.admin_blog_delete, name="admin_blog_delete"),
    # Tutorial Management
    path("administration/tutorials/", admin_views.admin_tutorial_list, name="admin_tutorial_list"),
    path("administration/tutorials/create/", admin_views.admin_tutorial_create, name="admin_tutorial_create"),
    path("administration/tutorials/<int:tutorial_id>/edit/", admin_views.admin_tutorial_edit, name="admin_tutorial_edit"),
    path("administration/tutorials/<int:tutorial_id>/delete/", admin_views.admin_tutorial_delete, name="admin_tutorial_delete"),
    path("administration/tutorials/<int:tutorial_id>/toggle/", admin_views.admin_tutorial_toggle_status, name="admin_tutorial_toggle"),
    # Student Management
    path("administration/students/", admin_views.admin_students, name="admin_students"),
    path("administration/students/enrol/", admin_views.admin_enrol_student, name="admin_enrol_student"),
    # Hidden Admin Login
    path("administration/login/", admin_views.admin_login, name="admin_login"),
    # Admin Dashboard
    path(
        "administration/dashboard/", admin_views.admin_dashboard, name="admin_dashboard"
    ),
    # Exam Management
    path("administration/exams/", admin_views.exam_list_admin, name="exam_list_admin"),
    path("administration/exam/create/", admin_views.create_exam, name="create_exam"),
    path(
        "administration/exam/<int:exam_id>/edit/",
        admin_views.edit_exam,
        name="edit_exam",
    ),
    path(
        "administration/exam/<int:exam_id>/delete/",
        admin_views.delete_exam,
        name="delete_exam",
    ),
    path(
        "administration/exam/<int:exam_id>/preview/",
        admin_views.preview_exam,
        name="preview_exam",
    ),
    # Question Management
    path(
        "administration/exam/<int:exam_id>/question/add/",
        admin_views.add_question,
        name="add_question",
    ),
    path(
        "administration/exam/<int:exam_id>/question/<int:question_id>/edit/",
        admin_views.edit_question,
        name="edit_question",
    ),
    path(
        "administration/exam/<int:exam_id>/question/<int:question_id>/delete/",
        admin_views.delete_question,
        name="delete_question",
    ),
    # Exam Hold/Resume
    path(
        "administration/exam/<int:exam_id>/hold/",
        admin_views.hold_exam,
        name="hold_exam",
    ),
    path(
        "administration/exam/<int:exam_id>/resume/",
        admin_views.resume_exam,
        name="resume_exam",
    ),
    # Attempt Management
    path("administration/attempts/", admin_views.view_attempts, name="view_attempts"),
    path(
        "administration/exam/<int:exam_id>/attempts/",
        admin_views.view_attempts,
        name="exam_attempts",
    ),
    path(
        "administration/attempt/<int:attempt_id>/grade/",
        admin_views.grade_attempt,
        name="grade_attempt",
    ),
    path(
        "administration/attempt/<int:attempt_id>/auto-grade/",
        admin_views.auto_grade_attempt,
        name="auto_grade_attempt",
    ),
    path(
        "administration/attempt/<int:attempt_id>/report/",
        admin_views.download_report,
        name="download_report",
    ),
    # Real-time AJAX Endpoints
    path(
        "administration/api/dashboard-stats/",
        admin_views.get_dashboard_stats,
        name="api_dashboard_stats",
    ),
    path(
        "administration/api/recent-attempts/",
        admin_views.get_recent_attempts,
        name="api_recent_attempts",
    ),
    path(
        "administration/api/exam/<int:exam_id>/stats/",
        admin_views.get_exam_statistics,
        name="api_exam_stats",
    ),
    path(
        "administration/api/exam/<int:exam_id>/hold/",
        admin_views.quick_hold_exam,
        name="api_hold_exam",
    ),
    path(
        "administration/api/exam/<int:exam_id>/resume/",
        admin_views.quick_resume_exam,
        name="api_resume_exam",
    ),
    # Announcements Management
    path(
        "administration/announcements/",
        admin_views.announcements_management,
        name="announcements_management",
    ),
    path(
        "administration/announcements/create/",
        admin_views.create_announcement,
        name="create_announcement",
    ),
    path(
        "administration/announcements/<int:announcement_id>/delete/",
        admin_views.delete_announcement,
        name="delete_announcement",
    ),
    path(
        "administration/announcements/<int:announcement_id>/update/",
        admin_views.update_announcement,
        name="update_announcement",
    ),
    path(
        "administration/api/announcements/",
        admin_views.get_announcements,
        name="api_announcements",
    ),
    # Submissions & Analytics
    path(
        "administration/submissions/",
        admin_views.student_submissions,
        name="student_submissions",
    ),
    path(
        "administration/submissions/<int:attempt_id>/",
        admin_views.submission_detail,
        name="submission_detail",
    ),
    path(
        "administration/analytics/exams/",
        admin_views.exam_analytics,
        name="exam_analytics",
    ),
    path(
        "administration/analytics/students/",
        admin_views.student_performance,
        name="student_performance",
    ),
    path(
        "administration/api/export-analytics/",
        admin_views.export_analytics,
        name="export_analytics",
    ),

    # ==================== TinyMCE Image Upload ====================
    path("administration/blog/upload-image/", admin_views.tinymce_image_upload, name="tinymce_image_upload"),

    # ==================== COURSES (Student) ====================
    path("student/courses/", tutorial_views.course_list, name="course_list"),
    path("student/courses/<slug:slug>/", tutorial_views.course_detail, name="course_detail"),
    path("student/courses/<slug:slug>/enrol/", tutorial_views.course_enrol, name="course_enrol"),
    path("student/courses/<slug:slug>/<int:lesson_num>/", tutorial_views.course_watch, name="course_watch"),

    # ==================== COURSES (Admin) ====================
    path("administration/courses/", admin_views.admin_course_list, name="admin_course_list"),
    path("administration/courses/create/", admin_views.admin_course_create, name="admin_course_create"),
    path("administration/courses/<int:course_id>/edit/", admin_views.admin_course_edit, name="admin_course_edit"),
    path("administration/courses/<int:course_id>/delete/", admin_views.admin_course_delete, name="admin_course_delete"),
    path("administration/courses/<int:course_id>/toggle/", admin_views.admin_course_toggle_status, name="admin_course_toggle"),
    path("administration/courses/<int:course_id>/reorder/", admin_views.admin_course_reorder_lessons, name="admin_course_reorder"),

    # ==================== v3: LIVE CLASSES & PRIVATE LESSONS ====================
    path("live/", features_views.live_sessions, name="live_sessions"),
    path("live/room/<slug:room_code>/", features_views.live_room, name="live_room"),
    path("live/room/<slug:room_code>/end/", features_views.live_end, name="live_end"),
    path("live/private-lessons/", features_views.lesson_request, name="lesson_request"),
    path("administration/live/new/", features_views.live_session_form, name="live_session_create"),
    path("administration/live/<int:session_id>/edit/", features_views.live_session_form, name="live_session_edit"),
    path("administration/live/<slug:room_code>/attendance/", features_views.live_attendance, name="live_attendance"),
    path("administration/private-lessons/", features_views.admin_lesson_requests, name="admin_lesson_requests"),

    # ==================== v3: CODE IDE ====================
    path("ide/", features_views.ide, name="ide"),
    path("ide/s/<str:share_id>/", features_views.ide, name="ide_share"),
    path("ide/run/", features_views.ide_run, name="ide_run"),
    path("ide/save/", features_views.ide_save, name="ide_save"),
    path("ide/ai/", features_views.ide_ai, name="ide_ai"),

    # ==================== v3: AI DIAGRAM STUDIO ====================
    path("diagrams/", features_views.diagram_studio, name="diagram_studio"),
    path("diagrams/d/<str:share_id>/", features_views.diagram_studio, name="diagram_share"),
    path("diagrams/generate/", features_views.diagram_generate, name="diagram_generate"),
    path("diagrams/save/", features_views.diagram_save, name="diagram_save"),

    # ==================== v3: COMMUNITY ====================
    path("community/", features_views.community, name="community"),
    path("community/new/", features_views.community_new, name="community_new"),
    path("community/vote/", features_views.community_vote, name="community_vote"),
    path("community/reply/<int:reply_id>/accept/", features_views.community_accept, name="community_accept"),
    path("community/<slug:slug>/", features_views.community_post, name="community_post"),
    path("community/<slug:slug>/reply/", features_views.community_reply, name="community_reply"),
    path("community/<slug:slug>/ai/", features_views.community_ai_answer, name="community_ai_answer"),
    path("community/<slug:slug>/moderate/", features_views.community_moderate, name="community_moderate"),

    # ==================== v3: AI TUTOR ====================
    path("student/tutor/", features_views.tutor, name="tutor"),
    path("student/tutor/chat/", features_views.tutor_chat, name="tutor_chat"),
    path("student/tutor/reset/", features_views.tutor_reset, name="tutor_reset"),

    # ==================== v3: ADMIN EXAM TOOLS & DOWNLOADS ====================
    path("administration/exam/<int:exam_id>/ai-generate/", admin_exam_tools.exam_ai_generate, name="exam_ai_generate"),
    path("administration/exam/<int:exam_id>/import/", admin_exam_tools.exam_import_questions, name="exam_import_questions"),
    path("administration/exam/<int:exam_id>/monitor/", admin_exam_tools.exam_monitor, name="exam_monitor"),
    path("administration/exam/<int:exam_id>/monitor/data/", admin_exam_tools.exam_monitor_data, name="exam_monitor_data"),
    path("administration/exam/<int:exam_id>/release/", admin_exam_tools.exam_release_results, name="exam_release_results"),
    path("administration/exam/<int:exam_id>/duplicate/", admin_exam_tools.exam_duplicate, name="exam_duplicate"),
    path("administration/exam/<int:exam_id>/regrade-all/", admin_exam_tools.exam_regrade_all, name="exam_regrade_all"),
    path("administration/exam-attempt/<int:attempt_id>/", admin_exam_tools.exam_attempt_action, name="exam_attempt_action"),
    path("administration/downloads/", features_views.admin_downloads, name="admin_downloads"),

    # ==================== MOBILE API ====================
    # ==================== MOBILE API v3 (guest-friendly) ====================
    path("api/mobile/auth/logout/", api_auth.api_logout, name="mobile_api_logout"),
    path("api/mobile/home/", m3.home, name="m3_home"),
    path("api/mobile/exams/", m3.exams, name="m3_exams"),
    path("api/mobile/exams/<int:exam_id>/", m3.exam_detail, name="m3_exam_detail"),
    path("api/mobile/exams/<int:exam_id>/start/", m3.exam_start, name="m3_exam_start"),
    path("api/mobile/attempts/<int:attempt_id>/save/", m3.attempt_save, name="m3_attempt_save"),
    path("api/mobile/attempts/<int:attempt_id>/submit/", m3.attempt_submit, name="m3_attempt_submit"),
    path("api/mobile/attempts/<int:attempt_id>/proctor/", m3.attempt_proctor, name="m3_attempt_proctor"),
    path("api/mobile/attempts/<int:attempt_id>/run/", m3.attempt_run, name="m3_attempt_run"),
    path("api/mobile/attempts/<int:attempt_id>/check/", m3.attempt_check, name="m3_attempt_check"),
    path("api/mobile/attempts/<int:attempt_id>/result/", m3.attempt_result, name="m3_attempt_result"),
    path("api/mobile/results/", m3.results, name="m3_results"),
    path("api/mobile/downloads/", m3.downloads, name="m3_downloads"),
    path("api/mobile/downloads/<int:resource_id>/link/", m3.download_link, name="m3_download_link"),
    path("api/mobile/papers/<int:paper_id>/link/", m3.paper_link, name="m3_paper_link"),
    path("api/mobile/blog/", m3.blog, name="m3_blog"),
    path("api/mobile/blog/<slug:slug>/", m3.blog_post, name="m3_blog_post"),
    path("api/mobile/community/", m3.community, name="m3_community"),
    path("api/mobile/community/vote/", m3.community_vote, name="m3_community_vote"),
    path("api/mobile/community/reply/<int:reply_id>/accept/", m3.community_accept, name="m3_community_accept"),
    path("api/mobile/community/<slug:slug>/", m3.community_post, name="m3_community_post"),
    path("api/mobile/community/<slug:slug>/reply/", m3.community_reply, name="m3_community_reply"),
    path("api/mobile/community/<slug:slug>/ai/", m3.community_ai, name="m3_community_ai"),
    path("api/mobile/ide/languages/", m3.ide_languages, name="m3_ide_languages"),
    path("api/mobile/ide/run/", m3.ide_run, name="m3_ide_run"),
    path("api/mobile/ide/ai/", m3.ide_ai, name="m3_ide_ai"),
    path("api/mobile/ide/snippets/", m3.snippets, name="m3_snippets"),
    path("api/mobile/ide/snippets/<int:snippet_id>/", m3.snippet_delete, name="m3_snippet_delete"),
    path("api/mobile/diagrams/", m3.diagrams, name="m3_diagrams"),
    path("api/mobile/diagrams/generate/", m3.diagram_generate, name="m3_diagram_generate"),
    path("api/mobile/diagrams/<int:diagram_id>/", m3.diagram_delete, name="m3_diagram_delete"),
    path("api/mobile/tutor/history/", m3.tutor_history, name="m3_tutor_history"),
    path("api/mobile/tutor/chat/", m3.tutor_chat, name="m3_tutor_chat"),
    path("api/mobile/tutor/reset/", m3.tutor_reset, name="m3_tutor_reset"),
    path("api/mobile/live/", m3.live, name="m3_live"),
    path("api/mobile/live/<slug:room_code>/join/", m3.live_join, name="m3_live_join"),
    path("api/mobile/lessons/", m3.lessons, name="m3_lessons"),
    path("api/mobile/notifications/", m3.notifications, name="m3_notifications"),
    path("api/mobile/notifications/read-all/", m3.notifications_read, name="m3_notifications_read"),
    path("api/mobile/web-link/", m3.web_link, name="m3_web_link"),
    path("m/web-login/<str:token>/", m3.mobile_web_login, name="mobile_web_login"),
    path("m/file/<str:token>/", m3.mobile_file, name="mobile_file"),
    path("api/mobile/auth/login/", api_auth.api_login, name="mobile_api_login"),
    path("api/mobile/auth/register/", api_auth.api_register, name="mobile_api_register"),
    path("api/mobile/auth/profile/", api_auth.api_profile, name="mobile_api_profile"),
    
    path("api/mobile/dashboard/", api_mobile.api_dashboard, name="mobile_api_dashboard"),
    path("api/mobile/exam/<int:exam_id>/take/", api_mobile.api_exam_take, name="mobile_api_exam_take"),
    path("api/mobile/exam/<int:exam_id>/submit/", api_mobile.api_exam_submit, name="mobile_api_exam_submit"),
    path("api/mobile/exam-attempt/<int:attempt_id>/status/", api_mobile.api_exam_status, name="mobile_api_exam_status"),
    
    path("api/mobile/tutor/conversation/", api_mobile.api_mobile_tutor_conversation, name="mobile_api_tutor_conversation"),
    path("api/mobile/tutor/send-message/", api_mobile.api_mobile_tutor_send_message, name="mobile_api_tutor_send_message"),
]
