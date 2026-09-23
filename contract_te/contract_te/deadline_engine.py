"""Moteur d'échéances & obligations contractuelles (Phase 6).

Deux volets, pilotés par une tâche quotidienne (scheduler_events["daily"]) :
  1. Échéances (Contract Deadline) : alertes anticipées aux paliers J-180/120/90/60/30 (cadence
     imposée par le scaffolding via les marqueurs `alerte_jXXX`), idempotentes et rejouables sans
     double envoi ; passage automatique en « Échue » une fois la date dépassée.
  2. Obligations (Contract Obligation) : bascule en « En retard » quand la date d'exécution est
     passée, notification du responsable ; génération de l'occurrence suivante pour les obligations
     récurrentes à leur exécution.

De plus, les échéances « Fin de contrat » / « Dénonciation tacite » sont générées automatiquement
depuis les dates du Contract (idempotent), en complément de la saisie manuelle.

Notifications : mêmes canaux que le circuit de validation (Notification Log + realtime + email),
réutilisés depuis approval_circuit pour ne pas dupliquer la logique d'envoi.
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, date_diff, getdate, nowdate

from contract_te.contract_te.approval_circuit import _active_users_of_role, _cloche

# Paliers d'alerte (jours avant échéance -> champ marqueur d'idempotence), du plus lointain au plus proche.
PALIERS = [
	(180, "alerte_j180"),
	(120, "alerte_j120"),
	(90, "alerte_j90"),
	(60, "alerte_j60"),
	(30, "alerte_j30"),
]

_STATUTS_ECHEANCE_ACTIFS = ["À venir", "Alertée"]
_STATUTS_OBLIGATION_OUVERTS = ["À faire", "En cours"]

# Fréquence -> pas en mois pour la génération de l'occurrence suivante.
_FREQ_MOIS = {"Mensuelle": 1, "Trimestrielle": 3, "Semestrielle": 6, "Annuelle": 12}

# Escalade vers le Manager Juridique (les niveaux diffèrent selon le champ : niveau de risque du
# Contract au masculin, criticité de l'obligation au féminin).
_NIVEAUX_RISQUE_ESCALADE = {"Élevé", "Critique"}
_CRITICITES_ESCALADE = {"Élevée", "Critique"}


# ----------------------------------------------------------------------
# Tâche quotidienne (point d'entrée scheduler)
# ----------------------------------------------------------------------
def run_daily():
	"""Point d'entrée du scheduler (quotidien). Testable en appel direct."""
	traiter_echeances()
	traiter_obligations()


# ----------------------------------------------------------------------
# Volet 1 — Échéances
# ----------------------------------------------------------------------
def traiter_echeances():
	aujourd = nowdate()
	noms = frappe.get_all(
		"Contract Deadline",
		filters={"statut": ["in", _STATUTS_ECHEANCE_ACTIFS], "date_echeance": ["is", "set"]},
		pluck="name",
	)
	for name in noms:
		try:
			_traiter_une_echeance(name, aujourd)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "contract_te.deadline_engine — échéance")


def _traiter_une_echeance(name, aujourd):
	deadline = frappe.get_doc("Contract Deadline", name)
	jours = date_diff(deadline.date_echeance, aujourd)  # > 0 = à venir

	if jours < 0:
		frappe.db.set_value("Contract Deadline", name, "statut", "Échue")
		return

	# Paliers franchis (jours restants ≤ seuil) et pas encore alertés.
	franchis = [(seuil, champ) for seuil, champ in PALIERS if jours <= seuil and not deadline.get(champ)]
	if not franchis:
		return

	# On notifie une seule fois, pour le palier le plus proche franchi (évite le spam si l'échéance
	# est créée tardivement) ; on marque tous les paliers franchis comme envoyés (idempotence).
	seuil_notif = min(seuil for seuil, _champ in franchis)
	_alerter_echeance(deadline, seuil_notif, jours)

	updates = {champ: 1 for _seuil, champ in franchis}
	updates["statut"] = "Alertée"
	frappe.db.set_value("Contract Deadline", name, updates)


def _destinataires_echeance(deadline):
	users = list(_active_users_of_role("CT Contract Manager"))
	# Depuis la Phase 12 le juriste en charge est porté par le contrat lui-même : plus besoin de
	# repasser par la demande, et un contrat sans demande d'origine est couvert lui aussi.
	juriste, niveau = frappe.db.get_value(
		"Contract", deadline.contrat, ["juriste_assigne", "niveau_risque_courant"])
	if juriste:
		users.append(juriste)
	if niveau in _NIVEAUX_RISQUE_ESCALADE:
		users += _active_users_of_role("CT Manager Juridique")
	return users


def _alerter_echeance(deadline, seuil, jours):
	url = frappe.utils.get_url()
	sujet = _("Échéance contractuelle J-{0} — {1} · {2}").format(
		seuil, deadline.contrat, deadline.type_echeance or _("Échéance"))
	corps = (
		"<p>Une échéance contractuelle approche (dans <b>{jours} jour(s)</b>).</p>"
		"<table style='border-collapse:collapse;width:100%;margin:8px 0;font-size:14px;'>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;width:38%;'>Contrat</td>"
		"<td style='padding:6px 10px;'>{contrat}</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Type</td>"
		"<td style='padding:6px 10px;'>{type}</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Date d'échéance</td>"
		"<td style='padding:6px 10px;font-weight:600;color:#0d1b2a;'>{date}</td></tr>"
		"</table>"
		"<p><a href='{url}/app/contract-deadline/{name}' "
		"style='background:#0d1b2a;color:#fff;padding:9px 18px;border-radius:6px;"
		"text-decoration:none;font-weight:600;'>Ouvrir l'échéance →</a></p>"
	).format(
		jours=jours, contrat=deadline.contrat, type=deadline.type_echeance or "—",
		date=frappe.utils.formatdate(deadline.date_echeance), url=url, name=deadline.name,
	)
	_cloche(_destinataires_echeance(deadline), sujet, corps, "Contract Deadline", deadline.name)


