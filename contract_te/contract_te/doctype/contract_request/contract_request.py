import frappe
from frappe import _
from frappe.model.document import Document

from contract_te.contract_te import (
	approval_circuit,
	contract_lifecycle_engine,
	criticality_engine,
	rule_engine,
)
from contract_te.integrations import due_diligence as dd_integration

# États au-delà desquels une DD requise mais non clôturée doit bloquer la progression.
# (Verrou métier ch. 1 — vérification fine de l'état terminal DD branchée en Phase 3.)
_ETATS_BLOQUES_SI_DD_OUVERTE = {"En rédaction", "En validation", "À signer", "Signée", "Clôturée"}

# État d'entrée en Due Diligence (Contract Request Workflow, fixtures/workflow.json) : la
# création de la mission et l'insertion des clauses paramétrées se déclenchent à cette étape.
_ETAT_EN_DD = "En Due Diligence"

# État d'entrée à la signature : verrouillé par le circuit de validation (cf. _verrou_circuit_validation).
_ETAT_A_SIGNER = "À signer"

# État d'entrée dans le cycle du contrat (Phase 9) : déclenche la génération automatique du
# Contract. cf. contract_lifecycle_engine — « Clôturée » reste accessible en génération manuelle
# uniquement (contract_te.api.generer_contrat), pour ne pas créer un contrat au seul classement
# administratif d'une demande.
_ETAT_SIGNEE = "Signée"


