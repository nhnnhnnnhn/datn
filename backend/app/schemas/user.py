from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    email: str
    password: str


class RegisterIn(BaseModel):
    name: str
    email: str
    password: str
    role: str = Field(default="student", pattern="^(student|teacher)$")


class ForgotPasswordIn(BaseModel):
    email: str


class ResetPasswordIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    token: str = Field(min_length=1)
    password: str = Field(min_length=6)


class ProfileUpdateIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str | None = None
    daily_goal: int | None = Field(default=None, alias="dailyGoal")


class ChangePasswordIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    current_password: str = Field(alias="currentPassword")
    new_password: str = Field(alias="newPassword")
