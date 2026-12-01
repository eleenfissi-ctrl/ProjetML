# Règles métier : le modèle PROPOSE, ces règles DÉCIDENT dans certains cas.
from app import config

# Règle 1 (sécurité) : si l'avis parle d'un danger, il est forcément négatif et urgent.
MOTS_DANGER = ["fumée", "brûlé", "brûlure", "dangereux", "électrocuté", "blessé", "feu"]


def appliquer_regles_et_decider(texte, note_client, sortie, seuil=None):
    """sortie = réponse du modèle déjà validée (SortieModele).
    Renvoie un dictionnaire avec la décision finale."""
    if seuil is None:
        seuil = config.SEUIL_CONFIANCE
    sentiment = sortie.sentiment.value
    confiance = sortie.confiance
    escalade = False
    regle = None

    # Refus : ce n'est pas un avis
    if not sortie.est_un_avis:
        return {"decision": "refuse", "sentiment": None, "confiance": confiance, "escalade": False,
                "regle": None, "raison": "Ce texte n'est pas un avis client."}

    # Règle 1 : danger -> négatif + escalade, quoi que dise le modèle
    if any(mot in texte.lower() for mot in MOTS_DANGER):
        if sentiment != "negatif":
            regle = f"R1 sécurité : sentiment {sentiment} remplacé par negatif"
        else:
            regle = "R1 sécurité : danger signalé"
        sentiment = "negatif"
        confiance = 1.0
        escalade = True

    # Règle 2 : les étoiles du client contredisent le texte -> revue humaine
    elif note_client is not None and (
        (note_client <= 2 and sentiment == "positif") or (note_client >= 4 and sentiment == "negatif")
    ):
        regle = f"R2 contradiction : {note_client} étoile(s) mais sentiment {sentiment}"
        return {"decision": "revue_humaine", "sentiment": sentiment, "confiance": confiance, "escalade": False,
                "regle": regle, "raison": "Les étoiles et le texte ne disent pas la même chose."}

    # Seuil : pas assez sûr -> revue humaine
    if confiance < seuil:
        return {"decision": "revue_humaine", "sentiment": sentiment, "confiance": confiance, "escalade": escalade,
                "regle": regle, "raison": f"Confiance {confiance} inférieure au seuil {seuil}."}

    return {"decision": "accepte", "sentiment": sentiment, "confiance": confiance, "escalade": escalade,
            "regle": regle, "raison": "Analyse acceptée."}
