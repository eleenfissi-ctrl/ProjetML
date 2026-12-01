# RAG : on cherche les documents (politiques de la boutique) les plus proches de la question,
# puis le modèle répond en citant sa source. Si aucun document n'est assez proche
# (score < RAG_SEUIL), on répond « Je ne sais pas » sans appeler le modèle.
import re
import unicodedata

from app import config
from app.db import get_db
from app.modele import repondre_rag

# Mots trop fréquents pour aider à trouver le bon document
MOTS_VIDES = set("""
a ai au aux avec ce ces combien comment dans de des du elle en est et etre il ils je la le les leur
ma mes mon ne nous on ou par pas pour puis quand que quel quelle quels quelles qui sa se ses son sur
ta tes ton tu un une vais vos votre vous y avez acceptez faire faut quoi
""".split())


def mots(texte):
    """'Délai de retour' -> {'dela', 'reto'} : minuscules, sans accents, sans mots vides,
    et chaque mot coupé à 4 lettres pour que « livré » et « livraison » se ressemblent."""
    t = unicodedata.normalize("NFKD", texte.lower()).encode("ascii", "ignore").decode()
    return {m[:4] for m in re.findall(r"[a-z0-9]+", t) if m not in MOTS_VIDES and len(m) > 1}


def score(question, document):
    """Nombre de mots de la question trouvés dans le document (un mot du titre compte double)."""
    q = mots(question)
    return len(q & mots(document["texte"])) + 2 * len(q & mots(document["titre"]))


def rechercher(question, k=None):
    """Renvoie les k documents les plus proches, du meilleur au moins bon, avec leur score."""
    k = k or config.RAG_K
    documents = list(get_db().documents.find({}, {"_id": 0}))
    for d in documents:
        d["score"] = score(question, d)
    documents.sort(key=lambda d: d["score"], reverse=True)
    return documents[:k]


def repondre(question):
    documents = rechercher(question)
    if not documents or documents[0]["score"] < config.RAG_SEUIL:
        return {"trouve": False, "reponse": "Je ne sais pas.", "sources": []}
    resultat = repondre_rag(question, documents)
    # on ne garde que des sources qui existent vraiment parmi les documents fournis
    connues = {d["source"] for d in documents}
    resultat["sources"] = [s for s in resultat.get("sources", []) if s in connues]
    if not resultat.get("trouve"):
        resultat["sources"] = []
    return {"trouve": bool(resultat.get("trouve")), "reponse": str(resultat.get("reponse", "")),
            "sources": resultat["sources"]}