from fastapi import APIRouter, Response

from app.core.deps import CurrentUser, DbSession
from app.lib.serializers import user_out
from app.schemas.user import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    ProfileUpdateIn,
    RegisterIn,
    ResetPasswordIn,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn, db: DbSession):
    return auth_service.login(db, body.email, body.password)


@router.post("/register")
def register(body: RegisterIn, db: DbSession):
    return auth_service.register(db, body.name, body.email, body.password, body.role)


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordIn, db: DbSession):
    return auth_service.forgot_password(db, body.email)


@router.post("/reset-password")
def reset_password(body: ResetPasswordIn, db: DbSession):
    return auth_service.reset_password(db, body.token, body.password)


@router.get("/me")
def me(user: CurrentUser):
    return user_out(user)


@router.patch("/me")
def update_me(body: ProfileUpdateIn, db: DbSession, user: CurrentUser):
    return auth_service.update_profile(db, user, body.name, body.daily_goal)


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, db: DbSession, user: CurrentUser):
    auth_service.change_password(db, user, body.current_password, body.new_password)
    return Response(status_code=204)
