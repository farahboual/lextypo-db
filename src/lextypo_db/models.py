"""SQLAlchemy ORM models for comparative lexical data."""

from sqlalchemy import Column, Float, ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    """Base declarative class for LexTypo-DB models."""


class Language(Base):
    """A documented language variety with Glottolog and ISO 639-3 identifiers."""

    __tablename__ = "languages"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False, index=True)
    glottocode = Column(String, nullable=True, index=True)
    iso639p3 = Column(String, nullable=True, index=True)
    family = Column(String, nullable=True, index=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    forms = relationship("LexicalForm", back_populates="language", cascade="all, delete-orphan")


class Concept(Base):
    """A comparative semantic concept (mapped to Concepticon where available)."""

    __tablename__ = "concepts"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False, index=True)
    concepticon_id = Column(String, nullable=True, index=True)
    semantic_field = Column(String, nullable=True, index=True)

    forms = relationship("LexicalForm", back_populates="concept", cascade="all, delete-orphan")


class LexicalForm(Base):
    """An attested lexical form linking a language and a concept with provenance."""

    __tablename__ = "lexical_forms"

    id = Column(String, primary_key=True)
    language_id = Column(String, ForeignKey("languages.id"), nullable=False, index=True)
    concept_id = Column(String, ForeignKey("concepts.id"), nullable=False, index=True)
    form = Column(String, nullable=False)
    ipa = Column(String, nullable=False, index=True)
    source = Column(String, nullable=False)

    language = relationship("Language", back_populates="forms")
    concept = relationship("Concept", back_populates="forms")


def create_db_engine(database_url: str = "sqlite:///lextypo.db"):
    """Create a SQLAlchemy engine and initialize tables."""
    if database_url == "sqlite:///:memory:":
        engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    else:
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        engine = create_engine(database_url, connect_args=connect_args)
    Base.metadata.create_all(engine)
    return engine


def get_session_factory(engine) -> sessionmaker[Session]:
    """Return a configured sessionmaker bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)
