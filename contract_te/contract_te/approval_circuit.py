"""Circuit de validation dynamique des contrats (ch. 2, Acteur 4).

Le circuit n'est PAS un Workflow figé à N états : il DÉCOULE de la catégorie de criticité ET des
Contract Rule « Imposer validation ». Il est matérialisé par des documents `Contract Approval` (un
par étape), générés à l'entrée du **contrat** en « En validation », puis parcourus séquentiellement.

Depuis la Phase 12 le circuit porte sur le Contract et non plus sur la Contract Request : on valide
un texte contractuel rédigé, pas un besoin exprimé. La demande, elle, s'arrête à « Prise en charge »
(cf. docs/04-PLAN-REFONTE.md §12.3). Chaque étape conserve un lien `contract_request` — la demande
d'origine reste l'entrée d'historique du dossier — mais c'est `contrat` qui identifie le circuit.

Les critères qui *façonnent* le circuit (criticité, données personnelles, règles) restent lus sur la
demande source pour ceux qui n'existent que là : le contrat ne porte que le résultat de la criticité,
pas les champs de qualification qui l'ont produite (cf. Contract._contexte_regles).

Décisions du valideur : Valider / Valider sous réserves / Refuser — horodatées et
signées nominativement (champ `decideur`).

Notifications : mêmes canaux que `due_diligence` — Notification Log (cloche) +
frappe.publish_realtime("notification", after_commit=True, user=...) + email
best-effort. Chaque acteur est notifié quand le dossier arrive à son niveau.
"""

import frappe
from frappe import _

from contract_te.contract_te import rule_engine

# États du contrat manipulés par le circuit (Contract Lifecycle Workflow).
ETAT_VALIDATION = "En validation"
ETAT_A_SIGNER = "En attente de signature"
ETAT_REJETE = "Rejeté"

# Circuit de base par catégorie de criticité (ch. 4 : seuil Critique ≥ 75).
# Chaque étape = (rôle valideur, libellé). L'ordre de la liste = l'ordre du circuit.
_CIRCUITS = {
	"Faible": [
		("CT Juriste Senior", "Validation juridique"),
	],
	"Modérée": [
		("CT Juriste Senior", "Validation juridique"),
		("CT Manager Juridique", "Validation hiérarchique juridique"),
	],
	"Élevée": [
		("CT Juriste Senior", "Validation juridique"),
		("CT Manager Juridique", "Validation hiérarchique juridique"),
		("DD Manager Compliance", "Validation Compliance"),
		("DD Financier", "Validation financière"),
	],
	"Critique": [
		("CT Juriste Senior", "Validation juridique"),
		("CT Manager Juridique", "Validation hiérarchique juridique"),
		("DD Manager Compliance", "Validation Compliance"),
		("DD Financier", "Validation financière"),
		("DD DG", "Validation Direction Générale"),
	],
}

# Étape cybersécurité, insérée juste avant la DG pour un circuit Critique
# impliquant des données personnelles ou des systèmes d'information (ch. 2 : « DD RSSI si données/SI »).
_ETAPE_RSSI = ("DD RSSI", "Revue cybersécurité")

_STATUTS_DECIDES = {"Validé", "Validé sous réserves", "Refusé", "Ignoré"}
_STATUTS_FAVORABLES = {"Validé", "Validé sous réserves"}


# ----------------------------------------------------------------------
# Construction du circuit
# ----------------------------------------------------------------------
def _qualification(contrat):
	"""Document sur lequel s'évaluent les critères de qualification (demande source, augmentée des
	`dd_*` du contrat). None si le contrat n'a pas de demande — le circuit se réduit alors au socle
	dicté par la criticité, sans étape RSSI ni étape imposée par règle."""
	if hasattr(contrat, "_contexte_regles"):
		return contrat._contexte_regles()
	if not contrat.get("contract_request"):
		return None
	return frappe.get_doc("Contract Request", contrat.contract_request)


def _implique_donnees_ou_si(qualif):
	"""Vrai si le dossier touche des données personnelles / des SI (déclenche l'étape RSSI)."""
	if qualif is None:
		return False
	if qualif.get("categories_donnees"):
		return True
	if qualif.get("reglementations"):
		return True
	return bool(qualif.get("transferts_internationaux"))


def _etapes_pour_criticite(contrat, qualif):
	categorie = contrat.get("categorie_criticite") or "Faible"
	etapes = list(_CIRCUITS.get(categorie, _CIRCUITS["Faible"]))
	if categorie == "Critique" and _implique_donnees_ou_si(qualif):
		etapes.insert(len(etapes) - 1, _ETAPE_RSSI)  # avant la DG
	return etapes


