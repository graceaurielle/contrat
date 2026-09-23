"""Contrôleur du Contract — porteur du cycle d'instruction depuis la Phase 12.

Jusqu'ici tout le cycle (analyse, rédaction, validation, signature) se jouait sur la
Contract Request, et le Contract naissait à la fin, déjà signé : on rédigeait, validait et signait
un contrat qui n'existait pas encore. L'ordre est inversé. La demande s'arrête à « Prise en
charge » ; le contrat naît à cet instant en « En instruction » et porte le reste du parcours.
Aucune règle métier n'a changé, seulement le document qui la porte — cf. docs/04-PLAN-REFONTE.md §12.3.

Ce que le contrat ne recalcule PAS : la criticité. Elle se déduit de champs de qualification
(montant, catégories de données, réglementations, hébergement) qui vivent sur la demande et n'ont
pas été recopiés ici — les recopier aurait créé deux vérités divergentes dès la première
correction. Le contrat en reçoit le *résultat* à sa création
(contract_lifecycle_engine) et, quand il doit rejouer les Contract Rule, les évalue sur sa demande
source (cf. `demande()`).

Piège Frappe déjà payé : `validate()` n'est pas rejoué après `docstatus = 1`
(run_before_save_methods ne l'appelle que pour save/submit). Tout verrou portant sur les transitions
postérieures à l'entrée en validation vit donc aussi dans `before_update_after_submit()`. Et
`before_workflow_action` n'existe pas côté serveur : il n'est déclenché que par le navigateur.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, cint, getdate, nowdate

from contract_te.contract_te import approval_circuit, rule_engine

# Entrée à la signature : verrouillée par le circuit de validation (cf. _verrou_circuit_validation).
_ETAT_SIGNATURE = "En attente de signature"
# Activation : le contrat engage, les obligations de son modèle deviennent des obligations à suivre.
_ETAT_EXECUTION = "En cours d'exécution"


def generer_obligations_modele(contrat):
	"""Crée (idempotent par libellé) les Contract Obligation décrites par le modèle d'origine du
	contrat. Retourne les noms créés. Date d'exécution = prise d'effet (à défaut signature, à défaut
	aujourd'hui) + délai en jours de la ligne du modèle."""
	lignes = frappe.get_all(
		"Contract Template Obligation", filters={"parent": contrat.modele_source},
		fields=["libelle", "partie", "clause_source", "frequence", "criticite", "delai_jours",
				"preuves_attendues", "consequences_non_respect"],
		order_by="idx asc")
	if not lignes:
		return []
	existants = set(frappe.get_all(
		"Contract Obligation", filters={"contrat": contrat.name}, pluck="libelle"))
	base = contrat.get("date_prise_effet") or contrat.get("date_signature") or nowdate()
	crees = []
	for l in lignes:
		if l.libelle in existants:
			continue
		obl = frappe.get_doc({
			"doctype": "Contract Obligation",
			"contrat": contrat.name,
			"libelle": l.libelle,
			"clause_source": l.clause_source or None,
			"partie": l.partie or "Cocontractant",
			"date_execution": add_days(getdate(base), cint(l.delai_jours)),
			"frequence": l.frequence or "Ponctuelle",
			"criticite": l.criticite or "Faible",
			"preuves_attendues": l.preuves_attendues,
			"consequences_non_respect": l.consequences_non_respect,
			"statut": "À faire",
		})
		obl.insert(ignore_permissions=True)
		crees.append(obl.name)
		existants.add(l.libelle)
	return crees


class Contract(Document):
	def validate(self):
		self._verrou_circuit_validation()

	def on_update(self):
		# Couvre le save (0 → 0) et le submit (0 → 1) : run_post_save_methods joue `on_update`
		# dans les deux cas, `on_submit` s'ajoutant seulement au second.
		self._maybe_build_circuit()
		self._maybe_ouvrir_signature()

	def on_update_after_submit(self):
		self._maybe_build_circuit()
		self._maybe_ouvrir_signature()
		self._maybe_generer_obligations_modele()

	def before_update_after_submit(self):
		self._verrou_circuit_validation()

	# ------------------------------------------------------------------
	# Demande source
	# ------------------------------------------------------------------
	def demande(self):
		"""La Contract Request qui a motivé ce contrat, ou None.

		Seul point d'accès aux champs de qualification : c'est sur ce document que les Contract Rule
		s'évaluent, puisque leurs conditions portent sur des champs (montant estimé, transferts
		internationaux, catégories de données…) qui n'existent que là."""
		if not self.contract_request:
			return None
		cache = getattr(self, "_demande_cache", None)
		if cache is None:
			cache = frappe.get_doc("Contract Request", self.contract_request)
			self._demande_cache = cache
		return cache

	# ------------------------------------------------------------------
	# Circuit de validation dynamique
	# ------------------------------------------------------------------
	def _maybe_build_circuit(self):
		"""À l'entrée en « En validation », génère le circuit (idempotent) à partir de la criticité
		reportée depuis la demande et des Contract Rule."""
		if self.statut != approval_circuit.ETAT_VALIDATION:
			return
		if approval_circuit.circuit_exists(self.name):
			return
		approval_circuit.build_circuit(self)

	def _verrou_circuit_validation(self):
		"""Interdit l'entrée en « En attente de signature » tant que le circuit n'est pas entièrement
		favorable. Un refus bascule le contrat en « Rejeté » (cf. approval_circuit.advance_circuit).

		Le contrôle vit dans le cycle de sauvegarde, pas dans un `before_workflow_action` : ce hook
		n'existe que côté navigateur. Ici il couvre le Desk, le portail (api.avancer_contrat) et tout
		appel programmatique."""
		if self.statut != _ETAT_SIGNATURE:
			return
		# Ne se joue qu'à l'entrée dans l'état : une fois la signature demandée, les sauvegardes
		# ultérieures ne doivent pas être rejetées si le circuit est retouché.
		avant = self.get_doc_before_save()
		if avant and avant.get("statut") == _ETAT_SIGNATURE:
			return
		if not approval_circuit.circuit_is_complete(self.name):
			frappe.throw(
				_("Le circuit de validation n'est pas terminé : chaque étape obligatoire doit être "
				  "validée (ou validée sous réserves) avant la transmission à la signature."),
				title=_("Validation incomplète"),
			)

	# ------------------------------------------------------------------
	# Transmission à la signature (Phase 15)
	# ------------------------------------------------------------------
	def _maybe_ouvrir_signature(self):
		"""À l'entrée en « En attente de signature » : fige le PDF et ouvre l'accès du cocontractant
		— le contrat apparaît alors dans son espace, sans e-mail
		(cf. signature_engine.ouvrir_signature, idempotent).

		Posé dans le cycle de sauvegarde et non dans l'endpoint du portail : la transition se joue
		aussi depuis le Desk, et le document doit exister quel que soit le chemin emprunté.

		Le garde `date_transmission_signature` évite de rejouer la transmission à chaque sauvegarde
		ultérieure du contrat dans le même état ; les erreurs sont absorbées par le moteur lui-même,
		pour qu'une mise à disposition impossible (tiers sans contact, wkhtmltopdf absent) ne bloque
		pas le cycle de vie — l'écran du contrat les affiche et propose de reprendre la main."""
		if self.statut != _ETAT_SIGNATURE or self.get("date_transmission_signature"):
			return
		from contract_te.contract_te import signature_engine

		try:
			signature_engine.ouvrir_signature(self)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"contract_te — transmission {self.name}")

	# ------------------------------------------------------------------
	# Obligations portées par le modèle
	# ------------------------------------------------------------------
	def _maybe_generer_obligations_modele(self):
		"""À l'activation (« En cours d'exécution »), crée les Contract Obligation que le modèle
		d'origine impose (Contract Template.obligations), datées depuis la prise d'effet.

		À l'activation et non à la composition : une obligation « À faire » sur un contrat encore en
		rédaction serait surveillée (et mise « En retard ») avant même que le contrat n'engage qui
		que ce soit. Idempotent par (contrat, libellé) : une désactivation/réactivation ne double
		pas les obligations, et une obligation retirée à la main ne revient pas tant qu'on ne
		repasse pas par l'activation."""
		if self.statut != _ETAT_EXECUTION or not self.get("modele_source"):
			return
		avant = self.get_doc_before_save()
		if avant and avant.get("statut") == _ETAT_EXECUTION:
			return
		try:
			generer_obligations_modele(self)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"contract_te — obligations modèle {self.name}")

	# ------------------------------------------------------------------
	# Clauses imposées par les règles
	# ------------------------------------------------------------------
	def append_clauses_imposees_depuis_regles(self):
		"""Dispatch des actions Contract Rule « Insérer clause » / « Rendre clause obligatoire » dont
		les conditions sont satisfaites (ex. dd_decision = « GO sous réserve »).

		Les règles s'évaluent sur la demande source, augmentée des champs `dd_*` portés par le
		contrat quand un dossier de due diligence lui a été explicitement rattaché : les critères
		contractuels (montant, données, hébergement) vivent sur la demande, le résultat d'un dossier
		de conformité sur le contrat.

		Idempotent ; ne sauvegarde que si une clause a réellement été ajoutée — sans quoi l'appel
		depuis `on_update` se rappellerait lui-même indéfiniment."""
		cible = self._contexte_regles()
		if cible is None:
			return []

		deja = {row.clause for row in (self.get("clauses_imposees") or [])}
		ajoutees = []
		for type_action in ("Insérer clause", "Rendre clause obligatoire"):
			for action in rule_engine.get_actions(cible, type_action):
				if action.cible_doctype != "Contract Clause" or not action.cible or action.cible in deja:
					continue
				self.append("clauses_imposees", {
					"clause": action.cible,
					"obligatoire": 1,
					"origine": "Règle",
					"regle_source": action.parent,
				})
				deja.add(action.cible)
				ajoutees.append(action.cible)
		if ajoutees:
			self.save(ignore_permissions=True)
		return ajoutees

	def _contexte_regles(self):
		"""Demande source dont les champs `dd_*` reflètent l'état du contrat.

		Les Contract Rule conditionnent sur `dd_decision` (« GO sous réserve » impose les clauses
		renforcées). Cette décision est écrite sur le contrat, pas sur la demande : on la superpose
		en mémoire — sans sauvegarder — plutôt que de la répliquer en base."""
		demande = self.demande()
		if demande is None:
			return None
		for champ in ("dd_decision", "dd_score", "dd_categorie_risque"):
			demande.set(champ, self.get(champ))
		return demande

