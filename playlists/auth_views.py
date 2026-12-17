from django.contrib.auth.hashers import check_password, make_password
from django.db import IntegrityError
from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .authentication import issue_access_token
from . import storage
from .media import discard_uploaded_file, remove_replaced_file, upload_media_file
from .models import AppUser
from .serializers import (
    AccountSerializer,
    AvatarUploadSerializer,
    AuthTokenSerializer,
)


def account_payload(user):
    return {
        "id": str(user.id),
        "email": user.email,
        "avatar_url": (
            storage.create_signed_url(user.avatar_path) if user.avatar_path else None
        ),
    }


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate_email(self, value):
        normalized_email = value.strip().lower()
        if AppUser.objects.filter(email__iexact=normalized_email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized_email


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, max_length=128)


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Register an account",
        request=RegisterSerializer,
        responses={201: AuthTokenSerializer},
        auth=[],
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = AppUser.objects.create(
                email=serializer.validated_data["email"],
                password_hash=make_password(serializer.validated_data["password"]),
            )
        except IntegrityError as error:
            raise serializers.ValidationError(
                {"email": "An account with this email already exists."}
            ) from error
        return Response(
            {
                "access_token": issue_access_token(user),
                "user": account_payload(user),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Log in",
        request=LoginSerializer,
        responses={200: AuthTokenSerializer},
        auth=[],
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        user = AppUser.objects.filter(email__iexact=email).first()
        if user is None or not check_password(
            serializer.validated_data["password"], user.password_hash
        ):
            raise exceptions.AuthenticationFailed("Invalid email or password.")
        return Response(
            {
                "access_token": issue_access_token(user),
                "user": account_payload(user),
            }
        )


class CurrentUserView(APIView):
    @extend_schema(summary="Get the current account", responses=AccountSerializer)
    def get(self, request):
        return Response(account_payload(request.user))


class CurrentUserAvatarView(APIView):
    @extend_schema(
        summary="Upload or replace the current account avatar",
        request=AvatarUploadSerializer,
        responses=AccountSerializer,
    )
    def post(self, request):
        serializer = AvatarUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        avatar_path = upload_media_file(
            "avatars", request.user.id, serializer.validated_data["avatar_file"]
        )
        old_avatar_path = request.user.avatar_path
        request.user.avatar_path = avatar_path
        try:
            request.user.save(update_fields=["avatar_path"])
        except Exception:
            discard_uploaded_file(avatar_path)
            raise
        remove_replaced_file(old_avatar_path)
        return Response(account_payload(request.user))

    @extend_schema(
        summary="Remove the current account avatar",
        responses=AccountSerializer,
    )
    def delete(self, request):
        old_avatar_path = request.user.avatar_path
        request.user.avatar_path = ""
        request.user.save(update_fields=["avatar_path"])
        remove_replaced_file(old_avatar_path)
        return Response(account_payload(request.user))
