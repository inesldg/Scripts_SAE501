import os
import pickle
import numpy as np
import pandas as pd
from flask import Flask, request, jsonify

app = Flask(__name__)

#Chemin absolu vers reco.pkl pour éviter les erreurs de fichier non trouvé
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHEMIN_PKL = os.path.join(BASE_DIR, "reco.pkl")

#Chargé une seule fois, au démarrage du serveur
with open(CHEMIN_PKL, "rb") as f:
    reco = pickle.load(f)

produits = reco["produits"]
similarite = reco["sim_contenu"]
coAchat = reco["cooccurrence"]
ids = reco["ids"]

#Classe de recommandation hybride
class RecommandeurHybrideSimple:
    def __init__(self, coAchat_train, similarite, ids):
        self.coAchat_train = coAchat_train
        self.similarite = similarite
        self.ids = ids

    def _normaliser(self, scores):
        max_val = scores.max()
        min_val = scores.min()
        if max_val > min_val:
            return (scores - min_val) / (max_val - min_val)
        return scores

    def obtenir_scores(self, produits_deja_achetes):
        indices_achetes = [self.ids.index(pid) for pid in produits_deja_achetes if pid in self.ids]
        if not indices_achetes:
            return np.zeros(len(self.ids))

        scores_co = self.coAchat_train[indices_achetes].sum(axis=0)
        scores_co_norm = self._normaliser(scores_co)

        scores_cont = self.similarite[indices_achetes].mean(axis=0)
        scores_cont_norm = self._normaliser(scores_cont)

        scores_hybrides = scores_co_norm + scores_cont_norm

        for idx in indices_achetes:
            scores_hybrides[idx] = -1

        return scores_hybrides

    def recommander(self, produits_deja_achetes, n=5):
        scores = self.obtenir_scores(produits_deja_achetes)
        top_indices = np.argsort(scores)[::-1][:n]
        return [self.ids[idx] for idx in top_indices if scores[idx] >= 0]

#Instanciation globale de l'hybride
hybride = RecommandeurHybrideSimple(coAchat, similarite, ids)

#Fonctions de reco de l'API
def formater_reco(p_id, score=None):
    row = produits[produits["produit_id"] == p_id].iloc[0]
    item = {
        "produit_id": int(row["produit_id"]),
        "nom": row["nom"],
        "type_magie": "" if pd.isna(row["type_magie"]) else str(row["type_magie"]),
        "puissance": row["puissance"],
        "prix": float(row["prix"])
    }
    if score is not None:
        item["score"] = float(round(score, 2))
    return item

URL_AUTORISEES = {
  "https://ip87-106-3-165.pbiaas.com", 
  "https://ip87-106-123-60.pbiaas.com", 
  "http://87.106.123.60",               
  "https://87.106.123.60",
}

#Routes API JSON pour l'intégration au site

#Page produit : obtenir les produits similaires par contenu
@app.route("/api/produits/<int:produit_id>/similaires")
def api_produits_similaires(produit_id):
    n = request.args.get("n", default=5, type=int)
    if produit_id not in ids:
        return jsonify({"erreur": "Produit inconnu", "recommandations": []})
    
    i = ids.index(produit_id)
    scores = similarite[i].copy()
    scores[i] = -1
    top_indices = np.argsort(scores)[::-1][:n]
    
    recos = [formater_reco(ids[idx], scores[idx]) for idx in top_indices]
    return jsonify({"recommandations": recos})

#Accueil / panier : obtenir les recommandations personnalisées hybrides
@app.route("/api/clients/<int:client_id>/recommandations")
def api_client_recommandations(client_id):
    n = request.args.get("n", default=5, type=int)
    
    #Récupérer les produits déjà achetés ou présents dans le panier via l'URL
    deja_achetes_str = request.args.get("deja_achetes", "")
    
    try:
        produits_deja_achetes = [int(x) for x in deja_achetes_str.split(",") if x.strip()]
    except ValueError:
        produits_deja_achetes = []

    recommandations_ids = hybride.recommander(produits_deja_achetes, n=n)
    recos = [formater_reco(p_id) for p_id in recommandations_ids]
    
    return jsonify({"recommandations": recos})

#Gestion globale du CORS sur toutes les routes
@app.after_request
def ajouter_cors(reponse):
    url = request.headers.get("Origin")
    if url in URL_AUTORISEES:
        reponse.headers["Access-Control-Allow-Origin"] = url
    return reponse

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
