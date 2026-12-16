import enum
from datetime import datetime

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class AnalysisStatus(enum.StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class Likelihood(enum.StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


def _enum(enum_cls: type[enum.Enum]) -> Enum:
    # Stored as plain strings holding the enum values, so the schema is the same
    # on Postgres and SQLite and adding a member needs no ALTER TYPE.
    return Enum(
        enum_cls,
        native_enum=False,
        length=20,
        values_callable=lambda cls: [member.value for member in cls],
    )


class Patent(Base):
    __tablename__ = "patent"

    id: Mapped[int] = mapped_column(primary_key=True)
    publication_number: Mapped[str] = mapped_column(String(40), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    abstract: Mapped[str] = mapped_column(Text)
    assignee: Mapped[str] = mapped_column(String(200))

    claims: Mapped[list["Claim"]] = relationship(
        back_populates="patent", order_by="Claim.number", cascade="all, delete-orphan"
    )


class Claim(Base):
    __tablename__ = "claim"
    __table_args__ = (UniqueConstraint("patent_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    patent_id: Mapped[int] = mapped_column(ForeignKey("patent.id"), index=True)
    number: Mapped[int]
    text: Mapped[str] = mapped_column(Text)

    patent: Mapped[Patent] = relationship(back_populates="claims")


class Company(Base):
    __tablename__ = "company"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)

    products: Mapped[list["Product"]] = relationship(
        back_populates="company", order_by="Product.id", cascade="all, delete-orphan"
    )


class Product(Base):
    __tablename__ = "product"
    __table_args__ = (UniqueConstraint("company_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("company.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)

    company: Mapped[Company] = relationship(back_populates="products")


class Analysis(Base):
    __tablename__ = "analysis"

    id: Mapped[int] = mapped_column(primary_key=True)
    patent_id: Mapped[int] = mapped_column(ForeignKey("patent.id"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("company.id"), index=True)
    status: Mapped[AnalysisStatus] = mapped_column(_enum(AnalysisStatus))
    model_name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    patent: Mapped[Patent] = relationship()
    company: Mapped[Company] = relationship()
    results: Mapped[list["AnalysisResult"]] = relationship(
        back_populates="analysis", order_by="AnalysisResult.id", cascade="all, delete-orphan"
    )


class AnalysisResult(Base):
    __tablename__ = "analysis_result"
    __table_args__ = (UniqueConstraint("analysis_id", "product_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analysis.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("product.id"))
    likelihood: Mapped[Likelihood | None] = mapped_column(_enum(Likelihood))
    relevant_claims: Mapped[list[int]] = mapped_column(JSON, default=list)
    explanation: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str | None] = mapped_column(Text)

    analysis: Mapped[Analysis] = relationship(back_populates="results")
    product: Mapped[Product] = relationship()
