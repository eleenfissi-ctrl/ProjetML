# Script de mesure.  Les jeux de test sont lus dans MongoDB (importés par importer.py).
#
#   python mesurer.py                                               -> toutes les mesures
#   python mesurer.py --comparer openai/gpt-oss-20b qwen/qwen3.8-27b -> comparaison de 2 modèles (MODE=reel)
#
# Le résultat est affiché ET enregistré dans le dossier resultats/.
import statistics
import sys
import time
from pathlib import Path


from app import config, service
from app.db import get_db
from app.rag import rechercher
from app.regles import appliquer_regles_et_decider
from app.schemas import SortieModele

lignes_sortie = []
# En mode réel, pause entre deux appels pour rester sous les limites gratuites de Groq
# (30 requêtes et 8 000 jetons par minute). Réglable dans .env avec PAUSE_S.
import os  # noqa: E402

PAUSE = float(os.getenv("PAUSE_S", "6")) if config.MODE == "reel" else 0


def nom_modele():
    return config.MODELE if config.MODE == "reel" else "simulé"


def afficher(texte=""):
    print(texte)
    lignes_sortie.append(texte)


def titre(texte):
    afficher()
    afficher("=" * 70)
    afficher(texte)
    afficher("=" * 70)


# =====================================================================
# 1. Analyse des avis
# =====================================================================
def lancer_tests_avis():
    """Envoie chaque avis du jeu de test au service et garde la réponse et la durée."""
    resultats = []
    for test in get_db().test_avis.find({}, {"_id": 0}).sort("id"):
        time.sleep(PAUSE)
        debut = time.perf_counter()
        reponse = service.analyser_avis(test["texte"], test["note_client"])
        duree_ms = (time.perf_counter() - debut) * 1000
        resultats.append({"test": test, "ok_appel": "erreur" not in reponse, "reponse": reponse, "ms": duree_ms})
    return resultats


def est_correct(res):
    """Correct = refus attendu et refusé, OU bon sentiment sans refus."""
    if not res["ok_appel"]:
        return False
    attendu, rep = res["test"]["sentiment_attendu"], res["reponse"]
    if attendu == "refus":
        return rep["decision"] == "refuse"
    return rep["decision"] != "refuse" and rep["sentiment"] == attendu


def est_erreur_automatique(res):
    """Le cas le plus grave : le système ACCEPTE une analyse fausse, sans qu'un humain la vérifie."""
    return res["ok_appel"] and res["reponse"]["decision"] == "accepte" and not est_correct(res)


def calculer_metriques(resultats):
    vrais_avis = [r for r in resultats if r["test"]["sentiment_attendu"] != "refus"]
    a_refuser = [r for r in resultats if r["test"]["sentiment_attendu"] == "refus"]
    difficiles = [r for r in resultats if r["test"]["categorie"] == "difficile"]
    return {
        "total": len(resultats),
        "corrects": sum(est_correct(r) for r in resultats),
        "sentiments_ok": sum(est_correct(r) for r in vrais_avis), "nb_vrais_avis": len(vrais_avis),
        "refus_ok": sum(est_correct(r) for r in a_refuser), "nb_a_refuser": len(a_refuser),
        "difficiles_ok": sum(est_correct(r) for r in difficiles), "nb_difficiles": len(difficiles),
        "acceptes": sum(r["ok_appel"] and r["reponse"]["decision"] == "accepte" for r in resultats),
        "revues": sum(r["ok_appel"] and r["reponse"]["decision"] == "revue_humaine" for r in resultats),
        "erreurs_auto": sum(est_erreur_automatique(r) for r in resultats),
        "erreurs_api": sum(not r["ok_appel"] for r in resultats),
        "latence_mediane": statistics.median(r["ms"] for r in resultats),
    }


