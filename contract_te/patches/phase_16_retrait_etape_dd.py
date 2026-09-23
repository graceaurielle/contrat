"""Retire du cycle contractuel l'étape « En Due Diligence » et son déclenchement automatique.

Décision métier : on ne fait pas d'analyse de due diligence dans un contrat. Elle s'instruit dans
l'app due_diligence, séparément — et les deux apps doivent rester installables l'une sans l'autre
(cf. CLAUDE.md). Ce qui remonte désormais côté contrat n'est plus qu'un **éclairage** en lecture :
si le cocontractant a déjà un dossier clôturé, le juridique en est averti sur la fiche de la demande
(integrations.due_diligence.dd_cloturees_pour_tiers) — jamais un verrou, jamais une étape.

Les fixtures ne suppriment rien : réimporter un fixture allégé laisse en base les enregistrements
retirés du fichier. C'est ce patch qui fait le ménage, et lui seul qui rattrape les contrats restés
dans l'état supprimé.
"""

import frappe

ETAT_SUPPRIME = "En Due Diligence"
ETAT_REPLI = "En instruction"

_ACTIONS_SUPPRIMEES = [
	"Déclencher la Due Diligence",
	"Due Diligence clôturée — passer en rédaction",
]

# Ces règles n'avaient qu'une action « Déclencher DD » : sans elle, elles ne font plus rien.
_REGLES_SUPPRIMEES = [
	"DD - Montant d'engagement ≥ 50M FCFA",
	"DD - Tiers nouveau",
	"DD - Durée supérieure à 5 ans",
]


def execute():
	_rapatrier_contrats()
	_purger_actions_regles()
	_purger_workflow()
	_purger_notification()


def _rapatrier_contrats():
	"""Aucun contrat ne doit rester dans un état qui n'existe plus : il serait bloqué, le workflow
	n'ayant plus aucune transition partant de là. On le repose à l'étape d'où il venait."""
	noms = frappe.get_all("Contract", filters={"statut": ETAT_SUPPRIME}, pluck="name")
	for nom in noms:
		frappe.db.set_value("Contract", nom, "statut", ETAT_REPLI, update_modified=False)
	if noms:
		print(f"contract_te : {len(noms)} contrat(s) ramené(s) de « {ETAT_SUPPRIME} » à « {ETAT_REPLI} »")


def _purger_actions_regles():
	"""Supprime les actions « Déclencher DD » et les règles qui n'avaient que celle-là."""
	frappe.db.delete("Contract Rule Action", {"type_action": "Déclencher DD"})
	for regle in _REGLES_SUPPRIMEES:
		if frappe.db.exists("Contract Rule", regle):
			frappe.delete_doc("Contract Rule", regle, force=True, ignore_permissions=True)


def _purger_workflow():
	"""Retire l'état et ses transitions du Contract Lifecycle Workflow, puis les enregistrements
	Workflow State / Workflow Action Master devenus orphelins.

	Suppression au niveau base et non par `Workflow.save()` : recharger le document déclencherait la
	validation de TOUS ses liens, or ce site a des Workflow Action Master manquants hérités d'une
	synchronisation de fixtures interrompue. Un patch de nettoyage ne doit pas échouer sur un défaut
	qu'il ne prétend pas corriger — la réimportation du fixture, juste après, reposera un workflow
	complet et cohérent."""
	frappe.db.delete("Workflow Document State", {
		"parent": "Contract Lifecycle Workflow", "state": ETAT_SUPPRIME,
	})
	for champ in ("state", "next_state"):
		frappe.db.delete("Workflow Transition", {
			"parent": "Contract Lifecycle Workflow", champ: ETAT_SUPPRIME,
		})
	# La transition restante vers la rédaction était conditionnée par `not doc.dd_requise` ; le champ
	# n'existe plus, la condition doit disparaître avec lui.
	frappe.db.set_value("Workflow Transition",
						{"parent": "Contract Lifecycle Workflow", "action": "Passer en rédaction"},
						"condition", None, update_modified=False)

	# Ces masters ne sont supprimables qu'une fois les lignes de workflow parties.
	if frappe.db.exists("Workflow State", ETAT_SUPPRIME):
		frappe.delete_doc("Workflow State", ETAT_SUPPRIME, force=True, ignore_permissions=True)
	for action in _ACTIONS_SUPPRIMEES:
		if frappe.db.exists("Workflow Action Master", action):
			frappe.delete_doc("Workflow Action Master", action, force=True, ignore_permissions=True)


def _purger_notification():
	if frappe.db.exists("Notification", "CT - Passage en Due Diligence"):
		frappe.delete_doc("Notification", "CT - Passage en Due Diligence", force=True,
						  ignore_permissions=True)
