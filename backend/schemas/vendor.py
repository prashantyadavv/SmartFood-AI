"""Vendor schemas."""

from pydantic import BaseModel, ConfigDict


class VendorResponse(BaseModel):
    """Safe vendor data returned by public endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    stall_name: str
    area: str
    block: str | None = None
    phone: str
    owner_student_id: int | None = None