def _etapes_imposees_par_regles(qualif):
	"""Étapes de validation supplémentaires issues des Contract Rule « Imposer validation »."""
	etapes = []
	if qualif is None:
		return etapes
	try:
		for rule in rule_engine.get_matching_rules(qualif):
			for action in (rule.actions or []):
				if (
					action.type_action == "Imposer validation"
					and action.cible_doctype == "Role"
					and action.cible
				):
					etapes.append((action.cible, _("Validation imposée : {0}").format(rule.nom_regle)))
	except Exception:
		frappe.log_error(frappe.get_traceback(), "contract_te.approval_circuit — évaluation des règles")
	return etapes


def build_circuit(contrat, force=False):
	"""Génère les `Contract Approval` du contrat `contrat`. Idempotent (ne régénère pas si déjà présent).

	Retourne la liste des noms créés (vide si le circuit existait déjà)."""
	existants = frappe.get_all("Contract Approval", filters={"contrat": contrat.name}, pluck="name")
	if existants and not force:
		return []

	qualif = _qualification(contrat)
	etapes = _etapes_pour_criticite(contrat, qualif) + _etapes_imposees_par_regles(qualif)

	# Déduplication par rôle en conservant l'ordre d'apparition.
	vus, ordonnees = set(), []
	for role, libelle in etapes:
		if role in vus:
			continue
		if not frappe.db.exists("Role", role):
			frappe.log_error(f"Rôle valideur inconnu, étape ignorée : {role}", "contract_te.approval_circuit")
			continue
		vus.add(role)
		ordonnees.append((role, libelle))

	noms = []
	for i, (role, libelle) in enumerate(ordonnees, start=1):
		appr = frappe.get_doc({
			"doctype": "Contract Approval",
			"contrat": contrat.name,
			"contract_request": contrat.get("contract_request"),
			"ordre": i,
			"etape": libelle,
			"role": role,
			"obligatoire": 1,
			"statut": "En cours" if i == 1 else "En attente",
		})
		appr.flags.from_circuit = True
		appr.insert(ignore_permissions=True)
		noms.append(appr.name)

	if noms:
		notify_validateur(frappe.get_doc("Contract Approval", noms[0]))
	return noms


# ----------------------------------------------------------------------
# Avancement du circuit (appelé après chaque décision)
# ----------------------------------------------------------------------
def advance_circuit(approval):
	"""Fait avancer le circuit après la décision rendue sur `approval`."""
	contrat_name = approval.contrat

	if approval.statut == "Refusé":
		# Refus → toutes les étapes restantes deviennent « Ignoré », le contrat passe en Rejeté.
		restantes = frappe.get_all(
			"Contract Approval",
			filters={"contrat": contrat_name, "statut": ["in", ["En attente", "En cours"]]},
			pluck="name",
		)
		for name in restantes:
			if name != approval.name:
				frappe.db.set_value("Contract Approval", name, "statut", "Ignoré")
		_set_contrat_state(
			contrat_name, ETAT_REJETE,
			_("Contrat rejeté par {0} à l'étape « {1} ».").format(approval.decideur, approval.etape),
		)
		_notifier_demandeur_rejet(contrat_name, approval)
		return

	if approval.statut not in _STATUTS_FAVORABLES:
		return

	# Activer la prochaine étape « En attente » (plus petit ordre) et notifier son rôle.
	suivant = frappe.get_all(
		"Contract Approval",
		filters={"contrat": contrat_name, "statut": "En attente"},
		fields=["name"], order_by="ordre asc", limit=1,
	)
	if suivant:
		frappe.db.set_value("Contract Approval", suivant[0].name, "statut", "En cours")
		notify_validateur(frappe.get_doc("Contract Approval", suivant[0].name))
	else:
		_notifier_circuit_complet(contrat_name)


def circuit_is_complete(contrat_name):
	"""Vrai si toutes les étapes obligatoires ont une décision favorable (aucune en attente / refusée)."""
	steps = frappe.get_all(
		"Contract Approval",
		filters={"contrat": contrat_name, "obligatoire": 1},
		fields=["statut"],
	)
	if not steps:
		return False
	return all(s.statut in _STATUTS_FAVORABLES for s in steps)


def circuit_exists(contrat_name):
	return bool(frappe.db.exists("Contract Approval", {"contrat": contrat_name}))


