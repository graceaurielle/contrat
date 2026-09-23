"""Cœur du portail web contract_te (pages www/).

Intégration avec due_diligence (cf. CLAUDE.md — due_diligence reste en LECTURE SEULE) : on
**réutilise** son design system (includes v_base_style / v_sidebar / v_table_style) et sa page de
connexion partagée (/vconnexion), sans jamais modifier un fichier due_diligence. Si due_diligence
n'est pas installée, un repli local prend le relais pour l'identité utilisateur.

Le sens inverse de l'intégration (faire apparaître « Contrats » DANS le portail due_diligence) est
assuré, lui, par le hook update_website_context de contract_te/website.py — également sans toucher
à due_diligence.
"""

from urllib.parse import quote

import frappe

# Rôles applicatifs contract_te qui *portent* un dossier contractuel : ils instruisent, décident,
# exécutent. Cette liste vaut habilitation d'écriture — elle alimente api._ROLES_SIGNALEMENT,
# api.peut_creer_tiers et responsables_ct() (sélecteur « Responsable » d'une obligation). Attention :
# elle ne dit PAS qui peut faire une demande — depuis la Phase 17, c'est api.ROLES_DEMANDE, réduite
# au seul « CT Demandeur Métier ». N'ajouter un rôle ici que s'il doit réellement pouvoir agir sur un
# dossier ET se voir confier une obligation.
CT_ROLES = [
	"CT Demandeur Métier",
	"CT Juriste Senior",
	"CT Manager Juridique",
	"CT Contract Manager",
]

# Rôles contract_te en LECTURE transverse : ils voient tout le portefeuille, n'écrivent rien.
# Délibérément hors de CT_ROLES — un analyste ne crée pas de demande et ne peut pas être désigné
# responsable d'une obligation. Les DocPerm des DocTypes disent la même chose (read/report seuls).
CT_ROLES_LECTURE = [
	"CT Analyste",
]

# Rôles due_diligence de pilotage qui voient aussi le portail contractuel (vue transverse).
DD_SUPERVISEURS = ["DD Manager Compliance", "DD DG"]

# Rôle du cocontractant (Phase 15) : hors portail équipe, il a son propre espace de signature.
ROLE_CLIENT = "CT Client"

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
	"CT Analyste": "Analyste contractuel",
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
_ICON_BIBLIOTHEQUE = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 19.5V5a2 2 0 0 1 2-2h13v18H6.5A2.5 2.5 0 0 1 4 19.5z"/><line x1="8" y1="7" x2="15" y2="7"/><line x1="8" y1="11" x2="15" y2="11"/></svg>'
# Flèches de passerelle entre les deux portails (aller vers les contrats / retour vers les DD).
_ICON_VERS_CONTRATS = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><polyline points="10 13 13 16 10 19"/></svg>'
_ICON_VERS_DD = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="13 9 10 12 13 15"/></svg>'

# Catalogue des items de navigation du portail contractuel (clé = active_page).
NAV_ITEMS = {
	"contrats": {"href": "/contrats", "label": "Tableau de bord", "icon": _ICON_DASHBOARD},
	"contrats-liste": {"href": "/contrats-liste", "label": "Contrats", "icon": _ICON_CONTRAT},
	"contrats-demandes": {"href": "/contrats-demandes", "label": "Demandes", "icon": _ICON_CONTRAT},
	"contrat-nouveau": {"href": "/contrat-nouveau", "label": "Nouvelle demande", "icon": _ICON_PLUS},
	"contrats-bibliotheque": {"href": "/contrats-bibliotheque", "label": "Bibliothèque", "icon": _ICON_BIBLIOTHEQUE},
	"contrats-validations": {"href": "/contrats-validations", "label": "Validations", "icon": _ICON_VALIDATION},
	"contrats-obligations": {"href": "/contrats-obligations", "label": "Obligations", "icon": _ICON_OBLIGATION},
	"contrats-echeances": {"href": "/contrats-echeances", "label": "Échéances", "icon": _ICON_ECHEANCE},
	"contrats-incidents": {"href": "/contrats-incidents", "label": "Incidents", "icon": _ICON_INCIDENT},
}

