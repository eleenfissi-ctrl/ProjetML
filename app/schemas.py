# Le contrat Pydantic : ce qui ENTRE dans le programme et ce qui en SORT.
# Toute valeur hors des valeurs permises ou des bornes déclenche une ValidationError,
# transformée en erreur gérée (« Entrée invalide » ou erreur du modèle) par app/service.py.
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------
# Valeurs permises
# ---------------------------------------------------------------------
class Sentiment(str, Enum):
    positif = "positif"
    neutre = "neutre"
    negatif = "negatif"


class Aspect(str, Enum):
    prix = "prix"
    qualite = "qualite"
    livraison = "livraison"
    service = "service"
    autre = "autre"


class Decision(str, Enum):
    accepte = "accepte"
    revue_humaine = "revue_humaine"
    refuse = "refuse"


# ---------------------------------------------------------------------
# Analyse d'un avis
# ---------------------------------------------------------------------
class AvisEntree(BaseModel):
    """Ce que l'utilisateur envoie."""
    texte: str = Field(min_length=3, max_length=2000)
    note_client: Optional[int] = Field(default=None, ge=1, le=5)   # étoiles de 1 à 5


class SortieModele(BaseModel):
    """Ce que le modèle doit renvoyer (vérifié avant d'être utilisé)."""
    est_un_avis: bool
    sentiment: Sentiment
    aspect: Aspect
    confiance: float = Field(ge=0, le=1)


class ReponseAnalyse(BaseModel):
    """Ce que le programme renvoie pour un avis."""
    decision: Decision
    sentiment: Optional[Sentiment] = None
    aspect: Optional[Aspect] = None
    confiance: float = Field(ge=0, le=1)
    escalade: bool = False
    regle: Optional[str] = None
    raison: str
    sortie_modele: SortieModele


# ---------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------
class RequeteAgent(BaseModel):
    message: str = Field(min_length=2, max_length=1000)
    autoriser_actions: bool = False      # sans autorisation, creer_ticket est bloqué


class AppelOutil(BaseModel):
    outil: str
    arguments: dict
    statut: str                          # "execute" ou "bloque"
    resultat: dict


class ReponseAgent(BaseModel):
    reponse: str
    outils_appeles: List[AppelOutil]
    tours: int
    arret: str                           # "termine" ou "max_tours_atteint"


# ---------------------------------------------------------------------
# RAG
# ---------------------------------------------------------------------
class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class ReponseRAG(BaseModel):
    trouve: bool
    reponse: str
    sources: List[str]