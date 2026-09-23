"""Moteur de risques contractuel (chapitre 9 — 9 dimensions pondérées).

Distinct du moteur de criticité (Phase 4, qui qualifie la demande AVANT signature) : ce moteur
évalue en continu un **Contract signé** et produit une Contract Risk Assessment horodatée à chaque
déclencheur (Création, Avenant, Incident, Renouvellement, Mise à jour DD, Évolution réglementaire,
Recalcul planifié). Il alimente le score/niveau courant du Contract et son historique.

Chaque dimension est notée sur 0-100 ; le score global est la moyenne pondérée par les poids de
Contract Risk Config (somme = 100). Explicabilité obligatoire (§9.12.10) : `detail_scoring` trace,
par dimension, le score, le poids, la contribution et les facteurs retenus.

⚠️ Le mapping des 9 dimensions ci-dessous est une v1 assumée (le brief source n'était pas
disponible) : logique codée par dimension, alimentée par les données réellement présentes
(Contract, Contract Request lié, Tiers, incidents). À affiner sans toucher au reste du moteur.
"""

import json

import frappe
from frappe.utils import cint, flt, now_datetime

from contract_te.contract_te.doctype.contract_risk_config.contract_risk_config import DIMENSIONS

# Libellés FR des dimensions (explicabilité).
_LIBELLES = {
	"juridique": "Juridique",
	"financier": "Financier",
	"operationnel": "Opérationnel",
	"cyber": "Cyber",
	"rgpd": "RGPD",
	"aml_compliance": "AML / Compliance",
	"esg": "ESG",
	"reputationnel": "Réputationnel",
	"fournisseur": "Fournisseur / Tiers",
}

# Échelles ordinales -> score 0-100 (facteur commun réutilisé par plusieurs dimensions).
_ECHELLE_IMPACT = {"Faible": 25, "Moyen": 50, "Élevé": 75, "Critique": 100}
_ECHELLE_CRITICITE_METIER = {"Non critique": 25, "Importante": 50, "Critique": 75, "Vitale": 100}
_ECHELLE_GRAVITE = {"Faible": 25, "Modérée": 50, "Élevée": 75, "Critique": 100}
_ECHELLE_CATEGORIE_CRIT = {"Faible": 25, "Modérée": 50, "Élevée": 75, "Critique": 100}
_ECHELLE_DD = {"GO": 0, "GO sous réserve": 60, "NO GO": 100}

_REGLEMENTATIONS_AML = {"AML-CFT", "KYC", "Anticorruption", "Sanctions internationales"}


def _clip(v):
	return max(0, min(100, int(round(v))))


# ----------------------------------------------------------------------
# Contexte d'évaluation (données réunies une fois)
# ----------------------------------------------------------------------
class _Contexte:
	def __init__(self, contract):
		self.contract = contract
		self.cr = frappe.get_doc("Contract Request", contract.contract_request) if contract.contract_request else None
		self.tiers = frappe.get_doc("Tiers", contract.tiers) if contract.get("tiers") else None

		cats = [r.categorie for r in (self.cr.get("categories_donnees") or [])] if self.cr else []
		self.categories_donnees = set(cats)
		self.categories_sensibles = set(frappe.get_all(
			"Contract Data Category", filters={"name": ["in", cats], "sensible": 1}, pluck="name",
		)) if cats else set()
		self.reglementations = {r.reglementation for r in (self.cr.get("reglementations") or [])} if self.cr else set()

		incidents = frappe.get_all(
			"Contract Incident", filters={"contrat": contract.name}, fields=["gravite"],
		)
		self.nb_incidents = len(incidents)
		self.gravite_max = max(
			(_ECHELLE_GRAVITE.get(i.gravite, 0) for i in incidents), default=0,
		)

	def cr_get(self, field):
		return self.cr.get(field) if self.cr else None

	def dd_get(self, field):
		"""Résultat de Due Diligence. Le contrat en est la source depuis la Phase 12 : c'est lui que
		la mission verrouille. La demande n'en garde qu'un écho, utile au moteur de règles — on ne
		s'y replie que pour les dossiers antérieurs à la bascule."""
		return self.contract.get(field) or self.cr_get(field)


# ----------------------------------------------------------------------
# Dimensions : chaque fonction renvoie (score_0_100, [facteurs])
# ----------------------------------------------------------------------
def _dim_juridique(ctx):
	facteurs = []
	# Criticité et dérogations se lisent sur le contrat : depuis la Phase 12 c'est lui qui les
	# porte, et un contrat sans demande d'origine doit être évalué comme les autres.
	criticite = ctx.contract.get("categorie_criticite")
	score = _ECHELLE_CATEGORIE_CRIT.get(criticite, 0)
	if score:
		facteurs.append(f"Criticité contractuelle : {criticite}")
	if frappe.db.exists("Contract Derogation", {"contrat": ctx.contract.name, "statut": "Active"}):
		score = max(score, 80)
		facteurs.append("Dérogation active (passage outre un signal défavorable)")
	return _clip(score), facteurs


