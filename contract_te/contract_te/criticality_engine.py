"""Moteur de criticité contractuel (ch. 2, Acteur 2).

Scoring cumulatif sur 100 à partir de critères **typés et prédéfinis** (le cahier fixe la liste
et la logique de chaque critère). Ce qui est paramétrable en fixtures :
  - les **points** de chaque critère et son éventuel **paramètre** (Contract Criticality Rule) ;
  - les **seuils** de catégorie et la liste des pays **UEMOA** (Contract Criticality Settings).

La logique de détection de chaque critère est codée ici (dispatch explicite par `code`, jamais
d'eval) : un critère dont le `code` n'a pas de détecteur est ignoré (et journalisé).

Le juriste peut surcharger la qualification (`criticite_surchargee`) avec justification tracée :
le moteur calcule toujours le score et le détail (traçabilité), mais n'écrase alors pas la
catégorie retenue.
"""

import json

import frappe
from frappe import _
from frappe.utils import flt

# Réglementations dont le cumul déclenche le critère « cumul_rgpd_aml_cyber »
# (noms = fixtures Contract Regulation).
_REGLEMENTATIONS_CUMUL = {"RGPD / loi locale", "AML-CFT", "Cybersécurité"}


# ----------------------------------------------------------------------
# Détecteurs — un par `code` de Contract Criticality Rule
# Chaque détecteur : (contract_request, parametre) -> bool
# ----------------------------------------------------------------------
def _det_montant_eleve(cr, parametre):
	# Repli sur le montant estimé si le montant total d'engagement n'est pas renseigné
	# (ce dernier n'est pas encore calculé automatiquement — cf. rapport de phase).
	montant = flt(cr.get("montant_total_engagement")) or flt(cr.get("montant_estime"))
	seuil = flt(parametre)
	return seuil > 0 and montant > seuil


def _det_donnees_sensibles(cr, parametre):
	categories = [row.categorie for row in (cr.get("categories_donnees") or []) if row.categorie]
	if not categories:
		return False
	return bool(frappe.get_all(
		"Contract Data Category",
		filters={"name": ["in", categories], "sensible": 1},
		limit=1,
	))


def _det_hebergement_hors_uemoa(cr, parametre):
	pays = cr.get("pays_hebergement")
	if not pays:
		return False
	return pays not in _pays_uemoa()


def _det_fournisseur_strategique(cr, parametre):
	if not cr.get("tiers"):
		return False
	return bool(frappe.db.get_value("Tiers", cr.tiers, "statut_strategique"))


def _det_fournisseur_unique(cr, parametre):
	if not cr.get("tiers"):
		return False
	return bool(frappe.db.get_value("Tiers", cr.tiers, "statut_unique"))


def _det_impact_critique(cr, parametre):
	return cr.get("impact_operationnel") == "Critique"


def _det_cumul_rgpd_aml_cyber(cr, parametre):
	presentes = {row.reglementation for row in (cr.get("reglementations") or []) if row.reglementation}
	return _REGLEMENTATIONS_CUMUL.issubset(presentes)


_DETECTEURS = {
	"montant_eleve": _det_montant_eleve,
	"donnees_sensibles": _det_donnees_sensibles,
	"hebergement_hors_uemoa": _det_hebergement_hors_uemoa,
	"fournisseur_strategique": _det_fournisseur_strategique,
	"fournisseur_unique": _det_fournisseur_unique,
	"impact_critique": _det_impact_critique,
	"cumul_rgpd_aml_cyber": _det_cumul_rgpd_aml_cyber,
}


# ----------------------------------------------------------------------
# Paramètres (seuils + UEMOA)
# ----------------------------------------------------------------------
def _settings():
	return frappe.get_cached_doc("Contract Criticality Settings")


def _pays_uemoa():
	return {row.pays for row in (_settings().pays_uemoa or []) if row.pays}


def categorie_pour_score(score):
	"""Applique les seuils paramétrés (par défaut 25 / 50 / 75)."""
	s = _settings()
	if score >= (s.seuil_critique or 75):
		return "Critique"
	if score >= (s.seuil_elevee or 50):
		return "Élevée"
	if score >= (s.seuil_moderee or 25):
		return "Modérée"
	return "Faible"


# ----------------------------------------------------------------------
# Calcul
# ----------------------------------------------------------------------
def compute(cr):
	"""Évalue tous les critères actifs. Retourne (score, categorie_auto, detail).

	`detail` : liste ordonnée de dicts {code, libelle, points, applique} — explicabilité (§9.12.10).
	Aucune écriture ici : fonction pure, réutilisable par le moteur de risques (Phase 5) et les tests."""
	regles = frappe.get_all(
		"Contract Criticality Rule",
		filters={"actif": 1},
		fields=["code", "libelle", "points", "parametre"],
		order_by="points desc, code asc",
	)
	score = 0
	detail = []
	for regle in regles:
		detecteur = _DETECTEURS.get(regle.code)
		if detecteur is None:
			frappe.log_error(
				f"Critère de criticité sans détecteur : {regle.code}",
				"contract_te.criticality_engine",
			)
			continue
		applique = bool(detecteur(cr, regle.parametre))
		if applique:
			score += int(regle.points or 0)
		detail.append({
			"code": regle.code,
			"libelle": regle.libelle,
			"points": int(regle.points or 0),
			"applique": applique,
		})
	score = min(score, 100)
	return score, categorie_pour_score(score), detail


def apply(cr):
	"""Calcule et pose score_criticite / categorie_criticite / detail_criticite sur la demande.

	Respecte la surcharge juriste : si `criticite_surchargee`, la catégorie retenue est la
	catégorie manuelle (justification obligatoire), mais le score et le détail restent calculés
	pour la traçabilité. N'appelle pas save() : à utiliser dans validate()/before_update_after_submit()."""
	score, categorie_auto, detail = compute(cr)
	cr.score_criticite = score
	cr.detail_criticite = json.dumps(detail, ensure_ascii=False)

	if cr.get("criticite_surchargee"):
		if not cr.get("categorie_criticite_manuelle"):
			frappe.throw(
				_("Une surcharge de criticité requiert une catégorie manuelle."),
				title=_("Surcharge incomplète"),
			)
		if not (cr.get("criticite_justification") or "").strip():
			frappe.throw(
				_("Une surcharge de criticité doit être justifiée (traçabilité)."),
				title=_("Justification requise"),
			)
		cr.categorie_criticite = cr.categorie_criticite_manuelle
	else:
		cr.categorie_criticite = categorie_auto
	return score, cr.categorie_criticite, detail
