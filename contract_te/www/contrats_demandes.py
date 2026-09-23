"""File d'attente du juridique — /contrats-demandes

Depuis la Phase 12 la demande ne fait plus que quatre états et son seul enjeu opérationnel est
celui-ci : une demande soumise attend qu'un juriste la prenne en charge. La page est donc organisée
autour de cette attente — les demandes soumises d'abord, avec l'action de prise en charge à portée
de clic — et non plus comme une liste de dossiers à tous les stades, que le contrat porte désormais
(cf. /contrats).
"""

import frappe

from contract_te.api import peut_creer_demande, peut_generer_contrat
from contract_te.contract_te.permissions import filtrer_demandes
from contract_te.portal_common import base_context, est_demandeur_seul, filtre_mes_demandes

login_required = True
no_cache = 1

_ETAT_A_TRAITER = "Soumise au Juridique"

# Les quatre états du Contract Request Workflow depuis la Phase 12. L'ordre est celui de la file :
# ce qui attend le juridique en tête, les sorties en fin.
_ETATS = ["Soumise au Juridique", "Informations complémentaires demandées", "Brouillon",
		  "Prise en charge", "Rejetée"]
_RANG = {e: i for i, e in enumerate(_ETATS)}


def get_context(context):
	base_context(context, active_page="contrats-demandes",
				 title="Mes demandes" if est_demandeur_seul() else "Demandes contractuelles")

	# La page est la file d'attente du juridique pour qui instruit, et le suivi de ses propres
	# dossiers pour le demandeur métier : mêmes colonnes, périmètre différent. `or_filters` est vide
	# pour tous les autres profils, la requête reste alors celle d'avant.
	demandeur_seul = est_demandeur_seul()
	demandes = frappe.get_all(
		"Contract Request",
		or_filters=filtre_mes_demandes(),
		fields=["name", "objet", "tiers", "workflow_state", "categorie_criticite",
				"score_criticite", "modified", "demandeur", "owner"],
		order_by="modified desc", page_length=2000, ignore_permissions=True,
	)

	# Un brouillon n'appartient qu'à son auteur : tant qu'il n'a pas été soumis, il n'a été adressé
	# à personne — pas même au juridique, qui lit pourtant tout le reste. La requête ci-dessus
	# ignore les permissions (c'est une file de travail, pas une liste Frappe), le filtre doit donc
	# être posé ici ; permissions.demande_visible dit la même chose côté Desk.
	demandes = filtrer_demandes(demandes)

	# Contrat né de chaque demande : c'est la destination réelle d'une demande prise en charge, la
	# fiche de besoin n'étant plus qu'une lecture. Une seule requête pour toute la liste.
	contrats = {
		c.contract_request: c for c in frappe.get_all(
			"Contract",
			filters={"contract_request": ["in", [d.name for d in demandes]]} if demandeur_seul
					else {"contract_request": ["is", "set"]},
			fields=["name", "contract_request", "statut"], ignore_permissions=True)
	}

	for d in demandes:
		ctr = contrats.get(d.name)
		d["contrat"] = ctr.name if ctr else None
		d["contrat_statut"] = ctr.statut if ctr else None

	# Les demandes soumises remontent en tête : c'est le travail en attente. Au sein d'un même état
	# les plus critiques d'abord ; à criticité égale l'ordre de la requête (plus récent d'abord)
	# est conservé, le tri de Python étant stable.
	demandes.sort(key=lambda d: (_RANG.get(d.workflow_state, len(_ETATS)), -(d.score_criticite or 0)))

	a_traiter = [d for d in demandes if d.workflow_state == _ETAT_A_TRAITER]

	context.demandes = demandes
	# Le décompte « en attente du juridique » est une information de file : elle n'a de sens que pour
	# qui dépile cette file. Le demandeur, lui, lit un suivi — on ne lui annonce pas une charge de
	# travail qui n'est pas la sienne (cf. le template, qui n'affiche le bandeau que si a_traiter).
	context.a_traiter = 0 if demandeur_seul else len(a_traiter)
	context.demandeur_seul = demandeur_seul
	context.etats = _ETATS
	context.criticites = ["Faible", "Modérée", "Élevée", "Critique"]
	# La prise en charge se déclenche depuis la file. Le droit affiché ici est le même que celui
	# rejoué par apply_workflow côté serveur : rien n'est ouvert par cet affichage.
	context.peut_prendre_en_charge = peut_generer_contrat()
	# Depuis la Phase 17 la demande n'appartient qu'au métier : les juristes lisent cette file, ils
	# ne l'alimentent pas. Le bouton disparaît pour eux plutôt que de mener à une porte fermée.
	context.peut_creer_demande = peut_creer_demande()
	context.etat_a_traiter = _ETAT_A_TRAITER
