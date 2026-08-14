"""Adaptateur d'intégration avec l'app due_diligence (lecture seule — cf. CLAUDE.md).

Seul fichier de contract_te autorisé à référencer due_diligence. Aucune logique de scoring, de
questionnaire ou de workflow DD n'est dupliquée ici : ce module se contente de déclencher des
missions DD (sens 1, §5.3) et de consommer leur résultat (sens 2, §5.4).
"""

import functools

import frappe
from frappe import _

# Sens 2 — états terminaux du workflow natif « Due Diligence Workflow »
# (due_diligence/fixtures/workflow.json) et décision contract_te correspondante. workflow_state
# est la source fiable : decision_finale n'est jamais renseigné automatiquement par le workflow
# et son option list ne peut représenter ni « Rejeté » ni « Sous surveillance continue ».
_ETATS_DD_TERMINAUX = {
	"Clôturé — GO": "GO",
	"Clôturé — NO GO": "NO GO",
	"Clôturé — GO sous réserve": "GO sous réserve",
	"Sous surveillance continue": "GO sous réserve",  # arbitrage validé : traité comme GO sous réserve
	"Rejeté": "NO GO",  # arbitrage validé : traité comme NO GO (tiers bloqué tôt dans le circuit)
}


def is_available():
	return "due_diligence" in frappe.get_installed_apps()


# ------------------------------------------------------------------
# Sens 1 bis : atterrissage après la connexion partagée /vconnexion
# ------------------------------------------------------------------
# /vconnexion ne décide pas de la destination : après authentification le navigateur passe par
# /vpost-connexion, qui délègue à due_diligence.www.vconnexion.default_landing_page(). Cette
# fonction ne connaît que les rôles DD et renvoie « /app » (le Desk) pour tout le reste — un
# porteur de rôle CT sans rôle DD atterrissait donc dans le Desk au lieu du portail contractuel.
#
# due_diligence restant en LECTURE SEULE (cf. CLAUDE.md), on ne l'édite pas : contract_te enveloppe
# la fonction au moment du démarrage de la requête (hook before_request). L'enveloppe est passive —
# elle ne remplace QUE le repli « /app », et laisse intacte toute destination DD (un profil mixte
# DD+CT continue d'arriver sur son portail DD, où le hook update_website_context lui affiche déjà
# l'entrée « Passer aux contrats »).
#
# Dissociabilité : ce correctif vit entièrement dans contract_te et n'est enregistré que par son
# hooks.py. Si contract_te n'est pas installée, aucune enveloppe n'existe et /vconnexion se comporte
# exactement comme avant. Symétriquement, si due_diligence est absente, install_landing_page_patch()
# ne fait rien.
_ATTERRISSAGE_CT = "/contrats"
_REPLI_DD = "/app"


def _atterrissage_contractuel(user):
	"""Destination portail contractuel pour `user`, ou None s'il n'a aucun rôle CT.

	Volontairement limité aux rôles CT_ROLES : ni « System Manager » ni « Administrator » ne sont
	détournés du Desk, qui reste leur point d'entrée naturel."""
	from contract_te.portal_common import CT_ROLES

	roles = set(frappe.get_roles(user))
	return _ATTERRISSAGE_CT if roles.intersection(CT_ROLES) else None


def install_landing_page_patch():
	"""Hook `before_request` : enveloppe default_landing_page(). Idempotent et sans effet si
	due_diligence n'est pas installée sur le site."""
	if not is_available():
		return

	try:
		from due_diligence.www import vconnexion
	except Exception:
		return

	original = getattr(vconnexion, "default_landing_page", None)
	if original is None or getattr(original, "_contract_te_patched", False):
		return

	@functools.wraps(original)
	def default_landing_page(user):
		destination = original(user)
		if destination == _REPLI_DD:
			return _atterrissage_contractuel(user) or destination
		return destination

	default_landing_page._contract_te_patched = True
	vconnexion.default_landing_page = default_landing_page


# ------------------------------------------------------------------
# Sens 2 bis : clients déjà connus de due_diligence (lecture seule)
# ------------------------------------------------------------------
# due_diligence ne possède aucun référentiel de tiers : les champs tiers_* d'une DD Request
# décrivent la contrepartie *examinée* par ce dossier, pas le client. Le client, lui, est un
# utilisateur porteur du rôle DD Client (DD Request.client_user) et s'affiche partout côté DD par
# son nom — User.full_name, cf. due_diligence/www/cidentification.py. C'est ce nom que le portail
# contractuel propose ; l'utilisateur ne devient un Tiers qu'à la sélection (api.importer_tiers_dd).
_ROLE_CLIENT_DD = "DD Client"