# ----------------------------------------------------------------------
# Volet 2 — Obligations
# ----------------------------------------------------------------------
def traiter_obligations():
	aujourd = nowdate()
	noms = frappe.get_all(
		"Contract Obligation",
		filters={"statut": ["in", _STATUTS_OBLIGATION_OUVERTS], "date_execution": ["<", aujourd]},
		pluck="name",
	)
	for name in noms:
		try:
			obl = frappe.get_doc("Contract Obligation", name)
			frappe.db.set_value("Contract Obligation", name, "statut", "En retard")
			_alerter_obligation_retard(obl)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "contract_te.deadline_engine — obligation")


def _destinataires_obligation(obl):
	if obl.responsable:
		users = [obl.responsable]
	else:
		users = list(_active_users_of_role("CT Contract Manager"))
	if obl.criticite in _CRITICITES_ESCALADE:
		users += _active_users_of_role("CT Manager Juridique")
	return users


def _alerter_obligation_retard(obl):
	url = frappe.utils.get_url()
	sujet = _("Obligation en retard — {0} · {1}").format(obl.contrat, obl.libelle)
	corps = (
		"<p>L'obligation contractuelle suivante est <b>en retard</b> "
		"(échéance d'exécution dépassée).</p>"
		"<table style='border-collapse:collapse;width:100%;margin:8px 0;font-size:14px;'>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;width:38%;'>Contrat</td>"
		"<td style='padding:6px 10px;'>{contrat}</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Obligation</td>"
		"<td style='padding:6px 10px;'>{libelle}</td></tr>"
		"<tr><td style='padding:6px 10px;font-weight:600;color:#64748b;'>Date prévue</td>"
		"<td style='padding:6px 10px;font-weight:600;color:#0d1b2a;'>{date}</td></tr>"
		"</table>"
		"<p><a href='{url}/app/contract-obligation/{name}' "
		"style='background:#0d1b2a;color:#fff;padding:9px 18px;border-radius:6px;"
		"text-decoration:none;font-weight:600;'>Ouvrir l'obligation →</a></p>"
	).format(
		contrat=obl.contrat, libelle=obl.libelle,
		date=frappe.utils.formatdate(obl.date_execution) if obl.date_execution else "—",
		url=url, name=obl.name,
	)
	_cloche(_destinataires_obligation(obl), sujet, corps, "Contract Obligation", obl.name)


def on_obligation_updated(doc, method):
	"""Génère l'occurrence suivante d'une obligation récurrente au moment de son exécution.

	Câblé sur Contract Obligation.on_update. Idempotent : ne recrée pas une occurrence déjà présente."""
	if not doc.has_value_changed("statut") or doc.statut != "Exécutée":
		return
	pas_mois = _FREQ_MOIS.get(doc.frequence)
	if not pas_mois or not doc.date_execution:
		return
	prochaine = add_months(getdate(doc.date_execution), pas_mois)
	if frappe.db.exists("Contract Obligation", {
		"contrat": doc.contrat, "libelle": doc.libelle, "date_execution": prochaine,
	}):
		return
	frappe.get_doc({
		"doctype": "Contract Obligation",
		"libelle": doc.libelle,
		"contrat": doc.contrat,
		"clause_source": doc.clause_source,
		"partie": doc.partie,
		"responsable": doc.responsable,
		"date_execution": prochaine,
		"frequence": doc.frequence,
		"criticite": doc.criticite,
		"statut": "À faire",
		"preuves_attendues": doc.preuves_attendues,
		"consequences_non_respect": doc.consequences_non_respect,
	}).insert(ignore_permissions=True)


# ----------------------------------------------------------------------
# Auto-génération des échéances depuis les dates du Contract
# ----------------------------------------------------------------------
def generer_echeances_contrat(contract):
	"""Crée (idempotent) les échéances déductibles des dates du Contract :
	  - « Fin de contrat » à date_expiration ;
	  - « Dénonciation tacite » à date_expiration − preavis_jours si renouvellement tacite."""
	if not contract.get("date_expiration"):
		return
	_assurer_echeance(contract.name, "Fin de contrat", contract.date_expiration)

	cr_name = contract.get("contract_request")
	if not cr_name:
		return
	cr = frappe.db.get_value(
		"Contract Request", cr_name, ["renouvellement_tacite", "preavis_jours"], as_dict=True)
	if cr and cr.renouvellement_tacite and cr.preavis_jours:
		date_denonciation = add_days(getdate(contract.date_expiration), -int(cr.preavis_jours))
		_assurer_echeance(contract.name, "Dénonciation tacite", date_denonciation)


def _assurer_echeance(contrat, type_echeance, date_echeance):
	if frappe.db.exists("Contract Deadline", {
		"contrat": contrat, "type_echeance": type_echeance, "date_echeance": date_echeance,
	}):
		return
	frappe.get_doc({
		"doctype": "Contract Deadline",
		"contrat": contrat,
		"type_echeance": type_echeance,
		"date_echeance": date_echeance,
		"statut": "À venir",
	}).insert(ignore_permissions=True)


def on_contract_saved(doc, method):
	"""Câblé sur Contract (after_insert / on_update / on_update_after_submit)."""
	try:
		generer_echeances_contrat(doc)
	except Exception:
		frappe.log_error(frappe.get_traceback(), "contract_te.deadline_engine — génération échéances")
