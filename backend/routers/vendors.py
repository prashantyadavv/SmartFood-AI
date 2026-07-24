"""Vendor profile endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database.session import get_db_session
from backend.models.student import Student
from backend.models.vendor import Vendor
from backend.schemas.vendor import VendorResponse
from backend.utils.security import get_current_student

router = APIRouter(prefix="/vendors", tags=["vendors"])


@router.get("/me", response_model=list[VendorResponse], summary="List stalls managed by the authenticated student")
async def get_my_vendor_stalls(
    student: Student = Depends(get_current_student),
    session: AsyncSession = Depends(get_db_session),
) -> list[VendorResponse]:
    """Return all vendor stalls owned by the currently authenticated student."""
    statement = select(Vendor).where(Vendor.owner_student_id == student.id)
    return list(await session.scalars(statement))
