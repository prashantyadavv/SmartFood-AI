"""Student registration and authentication use cases."""

import logging

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.student import Student
from backend.schemas.auth import StudentLogin, StudentRegister
from backend.services.student_service import StudentService
from backend.utils.security import create_access_token, hash_password, verify_password

logger = logging.getLogger(__name__)


class AuthService:
    """Coordinate secure account registration and login workflows."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._students = StudentService(session)

    async def register_student(self, payload: StudentRegister) -> Student:
        """Create a student after enforcing unique registration and phone values."""
        if await self._students.get_by_registration_number(payload.registration_number):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A student with this registration number already exists",
            )

        try:
            student = await self._students.create(
                registration_number=payload.registration_number,
                name=payload.name,
                phone=payload.phone,
                password_hash=hash_password(payload.password),
            )
            await self._session.commit()
        except IntegrityError as exception:
            await self._session.rollback()
            logger.info("Duplicate student registration rejected")
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A student with this registration number or phone already exists",
            ) from exception

        logger.info("Student registered", extra={"student_id": student.id})
        return student

    async def authenticate_student(self, payload: StudentLogin) -> tuple[Student, str]:
        """Verify credentials and return the student plus a signed access token."""
        student = await self._students.get_by_registration_number(payload.registration_number)
        invalid_credentials = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid registration number or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
        if student is None or not verify_password(payload.password, student.password_hash):
            raise invalid_credentials
        if not student.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This student account is inactive",
            )

        token = create_access_token(
            subject=student.id,
            registration_number=student.registration_number,
        )
        logger.info("Student authenticated", extra={"student_id": student.id})
        return student, token
