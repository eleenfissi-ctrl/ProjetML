# Connexion à MongoDB.
# L'API ne lit AUCUN fichier : toutes les données viennent de la base (remplie par importer.py).
from pymongo import MongoClient

from app import config

_db = None


class BaseIndisponible(Exception):
    pass


def get_db():
    """Renvoie la base MongoDB (la connexion est créée une seule fois)."""
    global _db
    if _db is None:
        if config.MONGO_URI.startswith("mongomock://"):
            # Base en mémoire, utilisée seulement pour les tests automatiques (pas besoin de serveur)
            import mongomock

            _db = mongomock.MongoClient()[config.MONGO_DB]
            from importer import importer_tout

            importer_tout(_db)
        else:
            client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=3000)
            _db = client[config.MONGO_DB]
    return _db


def verifier_connexion():
    """Lève BaseIndisponible si MongoDB ne répond pas (erreur gérée par l'API -> 503)."""
    try:
        get_db().command("ping")
    except Exception as e:
        raise BaseIndisponible(f"MongoDB injoignable ({config.MONGO_URI}) : {e.__class__.__name__}")
