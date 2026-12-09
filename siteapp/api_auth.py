"""Mobile authentication API (token based)."""

import re

from django.contrib.auth import authenticate
from django.db import IntegrityError
from django.db.models import Q
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from siteapp.models import CustomUser


def user_payload(user):
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "full_name": user.get_full_name() or user.username,
        "student_id": user.student_id or "",
        "school": user.school or "",
        "phone": user.phone or "",
        "level": user.current_level,
        "is_staff": user.is_staff,
        "role": "staff" if user.is_staff else "student",
        "avatar": user.profile_picture.url if user.profile_picture else None,
        "date_joined": user.date_joined.isoformat() if user.date_joined else None,
    }


@api_view(["POST"])
@permission_classes([AllowAny])
def api_login(request):
    """Sign in with username, email or student ID + password."""
    identifier = (request.data.get("username") or request.data.get("email") or "").strip()
    password = request.data.get("password") or ""
    if not identifier or not password:
        return Response({"error": "Enter your username/email and password."}, status=status.HTTP_400_BAD_REQUEST)

    candidate = CustomUser.objects.filter(
        Q(username__iexact=identifier) | Q(email__iexact=identifier) | Q(student_id__iexact=identifier)
    ).first()
    user = authenticate(request, username=candidate.username if candidate else identifier, password=password)
    if not user:
        return Response({"error": "Incorrect username/email or password."}, status=status.HTTP_401_UNAUTHORIZED)
    if not user.is_active:
        return Response({"error": "This account is disabled."}, status=status.HTTP_403_FORBIDDEN)

    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": user_payload(user)})


@api_view(["POST"])
@permission_classes([AllowAny])
def api_register(request):
    d = request.data
    email = (d.get("email") or "").strip().lower()
    password = d.get("password") or ""
    first_name = (d.get("first_name") or "").strip()[:150]
    last_name = (d.get("last_name") or "").strip()[:150]
    if not email or not password or not first_name:
        return Response({"error": "First name, email and password are required."}, status=status.HTTP_400_BAD_REQUEST)
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return Response({"error": "Enter a valid email address."}, status=status.HTTP_400_BAD_REQUEST)
    if len(password) < 8:
        return Response({"error": "Password must be at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)
    if CustomUser.objects.filter(email__iexact=email).exists():
        return Response({"error": "An account with this email already exists — sign in instead."}, status=status.HTTP_400_BAD_REQUEST)

    base = re.sub(r"[^\w.]", "", email.split("@")[0])[:24] or "student"
    username, n = base, 1
    while CustomUser.objects.filter(username__iexact=username).exists():
        n += 1
        username = f"{base}{n}"
    phone = (d.get("phone") or "").strip() or None
    if phone and CustomUser.objects.filter(phone=phone).exists():
        phone = None
    level = d.get("level") if d.get("level") in ("beginner", "intermediate", "advanced") else "beginner"
    try:
        user = CustomUser.objects.create_user(
            username=username, email=email, password=password, first_name=first_name, last_name=last_name,
            school=(d.get("school") or "").strip()[:200], phone=phone, current_level=level,
        )
    except IntegrityError:
        return Response({"error": "Could not create the account — try a different email."}, status=status.HTTP_400_BAD_REQUEST)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({"token": token.key, "user": user_payload(user)}, status=status.HTTP_201_CREATED)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def api_profile(request):
    user = request.user
    if request.method == "PATCH":
        for field in ("first_name", "last_name", "school"):
            if field in request.data:
                setattr(user, field, str(request.data[field])[:200])
        if request.data.get("level") in ("beginner", "intermediate", "advanced"):
            user.current_level = request.data["level"]
        user.save()
    return Response(user_payload(user))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def api_logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response({"ok": True})
