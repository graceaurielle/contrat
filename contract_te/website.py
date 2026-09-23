"""Intégration portail : injecte l'entrée « Contrats » dans TOUT portail partageant le design
system (y compris le portail due_diligence), sans modifier aucun fichier due_diligence.

Mécanisme : le hook Frappe `update_website_context` s'exécute sur chaque page website APRÈS son
get_context. Quand contract_te est installée, ce hook ajoute l'item de nav « Contrats » au
`nav_items` déjà présent dans le contexte des pages portail — la sidebar partagée (v_sidebar.html)
le rend alors automatiquement. Si contract_te n'est pas installée, le hook n'existe pas et
due_diligence fonctionne exactement comme avant : intégration à sens unique, découplée.
"""

import frappe

from contract_te.portal_common import (
	NAV_ITEM_CONTRATS,
	NAV_ITEM_SIGNATURE,
	ROLE_CLIENT,
	roles_autorises,
)


def inject_contract_nav(context):
	"""Hook update_website_context. Ne touche que les pages portail (celles qui exposent `nav_items`)
	et uniquement pour les utilisateurs autorisés à voir les contrats. Idempotent.

	Deux passerelles distinctes, parce que `CT Client` et les rôles d'équipe ne mènent pas au même
	endroit : l'équipe va au portefeuille (/contrats), le cocontractant à son espace de signature
	(/signature-accueil), auquel le portefeuille lui est fermé. Un profil qui cumule `DD Client` et
	`CT Client` atterrit sur le portail client due_diligence — c'est là que cet onglet « Contrats »
	lui est ajouté, et c'est son seul chemin vers ses contrats à signer."""
	nav = context.get("nav_items") if hasattr(context, "get") else None
	if not nav:
		return

	roles = set(frappe.get_roles(frappe.session.user))
	presents = {item.get("href") for item in nav}

	candidats = []
	if roles.intersection(roles_autorises()):
		candidats.append(NAV_ITEM_CONTRATS)
	if ROLE_CLIENT in roles:
		candidats.append(NAV_ITEM_SIGNATURE)

	for item in candidats:
		if item["href"] not in presents:
			nav.append(item)
			presents.add(item["href"])
