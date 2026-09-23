"""Moteur de bascule demande → contrat.

Le contrat est l'objet de travail ; la demande n'est que le besoin exprimé qui l'a motivé. Depuis la
Phase 12 la bascule intervient **au début** du parcours et non plus à la fin : le juriste prend en
charge une demande soumise, le contrat naît à cet instant en « En instruction », et c'est lui qui
porte l'analyse, la Due Diligence, la rédaction, la validation et la signature. La demande, elle,
passe en « Prise en charge » — état terminal — et devient une fiche de besoin en lecture.

Avant la Phase 12 le contrat naissait à l'entrée de la demande en « Signée » : on rédigeait, on
validait et on signait un contrat qui n'existait pas encore, et rien ne pouvait s'y rattacher.

L'insertion se fait ignore_permissions=True : l'habilitation d'appel est contrôlée en amont — par
le fait même que la transition « Prendre en charge » ait été acceptée, laquelle n'est ouverte qu'au
CT Juriste Senior. Une fois créé, le Contract déclenche de lui-même le moteur de risques et la
génération des échéances (doc_events["Contract"]["after_insert"], hooks.py) : rien à rejouer ici.
"""

import frappe
from frappe import _
from frappe.utils import add_months, formatdate, getdate, nowdate

# État de la demande qui ouvre la génération du contrat. Terminal côté demande : une fois prise en
# charge, elle ne bouge plus (Contract Request Workflow, fixtures/workflow.json).
ETAT_PRISE_EN_CHARGE = "Prise en charge"
ETATS_GENERATION = {ETAT_PRISE_EN_CHARGE}

# État d'entrée du contrat : première étape du Contract Lifecycle Workflow.
ETAT_INITIAL_CONTRAT = "En instruction"

# Champs recopiés tels quels de la demande vers le contrat. Ce sont des *résultats* d'instruction
# (la criticité calculée), pas les critères qui les produisent : ceux-là restent sur la demande,
# seule à porter la qualification, et le contrat les réinterroge via Contract.demande().
_CHAMPS_REPORTES = (
	"demandeur", "juriste_assigne",
	"score_criticite", "categorie_criticite", "detail_criticite",
)


def contrat_lie(demande_name):
	"""Nom du Contract déjà issu de cette demande, ou None."""
	noms = frappe.get_all("Contract", filters={"contract_request": demande_name}, pluck="name")
	return noms[0] if noms else None


def creer_contrat_depuis_demande(demande):
	"""Crée (ou retourne, idempotent) le Contract issu de `demande` (Document Contract Request).

	Lève si l'état de la demande ne permet pas encore la génération. Ne reprend que ce qui a été
	instruit en amont — dates, montant estimé, tiers, catégorie, criticité — jamais les clauses ni
	les signataires : le corps du contrat se compose à la prise en charge, depuis la bibliothèque
	contractuelle (Phase 13), et les signataires n'existent qu'à l'approche de la signature."""
	existant = contrat_lie(demande.name)
	if existant:
		return frappe.get_doc("Contract", existant)

	if (demande.workflow_state or "") not in ETATS_GENERATION:
		frappe.throw(
			_("Le contrat ne peut être généré qu'une fois la demande prise en charge par le juridique."),
			title=_("Demande non prise en charge"),
		)

	ctr = frappe.new_doc("Contract")
	ctr.contract_request = demande.name
	ctr.intitule_officiel = demande.objet
	ctr.tiers = demande.tiers
	ctr.categorie_contrat = demande.categorie_contrat
	ctr.montant_engage = demande.montant_estime
	ctr.statut = ETAT_INITIAL_CONTRAT
	for champ in _CHAMPS_REPORTES:
		ctr.set(champ, demande.get(champ))
	# Le juriste qui prend en charge devient le porteur du dossier s'il n'en avait pas déjà un.
	if not ctr.juriste_assigne:
		ctr.juriste_assigne = frappe.session.user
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


# ----------------------------------------------------------------------
# Expiration automatique (tâche quotidienne, scheduler_events["daily"])
# ----------------------------------------------------------------------
# États dans lesquels un contrat vit sa durée et peut encore être reconduit. Passée sa date
# d'expiration sans reconduction, il est expiré d'office : l'ancien bouton « Constater l'expiration »
# demandait à un Contract Manager de constater ce que la date dit toute seule, et un contrat expiré
# restait « En cours d'exécution » tant que personne n'y pensait.
ETATS_EXPIRABLES = ("En cours d'exécution", "En renouvellement")
ETAT_EXPIRE = "Expiré"
NOTIFICATION_EXPIRATION = "CT - Contrat expiré"


def expirer_contrats_echus():
	"""Point d'entrée du scheduler (quotidien). Testable en appel direct ; retourne les contrats
	basculés.

	Bascule en « Expiré » tout contrat en exécution ou en renouvellement dont la date d'expiration
	est dépassée. Le dernier jour du contrat compte : on expire à partir du lendemain. Idempotent —
	un contrat expiré n'est plus dans ETATS_EXPIRABLES.

	Le workflow n'a plus de transition vers « Expiré » (aucun utilisateur n'a à la jouer), donc
	`doc.save()` est impossible ici : validate_workflow rejette tout changement d'état sans
	transition. L'état est écrit en base, et ce que save() aurait produit est rejoué explicitement :
	la trace dans le fil du document et la notification « CT - Contrat expiré » (fixture), qui ne se
	déclenche d'elle-même que sur un save."""
	aujourd = nowdate()
	noms = frappe.get_all(
		"Contract",
		filters={"statut": ["in", ETATS_EXPIRABLES], "date_expiration": ["<", aujourd]},
		pluck="name",
	)
	for name in noms:
		try:
			_expirer_contrat(name)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"contract_te — expiration {name}")
	return noms


def _expirer_contrat(name):
	frappe.db.set_value("Contract", name, "statut", ETAT_EXPIRE)
	ctr = frappe.get_doc("Contract", name)
	frappe.get_doc({
		"doctype": "Comment",
		"comment_type": "Info",
		"reference_doctype": "Contract",
		"reference_name": name,
		"content": _("Contrat expiré automatiquement : date d'expiration ({0}) dépassée sans "
					 "reconduction.").format(formatdate(ctr.date_expiration)),
	}).insert(ignore_permissions=True)
	try:
		frappe.get_doc("Notification", NOTIFICATION_EXPIRATION).send(ctr)
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"contract_te — notification expiration {name}")
