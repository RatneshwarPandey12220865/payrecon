from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import StatementSource, UploadStatus


class BankAccountCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    bank_name: str = Field(min_length=2, max_length=120)
    account_last4: str = Field(pattern=r"^\d{4}$")
    currency: str = Field(default="INR", min_length=3, max_length=3)


class BankAccountOut(BankAccountCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime


class StatementUploadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source: StatementSource
    filename: str
    status: UploadStatus
    bank_account_id: int | None
    total_rows: int
    valid_rows: int
    invalid_rows: int
    errors: list
    created_at: datetime


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str | None
    txn_date: date
    amount: Decimal
    currency: str
    description: str | None
    counterparty: str | None
    upload_id: int