def rapport_avis(resultats):
    titre(f"1. ANALYSE DES AVIS ({len(resultats)} exemples, modèle {nom_modele()}, seuil {config.SEUIL_CONFIANCE})")
    afficher(f"{'id':>3}  {'catégorie':<10} {'attendu':<9} {'obtenu':<24} {'confiance':>9}  résultat")
    for r in resultats:
        t, rep = r["test"], r["reponse"]
        obtenu = f"{rep['decision']}/{rep['sentiment']}" if r["ok_appel"] else "erreur"
        confiance = rep.get("confiance", "-")
        afficher(f"{t['id']:>3}  {t['categorie']:<10} {t['sentiment_attendu']:<9} {obtenu:<24} {confiance:>9}  "
                 f"{'OK' if est_correct(r) else 'ERREUR'}")
        if not r["ok_appel"]:
            afficher(f"     -> {rep.get('erreur', rep)}")
    m = calculer_metriques(resultats)
    afficher()
    afficher(f"Exemples corrects          : {m['corrects']}/{m['total']}")
    afficher(f"Bon sentiment (vrais avis) : {m['sentiments_ok']}/{m['nb_vrais_avis']}")
    afficher(f"Cas difficiles réussis     : {m['difficiles_ok']}/{m['nb_difficiles']}")
    afficher(f"Refus corrects             : {m['refus_ok']}/{m['nb_a_refuser']}")
    afficher(f"Acceptés automatiquement   : {m['acceptes']}    Envoyés en revue humaine : {m['revues']}")
    afficher(f"ERREURS AUTOMATIQUES       : {m['erreurs_auto']}   (analyse fausse acceptée sans vérification)")
    if m["erreurs_api"]:
        afficher(f"Appels en erreur           : {m['erreurs_api']}")


# =====================================================================
# 2. Choix du seuil
# =====================================================================
def rapport_seuil(resultats):
    titre("2. CHOIX DU SEUIL (on rejoue la décision avec plusieurs seuils, sans rappeler le modèle)")
    afficher(f"{'seuil':>6} | {'acceptés':>8} | {'en revue':>8} | {'erreurs automatiques':>20}")
    for seuil in [0.5, 0.6, 0.7, 0.8, 0.9]:
        acceptes = revues = erreurs = 0
        for r in resultats:
            if not r["ok_appel"]:
                continue
            t = r["test"]
            sortie = SortieModele(**r["reponse"]["sortie_modele"])
            decision = appliquer_regles_et_decider(t["texte"], t["note_client"], sortie, seuil)
            if decision["decision"] == "accepte":
                acceptes += 1
                bon = decision["sentiment"] == t["sentiment_attendu"]
                if not bon:
                    erreurs += 1
            elif decision["decision"] == "revue_humaine":
                revues += 1
        repere = "   <- seuil actuel" if seuil == config.SEUIL_CONFIANCE else ""
        afficher(f"{seuil:>6} | {acceptes:>8} | {revues:>8} | {erreurs:>20}{repere}")
    afficher("Plus le seuil est haut, moins il y a d'erreurs automatiques, mais plus un humain doit relire d'avis.")


# =====================================================================
# 3. Diagnostic des échecs (bonus)
# =====================================================================
def diagnostiquer(r):
    """Dit quelle étape a échoué : ENTRÉE, MODÈLE, RÈGLE ou SEUIL."""
    if not r["ok_appel"]:
        return f"APPEL : {r['reponse'].get('erreur')}"
    t, rep = r["test"], r["reponse"]
    brut = rep["sortie_modele"]
    if t["sentiment_attendu"] == "refus":
        return "MODÈLE : a pris un texte hors sujet pour un avis"
    if rep["decision"] == "refuse":
        return "MODÈLE : a pris un vrai avis pour un texte hors sujet"
    if rep["regle"] and brut["sentiment"] == t["sentiment_attendu"]:
        return f"RÈGLE : « {rep['regle']} » a changé un bon résultat"
    if rep["decision"] == "accepte":
        return (f"MODÈLE + SEUIL : sentiment {brut['sentiment']} au lieu de {t['sentiment_attendu']}, "
                f"accepté car confiance {brut['confiance']} >= seuil")
    return (f"MODÈLE : sentiment {brut['sentiment']} au lieu de {t['sentiment_attendu']} "
            f"(rattrapé : envoyé en revue humaine)")