def _dim_financier(ctx):
	facteurs = []
	montant = flt(ctx.cr_get("montant_total_engagement")) or flt(ctx.cr_get("montant_estime")) \
		or flt(ctx.contract.get("montant_engage"))
	if montant > 200_000_000:
		score = 75
	elif montant > 50_000_000:
		score = 50
	elif montant > 0:
		score = 25
	else:
		score = 0
	if montant:
		facteurs.append(f"Montant d'engagement : {montant:,.0f}")
	if ctx.cr and not ctx.cr_get("budget_disponible"):
		score += 25
		facteurs.append("Budget non confirmé")
	return _clip(score), facteurs


def _dim_operationnel(ctx):
	facteurs = []
	s_impact = _ECHELLE_IMPACT.get(ctx.cr_get("impact_operationnel"), 0)
	s_metier = _ECHELLE_CRITICITE_METIER.get(ctx.cr_get("criticite_metier"), 0)
	score = max(s_impact, s_metier)
	if s_impact:
		facteurs.append(f"Impact opérationnel : {ctx.cr_get('impact_operationnel')}")
	if s_metier:
		facteurs.append(f"Criticité métier : {ctx.cr_get('criticite_metier')}")
	return _clip(score), facteurs


def _dim_cyber(ctx):
	facteurs = []
	score = 0
	if ctx.categories_sensibles:
		score += 60
		facteurs.append("Données sensibles traitées")
	if ctx.cr_get("transferts_internationaux"):
		score += 20
		facteurs.append("Transferts internationaux")
	if ctx.cr_get("pays_hebergement"):
		uemoa = {r.pays for r in (frappe.get_cached_doc("Contract Criticality Settings").pays_uemoa or [])}
		if ctx.cr_get("pays_hebergement") not in uemoa:
			score += 20
			facteurs.append(f"Hébergement hors UEMOA : {ctx.cr_get('pays_hebergement')}")
	return _clip(score), facteurs


def _dim_rgpd(ctx):
	facteurs = []
	if ctx.categories_sensibles:
		score = 80
		facteurs.append("Catégories particulières (art. 9/10 RGPD)")
	elif "Personnelles" in ctx.categories_donnees:
		score = 50
		facteurs.append("Données personnelles")
	else:
		score = 0
	if ctx.cr_get("transferts_internationaux"):
		score += 20
		facteurs.append("Transferts internationaux de données")
	return _clip(score), facteurs


def _dim_aml_compliance(ctx):
	facteurs = []
	base = 0
	inter = ctx.reglementations & _REGLEMENTATIONS_AML
	if inter:
		base = 50
		facteurs.append("Réglementations AML/Compliance : " + ", ".join(sorted(inter)))
	s_dd = _ECHELLE_DD.get(ctx.dd_get("dd_decision"), 0)
	if s_dd:
		facteurs.append(f"Décision Due Diligence : {ctx.dd_get('dd_decision')}")
	return _clip(max(base, s_dd)), facteurs


def _dim_esg(ctx):
	if "ESG" in ctx.reglementations:
		return 60, ["Réglementation ESG applicable"]
	return 0, []


def _dim_reputationnel(ctx):
	facteurs = []
	s_dd = _ECHELLE_DD.get(ctx.dd_get("dd_decision"), 0)
	if s_dd:
		facteurs.append(f"Décision Due Diligence : {ctx.dd_get('dd_decision')}")
	if ctx.gravite_max:
		facteurs.append(f"{ctx.nb_incidents} incident(s), gravité max notée {ctx.gravite_max}/100")
	return _clip(max(s_dd, ctx.gravite_max)), facteurs


def _dim_fournisseur(ctx):
	facteurs = []
	score = 0
	if ctx.tiers and ctx.tiers.get("statut_strategique"):
		score += 50
		facteurs.append("Tiers stratégique")
	if ctx.tiers and ctx.tiers.get("statut_unique"):
		score += 50
		facteurs.append("Fournisseur unique")
	if ctx.cr_get("tiers_nouveau"):
		score = max(score, 40)
		facteurs.append("Tiers nouveau (pas d'historique)")
	return _clip(score), facteurs


_DIMENSIONS_FN = {
	"juridique": _dim_juridique,
	"financier": _dim_financier,
	"operationnel": _dim_operationnel,
	"cyber": _dim_cyber,
	"rgpd": _dim_rgpd,
	"aml_compliance": _dim_aml_compliance,
	"esg": _dim_esg,
	"reputationnel": _dim_reputationnel,
	"fournisseur": _dim_fournisseur,
}


# ----------------------------------------------------------------------
# Niveau / tendance (seuils paramétrables — Contract Risk Config)
# ----------------------------------------------------------------------
def _config():
	return frappe.get_cached_doc("Contract Risk Config")


def niveau_pour_score(score, cfg=None):
	cfg = cfg or _config()
	if score >= (cfg.seuil_critique or 80):
		return "Critique"
	if score >= (cfg.seuil_eleve or 60):
		return "Élevé"
	if score >= (cfg.seuil_modere or 40):
		return "Modéré"
	if score >= (cfg.seuil_faible or 20):
		return "Faible"
	return "Très faible"


