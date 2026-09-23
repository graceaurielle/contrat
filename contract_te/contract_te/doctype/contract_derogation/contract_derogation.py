import frappe
from frappe import _
from frappe.model.document import Document


class ContractDerogation(Document):
	def validate(self):
		if not self.date_derogation:
			self.date_derogation = frappe.utils.now_datetime()
		if self.statut == "Active" and self._existe_autre_derogation_active():
			frappe.throw(
				_("Une dérogation active existe déjà pour le contrat {0}.").format(self.contrat),
				title=_("Dérogation déjà active"),
			)

	def _existe_autre_derogation_active(self):
		"""L'unicité se joue par contrat : c'est lui qu'une dérogation autorise à avancer malgré un
		signal défavorable, et deux dérogations actives sur le même contrat rendraient indécidable
		ce qui a été couvert."""
		return bool(frappe.db.exists("Contract Derogation", {
			"contrat": self.contrat,
			"statut": "Active",
			"name": ["!=", self.name or ""],
		}))
