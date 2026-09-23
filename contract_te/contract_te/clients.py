"""Cocontractants déjà connus du portail contractuel (référentiel des comptes clients).

Un « client » ici, c'est un porteur du rôle **CT Client** : une personne à qui un contrat a déjà été
transmis à la signature, et pour qui `signature_engine.assurer_compte_client` a ouvert un compte.
C'est donc un référentiel que contract_te se constitue lui-même, sans rien emprunter à une autre
app — les deux applications restant dissociables (cf. CLAUDE.md), le portail contractuel ne peut pas
dépendre de `DD Client` pour savoir qui sont ses cocontractants.

Ces comptes ne sont pas des `Tiers` : le `Tiers` est la personne morale au référentiel contractuel,
le compte client est la personne physique qui signe pour elle. La liste sert à proposer, au moment
de créer une demande, les cocontractants déjà rencontrés ; le `Tiers` est matérialisé à la sélection
(cf. `contract_te.api.importer_tiers_client`).
"""

import frappe

from contract_te.portal_common import ROLE_CLIENT


def clients_connus():
	"""Cocontractants connus : [{nom, email}], triés par nom, dédoublonnés par nom.

	L'e-mail est la clé stable transmise par le portail ; le nom (full_name, à défaut l'e-mail) est
	ce qui s'affiche et ce qui deviendra la raison sociale du Tiers."""
	emails = frappe.get_all("Has Role", filters={"role": ROLE_CLIENT, "parenttype": "User"},
							pluck="parent")
	if not emails:
		return []

	clients, vus = [], set()
	for u in frappe.get_all("User", filters={"name": ["in", emails], "enabled": 1},
							fields=["name", "full_name"], order_by="full_name asc, name asc"):
		nom = (u.full_name or "").strip() or u.name
		# Tiers est nommé par sa raison sociale : deux homonymes ne pourraient donner qu'un seul
		# Tiers, on n'affiche donc pas deux fois la même entrée.
		if nom in vus:
			continue
		vus.add(nom)
		clients.append({"nom": nom, "email": u.name})
	return clients


def clients_non_materialises():
	"""Clients pour lesquels aucun Tiers ne porte encore ce nom.

	Tiers est nommé par `field:raison_sociale` : le nom du document EST la raison sociale."""
	deja = set(frappe.get_all("Tiers", pluck="name"))
	return [c for c in clients_connus() if c["nom"] not in deja]


def fiche_client(email):
	"""Fiche d'un client à partir de son e-mail, ou None. Source unique de l'import : le navigateur
	n'envoie que l'e-mail, jamais le nom qu'il affiche."""
	email = (email or "").strip()
	return next((c for c in clients_connus() if c["email"] == email), None)
