# Importe les données du dossier donnees/ dans MongoDB.
# À lancer UNE fois (ou à chaque fois qu'on modifie les fichiers sources) :  python importer.py
#
# Après l'import, l'API ne lit plus aucun fichier : tout vient de MongoDB.
import csv
import re
import unicodedata
from pathlib import Path

DOSSIER = Path(__file__).parent / "donnees"


def lire_csv(nom):
    with open(DOSSIER / nom, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


def slug(titre):
    """'Délai de retour' -> 'delai-de-retour' (sert d'identifiant de source pour le RAG)."""
    t = unicodedata.normalize("NFKD", titre.lower()).encode("ascii", "ignore").decode()
    return "-".join(re.findall(r"[a-z0-9]+", t))


def lire_politiques():
    """Découpe politiques.md : chaque titre '## ...' devient un document."""
    texte = (DOSSIER / "politiques.md").read_text(encoding="utf-8")
    documents = []
    for bloc in texte.split("\n## ")[1:]:
        titre, contenu = bloc.split("\n", 1)
        documents.append({"source": slug(titre), "titre": titre.strip(), "texte": contenu.strip()})
    return documents


def importer_tout(db):
    # 1. Commandes
    commandes = lire_csv("commandes.csv")
    for c in commandes:
        c["montant_eur"] = float(c["montant_eur"])

    # 2. Historique des avis par produit (pour les statistiques)
    avis = lire_csv("avis_produits.csv")
    for a in avis:
        a["note"] = int(a["note"])

    # 3. Jeux de test annotés
    test_avis = lire_csv("test_avis.csv")
    for t in test_avis:
        t["id"] = int(t["id"])
        t["note_client"] = int(t["note_client"]) if t["note_client"] else None

    collections = {
        "commandes": commandes,
        "avis_produits": avis,
        "documents": lire_politiques(),
        "test_avis": test_avis,
        "test_questions": lire_csv("test_questions.csv"),
        "test_agent": lire_csv("test_agent.csv"),
    }
    for nom, lignes in collections.items():
        db[nom].delete_many({})          # on vide la collection avant de la remplir
        db[nom].insert_many(lignes)
        print(f"  {nom:<15} {len(lignes):>3} documents importés")


if __name__ == "__main__":
    from app import config
    from app.db import get_db

    print(f"Import dans MongoDB : {config.MONGO_URI} / base « {config.MONGO_DB} »")
    importer_tout(get_db())
    print("Import terminé.")
