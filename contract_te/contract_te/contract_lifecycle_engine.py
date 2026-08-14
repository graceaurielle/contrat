"""Moteur de bascule demande → contrat (Phase 9).

Le contrat (Contract Lifecycle Workflow, champ `statut`) est l'engagement signé, distinct de la
demande qui l'a instruit (Contract Request Workflow, champ `workflow_state`) — cf. docs/01-MODELE-
METIER.md. Ce module porte le seul passage entre les deux : la création, idempotente, du Contract
à partir d'une Contract Request suffisamment avancée.

Deux voies d'entrée, la même fonction :
  - automatique, à l'entrée en « Signée » (cf. ContractRequest._maybe_generer_contrat) ;
  - explicite, depuis le portail (cf. contract_te.api.generer_contrat), pour les demandes déjà
    au-delà de cet état (ex. « Clôturée ») qui n'ont jamais déclenché le hook — c'est le cas de
    toute demande antérieure à l'existence de ce moteur.

L'insertion se fait ignore_permissions=True (même choix que ContractRequest.append_clauses_
imposees_depuis_regles) : l'habilitation d'appel est contrôlée en amont — côté portail par
contract_te.api.peut_generer_contrat, côté hook par le fait même que la transition de workflow ait
été acceptée. Une fois créé, le Contract déclenche de lui-même le moteur de risques et la
génération des échéances (doc_events["Contract"]["after_insert"], hooks.py) : rien à rejouer ici.
"""

import frappe
from frappe import _
from frappe.utils import add_months, getdate

# États depuis lesquels la génération est ouverte. « Signée » déclenche automatiquement le
# contrat (cf. contract_request.py) ; « Clôturée » reste accessible en génération manuelle, pour
# les demandes déjà closes avant l'existence de ce moteur ou passées directement à cet état.
ETATS_GENERATION = {"Signée", "Clôturée"}


def contrat_lie(demande_name):
	"""Nom du Contract déjà issu de cette demande, ou None."""
	noms = frappe.get_all("Contract", filters={"contract_request": demande_name}, pluck="name")
	return noms[0] if noms else None


def creer_contrat_depuis_demande(demande):
	"""Crée (ou retourne, idempotent) le Contract issu de `demande` (Document Contract Request).

	Lève si l'état de la demande ne permet pas encore la génération. Ne reprend que ce qui a été
	instruit en amont — dates, montant estimé, tiers, catégorie — jamais les clauses ni les
	signataires : ceux-ci se négocient à la préparation du contrat, pas à la demande."""
	existant = contrat_lie(demande.name)
	if existant:
		return frappe.get_doc("Contract", existant)

	if (demande.workflow_state or "") not in ETATS_GENERATION:
		frappe.throw(
			_("Le contrat ne peut être généré qu'une fois la demande « Signée » ou « Clôturée »."),
			title=_("Demande non instruite"),
		)

	ctr = frappe.new_doc("Contract")
	ctr.contract_request = demande.name
	ctr.intitule_officiel = demande.objet
	ctr.tiers = demande.tiers
	ctr.categorie_contrat = demande.categorie_contrat
	ctr.montant_engage = demande.montant_estime
	ctr.statut = "En préparation"
	_reporter_dates(ctr, demande)
	ctr.insert(ignore_permissions=True)
	return ctr


def _reporter_dates(ctr, demande):
	"""Report des dates souhaitées de la demande vers le contrat. La date de fin, si absente, est
	déduite du début + durée en mois plutôt que laissée vide : c'est elle qui déclenche la
	génération de l'échéance « Fin de contrat » (cf. deadline_engine.generer_echeances_contrat) —
	sans elle, le contrat naît sans aucune échéance à surveiller."""
	if demande.date_debut_souhaitee:
		ctr.date_prise_effet = demande.date_debut_souhaitee
	if demande.date_fin_souhaitee:
		ctr.date_expiration = demande.date_fin_souhaitee
	elif demande.date_debut_souhaitee and demande.duree_mois:
		ctr.date_expiration = add_months(getdate(demande.date_debut_souhaitee), int(demande.duree_mois))