def _tendance(contract, nouveau_score, niveau, cfg):
	precedent = contract.get("score_risque_courant")
	if precedent is None or not contract.get("derniere_evaluation_risque"):
		return "Stable", None
	delta = int(nouveau_score) - int(precedent)
	if niveau == "Critique":
		tendance = "Sous surveillance renforcée"
	elif delta >= (cfg.seuil_hausse_rapide or 15):
		tendance = "En augmentation rapide"
	elif delta < 0:
		tendance = "En diminution"
	else:
		tendance = "Stable"
	return tendance, delta


# ----------------------------------------------------------------------
# Calcul + persistance
# ----------------------------------------------------------------------
def compute(contract):
	"""Fonction pure : retourne (score_global, niveau, dimensions) sans rien écrire.

	`dimensions` : liste de dicts {dimension, libelle, score, poids, contribution, facteurs}."""
	cfg = _config()
	poids = cfg.get_weights()
	ctx = _Contexte(contract)

	dimensions = []
	total = 0.0
	for dim in DIMENSIONS:
		score_dim, facteurs = _DIMENSIONS_FN[dim](ctx)
		p = poids.get(dim, 0)
		contribution = score_dim * p / 100.0
		total += contribution
		dimensions.append({
			"dimension": dim,
			"libelle": _LIBELLES[dim],
			"score": score_dim,
			"poids": p,
			"contribution": round(contribution, 1),
			"facteurs": facteurs,
		})
	score_global = _clip(total)
	return score_global, niveau_pour_score(score_global, cfg), dimensions


def evaluer(contract, declencheur):
	"""Crée une Contract Risk Assessment, met à jour le Contract et son historique.

	Idempotent au sens métier : chaque appel produit une nouvelle évaluation horodatée (audit).
	N'utilise jamais contract.save() (le Contract peut être soumis) : écritures ciblées via db_set
	et insertion directe de la ligne d'historique — le moteur est ainsi agnostique au déclencheur."""
	cfg = _config()
	score_global, niveau, dimensions = compute(contract)
	tendance, delta = _tendance(contract, score_global, niveau, cfg)

	detail = {
		"declencheur": declencheur,
		"score_global": score_global,
		"niveau": niveau,
		"tendance": tendance,
		"dimensions": dimensions,
	}

	assessment = frappe.get_doc({
		"doctype": "Contract Risk Assessment",
		"contrat": contract.name,
		"date_evaluation": now_datetime(),
		"declencheur": declencheur,
		"score_global": score_global,
		"niveau": niveau,
		"tendance": tendance,
		"detail_scoring": json.dumps(detail, ensure_ascii=False),
	})
	for d in dimensions:
		assessment.set(f"score_{d['dimension']}", d["score"])
	assessment.insert(ignore_permissions=True)

	# Report sur le Contract (écritures ciblées, compatibles docstatus=1).
	frappe.db.set_value("Contract", contract.name, {
		"score_risque_courant": score_global,
		"niveau_risque_courant": niveau,
		"derniere_evaluation_risque": assessment.name,
	}, update_modified=False)

	# Ligne d'historique (append-only) insérée directement dans la table enfant du Contract.
	idx = cint(frappe.db.count("Contract Risk History", {"parent": contract.name})) + 1
	delta_txt = "—" if delta is None else (f"+{delta}" if delta >= 0 else str(delta))
	frappe.get_doc({
		"doctype": "Contract Risk History",
		"parent": contract.name,
		"parenttype": "Contract",
		"parentfield": "historique_risque",
		"idx": idx,
		"date_calcul": now_datetime(),
		"calcule_par": frappe.session.user,
		"score_global": score_global,
		"niveau": niveau,
		"delta_niveau": delta_txt,
		"declencheur": declencheur,
		"risk_assessment": assessment.name,
	}).insert(ignore_permissions=True)

	return assessment.name


def evaluer_par_nom(contract_name, declencheur):
	return evaluer(frappe.get_doc("Contract", contract_name), declencheur)


def _safe_evaluer(contract, declencheur):
	"""Enveloppe défensive : une erreur de scoring ne doit jamais bloquer l'événement porteur
	(création de contrat, incident, clôture DD)."""
	try:
		evaluer(contract, declencheur)
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"contract_te.risk_engine — {declencheur}")


# ----------------------------------------------------------------------
# Déclencheurs (câblés via hooks.py::doc_events)
# ----------------------------------------------------------------------
def on_contract_created(doc, method):
	"""Déclencheur « Création » : première évaluation à la création du Contract."""
	_safe_evaluer(doc, "Création")


def on_incident(doc, method):
	"""Déclencheur « Incident » : recalcule le risque du contrat concerné."""
	if not doc.get("contrat"):
		return
	_safe_evaluer(frappe.get_doc("Contract", doc.contrat), "Incident")