# ----------------------------------------------------------------------
# Helpers état + notifications (canaux identiques à due_diligence)
# ----------------------------------------------------------------------
def _set_contrat_state(contrat_name, state, message):
	"""Bascule d'état décidée par le circuit lui-même — un refus ne passe pas par une transition de
	workflow, personne ne « clique » dessus. On écrit donc `statut` directement, comme le faisait la
	version demande de ce module."""
	frappe.db.set_value("Contract", contrat_name, "statut", state)
	frappe.get_doc("Contract", contrat_name).add_comment("Workflow", message)


def _active_users_of_role(role):
	membres = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent")
	if not membres:
		return []
	return frappe.get_all("User", filters={"name": ["in", membres], "enabled": 1}, pluck="name")


def _cloche(users, sujet, corps, document_type, document_name, email=True):
	"""Cloche desk (Notification Log) + push realtime + email best-effort."""
	users = [u for u in set(users) if u and u != "Administrator"]
	if not users:
		return
	for user in users:
		try:
			frappe.get_doc({
				"doctype": "Notification Log",
				"subject": sujet,
				"email_content": corps,
				"for_user": user,
				"from_user": frappe.session.user,
				"document_type": document_type,
				"document_name": document_name,
				"type": "Alert",
			}).insert(ignore_permissions=True)
			frappe.publish_realtime("notification", after_commit=True, user=user)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"contract_te — cloche {user}")
	if email:
		try:
			frappe.sendmail(recipients=users, subject=sujet, message=corps, now=True)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "contract_te — email notification")


def notify_validateur(approval):
	"""Notifie l'acteur (ou les membres du rôle) dont c'est le tour de décider."""
	if approval.valideur:
		destinataires = [approval.valideur]
	else:
		destinataires = _active_users_of_role(approval.role)
	if not destinataires:
		return

	ctr = frappe.get_doc("Contract", approval.contrat)
	url = frappe.utils.get_url()
	sujet = _("Validation requise — Contrat {0} · {1}").format(ctr.name, approval.etape)
	corps = (
		"<p>Le contrat ci-dessous requiert votre décision "
		"(rôle&nbsp;: <b>{role}</b>).</p>"
		"<table style='border-collapse:collapse;width:100%;margin:8px 0;font-size:14px;'>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;width:38%;'>Référence</td>"
		"<td style='padding:6px 10px;'>{name}</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Objet</td>"
		"<td style='padding:6px 10px;'>{objet}</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Criticité</td>"
		"<td style='padding:6px 10px;'>{crit} ({score} pts)</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Étape</td>"
		"<td style='padding:6px 10px;font-weight:600;color:#0d1b2a;'>{etape} (n°{ordre})</td></tr>"
		"</table>"
		"<p><a href='{url}/contrats-validations' "
		"style='background:#0d1b2a;color:#fff;padding:9px 18px;border-radius:6px;"
		"text-decoration:none;font-weight:600;'>Rendre ma décision →</a></p>"
	).format(
		role=approval.role, name=ctr.name, objet=ctr.intitule_officiel or "—",
		crit=ctr.categorie_criticite or "—", score=ctr.score_criticite or 0,
		etape=approval.etape, ordre=approval.ordre, url=url,
	)
	_cloche(destinataires, sujet, corps, "Contract Approval", approval.name)


def _notifier_circuit_complet(contrat_name):
	ctr = frappe.get_doc("Contract", contrat_name)
	users = _active_users_of_role("CT Manager Juridique") + _active_users_of_role("CT Juriste Senior")
	if ctr.juriste_assigne:
		users.append(ctr.juriste_assigne)
	_cloche(
		users,
		_("Circuit de validation terminé — Contrat {0}").format(ctr.name),
		_("<p>Toutes les validations du contrat <b>{0}</b> sont favorables. "
		  "Il peut être transmis à la signature.</p>").format(ctr.name),
		"Contract", ctr.name,
	)


def _notifier_demandeur_rejet(contrat_name, approval):
	ctr = frappe.get_doc("Contract", contrat_name)
	users = set(_active_users_of_role("CT Juriste Senior"))
	if ctr.demandeur:
		users.add(ctr.demandeur)
	if ctr.juriste_assigne:
		users.add(ctr.juriste_assigne)
	if ctr.owner:
		users.add(ctr.owner)
	_cloche(
		users,
		_("Contrat rejeté — {0}").format(ctr.name),
		_("<p>Le contrat <b>{0}</b> a été <b>rejeté</b> à l'étape « {1} » par {2}.</p>"
		  "<p><b>Motivation :</b> {3}</p>").format(
			ctr.name, approval.etape, approval.decideur, approval.argumentaire or "—"),
		"Contract", ctr.name,
	)
