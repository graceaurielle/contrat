import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from contract_te.contract_te import approval_circuit

# Décision (avis) → statut de l'étape.
_DECISIONS = {
	"Valider": "Validé",
	"Valider sous réserves": "Validé sous réserves",
	"Refuser": "Refusé",
}


class ContractApproval(Document):
	def validate(self):
		# Sans décision saisie, rien à faire (ligne générée ou simple relecture).
		if not self.avis:
			return

		# Argumentaire obligatoire pour réserves / refus (ch. 2, Acteur 4).
		if self.avis in ("Valider sous réserves", "Refuser") and not (self.argumentaire or "").strip():
			frappe.throw(
				_("Un argumentaire est obligatoire pour « {0} » (réserves ou motivation).").format(self.avis)
			)

		roles = set(frappe.get_roles())
		is_system_manager = "System Manager" in roles

		# Seul un porteur du rôle (ou le valideur désigné, ou un System Manager) peut décider.
		autorise = (
			is_system_manager
			or self.role in roles
			or (self.valideur and frappe.session.user == self.valideur)
		)
		if not autorise:
			frappe.throw(
				_("Seul un utilisateur du rôle « {0} » peut rendre cette décision.").format(self.role)
			)

		# L'étape doit être active (« En cours ») — sauf pour un System Manager.
		precedent = self.get_doc_before_save()
		statut_avant = precedent.statut if precedent else self.statut
		if not is_system_manager and statut_avant != "En cours":
			frappe.throw(
				_("Cette étape n'est pas encore active (statut : {0}). "
				  "Attendez la validation des étapes précédentes.").format(statut_avant)
			)

		# Horodatage + signature nominative.
		self.statut = _DECISIONS[self.avis]
		self.decideur = frappe.session.user
		self.date_decision = now_datetime()

	def on_update(self):
		# Les lignes fraîchement générées par le circuit ne déclenchent aucun avancement.
		if self.flags.get("from_circuit"):
			return
		if self.has_value_changed("statut") and self.statut in approval_circuit._STATUTS_DECIDES:
			approval_circuit.advance_circuit(self)