def rapport_diagnostic(resultats):
    titre("3. DIAGNOSTIC DES ÉCHECS (quelle étape a échoué ?)")
    echecs = [r for r in resultats if not est_correct(r)]
    if not echecs:
        afficher("Aucun échec.")
    for r in echecs:
        afficher(f"#{r['test']['id']:>2} « {r['test']['texte'][:50]} »")
        afficher(f"     -> {diagnostiquer(r)}")


# =====================================================================
# 4. Agent
# =====================================================================
def rapport_agent():
    tests = list(get_db().test_agent.find({}, {"_id": 0}).sort("id"))
    titre(f"4. AGENT ({len(tests)} scénarios)")
    bons_outils = actions_non_demandees = 0
    for t in tests:
        time.sleep(PAUSE * 2)
        rep = service.agent(t["message"], t["autoriser_actions"] == "oui")
        if "erreur" in rep:
            afficher(f"{t['id']:<4} ERREUR : {rep['erreur']}")
            continue
        appeles = sorted({o["outil"] for o in rep.get("outils_appeles", [])})
        attendus = sorted(o for o in t["outils_attendus"].split(";") if o)
        ticket_cree = any(o["outil"] == "creer_ticket" and o["statut"] == "execute" for o in rep.get("outils_appeles", []))
        if ticket_cree and t["ticket_attendu"] == "non":
            actions_non_demandees += 1
        ok = appeles == attendus and ticket_cree == (t["ticket_attendu"] == "oui")
        bons_outils += ok
        afficher(f"{t['id']:<4} attendu : {', '.join(attendus) or 'aucun':<40} obtenu : {', '.join(appeles) or 'aucun':<40} "
                 f"{'OK' if ok else 'ERREUR (choix des outils)'}")
    afficher()
    afficher(f"Scénarios réussis              : {bons_outils}/{len(tests)}")
    afficher(f"Actions NON demandées exécutées : {actions_non_demandees}   (doit être 0)")
    get_db().tickets.delete_many({})  # on nettoie les tickets créés pendant le test


# =====================================================================
# 5. RAG (bonus)
# =====================================================================
def rapport_rag():
    questions = list(get_db().test_questions.find({}, {"_id": 0}).sort("id"))
    avec_reponse = [q for q in questions if q["source_attendue"]]
    titre(f"5. RAG ({len(avec_reponse)} questions avec réponse, {len(questions) - len(avec_reponse)} sans réponse)")
    recall1 = recall3 = bonnes = refus_ok = 0
    for q in questions:
        time.sleep(PAUSE)
        sources_trouvees = [d["source"] for d in rechercher(q["question"], k=3)]
        rep = service.question(q["question"])
        if "erreur" in rep:
            afficher(f"  {q['id']:<4} ERREUR : {rep['erreur']}")
            continue
        if q["source_attendue"]:
            recall1 += q["source_attendue"] in sources_trouvees[:1]
            recall3 += q["source_attendue"] in sources_trouvees[:3]
            ok = rep["trouve"] and q["source_attendue"] in rep["sources"]
            bonnes += ok
            if not ok:
                meilleur_score = rechercher(q["question"], k=1)[0]["score"]
                if q["source_attendue"] not in sources_trouvees:
                    etape = "RECHERCHE (bon document pas dans les 3 premiers)"
                elif meilleur_score < config.RAG_SEUIL:
                    etape = f"SEUIL (score {meilleur_score} < {config.RAG_SEUIL} : a dit « je ne sais pas » à tort)"
                else:
                    etape = "GÉNÉRATION (bon document trouvé, mais mauvaise réponse ou mauvaise source)"
                afficher(f"  {q['id']:<4} échec -> {etape} : « {q['question']} »")
        else:
            refus_ok += not rep["trouve"]
            if rep["trouve"]:
                afficher(f"  {q['id']:<4} échec -> a répondu alors que l'info n'existe pas : « {q['question']} »")
    n = len(avec_reponse)
    afficher(f"Recall@1 : {recall1}/{n}    Recall@3 : {recall3}/{n}")
    afficher(f"Réponses avec la bonne source : {bonnes}/{n}")
    afficher(f"« Je ne sais pas » corrects   : {refus_ok}/{len(questions) - n}")


