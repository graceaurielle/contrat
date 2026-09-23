"""Variable de clause définie par les juristes, en plus du vocabulaire natif de l'app.

Le vocabulaire livré (`clause_variables.VARIABLES`) ne peut pas tout prévoir : chaque cabinet a ses
mentions récurrentes (lieu de juridiction, adresse du siège, délai de paiement standard). Plutôt que
de figer ces textes clause par clause, ce DocType laisse le juriste les nommer une fois et les
réutiliser partout.

Garde-fou repris du module natif : une variable ne peut pointer que vers un champ qui existe
réellement sur le Contract, la Contract Request ou le Tiers. Une variable qui rendrait « None » au
milieu d'un contrat passerait inaperçue à la relecture — on la refuse à la saisie.
"""

import re

import frappe
from frappe import _
from frappe.model.document import Document

# Le nom entre accolades doit rester un identifiant Jinja : ni espace, ni accent, ni tiret.
_MOTIF_NOM = re.compile(r"^[a-z][a-z0-9_]*$")

# Où se lit la valeur, selon l'origine déclarée.
DOCTYPE_PAR_SOURCE = {
	"Contrat": "Contract",
	"Demande": "Contract Request",
	"Tiers": "Tiers",
}


class ContractClauseVariable(Document):
	def validate(self):
		self._verifier_nom()
		self._verifier_champ_source()
		if not self.exemple:
			# L'aperçu de la bibliothèque doit rendre quelque chose de lisible, jamais un trou.
			self.exemple = self.valeur_fixe or self.libelle

	def _verifier_nom(self):
		self.variable = (self.variable or "").strip()
		if not _MOTIF_NOM.match(self.variable):
			frappe.throw(
				_("« {0} » n'est pas un nom de variable valide : uniquement des lettres minuscules "
				  "non accentuées, des chiffres et des tirets bas, en commençant par une lettre "
				  "(ex. « delai_paiement »).").format(self.variable),
				title=_("Nom de variable invalide"),
			)

		from contract_te.contract_te import clause_variables

		if self.variable in clause_variables.VARIABLES:
			frappe.throw(
				_("« {0} » est déjà une variable native de l'application ({1}) : elle est disponible "
				  "sans avoir à la redéfinir.").format(
					self.variable, clause_variables.VARIABLES[self.variable][0]),
				title=_("Variable déjà existante"),
			)

	def _verifier_champ_source(self):
		if self.source == "Valeur fixe":
			self.champ = None
			return

		doctype = DOCTYPE_PAR_SOURCE.get(self.source)
		if not doctype:
			frappe.throw(_("Origine de la valeur inconnue : {0}").format(self.source))

		self.valeur_fixe = None
		self.champ = (self.champ or "").strip()
		champs = {df.fieldname for df in frappe.get_meta(doctype).fields}
		champs.update({"name", "owner", "creation", "modified"})
		if self.champ not in champs:
			frappe.throw(
				_("Le champ « {0} » n'existe pas sur {1}. Une variable ne peut lire qu'un champ "
				  "réellement présent au modèle : sans quoi elle rendrait un vide invisible au "
				  "milieu du contrat.").format(self.champ, _(doctype)),
				title=_("Champ source introuvable"),
			)

	def on_update(self):
		frappe.cache().delete_value("contract_te:vocabulaire_clauses")

	def on_trash(self):
		frappe.cache().delete_value("contract_te:vocabulaire_clauses")
