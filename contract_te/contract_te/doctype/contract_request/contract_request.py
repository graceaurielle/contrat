"""Contrôleur de la Contract Request — la fiche de besoin, et rien de plus depuis la Phase 12.

La demande exprime un besoin, le qualifie, et s'arrête là : quatre états (Brouillon → Soumise au
Juridique → Prise en charge / Rejetée). Tout ce qui suit — analyse, rédaction,
validation, signature — se joue sur le Contract créé à la prise en charge, seul document qui puisse
porter des clauses, un circuit de validation et une signature (cf. docs/04-PLAN-REFONTE.md §12).

Ce qui reste ici, et pourquoi : la qualification des données et la criticité se calculent à partir
de champs qui n'existent que sur la demande (montant estimé, catégories de données traitées,
réglementations, pays d'hébergement, transferts internationaux). Les recalculer sur le contrat
aurait supposé de les y recopier, donc d'entretenir deux vérités. Le contrat en reçoit le résultat
à sa création et rejoue les Contract Rule sur la demande source (cf. Contract.demande()).

La due diligence, elle, ne se joue nulle part dans le parcours contractuel : elle est instruite par
l'app due_diligence, séparément. Ce qui remonte ici est un simple **éclairage** — si le
cocontractant présenté a déjà un dossier clôturé, le juridique en est averti à la soumission
(integrations.due_diligence.maybe_notifier_eclairage) et le voit sur la fiche de la demande. Aucun
verrou, aucune étape, et rien de tout cela quand due_diligence n'est pas installée.
"""

import frappe
from dateutil.relativedelta import relativedelta
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from contract_te.contract_te import contract_lifecycle_engine, criticality_engine
from contract_te.integrations import due_diligence as dd_integration


