import frappe
from frappe.utils import getdate, nowdate

from contract_te.api import peut_suivre_execution
from contract_te.contract_te.permissions import filtre_contrat, perimetre_contrats
from contract_te.portal_common import base_context

login_required = True
no_cache = 1

_STATUTS = ["À faire", "En cours", "Exécutée", "En retard", "Non exécutée"]
_STATUTS_TERMINES = {"Exécutée", "Non exécutée"}
_PILL = {
	"Exécutée": "ok", "Non exécutée": "ko", "En retard": "ko",
	"En cours": "cur", "À faire": "wait",
}


def get_context(context):
	base_context(context, active_page="contrats-obligations", title="Obligations contractuelles")

	user = frappe.session.user
	champs = ["name", "libelle", "contrat", "partie", "responsable", "date_execution",
			  "frequence", "criticite", "statut", "preuves_attendues"]

	obligations = frappe.get_all(
		"Contract Obligation", filters=filtre_contrat(user), fields=champs,
		order_by="date_execution asc", page_length=1000, ignore_permissions=True)

	# Hors périmètre du contrat, un utilisateur reste responsable des obligations qui lui sont
	# nommément assignées : on les réunit à la liste plutôt que de les lui cacher.
	if perimetre_contrats(user) is not None:
		deja = {o.name for o in obligations}
		obligations += [
			o for o in frappe.get_all(
				"Contract Obligation", filters={"responsable": user}, fields=champs,
				order_by="date_execution asc", page_length=1000, ignore_permissions=True)
			if o.name not in deja
		]

	aujourd = getdate(nowdate())
	for o in obligations:
		o["pill"] = _PILL.get(o.get("statut"), "wait")
		# « En retard » est positionné par le moteur d'échéances (tâche quotidienne) : entre deux
		# passages, on signale quand même visuellement une date dépassée non soldée.
		o["depassee"] = bool(
			o.get("date_execution") and getdate(o["date_execution"]) < aujourd
			and o.get("statut") not in _STATUTS_TERMINES
		)
		o["actionnable"] = o.get("statut") not in _STATUTS_TERMINES

	context.obligations = obligations
	context.statuts = _STATUTS
	context.criticites = ["Faible", "Modérée", "Élevée", "Critique"]
	context.peut_agir = peut_suivre_execution(user)
	context.aucun_contrat = not frappe.db.count("Contract")
