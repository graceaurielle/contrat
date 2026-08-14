"""Cœur du portail web contract_te (pages www/).

Intégration avec due_diligence (cf. CLAUDE.md — due_diligence reste en LECTURE SEULE) : on
**réutilise** son design system (includes v_base_style / v_sidebar / v_table_style) et sa page de
connexion partagée (/vconnexion), sans jamais modifier un fichier due_diligence. Si due_diligence
n'est pas installée, un repli local prend le relais pour l'identité utilisateur.

Le sens inverse de l'intégration (faire apparaître « Contrats » DANS le portail due_diligence) est
assuré, lui, par le hook update_website_context de contract_te/website.py — également sans toucher
à due_diligence.
"""

import frappe

# Rôles applicatifs contract_te ayant accès au portail contractuel.
CT_ROLES = [
	"CT Demandeur Métier",
	"CT Juriste Senior",
	"CT Manager Juridique",
	"CT Contract Manager",
]

# Rôles due_diligence de pilotage qui voient aussi le portail contractuel (vue transverse).
DD_SUPERVISEURS = ["DD Manager Compliance", "DD DG"]

# Rôles due_diligence appelés à *décider* dans un circuit de validation contractuel sans faire
# partie du pilotage (cf. approval_circuit._CIRCUITS : circuits Élevée / Critique). Ils n'ont accès
# qu'à l'écran de validation — pas au portefeuille contractuel. Sans eux, un circuit Élevée restait
# insoluble depuis le site : le valideur était renvoyé au Desk faute d'accès au portail.
DD_VALIDATEURS = ["DD Financier", "DD RSSI", "DD DPO"]

ROLE_LABELS = {
	"CT Demandeur Métier": "Demandeur métier",
	"CT Juriste Senior": "Juriste senior",
	"CT Manager Juridique": "Manager juridique",
	"CT Contract Manager": "Contract manager",
	"DD Manager Compliance": "Manager Compliance",
	"DD DG": "Direction Générale",
	"DD Financier": "Validation financière",
	"DD RSSI": "Revue cybersécurité",
	"DD DPO": "Protection des données",
	"Administrator": "Administration",
	"System Manager": "Administration",
}

_ICON_DASHBOARD = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg>'
_ICON_CONTRAT = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>'
_ICON_PLUS = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>'
_ICON_VALIDATION = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>'
_ICON_OBLIGATION = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 7 5 9 9 5"/><polyline points="3 17 5 19 9 15"/><line x1="13" y1="7" x2="21" y2="7"/><line x1="13" y1="17" x2="21" y2="17"/></svg>'
_ICON_ECHEANCE = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/></svg>'
_ICON_INCIDENT = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>'
# Flèches de passerelle entre les deux portails (aller vers les contrats / retour vers les DD).
_ICON_VERS_CONTRATS = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><polyline points="10 13 13 16 10 19"/></svg>'
_ICON_VERS_DD = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="13 9 10 12 13 15"/></svg>'

# Catalogue des items de navigation du portail contractuel (clé = active_page).
NAV_ITEMS = {
	"contrats": {"href": "/contrats", "label": "Tableau de bord", "icon": _ICON_DASHBOARD},
	"contrats-liste": {"href": "/contrats-liste", "label": "Contrats", "icon": _ICON_CONTRAT},
	"contrats-demandes": {"href": "/contrats-demandes", "label": "Demandes", "icon": _ICON_CONTRAT},
	"contrat-nouveau": {"href": "/contrat-nouveau", "label": "Nouvelle demande", "icon": _ICON_PLUS},
	"contrats-validations": {"href": "/contrats-validations", "label": "Validations", "icon": _ICON_VALIDATION},
	"contrats-obligations": {"href": "/contrats-obligations", "label": "Obligations", "icon": _ICON_OBLIGATION},
	"contrats-echeances": {"href": "/contrats-echeances", "label": "Échéances", "icon": _ICON_ECHEANCE},
	"contrats-incidents": {"href": "/contrats-incidents", "label": "Incidents", "icon": _ICON_INCIDENT},
}