class ContractRequest(Document):
	def validate(self):
		self._verrou_calendrier()
		self._verrou_qualification_donnees()
		self._recalculer_criticite()

	# La demande est soumise (docstatus 1) dès « Soumise au Juridique » : la prise en charge se fait
	# donc par une mise à jour après soumission. On câble les deux hooks pour couvrir les deux voies ;
	# la génération du contrat reste idempotente (contrat_lie).
	def on_update(self):
		self._maybe_generer_contrat()
		dd_integration.maybe_notifier_eclairage(self)

	def on_update_after_submit(self):
		self._maybe_generer_contrat()
		dd_integration.maybe_notifier_eclairage(self)

	def before_update_after_submit(self):
		# validate() n'est pas rejoué une fois docstatus=1 (Frappe : run_before_save_methods()
		# n'appelle « validate » que pour save/submit, jamais pour update_after_submit). La criticité
		# doit être fraîche AVANT d'être reportée sur le contrat à la prise en charge (on_update).
		# Le verrou de qualification, lui, ne se rejoue que si la qualification a bougé (Phase 17).
		if self._calendrier_modifie():
			self._verrou_calendrier()
		if self._qualification_modifiee():
			self._verrou_qualification_donnees()
		self._recalculer_criticite()

	def _qualification_modifiee(self):
		"""Vrai si cette mise à jour touche l'un des quatre champs de qualification des données.

		Depuis la Phase 17 ces champs sont `allow_on_submit` : le contract manager et le manager
		juridique peuvent reprendre une demande déjà soumise. Le verrou doit donc les suivre — sinon
		il suffirait de soumettre puis de retirer les réglementations pour le contourner. Mais il ne
		doit s'appliquer qu'à ce qui change *maintenant* : les demandes soumises avant la Phase 10
		sans qualification (cf. DEM-2026-00002) resteraient sinon bloquées à chaque enregistrement,
		prise en charge comprise, pour un manquement qu'aucune modification ne cherche à créer."""
		avant = self.get_doc_before_save()
		if not avant:
			return True
		if bool(self.get("transferts_internationaux")) != bool(avant.get("transferts_internationaux")):
			return True
		if (self.get("pays_hebergement") or None) != (avant.get("pays_hebergement") or None):
			return True
		# Tables enfants : `has_value_changed` comparerait des objets Document (donc toujours
		# différents). C'est le contenu déclaré qui compte, pas l'identité des lignes.
		for table, champ in (("reglementations", "reglementation"), ("categories_donnees", "categorie")):
			actuel = {r.get(champ) for r in (self.get(table) or [])}
			precedent = {r.get(champ) for r in (avant.get(table) or [])}
			if actuel != precedent:
				return True
		return False

	# ------------------------------------------------------------------
	# Qualification des données personnelles (Phase 10)
	# ------------------------------------------------------------------
	# ------------------------------------------------------------------
	# Calendrier souhaité
	# ------------------------------------------------------------------
	CHAMPS_CALENDRIER = ("date_debut_souhaitee", "date_fin_souhaitee", "duree_mois")

	def _calendrier_modifie(self):
		"""Vrai si cette mise à jour après soumission touche les dates ou la durée — même prudence
		que pour la qualification : ne pas geler une demande soumise avant la règle."""
		avant = self.get_doc_before_save()
		if not avant:
			return True
		return any(self.get(champ) != avant.get(champ) for champ in self.CHAMPS_CALENDRIER)

	def _verrou_calendrier(self):
		"""La date de fin souhaitée doit suivre strictement la date de début souhaitée, et la durée
		en mois se déduit des deux dates dès qu'elles sont toutes deux renseignées.

		L'écran /contrat-nouveau pose les mêmes bornes (min/max croisés) et affiche la durée
		calculée ; ici c'est ce qui fait foi, pour l'API comme pour le bureau. La durée reste saisie
		à la main quand une date manque : c'est alors elle, avec la date de début, qui donne la date
		d'expiration du contrat (contract_lifecycle_engine)."""
		debut, fin = self.get("date_debut_souhaitee"), self.get("date_fin_souhaitee")
		if not (debut and fin):
			return
		if getdate(fin) <= getdate(debut):
			frappe.throw(
				_("La date de fin souhaitée doit être postérieure à la date de début souhaitée."),
				title=_("Calendrier incohérent"),
			)
		self.duree_mois = duree_en_mois(debut, fin)

	def _verrou_qualification_donnees(self):
		"""Dès que la demande annonce des transferts internationaux OU un pays d'hébergement des
		données, la qualification doit être complète : réglementations applicables ET catégories de
		données traitées. Sans elles, ni le moteur de criticité ni la Due Diligence ne peuvent statuer
		sur un traitement transfrontalier.

		Ce contrôle est le SEUL qui fasse foi : `mandatory_depends_on` (posé sur les deux champs) ne
		s'évalue que côté navigateur — rien dans frappe/model/ ne le rejoue au serveur. Il ne couvre
		donc ni le portail, ni l'API, ni un import.

		Joué au `validate()` — donc à docstatus 0 — et, depuis la Phase 17 qui a rendu ces champs
		`allow_on_submit`, à chaque mise à jour après soumission qui les touche réellement
		(cf. `_qualification_modifiee`). Le rejouer inconditionnellement gèlerait rétroactivement les
		demandes déjà soumises sans cette qualification (cf. DEM-2026-00002), qui ne pourraient plus
		être prises en charge."""
		if not (self.get("transferts_internationaux") or self.get("pays_hebergement")):
			return
		manquants = []
		if not self.get("reglementations"):
			manquants.append(_("Réglementations applicables"))
		if not self.get("categories_donnees"):
			manquants.append(_("Catégories de données traitées"))
		if not manquants:
			return
		declencheur = (
			_("des transferts internationaux de données")
			if self.get("transferts_internationaux")
			else _("un pays d'hébergement des données")
		)
		# Formulation sans accord à porter : « Merci de renseigner : A, B. » reste correcte que la
		# liste compte un ou deux champs.
		frappe.throw(
			_("La demande déclare {0}. Merci de renseigner : {1}.").format(
				declencheur, ", ".join(manquants)
			),
			title=_("Qualification des données incomplète"),
		)

	# ------------------------------------------------------------------
	# Moteur de criticité (Phase 4)
	# ------------------------------------------------------------------
	def _recalculer_criticite(self):
		"""Recalcule score_criticite / categorie_criticite / detail_criticite à partir du barème
		paramétrable (Contract Criticality Rule) et des seuils (Contract Criticality Settings). La
		catégorie ainsi obtenue est reportée sur le contrat, où elle alimente le circuit de validation
		dynamique (approval_circuit)."""
		criticality_engine.apply(self)

	# ------------------------------------------------------------------
	# Bascule vers le contrat (Phase 12)
	# ------------------------------------------------------------------
	def _maybe_generer_contrat(self):
		"""À l'entrée en « Prise en charge », crée le Contract (idempotent) — cf.
		contract_lifecycle_engine.creer_contrat_depuis_demande."""
		if self.workflow_state != contract_lifecycle_engine.ETAT_PRISE_EN_CHARGE:
			return
		if contract_lifecycle_engine.contrat_lie(self.name):
			return
		contract_lifecycle_engine.creer_contrat_depuis_demande(self)


def duree_en_mois(debut, fin):
	"""Nombre de mois entre deux dates, au plus près : les mois entiers, plus un si le reliquat
	dépasse la moitié du mois entamé (10/02 → 26/08 : 6 mois et 16 jours → 7 ; 10/02 → 10/08 → 6).
	Même calcul que `dureeMois` dans contrat-nouveau.html — relativedelta et le JS clampent le jour
	de la même façon (31 janvier + 1 mois = fin février)."""
	debut, fin = getdate(debut), getdate(fin)
	if fin <= debut:
		return 0
	ecart = relativedelta(fin, debut)
	mois = ecart.years * 12 + ecart.months
	ancre = debut + relativedelta(months=mois)
	suivant = debut + relativedelta(months=mois + 1)
	if (fin - ancre) * 2 >= (suivant - ancre):
		mois += 1
	return mois
