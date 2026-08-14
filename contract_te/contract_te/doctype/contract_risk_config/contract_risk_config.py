import frappe
from frappe import _
from frappe.model.document import Document

# Dimensions pondérées du moteur de risques contractuel (chapitre 9).
# L'ordre et les libellés servent aussi à l'explicabilité du detail_scoring.
DIMENSIONS = (
	"juridique",
	"financier",
	"operationnel",
	"cyber",
	"rgpd",
	"aml_compliance",
	"esg",
	"reputationnel",
	"fournisseur",
)


class ContractRiskConfig(Document):
	def validate(self):
		total = sum(int(self.get(f"poids_{d}") or 0) for d in DIMENSIONS)
		if total != 100:
			frappe.throw(
				_("La somme des 9 pondérations doit être exactement égale à 100 (actuellement : {0}).").format(total)
			)
		if not (self.seuil_faible < self.seuil_modere < self.seuil_eleve < self.seuil_critique):
			frappe.throw(
				_("Les seuils de niveau doivent être strictement croissants : "
				  "Faible &lt; Modéré &lt; Élevé &lt; Critique.")
			)

	def get_weights(self):
		"""Retourne le dict {dimension: poids} — consommé par le moteur de risques (Phase 5)."""
		return {d: int(self.get(f"poids_{d}") or 0) for d in DIMENSIONS}
