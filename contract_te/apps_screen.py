"""Contrôle de visibilité de la tuile d'application sur l'écran /apps (Phase 8).

Le hook `add_to_apps_screen` de hooks.py référence `has_app_permission` : la tuile
« Contract Te » n'apparaît (et ne route vers le workspace) que pour les porteurs d'un
rôle CT ou un administrateur — les rôles de pilotage due_diligence en lecture seule ne
voient pas l'application contractuelle.
"""

import frappe

from contract_te.portal_common import CT_ROLES

_ROLES_APP = set(CT_ROLES) | {"Administrator", "System Manager"}


def has_app_permission() -> bool:
	"""True si l'utilisateur connecté peut voir la tuile Contract Te sur /apps."""
	if frappe.session.user == "Administrator":
		return True
	return bool(_ROLES_APP.intersection(frappe.get_roles(frappe.session.user)))