# Ordre d'affichage de référence du menu contractuel : cycle de vie de gauche à droite — pilotage,
# portefeuille, flux entrant, puis exécution du contrat signé.
_NAV_ORDONNE = [
	"contrats", "contrats-liste", "contrats-demandes", "contrat-nouveau",
	"contrats-validations", "contrats-obligations", "contrats-echeances", "contrats-incidents",
]

_NAV_COMPLET = set(_NAV_ORDONNE)

# Onglets ouverts à chaque rôle. Le menu ne montre que ce à quoi le rôle a réellement accès :
# - le demandeur métier n'a pas « Contrats » (portefeuille global) — permissions.py ne le range pas
#   dans _ROLES_PORTEFEUILLE et le limite aux contrats issus de ses propres demandes ; il garde en
#   revanche les obligations (il en est souvent le `responsable`) et les incidents (il les déclare) ;
# - les superviseurs DD ont une vue transverse en lecture seule, donc pas « Nouvelle demande » —
#   contrat_nouveau.py la leur refuse déjà (_ROLES_CREATION) en les renvoyant sur /contrats ;
# - les valideurs DD (financier / RSSI / DPO) ne voient QUE l'écran de validation : ils décident sur
#   une étape de circuit, ils ne pilotent pas le portefeuille contractuel.
_NAV_PAR_ROLE = {
	"CT Demandeur Métier": {"contrats", "contrats-demandes", "contrat-nouveau",
							"contrats-obligations", "contrats-incidents"},
	"CT Juriste Senior": _NAV_COMPLET,
	"CT Manager Juridique": _NAV_COMPLET,
	"CT Contract Manager": _NAV_COMPLET,
	"DD Manager Compliance": _NAV_COMPLET - {"contrat-nouveau"},
	"DD DG": _NAV_COMPLET - {"contrat-nouveau"},
	"DD Financier": {"contrats", "contrats-validations"},
	"DD RSSI": {"contrats", "contrats-validations"},
	"DD DPO": {"contrats", "contrats-validations"},
	"Administrator": _NAV_COMPLET,
	"System Manager": _NAV_COMPLET,
}

# Passerelle ALLER : item injecté dans le portail due_diligence par le hook (cf. website.py).
# Libellé explicite (« Passer aux contrats ») et non « Tableau de bord » : depuis le portail DD,
# l'utilisateur doit comprendre qu'il change d'application, pas qu'il ouvre un dashboard DD.
NAV_ITEM_CONTRATS = {
	"href": "/contrats",
	"label": "Passer aux contrats",
	"icon": _ICON_VERS_CONTRATS,
	"cross_app": True,
}

# Passerelle RETOUR : accueil du portail due_diligence selon le profil (équipe / client).
_DD_ACCUEIL_EQUIPE = "/vtableau-de-bord"
_DD_ACCUEIL_CLIENT = "/ctableau-de-bord"


def roles_autorises():
	"""Rôles ayant accès à *une partie au moins* du portail contractuel (portée la plus large).

	Sert de garde générale et de condition d'affichage de la passerelle « Passer aux contrats »
	injectée dans le portail due_diligence (cf. website.py). Le droit page par page, lui, se lit
	dans roles_pour_page()."""
	return CT_ROLES + DD_SUPERVISEURS + DD_VALIDATEURS + ["Administrator", "System Manager"]


def responsables_ct():
	"""Utilisateurs habilités du portail contractuel : [{nom, email}], triés par nom.

	Alimente le sélecteur « Responsable » du formulaire d'ajout d'obligation (cf.
	www/contrat.py) — mêmes rôles que CT_ROLES, sur le même modèle que due_diligence.
	clients_connus()."""
	emails = frappe.get_all("Has Role", filters={"role": ["in", CT_ROLES], "parenttype": "User"},
						   pluck="parent")
	if not emails:
		return []
	utilisateurs, vus = [], set()
	for u in frappe.get_all("User", filters={"name": ["in", emails], "enabled": 1},
							fields=["name", "full_name"], order_by="full_name asc, name asc"):
		if u.name in vus:
			continue
		vus.add(u.name)
		utilisateurs.append({"nom": (u.full_name or "").strip() or u.name, "email": u.name})
	return utilisateurs


