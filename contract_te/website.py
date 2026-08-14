"""Intégration portail : injecte l'entrée « Contrats » dans TOUT portail partageant le design
system (y compris le portail due_diligence), sans modifier aucun fichier due_diligence.

Mécanisme : le hook Frappe `update_website_context` s'exécute sur chaque page website APRÈS son
get_context. Quand contract_te est installée, ce hook ajoute l'item de nav « Contrats » au
`nav_items` déjà présent dans le contexte des pages portail — la sidebar partagée (v_sidebar.html)
le rend alors automatiquement. Si contract_te n'est pas installée, le hook n'existe pas et
due_diligence fonctionne exactement comme avant : intégration à sens unique, découplée.
"""

import frappe

from contract_te.portal_common import NAV_ITEM_CONTRATS, roles_autorises


def inject_contract_nav(context):
	"""Hook update_website_context. Ne touche que les pages portail (celles qui exposent `nav_items`)
	et uniquement pour les utilisateurs autorisés à voir les contrats. Idempotent."""
	nav = context.get("nav_items") if hasattr(context, "get") else None
	if not nav:
		return

	roles = set(frappe.get_roles(frappe.session.user))
	if not roles.intersection(roles_autorises()):
		return

	if any((item.get("href") == NAV_ITEM_CONTRATS["href"]) for item in nav):
		return

	nav.append(NAV_ITEM_CONTRATS)
