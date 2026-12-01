# Configuration du projet : tout est lu dans le fichier .env (la clé n'est jamais écrite dans le code).
import os

from dotenv import load_dotenv

load_dotenv()

# "simule" = pas d'appel à Groq (gratuit, pour tester) ; "reel" = appel du vrai modèle sur Groq
MODE = os.getenv("MODE", "simule")

# Groq
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
MODELE = os.getenv("MODELE", "openai/gpt-oss-20b")

# MongoDB
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "avis_clients")

# Seuils
SEUIL_CONFIANCE = float(os.getenv("SEUIL_CONFIANCE", "0.7"))  # sous ce seuil -> revue humaine
MAX_TOURS = int(os.getenv("MAX_TOURS", "5"))                  # limite de la boucle de l'agent
RAG_K = int(os.getenv("RAG_K", "3"))                          # nombre de documents récupérés
RAG_SEUIL = int(os.getenv("RAG_SEUIL", "2"))                  # score minimal pour oser répondre
