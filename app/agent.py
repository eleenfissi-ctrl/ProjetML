# L'agent du service client : 3 outils décrits en JSON Schema et une boucle limitée à MAX_TOURS.
#
# Sécurité : l'outil creer_ticket est une ACTION (il écrit dans la base). Il n'est exécuté que si
# l'utilisateur l'a autorisé (autoriser_actions=True). Sinon l'appel est « bloqué » et le modèle
# en est informé.
import json
from datetime import datetime

from app import config
from app.db import get_db
from app.modele import CONSIGNE_AGENT, discuter

# ---------------------------------------------------------------------
# Les 3 outils, décrits en JSON Schema (format attendu par Groq)
# ---------------------------------------------------------------------
OUTILS = [
    {
        "type": "function",
        "function": {
            "name": "chercher_commande",
            "description": "Donne le statut, le produit et la date de livraison prévue d'une commande.",
            "parameters": {
                "type": "object",
                "properties": {"numero": {"type": "string", "description": "Numéro de commande, ex. CMD-1001"}},
                "required": ["numero"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "statistiques_produit",
            "description": "Résume les anciens avis d'un produit : nombre d'avis, note moyenne, sentiments.",
            "parameters": {
                "type": "object",
                "properties": {"produit_id": {"type": "string", "description": "Identifiant du produit, ex. P001"}},
                "required": ["produit_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "creer_ticket",
            "description": "Ouvre un ticket au service après-vente. À utiliser SEULEMENT si le client le demande.",
            "parameters": {
                "type": "object",
                "properties": {
                    "numero": {"type": "string", "description": "Numéro de commande concernée"},
                    "motif": {"type": "string", "description": "Raison du ticket, en une phrase"},
                },
                "required": ["numero", "motif"],
            },
        },
    },
]

ACTIONS = {"creer_ticket"}   # outils qui modifient quelque chose : autorisation obligatoire


# ---------------------------------------------------------------------
# Code des outils (ils lisent et écrivent dans MongoDB)
# ---------------------------------------------------------------------
def chercher_commande(numero=""):
    commande = get_db().commandes.find_one({"numero": numero.strip().upper()}, {"_id": 0})
    if commande is None:
        return {"erreur": f"Commande {numero} introuvable"}
    return commande


def statistiques_produit(produit_id=""):
    avis = list(get_db().avis_produits.find({"produit_id": produit_id.strip().upper()}, {"_id": 0}))
    if not avis:
        return {"erreur": f"Aucun avis pour le produit {produit_id}"}
    sentiments = {s: sum(a["sentiment"] == s for a in avis) for s in ("positif", "neutre", "negatif")}
    return {"produit_id": produit_id.upper(), "nombre_avis": len(avis),
            "note_moyenne": round(sum(a["note"] for a in avis) / len(avis), 2), **sentiments}


def creer_ticket(numero="", motif=""):
    ticket = {"numero": numero, "motif": motif[:200], "statut": "ouvert",
              "date": datetime.now().isoformat(timespec="seconds")}
    get_db().tickets.insert_one(dict(ticket))
    return {"ticket": "créé", **ticket}


FONCTIONS = {"chercher_commande": chercher_commande, "statistiques_produit": statistiques_produit,
             "creer_ticket": creer_ticket}


def executer_outil(nom, arguments, autoriser_actions):
    """Exécute un outil demandé par le modèle, ou le bloque. Renvoie (statut, résultat)."""
    if nom not in FONCTIONS:
        return "bloque", {"erreur": f"Outil inconnu : {nom}"}
    if nom in ACTIONS and not autoriser_actions:
        return "bloque", {"erreur": "Action non autorisée : le client doit confirmer avant la création d'un ticket"}
    try:
        return "execute", FONCTIONS[nom](**arguments)
    except TypeError:
        return "bloque", {"erreur": f"Arguments invalides pour {nom}"}


# ---------------------------------------------------------------------
# La boucle de l'agent
# ---------------------------------------------------------------------
def executer_agent(requete):
    """requete = RequeteAgent validée. Renvoie un dictionnaire conforme à ReponseAgent."""
    messages = [{"role": "system", "content": CONSIGNE_AGENT},
                {"role": "user", "content": requete.message}]
    outils_appeles = []

    for tour in range(1, config.MAX_TOURS + 1):
        reponse = discuter(messages, OUTILS)

        # Pas d'outil demandé : c'est la réponse finale
        if not reponse["appels"]:
            return {"reponse": reponse["contenu"] or "", "outils_appeles": outils_appeles,
                    "tours": tour, "arret": "termine"}

        # Le modèle demande un ou plusieurs outils
        messages.append({"role": "assistant", "content": reponse["contenu"] or "", "tool_calls": [
            {"id": a["id"], "type": "function",
             "function": {"name": a["nom"], "arguments": json.dumps(a["arguments"], ensure_ascii=False)}}
            for a in reponse["appels"]]})
        for appel in reponse["appels"]:
            statut, resultat = executer_outil(appel["nom"], appel["arguments"], requete.autoriser_actions)
            outils_appeles.append({"outil": appel["nom"], "arguments": appel["arguments"],
                                   "statut": statut, "resultat": resultat})
            messages.append({"role": "tool", "tool_call_id": appel["id"],
                             "content": json.dumps(resultat, ensure_ascii=False)})

    # Sécurité : on s'arrête après MAX_TOURS, même si le modèle voulait continuer
    return {"reponse": "Arrêt : nombre maximal de tours atteint.", "outils_appeles": outils_appeles,
            "tours": config.MAX_TOURS, "arret": "max_tours_atteint"}