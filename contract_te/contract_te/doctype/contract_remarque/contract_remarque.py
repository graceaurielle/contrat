"""Remarque portée par une partie sur le projet de contrat qui lui a été transmis (Phase 17).

Table enfant du Contract : une remarque n'a pas d'existence hors du contrat qu'elle commente, et
c'est le contrat qui doit la porter — on lit la négociation là où on lit le texte, pas dans un
registre séparé qu'il faudrait penser à ouvrir.
"""

import frappe
from frappe.model.document import Document


class ContractRemarque(Document):
	pass
