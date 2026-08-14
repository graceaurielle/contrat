import frappe
from frappe import _
from frappe.model.document import Document


class ContractDerogation(Document):
	def validate(self):
		if not self.date_derogation:
			self.date_derogation = frappe.utils.now_datetime()
		if self.statut == "Active" and self._existe_autre_derogation_active():
			frappe.throw(
				_("Une dérogation active existe déjà pour la demande {0}.").format(self.contract_request),
				title=_("Dérogation déjà active"),
			)

	def _existe_autre_derogation_active(self):
		return bool(frappe.db.exists("Contract Derogation", {
			"contract_request": self.contract_request,
			"statut": "Active",
			"name": ["!=", self.name or ""],
		}))
