"""Identité de notre entité — en-tête du PDF du contrat et variable {{ entreprise }} des clauses.

Le site ne porte aucune entité juridique paramétrable : pas d'ERPNext, donc pas de `Company`, et
`Website Settings.app_name` vaut « Frappe » par défaut. Jusqu'ici `clause_variables` se repliait sur
une constante en dur. Ce Single donne enfin un endroit unique où dire qui contracte — cf. le point de
backlog ouvert en Phase 11 et refermé en Phase 15.
"""

from frappe.model.document import Document


class ContractSettings(Document):
	pass
