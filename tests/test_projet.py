# Tests automatiques.  Lancer :  python3 -m pytest -v
# Ils utilisent une base MongoDB en mémoire (mongomock) : pas besoin de serveur MongoDB pour les tests.
import os

os.environ["MONGO_URI"] = "mongomock://"
os.environ["MODE"] = "simule"

from app import config, service  # noqa: E402
from app.db import get_db  # noqa: E402


def test_avis_positif_accepte():
    r = service.analyser_avis("Très bon produit, livraison rapide.")
    assert r["decision"] == "accepte" and r["sentiment"] == "positif"


def test_entree_invalide():
    assert service.analyser_avis("")["type"] == "entree_invalide"            # texte trop court
    assert service.analyser_avis("Bon produit", 9)["type"] == "entree_invalide"  # 9 étoiles : hors bornes


def test_refus_hors_sujet():
    assert service.analyser_avis("Quelle est la capitale de l'Australie ?")["decision"] == "refuse"


def test_regle_securite():
    r = service.analyser_avis("La lampe a fait de la fumée.", 5)
    assert r["sentiment"] == "negatif" and r["escalade"] is True


def test_regle_contradiction_etoiles():
    assert service.analyser_avis("Parfait, rien à redire.", 1)["decision"] == "revue_humaine"


def test_analyse_enregistree_dans_mongodb():
    avant = get_db().analyses.count_documents({})
    service.analyser_avis("Très bon produit.")
    assert get_db().analyses.count_documents({}) == avant + 1


def test_agent_bloque_le_ticket_sans_autorisation():
    r = service.agent("CMD-1003 cassée, ouvrez un ticket", autoriser_actions=False)
    dernier = r["outils_appeles"][-1]
    assert dernier["outil"] == "creer_ticket" and dernier["statut"] == "bloque"


def test_agent_max_tours():
    config.MAX_TOURS = 1
    r = service.agent("Statut de CMD-1002 et avis sur P002")
    config.MAX_TOURS = 5
    assert r["arret"] == "max_tours_atteint"


def test_rag_cite_la_source():
    r = service.question("Puis-je payer en plusieurs fois ?")
    assert r["trouve"] and r["sources"] == ["paiement-en-plusieurs-fois"]


def test_rag_je_ne_sais_pas():
    assert service.question("Quel est le salaire du directeur ?")["trouve"] is False
