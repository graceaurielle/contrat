"""Adaptateur d'intégration avec l'app due_diligence (lecture seule — cf. CLAUDE.md).

Seul fichier de contract_te autorisé à référencer due_diligence.

**L'intégration ne va plus que dans un sens : contract_te LIT due_diligence.** Le contrat ne
déclenche plus de mission, n'attend plus de verdict et ne comporte plus d'étape « En Due
Diligence » : on ne fait pas d'analyse due diligence dans un contrat. Ce que le juridique a besoin
de savoir, c'est si le cocontractant qu'on lui présente a **déjà** été instruit ailleurs — et avec
quel résultat. C'est le rôle de `dd_cloturees_pour_tiers()` : un éclairage, jamais un verrou.

Dissociabilité : chaque fonction commence par `is_available()`. Installée seule, contract_te ne
perd aucune fonction — elle n'affiche simplement aucun éclairage, et son cycle de vie contractuel
est complet sans lui.
"""

import functools

import frappe
from frappe import _

# États terminaux du workflow natif « Due Diligence Workflow » (due_diligence/fixtures/workflow.json)
# et décision lisible correspondante. workflow_state est la source fiable : decision_finale n'est
# jamais renseigné automatiquement par le workflow et son option list ne peut représenter ni
# « Rejeté » ni « Sous surveillance continue ».
_ETATS_DD_TERMINAUX = {
	"Clôturé — GO": "GO",
	"Clôturé — NO GO": "NO GO",
	"Clôturé — GO sous réserve": "GO sous réserve",
	"Sous surveillance continue": "GO sous réserve",  # arbitrage validé : traité comme GO sous réserve
	"Rejeté": "NO GO",  # arbitrage validé : traité comme NO GO (tiers bloqué tôt dans le circuit)
}

_ETAT_DEMANDE_SOUMISE = "Soumise au Juridique"

# Rôles prévenus qu'un cocontractant a déjà un dossier de due diligence clôturé. Le juridique, et
# lui seul : c'est une aide à l'instruction, pas une alerte de conformité.
_DESTINATAIRES_ECLAIRAGE = ["CT Juriste Senior", "CT Manager Juridique"]


def is_available():
	return "due_diligence" in frappe.get_installed_apps()


# ------------------------------------------------------------------
# Atterrissage après la connexion partagée /vconnexion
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
# l'entrée « Passer aux contrats » ou, pour un cocontractant, l'onglet « Contrats »).
#
# Dissociabilité : ce correctif vit entièrement dans contract_te et n'est enregistré que par son
# hooks.py. Si contract_te n'est pas installée, aucune enveloppe n'existe et /vconnexion se comporte
# exactement comme avant. Symétriquement, si due_diligence est absente, install_landing_page_patch()
# ne fait rien.
_ATTERRISSAGE_CT = "/contrats"
_ATTERRISSAGE_CLIENT = "/signature-accueil"
_REPLI_DD = "/app"


def _atterrissage_contractuel(user):
	"""Destination contractuelle pour `user`, ou None s'il n'a aucun rôle contract_te.

	Le cocontractant passe en premier : `CT Client` est un Website User sans accès Desk, et il n'a
	rien à faire sur le portefeuille — son espace, c'est la signature. Volontairement limité aux
	rôles contract_te : ni « System Manager » ni « Administrator » ne sont détournés du Desk, qui
	reste leur point d'entrée naturel."""
	from contract_te.portal_common import CT_ROLES, ROLE_CLIENT

	roles = set(frappe.get_roles(user))
	if roles.intersection(CT_ROLES):
		return _ATTERRISSAGE_CT
	if ROLE_CLIENT in roles:
		return _ATTERRISSAGE_CLIENT
	return None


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
# Éclairage : les due diligences déjà clôturées sur un cocontractant
# ------------------------------------------------------------------
# due_diligence n'a pas de référentiel de tiers : la contrepartie examinée par un dossier est
# décrite en clair (DD Request.tiers_nom). contract_te, lui, a un `Tiers` nommé par sa raison
# sociale. Le rapprochement se fait donc sur ces deux clés — le Custom Field `DD Request.tiers`
# (posé par contract_te, renseigné quand quelqu'un rattache explicitement un dossier à un tiers)
# quand il existe, la raison sociale sinon.
_CHAMPS_DD = [
	"name", "workflow_state", "dd_type", "categorie_risque", "score_residuel",
	"reserves", "date_decision", "tiers_nom", "modified",
]