class ContractRequest(Document):
	def validate(self):
		self._recalculer_criticite()
		self._recalculer_dd_requise()
		self._verrou_due_diligence()
		self._verrou_circuit_validation()

	# La demande est soumise (docstatus 1) dès l'état « Soumise au Juridique » ; l'entrée
	# en « En validation » se fait donc par une mise à jour après soumission. On câble les
	# deux hooks pour couvrir les deux cas ; la génération reste idempotente (circuit_exists).
	def on_update(self):
		self._maybe_build_circuit()
		self._maybe_creer_mission_dd()
		self._maybe_generer_contrat()

	def on_update_after_submit(self):
		self._maybe_build_circuit()
		self._maybe_creer_mission_dd()
		self._maybe_generer_contrat()

	def before_update_after_submit(self):
		# validate() n'est pas rejoué une fois docstatus=1 (Frappe : run_before_save_methods()
		# n'appelle "validate" que pour les actions save/submit, jamais update_after_submit) :
		# criticité et verrou doivent donc aussi être (re)joués ici pour s'appliquer aux transitions
		# de workflow post-soumission (apply_workflow, dès la sortie de « Brouillon »). La criticité
		# doit notamment être fraîche AVANT la génération du circuit à « En validation » (on_update).
		self._recalculer_criticite()
		self._verrou_due_diligence()
		self._verrou_circuit_validation()

	# ------------------------------------------------------------------
	# Moteur de criticité (Phase 4)
	# ------------------------------------------------------------------
	def _recalculer_criticite(self):
		"""Recalcule score_criticite / categorie_criticite / detail_criticite à partir du barème
		paramétrable (Contract Criticality Rule) et des seuils (Contract Criticality Settings). La
		catégorie ainsi obtenue alimente le circuit de validation dynamique (approval_circuit)."""
		criticality_engine.apply(self)

	# ------------------------------------------------------------------
	# Circuit de validation dynamique
	# ------------------------------------------------------------------
	def _maybe_build_circuit(self):
		"""À l'entrée en « En validation », génère le circuit de validation dynamique
		(idempotent) à partir de la criticité et des Contract Rule."""
		if self.workflow_state != approval_circuit.ETAT_VALIDATION:
			return
		if approval_circuit.circuit_exists(self.name):
			return
		approval_circuit.build_circuit(self)

	def _verrou_circuit_validation(self):
		"""Interdit l'entrée en « À signer » tant que le circuit de validation dynamique n'est pas
		entièrement favorable (toutes les étapes obligatoires validées, éventuellement sous
		réserves). Un refus bascule la demande en « Rejetée » (cf. approval_circuit).

		Le contrôle est fait dans le cycle de sauvegarde et non dans un `before_workflow_action` :
		ce hook-là n'existe que côté navigateur (frappe/public/js/frappe/form/workflow.js passe par
		script_manager.trigger, qui ne joue que des scripts client), il n'était donc jamais exécuté
		côté serveur. Ici, le verrou couvre toutes les voies d'accès : Desk, portail
		(contract_te.api.avancer_demande) et appels programmatiques."""
		if self.workflow_state != _ETAT_A_SIGNER:
			return
		# Ne se joue qu'à l'entrée dans l'état : une fois « À signer » atteint, les sauvegardes
		# ultérieures ne doivent pas être rejetées si le circuit est retouché.
		avant = self.get_doc_before_save()
		if avant and avant.get("workflow_state") == _ETAT_A_SIGNER:
			return
		if not approval_circuit.circuit_is_complete(self.name):
			frappe.throw(
				_("Le circuit de validation n'est pas terminé : chaque étape obligatoire doit être "
				  "validée (ou validée sous réserves) avant la transmission à la signature."),
				title=_("Validation incomplète"),
			)

	# ------------------------------------------------------------------
	# Bascule vers le contrat (Phase 9)
	# ------------------------------------------------------------------
	def _maybe_generer_contrat(self):
		"""À l'entrée en « Signée », génère automatiquement le Contract (idempotent) — cf.
		contract_lifecycle_engine.creer_contrat_depuis_demande. Les demandes déjà « Signée » avant
		l'existence de ce moteur, ou passées directement en « Clôturée », restent accessibles à la
		génération manuelle depuis le portail (contract_te.api.generer_contrat)."""
		if self.workflow_state != _ETAT_SIGNEE:
			return
		if contract_lifecycle_engine.contrat_lie(self.name):
			return
		contract_lifecycle_engine.creer_contrat_depuis_demande(self)

	# ------------------------------------------------------------------
	# Due Diligence — déclenchement (sens 1, §5.3)
	# ------------------------------------------------------------------
	def _recalculer_dd_requise(self):
		"""Recalculé à partir des Contract Rule actives (aucun critère codé en dur ici) ; conditionne
		le bouton de workflow « Déclencher la Due Diligence ». Ne redescend jamais à 0 une fois déjà
		à 1 (ou une mission créée), pour ne jamais neutraliser rétroactivement le verrou ci-dessous."""
		if self.dd_request or self.get("dd_requise"):
			return
		requise, _motifs, _niveau = dd_integration.should_trigger_dd(self)
		self.dd_requise = 1 if requise else 0

	def _maybe_creer_mission_dd(self):
		"""À l'entrée en « En Due Diligence », crée la mission (idempotent) et applique les
		clauses éventuellement imposées dès le déclenchement (ex. DPA sur un SaaS avec transferts
		internationaux) — indépendamment du résultat futur de la mission."""
		if self.workflow_state != _ETAT_EN_DD:
			return
		if not self.dd_request:
			dd_integration.create_dd_mission(self)
		self.append_clauses_imposees_depuis_regles()

	def append_clauses_imposees_depuis_regles(self):
		"""Dispatch des actions Contract Rule « Insérer clause » / « Rendre clause obligatoire »
		dont les conditions sont actuellement satisfaites (ex. dd_decision = « GO sous réserve »).
		Idempotent ; ne sauvegarde que si une nouvelle clause a été ajoutée — appelable aussi bien au
		déclenchement de la DD qu'à la réception de son résultat (cf. integrations/due_diligence.py)."""
		deja = {row.clause for row in (self.get("clauses_imposees") or [])}
		ajoutees = []
		for type_action in ("Insérer clause", "Rendre clause obligatoire"):
			for action in rule_engine.get_actions(self, type_action):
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

	# ------------------------------------------------------------------
	# Due Diligence — verrou de progression (sens 2, §5.4)
	# ------------------------------------------------------------------
	def _verrou_due_diligence(self):
		"""Si une DD est requise et non clôturée, la demande ne doit pas progresser au-delà
		de « En Due Diligence » (exigence ch. 1 : ne pas rédiger un contrat sur un tiers à risque).
		Un NO GO bloque définitivement, sauf dérogation motivée et tracée (Contract Derogation)."""
		if not self.get("dd_requise"):
			return
		if self.workflow_state not in _ETATS_BLOQUES_SI_DD_OUVERTE:
			return
		if not self.dd_request or not dd_integration.est_dd_cloturee(self.dd_request):
			frappe.throw(
				_("La mission de Due Diligence liée n'est pas encore clôturée : la demande ne peut "
				  "pas progresser au-delà de « En Due Diligence »."),
				title=_("Due Diligence en cours"),
			)
		if self.get("dd_decision") == "NO GO" and not dd_integration.has_active_derogation(self.name):
			frappe.throw(
				_("La mission de Due Diligence a conclu à un NO GO : la demande ne peut pas "
				  "progresser. Seule une dérogation motivée et tracée (Contract Derogation), "
				  "validée par la Direction Générale, permet de poursuivre."),
				title=_("Due Diligence défavorable"),
			)
