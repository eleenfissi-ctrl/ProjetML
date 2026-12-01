# Fiche projet — Analyse d'avis clients

**Étudiante :** Hadhemi Nfissi · **Module :** Machine learning appliqué, L3 DSI

> Comment remplir les `___` : mets `MODE=reel` dans `.env`, lance `python mesurer.py`, puis
> `python mesurer.py --comparer openai/gpt-oss-20b qwen/qwen3.8-27b`, et recopie les chiffres de
> `resultats/mesures.txt` et `resultats/comparaison.txt`.

## Thème
Le programme lit un avis client et donne son sentiment (positif, neutre ou négatif) et son aspect principal
(prix, qualité, livraison, service). Elle décide ensuite d'**accepter** l'analyse, de l'envoyer en
**revue humaine** si le modèle n'est pas assez sûr, ou de la **refuser** si le texte n'est pas un avis.

Deux règles métier passent avant le modèle :
- **R1** : si l'avis parle d'un danger (fumée, brûlure), il est forcément négatif et urgent ;
- **R2** : si les étoiles contredisent le texte, l'avis part en revue humaine.

Le modèle est appelé sur Groq (`openai/gpt-oss-20b`). Toutes les données (commandes, documents,
jeux de test, analyses, tickets) sont dans MongoDB. Un agent à 3 outils (`max_tours = 5`, ticket
bloqué sans autorisation) et un RAG sur les politiques de la boutique complètent le projet.

## Mesures (26 avis annotés : 13 faciles, 9 difficiles, 4 à refuser)
| Mesure | Résultat |
|---|---|
| Exemples corrects | ___ / 26 |
| Bon sentiment sur les vrais avis | ___ / 22 |
| Cas difficiles réussis | ___ / 9 |
| Refus corrects | ___ / 4 |
| Erreurs automatiques (analyse fausse acceptée) | ___ |
| Agent : scénarios réussis / actions non demandées | ___ / 8   /   0 |
| RAG : Recall@3 / bonnes sources / « je ne sais pas » corrects | ___ / 10   /   ___ / 10   /   ___ / 2 |
| Latence (min / médiane / max sur 20 appels) | ___ / ___ / ___ ms |

## Comparaison : une seule variable change, le modèle
| | gpt-oss-20b | Qwen |
|---|---|---|
| Exemples corrects | ___ / 26 | ___ / 26 |
| Erreurs automatiques | ___ | ___ |
| Latence médiane | ___ ms | ___ ms |

**Écart : ___ exemple(s).** Les exemples où les modèles diffèrent sont surtout : ___ (ironie, négation...).

## Seuil retenu : ___
Recopie le tableau de la section 2 de `resultats/mesures.txt`, puis explique ton choix ainsi :
« Avec le seuil ___, il y a ___ erreurs automatiques et ___ avis envoyés en revue. En montant à ___,
les erreurs ne baissent plus, mais il faut relire ___ avis de plus. J'ai donc choisi ___. Une analyse
fausse acceptée sans vérification coûte plus cher qu'un avis relu par un humain. »

## Diagnostic des échecs
Pour chaque erreur, recopie l'étape indiquée dans la section 3 (MODÈLE, RÈGLE ou SEUIL) et résume, par exemple :
« ___ erreurs viennent du modèle (surtout l'ironie), ___ de la règle, ___ du seuil. »
