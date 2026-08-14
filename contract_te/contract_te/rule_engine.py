"""Évaluateur du moteur de règles Contract Rule (chapitre 3.5.2).

Sécurité : les conditions sont saisies par un juriste (entrée non fiable).
Aucune condition n'est jamais évaluée avec eval() — dispatch explicite par opérateur.
"""

import frappe
from frappe.utils import cint, flt


def _to_number_if_possible(value):
	"""flt() ne lève jamais d'exception (elle vaut 0.0 pour toute chaîne non numérique) : l'utiliser
	ici ferait considérer comme égales deux valeurs non numériques distinctes (ou un champ vide face
	à une valeur de condition textuelle). float() natif, lui, échoue bien sur du texte non numérique."""
	try:
		return float(value)
	except (TypeError, ValueError):
		return value


def _op_egal(a, b):
	return _to_number_if_possible(a) == _to_number_if_possible(b)


def _op_different(a, b):
	return not _op_egal(a, b)


def _op_superieur(a, b):
	return flt(a) > flt(b)


def _op_inferieur(a, b):
	return flt(a) < flt(b)


def _op_superieur_egal(a, b):
	return flt(a) >= flt(b)


def _op_inferieur_egal(a, b):
	return flt(a) <= flt(b)


def _op_contient(a, b):
	return str(b or "") in str(a or "")


def _op_dans(a, b):
	valeurs = [v.strip() for v in str(b or "").split(",")]
	return str(a) in valeurs


OPERATEURS = {
	"=": _op_egal,
	"≠": _op_different,
	">": _op_superieur,
	"<": _op_inferieur,
	"≥": _op_superieur_egal,
	"≤": _op_inferieur_egal,
	"contient": _op_contient,
	"dans": _op_dans,
}


def evaluate_condition(condition, contract_request):
	"""condition: une ligne Contract Rule Condition. contract_request: doc Contract Request."""
	if not contract_request.meta.has_field(condition.champ):
		frappe.log_error(
			f"Contract Rule Condition : champ inconnu « {condition.champ} » sur Contract Request",
			"contract_te.rule_engine",
		)
		return False

	operateur = OPERATEURS.get(condition.operateur)
	if operateur is None:
		frappe.log_error(f"Opérateur inconnu : {condition.operateur}", "contract_te.rule_engine")
		return False

	valeur_champ = contract_request.get(condition.champ)
	return operateur(valeur_champ, condition.valeur)


def evaluate_rule(rule, contract_request):
	"""Toutes les conditions d'une règle sont évaluées en ET."""
	if not rule.conditions:
		return False
	return all(evaluate_condition(c, contract_request) for c in rule.conditions)


def get_matching_rules(contract_request):
	"""Retourne, par priorité croissante, les Contract Rule actives dont les conditions sont satisfaites."""
	rules = frappe.get_all("Contract Rule", filters={"actif": 1}, order_by="priorite asc", pluck="name")
	matched = []
	for rule_name in rules:
		rule = frappe.get_doc("Contract Rule", rule_name)
		if evaluate_rule(rule, contract_request):
			matched.append(rule)
	return matched


def get_actions(contract_request, type_action):
	"""Retourne les Contract Rule Action d'un type donné, parmi toutes les règles actives dont
	les conditions sont actuellement satisfaites pour ce Contract Request.

	Dispatch générique consommé par les couches d'intégration (ex. déclenchement DD, insertion
	de clauses) — le moteur se contente d'évaluer les conditions ; il n'interprète jamais lui-même
	la sémantique d'un type_action."""
	actions = []
	for rule in get_matching_rules(contract_request):
		for action in rule.actions:
			if action.type_action == type_action:
				actions.append(action)
	return actions
