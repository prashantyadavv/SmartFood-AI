"""Student registration and login endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.session import get_db_session
from backend.schemas.auth import StudentLogin, StudentRegister, StudentResponse, Token
from backend.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post(
    "/register",
    response_model=StudentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a student account",
)
async def register_student(
    payload: StudentRegister, session: AsyncSession = Depends(get_db_session)
) -> StudentResponse:
    """Create a student account with a bcrypt-hashed password."""
    student = await AuthService(session).register_student(payload)
    return StudentResponse.model_validate(student)


@router.post(
    "/login",
    response_model=Token,
    summary="Authenticate a student",
)
async def login_student(
    payload: StudentLogin, session: AsyncSession = Depends(get_db_session)
) -> Token:
    """Validate credentials and issue a Bearer JWT access token."""
    student, access_token = await AuthService(session).authenticate_student(payload)
    return Token(access_token=access_token, student=StudentResponse.model_validate(student))
