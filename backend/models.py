from sqlalchemy import Column, Integer, String, Float, DateTime
from database import Base
import datetime


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, default="Pharmacien")
    role = Column(String, default="pharmacien")
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=_utcnow)


class Drug(Base):
    __tablename__ = "drugs"

    id = Column(Integer, primary_key=True, index=True)
    reference_document = Column(String, index=True)
    designation = Column(String, index=True)
    code_barre = Column(String, index=True, nullable=True)
    quantite = Column(Integer, default=0)
    prix_achat_ht = Column(Float, default=0.0)
    total_achat_ht = Column(Float, default=0.0)
    ppv = Column(Float, default=0.0)
    total_ppv = Column(Float, default=0.0)
    tva_pourcentage = Column(Float, default=7.0)


class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    drug_id = Column(Integer, index=True)
    designation = Column(String)
    quantite = Column(Integer)
    prix_vente_unitaire = Column(Float)
    total_vente = Column(Float)
    prix_achat_ht = Column(Float, default=0.0)
    marge_brut = Column(Float, default=0.0)
    famille = Column(String, default="Médicament")
    sous_famille = Column(String, default="")
    vendeur = Column(String, default="")
    mode_paiement = Column(String, default="")
    date_vente = Column(DateTime, default=_utcnow)
