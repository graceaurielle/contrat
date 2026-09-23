"""Conditions de requête de permission (`permission_query_conditions`).

Frappe ajoute la chaîne SQL retournée avec un AND à la clause WHERE des listes/rapports.
Retourner "" (ou None) = aucune restriction supplémentaire (les DocPerm rôle s'appliquent).
"""

import frappe

# Rôles qui voient l'intégralité du portefeuille contractuel.
# `CT Analyste` y figure en LECTURE seule : le périmètre de visibilité est le même que celui des
# porteurs du dossier, mais aucun DocPerm ne lui accorde write/create/submit (cf. les .json des
# DocTypes). Une condition de requête élargit ce qu'on voit, elle n'autorise jamais à écrire.
_ROLES_PORTEFEUILLE = {
	"System Manager",
	"CT Juriste Senior",
	"CT Manager Juridique",
	"CT Contract Manager",
	"CT Analyste",
}

# Un brouillon n'est pas une demande : c'est un besoin que son auteur est en train d'écrire, et qui
# n'a été adressé à personne tant qu'il ne l'a pas soumis. Personne d'autre que lui ne le voit —
# pas même le juridique, à qui il n'a rien demandé encore. La règle ne dépend d'aucun rôle : elle
# porte sur la paternité du document, ce qui la rend valable pour tout profil, présent ou à venir.
ETAT_BROUILLON = "Brouillon"

# Seule exception : l'administration technique, qui doit pouvoir diagnostiquer un document quel que
# soit son état. Ce n'est pas un profil métier — aucun utilisateur du portail ne le porte.
_ROLES_ADMIN = {"Administrator", "System Manager"}


def brouillons_cloisonnes(user=None):
	"""Vrai si `user` ne doit voir que ses propres brouillons (donc : tout le monde sauf l'admin)."""
	user = user or frappe.session.user
	return user != "Administrator" and not (set(frappe.get_roles(user)) & _ROLES_ADMIN)


def demande_visible(demande, user=None):
	"""Vrai si `user` a le droit de lire cette demande au regard de la seule règle du brouillon.

	`demande` : un dict ou un document portant `workflow_state`, `demandeur` et `owner`. Sert aux
	écrans du portail, qui interrogent en `ignore_permissions` (ils affichent une file de travail,
	pas une liste Frappe) et ne bénéficient donc pas de `contract_request_query` ci-dessous. Les
	deux disent la même chose — c'est voulu, et c'est pour cela qu'ils tiennent côte à côte.

	Un `workflow_state` vide est traité comme un brouillon : un document qui n'a pas encore d'état
	n'a sûrement pas été soumis, et se tromper dans ce sens-là ne divulgue rien."""
	if not brouillons_cloisonnes(user):
		return True
	if (demande.get("workflow_state") or ETAT_BROUILLON) != ETAT_BROUILLON:
		return True
	return (user or frappe.session.user) in (demande.get("demandeur"), demande.get("owner"))


def filtrer_demandes(demandes, user=None):
	"""Retire d'une liste de demandes les brouillons qui ne sont pas ceux de `user`."""
	if not brouillons_cloisonnes(user):
		return list(demandes)
	return [d for d in demandes if demande_visible(d, user)]


def _clause_brouillon(user, esc):
	"""Fragment SQL : « ce n'est pas un brouillon, ou c'est le mien ».

	`coalesce` est indispensable : en SQL, `workflow_state != 'Brouillon'` est FAUX quand la colonne
	est NULL, mais `NULL` doit ici valoir « brouillon » — sans lui, un document sans état échapperait
	au filtre par le mauvais côté."""
	if not brouillons_cloisonnes(user):
		return ""
	return (f"(coalesce(`tabContract Request`.workflow_state, '') != {frappe.db.escape(ETAT_BROUILLON)} "
			f"or `tabContract Request`.demandeur = {esc} or `tabContract Request`.owner = {esc})")


def contract_request_query(user=None):
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	esc = frappe.db.escape(user)
	if roles & _ROLES_PORTEFEUILLE:
		# Vue transverse — mais les brouillons des autres n'en font pas partie.
		return _clause_brouillon(user, esc)
	# Demandeur métier : uniquement ses propres demandes. Le filtre du brouillon serait redondant
	# (il ne voit déjà que les siennes), on ne l'ajoute pas.
	if "CT Demandeur Métier" in roles:
		return f"(`tabContract Request`.demandeur = {esc} or `tabContract Request`.owner = {esc})"
	# NB : `DD Analyste` avait ici une branche « demandes avec dd_requise = 1 ». Elle a été retirée —
	# l'analyste des due diligences et l'analyste contractuel ne sont pas la même personne (le
	# précédent existait déjà : `DD Juridique` n'a jamais été réutilisé, on a créé `CT Juriste
	# Senior`). L'analyste contractuel est désormais `CT Analyste`, en lecture transverse ci-dessus.
	# Les rôles DD gardent leur place légitime dans le circuit de validation (Contract Approval) et
	# dans la notification « CT - Passage en Due Diligence », qui relève bien du travail DD.
	return _clause_brouillon(user, esc)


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
	# Phase 15 — le cocontractant ne voit que ce qui lui a été **transmis**, contrat par contrat
	# (`client_utilisateur`, renseigné à l'entrée en « En attente de signature »). Volontairement
	# plus étroit qu'un filtre sur son tiers : le contact d'une entreprise n'a pas à découvrir tout
	# ce qui a été signé avec elle avant lui. Testé en dernier, pour qu'un salarié qui porterait à
	# la fois un rôle interne et `CT Client` garde le périmètre le plus large.
	if "CT Client" in roles:
		return f"`tabContract`.client_utilisateur = {esc}"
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
