# Les 4 fonctions du projet (le « service ») :
#   sante()                          -> vérifie que MongoDB répond
#   analyser_avis(texte, etoiles)    -> analyse d'un avis
#   agent(message, autoriser)        -> assistant du service client avec outils
#   question(texte)                  -> réponse à partir des documents (RAG)
#
# Chaque fonction renvoie un dictionnaire. En cas de problème, le dictionnaire contient une clé
# "erreur" (et "type") au lieu de faire planter le programme : ce sont les « erreurs gérées ».
from datetime import datetime

from pydantic import ValidationError
from pymongo.errors import PyMongoError

from app import config
from app.agent import executer_agent
from app.db import BaseIndisponible, get_db, verifier_connexion
from app.modele import ErreurModele, analyser
from app.rag import repondre
from app.regles import appliquer_regles_et_decider
from app.schemas import (AvisEntree, Question, ReponseAgent, ReponseAnalyse, ReponseRAG, RequeteAgent,
                         SortieModele)


def avec_erreurs_gerees(fonction):
    """Exécute la fonction et transforme chaque erreur connue en message clair."""
    try:
        return fonction()
    except ValidationError as e:
        details = [f"{err['loc'][0]} : {err['msg']}" for err in e.errors()]
        return {"erreur": "Entrée invalide", "type": "entree_invalide", "details": details}
    except ErreurModele as e:
        return {"erreur": str(e), "type": "modele"}
    except (BaseIndisponible, PyMongoError) as e:
        return {"erreur": f"Base de données indisponible : {e}", "type": "base"}


def sante():
    def faire():
        verifier_connexion()
        return {"statut": "ok", "mode": config.MODE, "modele": config.MODELE, "seuil": config.SEUIL_CONFIANCE}
    return avec_erreurs_gerees(faire)


def analyser_avis(texte, note_client=None):
    def faire():
        # 0. vérification de l'entrée avec le contrat Pydantic
        avis = AvisEntree(texte=texte, note_client=note_client)

        # 1. appel du modèle + vérification de sa réponse avec le contrat (2 essais maximum)
        for essai in (1, 2):
            brut = analyser(avis.texte, avis.note_client)
            try:
                sortie = SortieModele(**brut)
                break
            except (ValidationError, TypeError):
                if essai == 2:
                    raise ErreurModele("La réponse du modèle ne respecte pas le contrat")

        # 2. règles métier + seuil
        resultat = appliquer_regles_et_decider(avis.texte, avis.note_client, sortie)
        reponse = {**resultat, "aspect": sortie.aspect.value if resultat["decision"] != "refuse" else None,
                   "sortie_modele": sortie.model_dump(mode="json")}

        # 3. on enregistre l'analyse dans MongoDB (historique)
        get_db().analyses.insert_one({**reponse, "texte": avis.texte, "modele": config.MODELE,
                                      "date": datetime.now().isoformat(timespec="seconds")})
        # 4. la réponse elle-même est vérifiée par le contrat de sortie
        return ReponseAnalyse(**reponse).model_dump(mode="json")
    return avec_erreurs_gerees(faire)


def agent(message, autoriser_actions=False):
    def faire():
        requete = RequeteAgent(message=message, autoriser_actions=autoriser_actions)
        return ReponseAgent(**executer_agent(requete)).model_dump(mode="json")
    return avec_erreurs_gerees(faire)


def question(texte):
    def faire():
        q = Question(question=texte)
        return ReponseRAG(**repondre(q.question)).model_dump(mode="json")
    return avec_erreurs_gerees(faire)