def dd_cloturees_pour_tiers(tiers):
	"""Due diligences **clôturées** connues pour ce Tiers, les plus récentes d'abord.

	Lecture pure : aucune écriture, aucun déclenchement, aucun verrou. Renvoie [] si due_diligence
	n'est pas installée — c'est le cas nominal d'une installation contract_te seule."""
	if not is_available() or not tiers:
		return []

	raison = frappe.db.get_value("Tiers", tiers, "raison_sociale") or tiers

	or_filters = {"tiers_nom": raison}
	if frappe.db.has_column("DD Request", "tiers"):
		or_filters["tiers"] = tiers

	try:
		lignes = frappe.get_all(
			"DD Request",
			filters={"workflow_state": ["in", list(_ETATS_DD_TERMINAUX)]},
			or_filters=or_filters,
			fields=_CHAMPS_DD,
			order_by="date_decision desc, modified desc",
			ignore_permissions=True,
		)
	except Exception:
		# Une évolution de schéma côté due_diligence ne doit pas faire tomber l'écran qui affiche
		# l'éclairage : sans dossier lisible, on n'en affiche aucun.
		frappe.log_error(frappe.get_traceback(), "contract_te — éclairage DD")
		return []

	for l in lignes:
		l["decision"] = _ETATS_DD_TERMINAUX.get(l.workflow_state)
	return lignes


def resume_eclairage(tiers):
	"""Résumé d'un mot pour un bandeau : {nb, decision, dossier, date} ou None.

	La décision retenue est la plus défavorable rencontrée — c'est celle qui doit sauter aux yeux du
	juriste, pas la plus récente."""
	dossiers = dd_cloturees_pour_tiers(tiers)
	if not dossiers:
		return None

	ordre = {"NO GO": 0, "GO sous réserve": 1, "GO": 2}
	pire = min(dossiers, key=lambda d: ordre.get(d.get("decision"), 3))
	return {
		"nb": len(dossiers),
		"decision": pire.get("decision"),
		"dossier": pire.get("name"),
		"date": pire.get("date_decision"),
		"categorie_risque": pire.get("categorie_risque"),
		"score_residuel": pire.get("score_residuel"),
	}


def notifier_eclairage_dd(demande):
	"""Prévient le juridique qu'un cocontractant présenté à l'instruction a déjà un dossier de due
	diligence clôturé. Best-effort : l'échec d'une notification ne bloque pas la demande.

	Le message est délibérément posé **hors du contrat** : c'est une information sur le tiers, pas
	une étape du dossier contractuel."""
	if not is_available() or not demande.get("tiers"):
		return

	resume = resume_eclairage(demande.tiers)
	if not resume:
		return

	from contract_te.contract_te.approval_circuit import _active_users_of_role, _cloche

	destinataires = []
	for role in _DESTINATAIRES_ECLAIRAGE:
		destinataires.extend(_active_users_of_role(role))
	if not destinataires:
		return

	url = frappe.utils.get_url()
	sujet = _("[Contrats] Le tiers {0} a déjà une due diligence clôturée").format(demande.tiers)
	corps = (
		"<p>La demande <b>{demande}</b> ({objet}) porte sur un cocontractant déjà instruit par la "
		"conformité. C'est une information d'instruction : elle n'ouvre aucune étape dans le "
		"contrat et ne conditionne pas sa progression.</p>"
		"<table style='border-collapse:collapse;width:100%;margin:8px 0;font-size:14px;'>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;width:38%;'>Tiers</td>"
		"<td style='padding:6px 10px;'>{tiers}</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Dossiers clôturés</td>"
		"<td style='padding:6px 10px;'>{nb}</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Décision la plus "
		"défavorable</td><td style='padding:6px 10px;font-weight:600;'>{decision}</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Catégorie de risque</td>"
		"<td style='padding:6px 10px;'>{risque}</td></tr>"
		"</table>"
		"<p><a href='{url}/demande?name={demande}' "
		"style='background:#0d1b2a;color:#fff;padding:9px 18px;border-radius:6px;"
		"text-decoration:none;font-weight:600;'>Ouvrir la demande →</a></p>"
	).format(
		demande=demande.name, objet=demande.get("objet") or "—", tiers=demande.tiers,
		nb=resume["nb"], decision=resume["decision"] or "—",
		risque=resume["categorie_risque"] or "—", url=url,
	)
	_cloche(destinataires, sujet, corps, "Contract Request", demande.name)


