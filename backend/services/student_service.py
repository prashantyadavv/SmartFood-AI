"""Student persistence operations."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.student import Student


class StudentService:
    """Encapsulate student lookup and persistence operations."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_registration_number(self, registration_number: str) -> Student | None:
        """Return a student by registration number, if one exists."""
        statement = select(Student).where(Student.registration_number == registration_number)
        return await self._session.scalar(statement)

    async def get_by_id(self, student_id: int) -> Student | None:
        """Return a student by primary key, if one exists."""
        return await self._session.get(Student, student_id)

    async def create(
        self, *, registration_number: str, name: str, phone: str, password_hash: str
    ) -> Student:
        """Persist a newly registered student and return the refreshed entity."""
        student = Student(
            registration_number=registration_number,
            name=name,
            phone=phone,
            password_hash=password_hash,
        )
        self._session.add(student)
        await self._session.flush()
        await self._session.refresh(student)
        return student
