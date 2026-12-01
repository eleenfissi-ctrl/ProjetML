# Analyse d'avis clients

Un petit programme Python qui lit un **avis client** (par exemple « Très bon produit, livraison rapide ») et répond :
- le **sentiment** : positif, neutre ou négatif ;
- l'**aspect** : prix, qualité, livraison, service ou autre ;
- la **décision** : `accepte` (on fait confiance au modèle), `revue_humaine` (pas assez sûr, un humain vérifie)
  ou `refuse` (ce n'est pas un avis).

Elle contient aussi un **agent** (assistant du service client avec 3 outils) et un **RAG**
(il répond aux questions des clients à partir des politiques de la boutique, en citant la source).

Le modèle est appelé sur **Groq** (`openai/gpt-oss-20b` ou Qwen). Toutes les données sont dans **MongoDB**.
Tout se teste **depuis le terminal Ubuntu**, sans lancer de serveur.

---

## Comment ça marche

```
fichiers du dossier donnees/  --(python3 importer.py)-->  MongoDB  <--  le programme lit et écrit ici

Avis --> 1. le modèle analyse (Groq ou simulé)
     --> 2. Pydantic vérifie la réponse (valeurs permises, bornes)
     --> 3. les règles métier peuvent changer la décision
     --> 4. le seuil de confiance décide : accepte / revue_humaine / refuse
     --> 5. l'analyse est enregistrée dans MongoDB
```

Le cœur du projet est `app/service.py` : 4 fonctions (`sante`, `analyser_avis`, `agent`, `question`)
qui renvoient un dictionnaire. `main.py` (ligne de commande), `mesurer.py` et les tests appellent ces fonctions.
Aucun serveur n'est nécessaire : tout se lance avec `python3`.

---

## Installation (une seule fois)

Le projet est dans Ubuntu (WSL) et MongoDB est installé sur Windows.

### 1. Côté Windows : autoriser Ubuntu à joindre MongoDB
Dans un **cmd administrateur** :
```cmd
notepad "C:\Program Files\MongoDB\Server\5.0\bin\mongod.cfg"
```
Dans le fichier, remplace `bindIp: 127.0.0.1` par `bindIp: 0.0.0.0`, enregistre, puis :
```cmd
net stop MongoDB
net start MongoDB
netsh advfirewall firewall add rule name="MongoDB depuis WSL" dir=in action=allow protocol=TCP localport=27017 remoteip=172.16.0.0/12
```

### 2. Côté Ubuntu : installer le projet
```bash
cd ~/analyse-avis-clients
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 3. Mettre l'adresse de Windows dans `.env`
```bash
sed -i "s#^MONGO_URI=.*#MONGO_URI=mongodb://$(ip route show default | awk '{print $3}'):27017#" .env
grep MONGO .env
```
> À refaire si l'erreur `Connection refused` apparaît après un redémarrage du PC (l'adresse peut changer).

### 4. Importer les données dans MongoDB
```bash
python3 importer.py
```
Résultat attendu : 6 lignes « documents importés » (commandes, avis_produits, documents,
test_avis, test_questions, test_agent).

---

## Tester le projet (dans Ubuntu)

À chaque nouvelle fenêtre Ubuntu :
```bash
cd ~/analyse-avis-clients
source .venv/bin/activate
```

### Essayer un cas précis (ligne de commande)
```bash
python3 main.py sante
python3 main.py avis "Très bon produit, livraison rapide." --etoiles 5
python3 main.py avis "Super, encore cassé à la livraison, merci beaucoup !" --etoiles 1
python3 main.py agent "Où en est ma commande CMD-1001 ?"
python3 main.py agent "Ma commande CMD-1003 est cassée, ouvrez un ticket" --autoriser
python3 main.py question "Puis-je payer en plusieurs fois ?"
```

### Les tests automatiques
```bash
python3 -m pytest -v
```
Résultat attendu : `10 passed`. Ils utilisent une base en mémoire : ils ne modifient pas tes données MongoDB.

Tester une seule partie du projet (le mot après `-k` choisit les tests) :

| Partie | Commande | Ce que le test vérifie |
|---|---|---|
| Analyse d'un avis | `python3 -m pytest -v -k avis_positif` | un bon avis est accepté et positif |
| Contrat Pydantic | `python3 -m pytest -v -k invalide` | texte vide ou 9 étoiles → « Entrée invalide » |
| Règles métier | `python3 -m pytest -v -k regle` | R1 danger → négatif ; R2 étoiles contradictoires → revue |
| « Je ne sais pas » | `python3 -m pytest -v -k refus` | un texte hors sujet est refusé |
| MongoDB | `python3 -m pytest -v -k mongodb` | chaque analyse est enregistrée |
| Agent | `python3 -m pytest -v -k agent` | ticket bloqué sans autorisation ; arrêt à `max_tours` |
| RAG | `python3 -m pytest -v -k rag` | réponse avec source ; « je ne sais pas » |

### Les mesures
```bash
python3 mesurer.py
cat resultats/mesures.txt
```
Le script lit les jeux de test **dans MongoDB** et affiche :
1. le résultat de chaque avis et les métriques (exemples corrects, refus corrects, erreurs automatiques) ;
2. un tableau pour **choisir le seuil** ;
3. le **diagnostic des échecs** : quelle étape s'est trompée (modèle, règle ou seuil) ;
4. les résultats de l'**agent** (bons outils, aucune action non demandée) ;
5. le **RAG** : Recall@1, Recall@3, réponses avec la bonne source ;
6. la **latence** : minimum, médiane et maximum sur 20 appels.

### Vérifier la base (cmd Windows)
```
mongosh
use avis_clients
show collections
db.analyses.find().sort({ _id: -1 }).limit(3)
db.tickets.find()
```

---

## Passer au vrai modèle (Groq)

```bash
nano .env
```
Modifie :
```
MODE=reel
GROQ_API_KEY=gsk_...          (créée sur console.groq.com/keys)
MODELE=openai/gpt-oss-20b
```
Vérifie avec `grep -E "^MODE|^MODELE" .env` (tu dois voir `MODE=reel`).
Enregistre (Ctrl+O, Entrée) et quitte (Ctrl+X). Puis :
```bash
python3 mesurer.py
python3 mesurer.py --comparer openai/gpt-oss-20b qwen/qwen3.8-27b
```
La dernière commande compare les deux modèles en ne changeant **qu'une seule chose** : le modèle.
Résultat dans `resultats/comparaison.txt`. En mode réel, le script fait de petites pauses pour
respecter la limite gratuite de Groq (30 requêtes par minute) : il met quelques minutes.

Pour Qwen, copie le nom exact affiché dans la console Groq. Le code règle automatiquement ce que
chaque modèle demande chez Groq (fichier `app/modele.py`, fonction `options_du_modele`).

---

## Les fichiers

| Fichier | Rôle |
|---|---|
| `donnees/*.csv`, `donnees/politiques.md` | données sources, **importées** dans MongoDB par `importer.py` (le programme ne les lit jamais) |
| `importer.py` | remplit MongoDB |
| `mesurer.py` | le script de mesure |
| `app/config.py` | lit le fichier `.env` |
| `app/db.py` | connexion à MongoDB |
| `app/schemas.py` | le contrat Pydantic (ce qui entre et ce qui sort) |
| `app/modele.py` | appel du modèle : simulé ou Groq |
| `app/regles.py` | règles métier + seuil de décision |
| `app/agent.py` | les 3 outils et la boucle de l'agent |
| `app/rag.py` | recherche dans les documents + réponse avec source |
| `app/service.py` | les 4 fonctions du projet et les erreurs gérées |
| `main.py` | essayer le projet en ligne de commande |
| `tests/test_projet.py` | les tests automatiques |

## Collections MongoDB

| Collection | Contenu | Remplie par |
|---|---|---|
| `commandes` | commandes des clients | `importer.py` |
| `avis_produits` | anciens avis (pour les statistiques) | `importer.py` |
| `documents` | politiques de la boutique (pour le RAG) | `importer.py` |
| `test_avis`, `test_questions`, `test_agent` | jeux de test annotés | `importer.py` |
| `analyses` | chaque avis analysé | `service.analyser_avis()` |
| `tickets` | tickets créés par l'agent | `service.agent()` |

---

## Correspondance avec le guide du projet

| Point du guide | Dans le projet | Comment le montrer |
|---|---|---|
| 1. Appel du modèle derrière ses propres fonctions, contrat Pydantic, mode simulé et réel, clé dans `.env` | `app/service.py`, `app/schemas.py`, `app/modele.py`, `.env` | `python3 -m pytest -v -k avis_positif`, puis `python3 mesurer.py` en `MODE=reel` |
| 2. Valeurs permises, bornes, règle métier | énumérations et bornes dans `app/schemas.py` ; règles R1 et R2 dans `app/regles.py` | `python3 -m pytest -v -k "invalide or regle"` |
| 3. Dire « je ne sais pas » | seuil → `revue_humaine`, refus des textes hors sujet | `python3 -m pytest -v -k refus` + section 2 de `mesurer.py` |
| 4. Agent : 3 outils en JSON Schema, `max_tours`, aucune action non demandée | `app/agent.py` | `python3 -m pytest -v -k agent` + section 4 de `mesurer.py` |
| 5. Jeu de test (≥ 20, cas difficiles et à refuser) + métrique par script | collection `test_avis` (26 avis : 13 faciles, 9 difficiles, 4 à refuser) | `python3 mesurer.py` |
| 6. Comparer en changeant une seule variable | le modèle | `python3 mesurer.py --comparer ...` |
| Bonus RAG | `app/rag.py`, collection `documents` | `python3 -m pytest -v -k rag` + section 5 de `mesurer.py` |
| Bonus diagnostic des échecs | `mesurer.py` | section 3 de `mesurer.py` |
| Bonus latence | `mesurer.py` | section 6 de `mesurer.py` |

## Erreurs gérées (à montrer à la soutenance)

Au lieu de planter, chaque fonction renvoie un dictionnaire avec une clé `erreur` et un `type`.

| Situation | Comment la provoquer | Réponse |
|---|---|---|
| entrée invalide | `python3 main.py avis "" --etoiles 9` | `"type": "entree_invalide"` avec le champ en faute |
| réponse du modèle qui ne respecte pas le contrat | — | `"type": "modele"` (après 2 essais) |
| clé Groq absente | `MODE=reel` avec `GROQ_API_KEY` vide, puis `python3 main.py avis "Bon produit"` | `"type": "modele"`, message clair |
| trop de requêtes chez Groq | — | nouvelle tentative automatique, puis `"type": "modele"` |
| MongoDB arrêté | `net stop MongoDB` (cmd Windows administrateur), puis `python3 main.py sante` | `"type": "base"`, « Base de données indisponible » (relancer avec `net start MongoDB`) |