def roles_pour_page(cle_nav):
	"""Rôles autorisés sur la page `cle_nav`, dérivés du menu lui-même.

	Ce qui n'apparaît pas dans le menu d'un rôle ne lui est pas non plus accessible en tapant l'URL :
	une seule table (_NAV_PAR_ROLE) gouverne l'affichage ET le contrôle d'accès, les deux ne peuvent
	donc pas diverger au fil des évolutions."""
	return [role for role, pages in _NAV_PAR_ROLE.items() if cle_nav in pages]


def _nav_retour_due_diligence(user_roles):
	"""Item « Revenir aux due diligences », ou None si la passerelle n'a pas lieu d'être.

	Les deux applications sont dissociables : si due_diligence n'est pas installée, aucun lien de
	retour n'est affiché (symétrique du hook update_website_context, qui n'existe pas quand
	contract_te est absente). Le lien n'apparaît que pour un utilisateur qui a réellement accès au
	portail DD — sinon il tomberait sur une redirection."""
	try:
		from due_diligence.portal_common import ROLE_NAV
	except Exception:
		return None

	role_dd = next((r for r in ROLE_NAV if r in user_roles), None)
	if not role_dd:
		return None

	href = _DD_ACCUEIL_CLIENT if role_dd == "DD Client" else _DD_ACCUEIL_EQUIPE
	return {
		"href": href,
		"label": "Revenir aux due diligences",
		"icon": _ICON_VERS_DD,
		"cross_app": True,
	}


def nav_pour_roles(user_roles):
	"""Onglets contractuels visibles par l'utilisateur : union de ses rôles, dans l'ordre de
	référence. Repli sur le tableau de bord seul pour un profil autorisé mais non cartographié."""
	visibles = set()
	for role in user_roles:
		visibles |= _NAV_PAR_ROLE.get(role, set())
	return [NAV_ITEMS[k] for k in _NAV_ORDONNE if k in visibles] or [NAV_ITEMS["contrats"]]


def _label_pour_role(role):
	return ROLE_LABELS.get(role, "Contrats")


def _user_identity(user):
	"""Réutilise l'identité du portail due_diligence si présent, sinon repli local."""
	try:
		from due_diligence.portal_common import user_identity
		return user_identity(user)
	except Exception:
		full_name = frappe.utils.get_fullname(user) or user
		initials = "".join(p[0] for p in full_name.split()[:2]).upper() or "?"
		return full_name, initials


def resolve_portal_access(allowed_roles, fallback_redirect="/app"):
	"""Contrôle d'accès unique pour les pages www/ du portail contractuel.

	Renvoie (user, role, role_label, nav_items). Redirige les Guests vers la page de connexion
	partagée du portail, et les utilisateurs sans rôle autorisé vers `fallback_redirect`."""
	user = frappe.session.user
	if user == "Guest":
		frappe.local.flags.redirect_location = "/vconnexion"
		raise frappe.Redirect

	roles = set(frappe.get_roles(user))
	autorises = [r for r in allowed_roles if r in roles]
	if not autorises:
		frappe.local.flags.redirect_location = fallback_redirect
		raise frappe.Redirect

	# Rôle « principal » : premier rôle autorisé trouvé (ordre de allowed_roles).
	role = autorises[0]
	nav_items = nav_pour_roles(roles)

	# Passerelle de retour vers le portail due_diligence (omise si DD absente / inaccessible).
	retour_dd = _nav_retour_due_diligence(roles)
	if retour_dd:
		nav_items.append(retour_dd)
	full_name, initials = _user_identity(user)

	return user, role, _label_pour_role(role), nav_items


def base_context(context, active_page, title, allowed_roles=None, fallback_redirect="/app"):
	"""Applique le squelette commun (auth + variables attendues par v_sidebar/v_base_style).

	Sans `allowed_roles` explicite, le droit d'accès est celui de l'onglet `active_page` (cf.
	roles_pour_page) : une page absente du menu d'un rôle lui est fermée, même en URL directe."""
	user, role, role_label, nav_items = resolve_portal_access(
		allowed_roles or roles_pour_page(active_page) or roles_autorises(), fallback_redirect)
	full_name, initials = _user_identity(user)

	context.full_width = True
	context.active_page = active_page
	context.title = title
	context.role_label = role_label
	context.nav_items = nav_items
	context.user_full_name = full_name
	context.user_initials = initials
	return user, role
