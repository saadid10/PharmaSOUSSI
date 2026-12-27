from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, field_validator


class DrugBase(BaseModel):
    reference_document: str = ""
    designation: str
    code_barre: Optional[str] = None
    quantite: int = 0
    prix_achat_ht: float = 0.0
    total_achat_ht: float = 0.0
    ppv: float = 0.0
    total_ppv: float = 0.0
    tva_pourcentage: float = 7.0

    @field_validator(
        "prix_achat_ht",
        "total_achat_ht",
        "ppv",
        "total_ppv",
        "tva_pourcentage",
        mode="before",
    )
    @classmethod
    def _coerce_none_float(cls, v):
        return 0.0 if v is None else v

    @field_validator("quantite", mode="before")
    @classmethod
    def _coerce_none_int(cls, v):
        return 0 if v is None else v

    @field_validator("reference_document", mode="before")
    @classmethod
    def _coerce_none_str(cls, v):
        return "" if v is None else v


class Drug(DrugBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


class DrugCreate(BaseModel):
    designation: str
    code_barre: str = ""
    quantite: int
    prix_achat_ht: float
    ppv: float


class SaleCreate(BaseModel):
    drug_id: int
    quantite: int


class Sale(BaseModel):
    id: int
    drug_id: int
    designation: str
    quantite: int
    prix_vente_unitaire: float
    total_vente: float
    date_vente: datetime
    model_config = ConfigDict(from_attributes=True)
