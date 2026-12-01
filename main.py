# Essayer le projet en ligne de commande :
#
#   python3 main.py sante
#   python3 main.py avis "Très bon produit, livraison rapide." --etoiles 5
#   python3 main.py agent "Où en est ma commande CMD-1001 ?"
#   python3 main.py agent "Ma commande CMD-1003 est cassée, ouvrez un ticket" --autoriser
#   python3 main.py question "Puis-je payer en plusieurs fois ?"
import argparse
import json

from app import service

parser = argparse.ArgumentParser(description="Analyse d'avis clients")
commandes = parser.add_subparsers(dest="commande", required=True)

commandes.add_parser("sante", help="vérifier que MongoDB répond")

p = commandes.add_parser("avis", help="analyser un avis")
p.add_argument("texte")
p.add_argument("--etoiles", type=int, default=None)

p = commandes.add_parser("agent", help="poser une question à l'agent")
p.add_argument("message")
p.add_argument("--autoriser", action="store_true", help="autoriser la création d'un ticket")

p = commandes.add_parser("question", help="poser une question sur les politiques (RAG)")
p.add_argument("texte")

args = parser.parse_args()

if args.commande == "sante":
    resultat = service.sante()
elif args.commande == "avis":
    resultat = service.analyser_avis(args.texte, args.etoiles)
elif args.commande == "agent":
    resultat = service.agent(args.message, args.autoriser)
else:
    resultat = service.question(args.texte)

print(json.dumps(resultat, indent=2, ensure_ascii=False))