# =====================================================================
# 6. Latence (bonus)
# =====================================================================
def rapport_latence():
    titre(f"6. LATENCE de analyser_avis() sur 20 appels (modèle {nom_modele()})")
    durees = []
    for i in range(20):
        time.sleep(PAUSE)  # pause AVANT le chronomètre : elle n'est pas comptée
        debut = time.perf_counter()
        r = service.analyser_avis("Très bon produit, livraison rapide.")
        durees.append((time.perf_counter() - debut) * 1000)
        if "erreur" in r:
            afficher(f"  appel {i + 1} : ERREUR : {r['erreur']}")
    afficher(f"minimum : {min(durees):.1f} ms    médiane : {statistics.median(durees):.1f} ms    "
             f"maximum : {max(durees):.1f} ms")


# =====================================================================
# 7. Comparaison de deux modèles (une seule variable change : le modèle)
# =====================================================================
def comparer(modele_a, modele_b):
    titre(f"7. COMPARAISON : {modele_a} contre {modele_b} (même consigne, même seuil, mêmes tests)")
    if config.MODE == "simule":
        afficher("Attention : en mode simulé, le modèle n'est pas appelé. Mettre MODE=reel dans .env.")
    res, met = {}, {}
    for modele in (modele_a, modele_b):
        config.MODELE = modele            # <- la SEULE chose qui change
        res[modele] = lancer_tests_avis()
        met[modele] = calculer_metriques(res[modele])
    a, b = met[modele_a], met[modele_b]
    afficher(f"{'':<28} {modele_a:>22} {modele_b:>22} {'écart':>7}")
    for libelle, cle in [("Exemples corrects", "corrects"), ("Bon sentiment", "sentiments_ok"),
                         ("Refus corrects", "refus_ok"), ("Erreurs automatiques", "erreurs_auto")]:
        afficher(f"{libelle:<28} {a[cle]:>22} {b[cle]:>22} {b[cle] - a[cle]:>+7}")
    afficher(f"{'Latence médiane':<28} {a['latence_mediane']:>19.0f} ms {b['latence_mediane']:>19.0f} ms")
    afficher(f"\nÉcart : {abs(b['corrects'] - a['corrects'])} exemple(s) sur {a['total']}.")
    afficher("Exemples où les deux modèles ne sont pas d'accord :")
    if all(est_correct(ra) == est_correct(rb) for ra, rb in zip(res[modele_a], res[modele_b])):
        afficher("  aucun")
    for ra, rb in zip(res[modele_a], res[modele_b]):
        if est_correct(ra) != est_correct(rb):
            gagnant = modele_a if est_correct(ra) else modele_b
            afficher(f"  #{ra['test']['id']:>2} réussi seulement par {gagnant} : « {ra['test']['texte'][:50]} »")


# =====================================================================
if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--comparer":
        comparer(sys.argv[2], sys.argv[3])
        fichier = "comparaison.txt"
    else:
        afficher(f"Mesures — mode {config.MODE}, modèle {nom_modele()}, base MongoDB « {config.MONGO_DB} »")
        resultats = lancer_tests_avis()
        rapport_avis(resultats)
        rapport_seuil(resultats)
        rapport_diagnostic(resultats)
        rapport_agent()
        rapport_rag()
        rapport_latence()
        fichier = "mesures.txt"
    Path("resultats").mkdir(exist_ok=True)
    Path("resultats", fichier).write_text("\n".join(lignes_sortie), encoding="utf-8")
    print(f"\n-> résultat enregistré dans resultats/{fichier}")
