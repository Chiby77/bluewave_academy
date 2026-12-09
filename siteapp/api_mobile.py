from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.utils import timezone
import json
import threading

from siteapp.models import Exam, ExamAttempt, Question, Answer, TutorConversation, TutorMessage
from siteapp import exam_engine as engine
from siteapp.ai_tutor import get_tutor_service


def _question_payload(q):
    return {
        "id": q.id,
        "number": getattr(q, "display_number", None),
        "text": q.question_text,
        "question_type": q.question_type,
        "marks": q.marks,
        "options": [{"key": k, "text": t} for k, t in getattr(q, "display_choices", q.get_choices)],
        "starter_code": q.starter_code if q.question_type == "code" else "",
        "language": q.code_language if q.question_type == "code" else "",
        "image": q.image.url if q.image else None,
    }


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_exam_take(request, exam_id):
    """Start or resume an attempt using the v3 engine (same rules as the website)."""
    exam = get_object_or_404(Exam, id=exam_id)
    attempt, reason = engine.start_or_resume(exam, request.user, request)
    if not attempt:
        return Response({"error": reason}, status=status.HTTP_403_FORBIDDEN)
    questions = engine.ordered_questions(attempt)
    return Response({
        "attempt_id": attempt.id,
        "seconds_remaining": attempt.seconds_remaining(),
        "saved_answers": {str(k): v for k, v in engine.answers_map(attempt).items()},
        "exam": {"id": exam.id, "title": exam.title, "duration_minutes": exam.duration_minutes,
                 "total_marks": exam.total_marks, "type": exam.exam_type},
        "questions": [_question_payload(q) for q in questions],
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_exam_submit(request, exam_id):
    """JSON: {"attempt_id": 123, "answers": {"<question_id>": "<answer>"}}"""
    exam = get_object_or_404(Exam, id=exam_id)
    attempt = get_object_or_404(ExamAttempt, id=request.data.get("attempt_id"), student=request.user, exam=exam)
    if attempt.status != "in_progress":
        return Response({"attempt_id": attempt.id, "status": attempt.status})
    answers = {}
    for k, v in (request.data.get("answers") or {}).items():
        if str(k).isdigit():
            answers[int(k)] = ",".join(v) if isinstance(v, list) else str(v)
    attempt = engine.submit(attempt, answers)
    return Response({"message": "Exam submitted", "attempt_id": attempt.id, "status": attempt.status,
                     "score": str(attempt.score) if exam.results_visible() else None})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_exam_status(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt, id=attempt_id, student=request.user)
    visible = attempt.exam.results_visible()
    return Response({
        "id": attempt.id,
        "status": attempt.status,
        "score": str(attempt.score) if visible and attempt.score is not None else None,
        "percentage": str(attempt.percentage) if visible and attempt.percentage is not None else None,
        "total_possible_score": attempt.exam.total_marks,
        "passed": attempt.is_passed() if visible else None,
        "results_visible": visible,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_dashboard(request):
    """Mobile dashboard data: enrolled classrooms, recent exams, stats"""
    user = request.user
    
    # Very simplified dashboard
    now = timezone.now()
    exams = Exam.objects.filter(is_active=True, is_held=False, start_date__lte=now, end_date__gte=now).order_by('end_date')[:5]
    recent_attempts = ExamAttempt.objects.filter(student=user).select_related('exam').order_by('-created_at')[:5]
    
    return Response({
        'user': {
            'first_name': user.first_name,
        },
        'available_exams': [
            {'id': e.id, 'title': e.title, 'duration_minutes': e.duration_minutes}
            for e in exams
        ],
        'recent_attempts': [
            {
                'id': a.id, 
                'exam_title': a.exam.title, 
                'status': a.status, 
                'score': a.score
            }
            for a in recent_attempts
        ]
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_mobile_tutor_conversation(request):
    """Get or create a tutor conversation for the mobile user."""
    conversation = TutorConversation.objects.filter(user=request.user).order_by('-updated_at').first() or TutorConversation.objects.create(user=request.user)
    messages = conversation.messages.all().order_by("timestamp")
    message_data = [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "timestamp": m.timestamp.isoformat(),
        }
        for m in messages
    ]
    return Response({
        "conversation_id": conversation.id,
        "messages": message_data,
        "created_at": conversation.created_at.isoformat(),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_mobile_tutor_send_message(request):
    """Send a message to AI tutor from mobile app."""
    user_message = request.data.get("message", "").strip()
    if not user_message:
        return Response({"error": "Message is required"}, status=400)

    conversation = TutorConversation.objects.filter(user=request.user).order_by('-updated_at').first() or TutorConversation.objects.create(user=request.user)

    # Save user message
    user_msg = TutorMessage.objects.create(
        conversation=conversation,
        role="user",
        content=user_message,
    )

    # Get AI response
    tutor_service = get_tutor_service()
    response = tutor_service.chat_with_tutor(
        user=request.user,
        message=user_message,
    )

    # Save AI message
    ai_msg = TutorMessage.objects.create(
        conversation=conversation,
        role="assistant",
        content=response["response"],
    )

    return Response({
        "ok": True,
        "user_message": {
            "id": user_msg.id,
            "role": "user",
            "content": user_msg.content,
            "timestamp": user_msg.timestamp.isoformat(),
        },
        "ai_message": {
            "id": ai_msg.id,
            "role": "assistant",
            "content": ai_msg.content,
            "timestamp": ai_msg.timestamp.isoformat(),
        },
        "suggestions": response.get("suggestions", []),
    })