def maybe_notifier_eclairage(demande):
	"""Appelé depuis ContractRequest : notifie une seule fois, à l'entrée en « Soumise au
	Juridique ». Le doublon est évité par comparaison avec l'état d'avant l'enregistrement."""
	if demande.get("workflow_state") != _ETAT_DEMANDE_SOUMISE:
		return
	avant = demande.get_doc_before_save()
	if avant is not None and avant.get("workflow_state") == _ETAT_DEMANDE_SOUMISE:
		return
	try:
		notifier_eclairage_dd(demande)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "contract_te — notification éclairage DD")


# ------------------------------------------------------------------
# Report d'un résultat DD sur un contrat explicitement rattaché
# ------------------------------------------------------------------
# Il n'existe plus de déclenchement automatique : `DD Request.contrat_lie` n'est renseigné que si
# quelqu'un rattache lui-même un dossier à un contrat. Quand c'est le cas, la clôture du dossier est
# recopiée sur le contrat — toujours en lecture de due_diligence — pour que les Contract Rule
# conditionnées sur `dd_decision` (clauses renforcées sur un « GO sous réserve ») s'appliquent.
def est_dd_cloturee(dd_request_name):
	if not dd_request_name:
		return False
	workflow_state = frappe.db.get_value("DD Request", dd_request_name, "workflow_state")
	return workflow_state in _ETATS_DD_TERMINAUX


def on_dd_updated(doc, method):
	"""Câblé depuis contract_te/hooks.py::doc_events sur DD Request (on_submit,
	on_update_after_submit). Ne touche jamais une DD Request étrangère au module contrat."""
	if not doc.get("contrat_lie"):
		return
	if doc.workflow_state not in _ETATS_DD_TERMINAUX:
		return
	sync_dd_result(doc)


def _set_sync_fields(doc, **fields):
	for fieldname, value in fields.items():
		doc.db_set(fieldname, value, update_modified=False)


def sync_dd_result(dd_doc):
	"""Reporte le résultat clôturé sur le Contract lié, applique les clauses renforcées paramétrées
	via Contract Rule (ch.1, table des conséquences) et relance le moteur de risque contractuel.

	Le résultat est aussi recopié sur la demande d'origine. Ce n'est pas une seconde vérité : c'est
	l'écho dont les Contract Rule ont besoin — leurs conditions s'évaluent sur la demande
	(`rule_engine.evaluate_condition` refuse tout champ absent de son schéma)."""
	if not frappe.db.exists("Contract", dd_doc.contrat_lie):
		return None
	contrat = frappe.get_doc("Contract", dd_doc.contrat_lie)

	resultat = {
		"dd_score": dd_doc.score_residuel,
		"dd_categorie_risque": dd_doc.categorie_risque,
		"dd_decision": _ETATS_DD_TERMINAUX.get(dd_doc.workflow_state),
		"dd_reserves": dd_doc.reserves,
		"dd_date_cloture": frappe.utils.now_datetime(),
	}
	_set_sync_fields(contrat, **resultat)
	if contrat.contract_request:
		demande = frappe.get_doc("Contract Request", contrat.contract_request)
		_set_sync_fields(demande, dd_request=dd_doc.name, **resultat)

	contrat.reload()
	contrat.append_clauses_imposees_depuis_regles()
	_relancer_moteur_risques(contrat)
	return contrat


def _relancer_moteur_risques(contrat):
	"""Déclencheur « Mise à jour DD » du moteur de risques (Phase 5)."""
	from contract_te.contract_te import risk_engine

	risk_engine._safe_evaluer(contrat, "Mise à jour DD")