def clients_connus():
	"""Clients de due_diligence : [{nom, email}], triés par nom, dédoublonnés par nom.

	L'e-mail est la clé stable transmise par le portail ; le nom (full_name, à défaut l'e-mail) est
	ce qui s'affiche et ce qui deviendra la raison sociale du Tiers.
	Renvoie [] si due_diligence n'est pas installée (les deux apps restent dissociables)."""
	if not is_available():
		return []

	emails = frappe.get_all("Has Role", filters={"role": _ROLE_CLIENT_DD, "parenttype": "User"},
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


def clients_dd_non_materialises():
	"""Clients DD pour lesquels aucun Tiers ne porte encore ce nom.

	Tiers est nommé par `field:raison_sociale` : le nom du document EST la raison sociale."""
	deja = set(frappe.get_all("Tiers", pluck="name"))
	return [c for c in clients_connus() if c["nom"] not in deja]


def fiche_client_dd(email):
	"""Fiche d'un client DD à partir de son e-mail, ou None. Source unique de l'import : le
	navigateur n'envoie que l'e-mail, jamais le nom qu'il affiche."""
	email = (email or "").strip()
	return next((c for c in clients_connus() if c["email"] == email), None)


# ------------------------------------------------------------------
# Sens 1 : contract_te -> due_diligence (déclenchement, §5.3)
# ------------------------------------------------------------------
def _resoudre_declenchement_dd(contract_request):
	"""Un seul passage sur les Contract Rule actives dont les conditions sont satisfaites.

	Aucun critère de déclenchement n'est codé en dur : tout vient des actions « Déclencher DD »
	paramétrées en Contract Rule (fixtures/contract_rule.json). Renvoie (motifs, niveau, dd_type_cible)."""
	from contract_te.contract_te import rule_engine

	motifs = []
	niveau = "Standard"
	dd_type_cible = None
	for rule in rule_engine.get_matching_rules(contract_request):
		for action in rule.actions:
			if action.type_action != "Déclencher DD":
				continue
			motifs.append(rule.name)
			if action.valeur == "Renforcée":
				niveau = "Renforcée"
			if not dd_type_cible and action.cible_doctype == "DD Type" and action.cible:
				dd_type_cible = action.cible
	return motifs, niveau, dd_type_cible


def should_trigger_dd(contract_request):
	"""§5.3 : (déclenchement, motifs, niveau Standard/Renforcée)."""
	motifs, niveau, _dd_type_cible = _resoudre_declenchement_dd(contract_request)
	return (bool(motifs), motifs, niveau)


def _has_personal_data(contract_request):
	return 1 if contract_request.get("categories_donnees") else 0


def _contexte_contractuel(contract_request, niveau):
	parties = [contract_request.objet]
	if contract_request.montant_total_engagement:
		parties.append(frappe.utils.fmt_money(
			contract_request.montant_total_engagement, currency=contract_request.devise))
	if contract_request.duree_mois:
		parties.append(_("{0} mois").format(contract_request.duree_mois))
	if contract_request.pays_hebergement:
		parties.append(contract_request.pays_hebergement)
	if contract_request.tiers:
		parties.append(contract_request.tiers)
	parties.append(_("Niveau demandé : {0}").format(niveau))
	return " | ".join(str(p) for p in parties if p)


def create_dd_mission(contract_request):
	"""Idempotent : ne recrée jamais de mission si contract_request.dd_request est déjà renseigné."""
	if not is_available():
		frappe.log_error("due_diligence non installée", "contract_te")
		return None
	if contract_request.get("dd_request"):
		return contract_request.dd_request

	motifs, niveau, dd_type_cible = _resoudre_declenchement_dd(contract_request)
	dd_type = dd_type_cible or frappe.db.get_value(
		"Contract DD Mapping", {"categorie_contrat": contract_request.categorie_contrat}, "dd_type"
	)
	if not dd_type:
		frappe.log_error(
			"Aucun DD Type résolu (ni Contract Rule, ni Contract DD Mapping) pour {0}".format(
				contract_request.name),
			"contract_te.integrations.due_diligence",
		)
		return None

	contexte = _contexte_contractuel(contract_request, niveau)

	dd = frappe.new_doc("DD Request")
	dd.dd_type = dd_type
	dd.tiers = contract_request.tiers
	dd.tiers_montant_contrat = contract_request.montant_total_engagement
	dd.donnees_personnelles = _has_personal_data(contract_request)
	dd.contrat_lie = contract_request.name
	dd.source_module = "Gestion Contractuelle"
	dd.contexte_contractuel = contexte
	# Champs obligatoires du questionnaire DD Request natif, non couverts par le squelette de la
	# fiche de cadrage : la mission étant déclenchée automatiquement (aucune saisie humaine côté DD
	# Client), on renseigne des valeurs par défaut prudentes plutôt que d'inventer une caractérisation
	# stratégique/urgente que rien dans Contract Request ne permet d'établir (cf. rapport de phase).
	dd.demandeur_nom = frappe.utils.get_fullname(contract_request.demandeur) or contract_request.demandeur
	dd.relation_description = contexte
	dd.relation_objectif_metier = contract_request.objet
	dd.relation_justification_choix = _(
		"Mission créée automatiquement depuis le module Gestion Contractuelle, à l'entrée en Due "
		"Diligence de la demande {0}."
	).format(contract_request.name)
	dd.relation_strategique = "Non"
	dd.relation_urgence = "Non"
	dd.insert(ignore_permissions=True)

	contract_request.db_set("dd_request", dd.name)
	return dd.name


# ------------------------------------------------------------------
# Sens 2 : due_diligence -> contract_te (retour du résultat, §5.4)
# ------------------------------------------------------------------
def est_dd_cloturee(dd_request_name):
	if not dd_request_name:
		return False
	workflow_state = frappe.db.get_value("DD Request", dd_request_name, "workflow_state")
	return workflow_state in _ETATS_DD_TERMINAUX


def has_active_derogation(contract_request_name):
	return bool(frappe.db.exists("Contract Derogation", {
		"contract_request": contract_request_name,
		"statut": "Active",
	}))


def on_dd_updated(doc, method):
	"""Câblé depuis contract_te/hooks.py::doc_events sur DD Request (on_submit,
	on_update_after_submit). Ne touche jamais une DD Request étrangère au module contrat."""
	if not doc.get("contrat_lie"):
		return
	if doc.workflow_state not in _ETATS_DD_TERMINAUX:
		return
	sync_dd_result(doc)


def _set_sync_fields(contract_request, **fields):
	for fieldname, value in fields.items():
		contract_request.db_set(fieldname, value, update_modified=False)


def sync_dd_result(dd_doc):
	"""Reporte le résultat clôturé sur la Contract Request liée, applique les clauses renforcées
	paramétrées via Contract Rule (ch.1, table des conséquences) et relance le moteur de risque
	contractuel (point d'ancrage Phase 4/5)."""
	contract_request = frappe.get_doc("Contract Request", dd_doc.contrat_lie)

	_set_sync_fields(
		contract_request,
		dd_score=dd_doc.score_residuel,
		dd_categorie_risque=dd_doc.categorie_risque,
		dd_decision=_ETATS_DD_TERMINAUX.get(dd_doc.workflow_state),
		dd_reserves=dd_doc.reserves,
		dd_date_cloture=frappe.utils.now_datetime(),
	)
	contract_request.reload()
	contract_request.append_clauses_imposees_depuis_regles()
	_relancer_moteur_risques(contract_request)
	return contract_request


def _relancer_moteur_risques(contract_request):
	"""Déclencheur « Mise à jour DD » du moteur de risques (Phase 5).

	La Due Diligence se clôture souvent AVANT qu'un Contract existe (la demande est encore dans son
	circuit). On ne recalcule donc le risque que si un Contract est déjà rattaché à la demande ;
	sinon la première évaluation aura lieu au déclencheur « Création » du Contract."""
	from contract_te.contract_te import risk_engine

	contrats = frappe.get_all("Contract", filters={"contract_request": contract_request.name}, pluck="name")
	for name in contrats:
		risk_engine._safe_evaluer(frappe.get_doc("Contract", name), "Mise à jour DD")
