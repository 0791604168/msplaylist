import uuid
from datetime import datetime, timedelta, timezone

import jwt
from django.conf import settings
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication, get_authorization_header

from .models import AppUser
from .middleware import set_database_claims


def issue_access_token(user):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(user.id),
            "role": user.role,
            "iat": now,
            "exp": now
            + timedelta(minutes=settings.JWT_ACCESS_TOKEN_LIFETIME_MINUTES),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
        },
        settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )


class JWTAuthentication(BaseAuthentication):
    def authenticate(self, request):
        header = get_authorization_header(request).split()
        if not header:
            return None
        if len(header) != 2 or header[0].lower() != b"bearer":
            raise exceptions.AuthenticationFailed("Use a Bearer access token.")

        token = header[1].decode("utf-8")
        try:
            claims = jwt.decode(
                token,
                settings.JWT_SECRET_KEY,
                algorithms=["HS256"],
                audience=settings.JWT_AUDIENCE,
                issuer=settings.JWT_ISSUER,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
            )
        except (jwt.PyJWTError, ValueError) as error:
            raise exceptions.AuthenticationFailed("Invalid or expired access token.") from error

        subject = claims.get("sub")
        role = claims.get("role")
        if not subject or not isinstance(role, str):
            raise exceptions.AuthenticationFailed("This account is not authorized.")
        try:
            user_id = str(uuid.UUID(subject))
        except (TypeError, ValueError, AttributeError) as error:
            raise exceptions.AuthenticationFailed("Invalid user identity in token.") from error

        try:
            user = AppUser.objects.get(id=user_id)
        except AppUser.DoesNotExist as error:
            raise exceptions.AuthenticationFailed("This account no longer exists.") from error
        user.role = role
        set_database_claims(user_id)
        return user, claims

    def authenticate_header(self, request):
        return "Bearer"