# Ordre d'affichage de référence du menu contractuel : cycle de vie de gauche à droite — pilotage,
# portefeuille, flux entrant, puis exécution du contrat signé.
_NAV_ORDONNE = [
	"contrats", "contrats-liste", "contrats-demandes", "contrat-nouveau",
	"contrats-bibliotheque",
	"contrats-validations", "contrats-obligations", "contrats-echeances", "contrats-incidents",
]

_NAV_COMPLET = set(_NAV_ORDONNE)

# Onglets ouverts à chaque rôle. Le menu ne montre que ce à quoi le rôle a réellement accès :
# - le demandeur métier n'a QUE le parcours de sa demande : déposer, suivre, consulter. Pas de
#   « Contrats » (portefeuille global — permissions.py ne le range pas dans _ROLES_PORTEFEUILLE),
#   et depuis la présente révision plus d'« Obligations », d'« Incidents » ni de « Bibliothèque » :
#   le suivi d'exécution et le référentiel de rédaction sont le métier du juridique, pas le sien.
#   Ce retrait n'est PAS une perte pour un profil cumulé : nav_pour_roles() fait l'union des rôles,
#   un demandeur qui est aussi juriste (ou contract manager, ou analyste) retrouve tout par l'autre
#   rôle. Seul le demandeur « pur » (cf. est_demandeur_seul) voit son portail réduit ;
# - `CT Analyste` a la même vue transverse, en lecture seule elle aussi : tout le portefeuille, mais
#   pas « Nouvelle demande » (cf. ci-dessous). Les boutons d'action des fiches disparaissent d'eux-
#   mêmes : aucune Workflow Transition ne l'a dans `allowed` ;
# - « Nouvelle demande » n'est ouverte qu'au demandeur métier (Phase 17) : le besoin naît du métier
#   et de lui seul. Le juridique, le contract manager, l'analyste et les superviseurs DD ne l'ont
#   donc pas — contrat_nouveau.py la leur refuse déjà (api.ROLES_DEMANDE) en les renvoyant sur
#   /contrats ; l'onglet disparaît pour éviter d'offrir une porte qui se referme ;
# - les valideurs DD (financier / RSSI / DPO) ne voient QUE l'écran de validation : ils décident sur
#   une étape de circuit, ils ne pilotent pas le portefeuille contractuel ;
# - « Bibliothèque » (Phase 11) est ouverte aux rôles CT qui rédigent, et aux superviseurs DD au
#   titre de leur vue transverse — les clauses renforcées qu'ils y lisent sont précisément celles que
#   le moteur de règles DD impose. Elle n'est plus ouverte au demandeur métier : depuis que la
#   bibliothèque s'édite (création de clauses et d'obligations de trame), ce n'est plus l'écran de
#   lecture qu'elle était, et l'exposer à qui ne rédige pas revient à montrer une salle de machines.
#   Les valideurs DD ne l'ont pas non plus : leur accès au portail se limite à l'étape de circuit
#   sur laquelle ils décident.
_NAV_PAR_ROLE = {
	"CT Demandeur Métier": {"contrats", "contrats-demandes", "contrat-nouveau"},
	"CT Juriste Senior": _NAV_COMPLET - {"contrat-nouveau"},
	"CT Manager Juridique": _NAV_COMPLET - {"contrat-nouveau"},
	"CT Contract Manager": _NAV_COMPLET - {"contrat-nouveau"},
	"CT Analyste": _NAV_COMPLET - {"contrat-nouveau"},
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

# Passerelle ALLER, version cocontractant : `CT Client` n'a pas accès au portefeuille (/contrats),
# son espace à lui c'est la signature. Un profil qui cumule `DD Client` et `CT Client` atterrit sur
# le portail client due_diligence (c'est due_diligence qui décide de l'atterrissage) : cet item lui
# donne l'onglet « Contrats » qui l'y emmène. Un cocontractant purement contractuel, lui, n'a aucun
# portail DD à voir — il va droit à /signature-accueil (cf. integrations.due_diligence).
NAV_ITEM_SIGNATURE = {
	"href": "/signature-accueil",
	"label": "Contrats",
	"icon": _ICON_VERS_CONTRATS,
	"cross_app": True,
}

# Passerelle RETOUR : accueil du portail due_diligence selon le profil (équipe / client).
_DD_ACCUEIL_EQUIPE = "/vtableau-de-bord"
_DD_ACCUEIL_CLIENT = "/ctableau-de-bord"


# Rôle du demandeur métier, isolé ici parce que tout le portail le traite à part : c'est le seul
# rôle CT qui ne porte pas le portefeuille, seulement ses propres dossiers.
ROLE_DEMANDEUR = "CT Demandeur Métier"

# Rôles qui ouvrent une vue au-delà des demandes déposées par l'utilisateur lui-même. Dès qu'un seul
# d'entre eux est porté, le portail redevient ce qu'il était : portefeuille complet, tableau de bord
# transverse, onglets d'exécution. C'est la clause « à moins d'être combiné à un autre profil ».
ROLES_VUE_ETENDUE = (set(CT_ROLES) | set(CT_ROLES_LECTURE) | set(DD_SUPERVISEURS)
					 | set(DD_VALIDATEURS) | {"Administrator", "System Manager"}) - {ROLE_DEMANDEUR}


def est_demandeur_seul(user=None):
	"""Vrai si `user` est demandeur métier ET rien d'autre dans le portail contractuel.

	Cumuler les profils est courant (un juriste peut aussi exprimer un besoin pour son service) :
	c'est pourquoi la restriction ne porte pas sur le rôle mais sur son *isolement*. Un demandeur qui
	est aussi juriste n'est pas un demandeur restreint — il voit tout, par son autre rôle.

	Les fonctions appelantes s'en servent pour deux choses distinctes qu'il ne faut pas confondre :
	restreindre un **périmètre** (ne montrer que ses demandes) et restreindre une **vue** (masquer
	les chiffres du portefeuille). Le contrôle d'accès aux pages, lui, ne passe pas par ici : il est
	porté par _NAV_PAR_ROLE via roles_pour_page(), qui est déjà une union de rôles."""
	roles = set(frappe.get_roles(user or frappe.session.user))
	return ROLE_DEMANDEUR in roles and not (roles & ROLES_VUE_ETENDUE)


def filtre_mes_demandes(user=None):
	"""`or_filters` restreignant une liste de Contract Request aux demandes de `user`, ou `[]`.

	Deux champs plutôt qu'un : `demandeur` dit qui a exprimé le besoin (c'est lui qui compte
	métier), `owner` qui a saisi la fiche. Ils coïncident pour une demande déposée depuis le portail
	(api.creer_demande force `demandeur` à l'utilisateur connecté), mais pas pour une demande créée
	au Desk pour le compte de quelqu'un. Même paire que permissions.contract_request_query, pour que
	la liste du portail et celle du Desk ne divergent jamais."""
	if not est_demandeur_seul(user):
		return []
	user = user or frappe.session.user
	return [["demandeur", "=", user], ["owner", "=", user]]


def roles_autorises():
	"""Rôles ayant accès à *une partie au moins* du portail contractuel (portée la plus large).

	Sert de garde générale et de condition d'affichage de la passerelle « Passer aux contrats »
	injectée dans le portail due_diligence (cf. website.py). Le droit page par page, lui, se lit
	dans roles_pour_page()."""
	return (CT_ROLES + CT_ROLES_LECTURE + DD_SUPERVISEURS + DD_VALIDATEURS
			+ ["Administrator", "System Manager"])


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
		# Le cocontractant est un Website User : le renvoyer sur /app lui vaudrait un refus d'accès
		# au Desk. Son espace à lui, c'est la signature (Phase 15).
		frappe.local.flags.redirect_location = (
			"/signature-accueil" if ROLE_CLIENT in roles else fallback_redirect)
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


# ------------------------------------------------------------------
# Espace du cocontractant (Phase 15)
# ------------------------------------------------------------------
# Le client n'entre PAS dans _NAV_PAR_ROLE : il ne voit ni portefeuille, ni demandes, ni
# bibliothèque. Son espace tient en deux écrans — ce qu'il a à signer, et le contrat lui-même — mais
# il se rend dans le MÊME châssis que le reste du site (barre latérale à gauche, contenu à droite) :
# un cocontractant qui cumule `DD Client` clique « Contrats » dans son portail due diligence, et
# rien ne doit lui donner l'impression d'avoir quitté son espace pour un autre site.

_NAV_CLIENT = [
	{"href": "/signature-accueil", "label": "Mes contrats à signer", "icon": _ICON_CONTRAT},
]

_LABEL_CLIENT_SEUL = "Espace signature"
# Reprise du libellé de rôle du portail client due_diligence (ROLE_LABELS["DD Client"]) : la
# barre latérale ne doit pas changer de sous-titre d'un onglet à l'autre du même espace.
_LABEL_CLIENT_DD = "Client"


def _nav_client_due_diligence(user_roles):
	"""Onglets du portail client due_diligence, ou [] si l'utilisateur n'en est pas un.

	On reprend son menu DD tel quel plutôt que de lui substituer un menu de deux lignes : sinon,
	ouvrir l'onglet « Contrats » lui ferait perdre son tableau de bord, ses dossiers et son suivi —
	il n'aurait plus, pour y revenir, qu'un lien de retour en bas de liste. La navigation reste la
	sienne, l'onglet « Contrats » s'y ajoute simplement et devient actif."""
	if "DD Client" not in user_roles:
		return []
	try:
		from due_diligence.portal_common import NAV_ITEMS, ROLE_NAV
	except Exception:
		return []
	return [NAV_ITEMS[cle] for cle in ROLE_NAV.get("DD Client", []) if cle in NAV_ITEMS]


def _nav_client(user_roles):
	"""(items de navigation, libellé de rôle) du cocontractant.

	Deux profils, deux barres latérales : le client due diligence garde la sienne augmentée de
	l'onglet « Contrats » ; le cocontractant purement contractuel, lui, n'a aucun portail DD à voir
	— il reçoit ses seuls écrans, plus le chemin du retour si un rôle DD lui en ouvre un."""
	nav_dd = _nav_client_due_diligence(user_roles)
	if nav_dd:
		return nav_dd + [NAV_ITEM_SIGNATURE], _LABEL_CLIENT_DD

	items = list(_NAV_CLIENT)
	retour_dd = _nav_retour_due_diligence(user_roles)
	if retour_dd:
		items.append(retour_dd)
	return items, _LABEL_CLIENT_SEUL


def client_context(context, active_page, title):
	"""Squelette des pages du cocontractant. Retourne l'utilisateur.

	Un Guest est renvoyé vers la connexion partagée **avec retour sur la page demandée** : le lien
	reçu par e-mail pointe directement sur un contrat, il doit y ramener après authentification
	(sans quoi la page de connexion le déposerait sur l'accueil du portail équipe, auquel il n'a pas
	accès). Un utilisateur connecté sans le rôle est renvoyé vers l'accueil du site plutôt que vers
	/app : un Website User n'a pas d'accès Desk."""
	user = frappe.session.user
	if user == "Guest":
		chemin = frappe.request.full_path if getattr(frappe, "request", None) else "/signature-accueil"
		chemin = (chemin or "/signature-accueil").rstrip("?")
		# `safe=""` : la query du chemin doit être encodée, sinon le `?name=…` du contrat serait lu
		# comme un paramètre de la page de connexion et le client reviendrait sans son contrat.
		frappe.local.flags.redirect_location = f"/vconnexion?redirect-to={quote(chemin, safe='')}"
		raise frappe.Redirect

	roles = set(frappe.get_roles(user))
	if ROLE_CLIENT not in roles:
		frappe.local.flags.redirect_location = "/"
		raise frappe.Redirect

	full_name, initials = _user_identity(user)
	context.full_width = True
	context.active_page = active_page
	context.title = title
	context.nav_items, context.role_label = _nav_client(roles)
	context.user_full_name = full_name
	context.user_initials = initials
	return user
