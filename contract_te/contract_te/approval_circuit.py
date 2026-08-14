"""Circuit de validation dynamique des demandes contractuelles (ch. 2, Acteur 4).

Le circuit n'est PAS un Workflow figé à N états : il DÉCOULE du score / de la
catégorie de criticité de la demande ET des Contract Rule « Imposer validation ».
Il est matérialisé par des documents `Contract Approval` (un par étape), générés
à l'entrée de la demande en « En validation », puis parcourus séquentiellement.

Décisions du valideur : Valider / Valider sous réserves / Refuser — horodatées et
signées nominativement (champ `decideur`).

Notifications : mêmes canaux que `due_diligence` — Notification Log (cloche) +
frappe.publish_realtime("notification", after_commit=True, user=...) + email
best-effort. Chaque acteur est notifié quand le dossier arrive à son niveau.
"""

import frappe
from frappe import _
from frappe.utils import now_datetime

from contract_te.contract_te import rule_engine

# États de la demande manipulés par le circuit.
ETAT_VALIDATION = "En validation"
ETAT_A_SIGNER = "À signer"
ETAT_REJETEE = "Rejetée"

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
def _implique_donnees_ou_si(cr):
	"""Vrai si la demande touche des données personnelles / des SI (déclenche l'étape RSSI)."""
	if cr.get("categories_donnees"):
		return True
	if cr.get("reglementations"):
		return True
	return bool(cr.get("transferts_internationaux"))


def _etapes_pour_criticite(cr):
	categorie = cr.get("categorie_criticite") or "Faible"
	etapes = list(_CIRCUITS.get(categorie, _CIRCUITS["Faible"]))
	if categorie == "Critique" and _implique_donnees_ou_si(cr):
		etapes.insert(len(etapes) - 1, _ETAPE_RSSI)  # avant la DG
	return etapes


def _etapes_imposees_par_regles(cr):
	"""Étapes de validation supplémentaires issues des Contract Rule « Imposer validation »."""
	etapes = []
	try:
		for rule in rule_engine.get_matching_rules(cr):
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


def build_circuit(cr, force=False):
	"""Génère les `Contract Approval` de la demande `cr`. Idempotent (ne régénère pas si déjà présent).

	Retourne la liste des noms créés (vide si le circuit existait déjà)."""
	existants = frappe.get_all("Contract Approval", filters={"contract_request": cr.name}, pluck="name")
	if existants and not force:
		return []

	etapes = _etapes_pour_criticite(cr) + _etapes_imposees_par_regles(cr)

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
			"contract_request": cr.name,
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
	cr_name = approval.contract_request

	if approval.statut == "Refusé":
		# Refus → toutes les étapes restantes deviennent « Ignoré », la demande passe en Rejetée.
		restantes = frappe.get_all(
			"Contract Approval",
			filters={"contract_request": cr_name, "statut": ["in", ["En attente", "En cours"]]},
			pluck="name",
		)
		for name in restantes:
			if name != approval.name:
				frappe.db.set_value("Contract Approval", name, "statut", "Ignoré")
		_set_demande_state(
			cr_name, ETAT_REJETEE,
			_("Demande rejetée par {0} à l'étape « {1} ».").format(approval.decideur, approval.etape),
		)
		_notifier_demandeur_rejet(cr_name, approval)
		return

	if approval.statut not in _STATUTS_FAVORABLES:
		return

	# Activer la prochaine étape « En attente » (plus petit ordre) et notifier son rôle.
	suivant = frappe.get_all(
		"Contract Approval",
		filters={"contract_request": cr_name, "statut": "En attente"},
		fields=["name"], order_by="ordre asc", limit=1,
	)
	if suivant:
		frappe.db.set_value("Contract Approval", suivant[0].name, "statut", "En cours")
		notify_validateur(frappe.get_doc("Contract Approval", suivant[0].name))
	else:
		_notifier_circuit_complet(cr_name)


def circuit_is_complete(cr_name):
	"""Vrai si toutes les étapes obligatoires ont une décision favorable (aucune en attente / refusée)."""
	steps = frappe.get_all(
		"Contract Approval",
		filters={"contract_request": cr_name, "obligatoire": 1},
		fields=["statut"],
	)
	if not steps:
		return False
	return all(s.statut in _STATUTS_FAVORABLES for s in steps)


def circuit_exists(cr_name):
	return bool(frappe.db.exists("Contract Approval", {"contract_request": cr_name}))


# ----------------------------------------------------------------------
# Helpers état + notifications (canaux identiques à due_diligence)
# ----------------------------------------------------------------------
def _set_demande_state(cr_name, state, message):
	frappe.db.set_value("Contract Request", cr_name, "workflow_state", state)
	frappe.get_doc("Contract Request", cr_name).add_comment("Workflow", message)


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

	cr = frappe.get_doc("Contract Request", approval.contract_request)
	url = frappe.utils.get_url()
	sujet = _("Validation requise — Demande {0} · {1}").format(cr.name, approval.etape)
	corps = (
		"<p>La demande contractuelle ci-dessous requiert votre décision "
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
		"<p><a href='{url}/app/contract-approval/{appr}' "
		"style='background:#0d1b2a;color:#fff;padding:9px 18px;border-radius:6px;"
		"text-decoration:none;font-weight:600;'>Rendre ma décision →</a></p>"
	).format(
		role=approval.role, name=cr.name, objet=cr.objet or "—",
		crit=cr.categorie_criticite or "—", score=cr.score_criticite or 0,
		etape=approval.etape, ordre=approval.ordre, url=url, appr=approval.name,
	)
	_cloche(destinataires, sujet, corps, "Contract Approval", approval.name)


def _notifier_circuit_complet(cr_name):
	cr = frappe.get_doc("Contract Request", cr_name)
	users = _active_users_of_role("CT Manager Juridique") + _active_users_of_role("CT Juriste Senior")
	if cr.juriste_assigne:
		users.append(cr.juriste_assigne)
	_cloche(
		users,
		_("Circuit de validation terminé — Demande {0}").format(cr.name),
		_("<p>Toutes les validations de la demande <b>{0}</b> sont favorables. "
		  "Elle peut être transmise à la signature.</p>").format(cr.name),
		"Contract Request", cr.name,
	)


def _notifier_demandeur_rejet(cr_name, approval):
	cr = frappe.get_doc("Contract Request", cr_name)
	users = set(_active_users_of_role("CT Juriste Senior"))
	if cr.demandeur:
		users.add(cr.demandeur)
	if cr.owner:
		users.add(cr.owner)
	_cloche(
		users,
		_("Demande rejetée — {0}").format(cr.name),
		_("<p>La demande <b>{0}</b> a été <b>rejetée</b> à l'étape « {1} » par {2}.</p>"
		  "<p><b>Motivation :</b> {3}</p>").format(
			cr.name, approval.etape, approval.decideur, approval.argumentaire or "—"),
		"Contract Request", cr.name,
	)
