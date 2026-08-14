import frappe
from frappe import _
from frappe.model.document import Document


class ContractCriticalitySettings(Document):
	def validate(self):
		# Les seuils doivent être strictement croissants pour que la classification soit cohérente.
		if not (self.seuil_moderee < self.seuil_elevee < self.seuil_critique):
			frappe.throw(
				_("Les seuils doivent être strictement croissants : "
				  "Modérée &lt; Élevée &lt; Critique."),
				title=_("Seuils incohérents"),
			)
