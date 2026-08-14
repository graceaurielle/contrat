import frappe
from frappe import _
from frappe.model.document import Document


class ContractClause(Document):
	def validate(self):
		if self.is_new() or self.statut != "Validée":
			return
		before = self.get_doc_before_save()
		if before and before.texte != self.texte:
			frappe.throw(
				_(
					"Une clause « Validée » ne peut pas être modifiée directement. "
					"Utilisez « Créer une nouvelle version » pour préserver les contrats déjà signés avec la version actuelle."
				)
			)


@frappe.whitelist()
def creer_nouvelle_version(clause_name):
	"""Fige la version courante dans Contract Clause Version puis incrémente le numéro de version."""
	clause = frappe.get_doc("Contract Clause", clause_name)

	figee = frappe.new_doc("Contract Clause Version")
	figee.clause = clause.name
	figee.version = clause.version
	figee.texte = clause.texte
	figee.date_figee = frappe.utils.now_datetime()
	figee.figee_par = frappe.session.user
	figee.insert(ignore_permissions=True)
	figee.submit()

	try:
		major, minor = clause.version.split(".")
		clause.version = f"{major}.{int(minor) + 1}"
	except (ValueError, AttributeError):
		clause.version = "1.1"
	clause.statut = "En validation"
	clause.save(ignore_permissions=True)
	return clause.version
