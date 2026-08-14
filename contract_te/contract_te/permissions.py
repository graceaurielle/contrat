"""Conditions de requête de permission (`permission_query_conditions`).

Frappe ajoute la chaîne SQL retournée avec un AND à la clause WHERE des listes/rapports.
Retourner "" (ou None) = aucune restriction supplémentaire (les DocPerm rôle s'appliquent).
"""

import frappe

# Rôles qui voient l'intégralité du portefeuille contractuel.
_ROLES_PORTEFEUILLE = {
	"System Manager",
	"CT Juriste Senior",
	"CT Manager Juridique",
	"CT Contract Manager",
}


def contract_request_query(user=None):
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if roles & _ROLES_PORTEFEUILLE:
		return ""
	esc = frappe.db.escape(user)
	# Demandeur métier : uniquement ses propres demandes.
	if "CT Demandeur Métier" in roles:
		return f"(`tabContract Request`.demandeur = {esc} or `tabContract Request`.owner = {esc})"
	# Analyste DD : uniquement les demandes nécessitant une Due Diligence.
	if "DD Analyste" in roles:
		return "`tabContract Request`.dd_requise = 1"
	return ""


def contract_query(user=None):
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if roles & _ROLES_PORTEFEUILLE:
		return ""
	esc = frappe.db.escape(user)
	if "CT Demandeur Métier" in roles:
		return (
			"`tabContract`.contract_request in "
			f"(select name from `tabContract Request` where demandeur = {esc} or owner = {esc})"
		)
	return ""


def perimetre_contrats(user=None):
	"""Contrats visibles par `user` — `None` signifie « tous » (aucune restriction).

	Utilisé par les écrans de suivi d'exécution du portail (obligations, échéances, incidents), qui
	portent sur Contract Obligation / Deadline / Incident : ces DocTypes n'ont pas de
	permission_query_conditions propre, leur périmètre se déduit de celui du contrat parent. La règle
	est celle de contract_query() — un seul endroit décide qui voit quel contrat."""
	condition = contract_query(user)
	if not condition:
		return None
	# La condition est bâtie ici même (identifiants échappés par frappe.db.escape), jamais reçue de
	# l'extérieur : l'interpolation ci-dessous ne porte aucune donnée utilisateur brute.
	return frappe.db.sql_list(f"select name from `tabContract` where {condition}")


def filtre_contrat(user=None):
	"""Filtre `{"contrat": [...]}` restreignant une liste de suivi au périmètre de `user`, ou `{}`
	s'il voit tout. Le `[""]` du cas vide est délibéré : un périmètre vide ne doit rien remonter,
	alors qu'un filtre absent remonterait tout."""
	contrats = perimetre_contrats(user)
	if contrats is None:
		return {}
	return {"contrat": ["in", contrats or [""]]}


def contract_approval_query(user=None):
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if "System Manager" in roles:
		return ""
	esc = frappe.db.escape(user)
	# Un valideur voit les étapes routées vers un rôle qu'il porte, ou celles qui lui sont désignées.
	roles_sql = ", ".join(frappe.db.escape(r) for r in roles) or "''"
	return f"(`tabContract Approval`.valideur = {esc} or `tabContract Approval`.role in ({roles_sql}))"
