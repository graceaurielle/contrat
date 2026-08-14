import frappe
from frappe.model.document import Document


class ContractAmendment(Document):
	def on_update_after_submit(self):
		"""Point d'extension — recalcul à la validation de l'avenant (chapitre 7).

		À la validation d'un avenant, le cahier de charges impose le recalcul
		automatique du montant total engagé, du reste à engager, des seuils de
		validation applicables, des échéances et des alertes, puis la relance du
		moteur de risques (Contract Risk Assessment avec declencheur = "Avenant").

		Non implémenté en Phase 1 (modèle de données) : la logique de recalcul
		dépend du moteur de risques construit en Phase 5. Ce hook est le point
		d'ancrage prévu.
		"""
		pass
