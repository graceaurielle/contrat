import frappe
from frappe.utils import add_days, getdate, nowdate

from contract_te.contract_te.permissions import filtrer_demandes
from contract_te.portal_common import base_context, est_demandeur_seul, filtre_mes_demandes

login_required = True
no_cache = 1

# États terminaux d'une demande contractuelle (Contract Request Workflow). Depuis la Phase 12 une
# demande prise en charge est close de son côté : le dossier se poursuit sur le contrat, qui a son
# propre suivi — la compter parmi les demandes en cours ferait un doublon dans le tableau de bord.
_ETATS_DEMANDE_TERMINAUX = {"Prise en charge", "Rejetée"}
_NIVEAUX_RISQUE_ELEVES = {"Élevé", "Critique"}

# Une demande « prise en charge » est une demande **acceptée** : le juridique l'a retenue et en a
# tiré un contrat. C'est le mot du workflow ; côté demandeur on affiche le mot du métier.
_ETAT_ACCEPTEE = "Prise en charge"
_ETAT_REJETEE = "Rejetée"


def get_context(context):
	base_context(context, active_page="contrats", title="Contrats — Tableau de bord")

	# Le demandeur métier « pur » n'a pas le même tableau de bord : il n'a rien à faire des chiffres
	# du portefeuille (échéances, incidents, contrats à risque), qui portent sur des dossiers dont il
	# n'est pas responsable et qu'il n'a pas le droit d'ouvrir. On lui rend le seul tableau qui le
	# concerne — ses demandes à lui — et on s'arrête là. Dès qu'il porte un second rôle du portail,
	# cette branche ne s'applique plus et il retrouve la vue transverse (cf. est_demandeur_seul).
	if est_demandeur_seul():
		return _tableau_demandeur(context)

	# `owner` et `demandeur` ne sont pas affichés : ils servent au filtre du brouillon ci-dessous.
	demandes = filtrer_demandes(frappe.get_all(
		"Contract Request",
		fields=["name", "objet", "workflow_state", "categorie_criticite", "modified",
				"demandeur", "owner"],
		order_by="modified desc", page_length=500, ignore_permissions=True,
	))
	contrats = frappe.get_all(
		"Contract",
		fields=["name", "intitule_officiel", "statut", "niveau_risque_courant",
				"score_risque_courant", "date_expiration", "modified"],
		order_by="modified desc", page_length=500, ignore_permissions=True,
	)

	aujourd = getdate(nowdate())
	horizon = add_days(aujourd, 90)
	echeances_proches = frappe.db.count("Contract Deadline", {
		"statut": ["in", ["À venir", "Alertée"]],
		"date_echeance": ["between", [str(aujourd), str(horizon)]],
	})
	obligations_retard = frappe.db.count("Contract Obligation", {"statut": "En retard"})
	incidents_ouverts = frappe.db.count("Contract Incident", {"workflow_state": ["not in", ["Clôturé", "Résolu", "Clôturée"]]})

	demandes_en_cours = [d for d in demandes if (d.workflow_state or "") not in _ETATS_DEMANDE_TERMINAUX]
	contrats_actifs = [c for c in contrats if c.statut == "En cours d'exécution"]
	contrats_risque = [c for c in contrats if c.niveau_risque_courant in _NIVEAUX_RISQUE_ELEVES]

	# Répartition des contrats par niveau de risque (mini-barres).
	niveaux = ["Très faible", "Faible", "Modéré", "Élevé", "Critique"]
	couleurs = {"Très faible": "#16a34a", "Faible": "#65a30d", "Modéré": "#d97706",
				"Élevé": "#ea580c", "Critique": "#dc2626"}
	total_contrats = len(contrats) or 1
	repartition_risque = []
	for n in niveaux:
		cnt = sum(1 for c in contrats if (c.niveau_risque_courant or "") == n)
		repartition_risque.append({
			"label": n, "count": cnt, "pct": round(cnt * 100 / total_contrats),
			"color": couleurs[n],
		})

	context.update({
		"vue_transverse": True,
		"titre_demandes": "Demandes en cours",
		"vide_demandes": "Aucune demande en cours.",
		"kpis": [
			{"label": "Demandes en cours", "value": len(demandes_en_cours), "accent": "#2563eb"},
			{"label": "Contrats actifs", "value": len(contrats_actifs), "accent": "#0f1c2c"},
			{"label": "Échéances < 90 j", "value": echeances_proches, "accent": "#d97706"},
			{"label": "Obligations en retard", "value": obligations_retard, "accent": "#ba1a1a"},
			{"label": "Contrats à risque élevé", "value": len(contrats_risque), "accent": "#dc2626"},
			{"label": "Incidents ouverts", "value": incidents_ouverts, "accent": "#7c3aed"},
		],
		"repartition_risque": repartition_risque,
		"contrats_recents": contrats[:6],
		"demandes_recentes": demandes_en_cours[:6],
	})


def _tableau_demandeur(context):
	"""Tableau de bord du demandeur métier : ses demandes, et rien d'autre.

	Aucune requête ne sort de son périmètre — pas même comptée. Masquer une carte dans le template
	aurait suffi visuellement, mais le chiffre aurait quand même été calculé sur tout le portefeuille
	et serait parti dans le HTML au premier oubli de garde. Ici il n'existe pas."""
	mes = frappe.get_all(
		"Contract Request",
		or_filters=filtre_mes_demandes(),
		fields=["name", "objet", "workflow_state", "categorie_criticite", "modified"],
		order_by="modified desc", page_length=500, ignore_permissions=True,
	)

	en_cours = [d for d in mes if (d.workflow_state or "") not in _ETATS_DEMANDE_TERMINAUX]
	acceptees = [d for d in mes if d.workflow_state == _ETAT_ACCEPTEE]
	rejetees = [d for d in mes if d.workflow_state == _ETAT_REJETEE]

	context.update({
		"vue_transverse": False,
		"titre_demandes": "Mes demandes en cours",
		"vide_demandes": "Vous n'avez aucune demande en cours.",
		"kpis": [
			{"label": "Mes demandes", "value": len(mes), "accent": "#0f1c2c"},
			{"label": "En cours d'instruction", "value": len(en_cours), "accent": "#2563eb"},
			{"label": "Demandes acceptées", "value": len(acceptees), "accent": "#16a34a"},
			{"label": "Demandes rejetées", "value": len(rejetees), "accent": "#ba1a1a"},
		],
		"demandes_recentes": en_cours[:6],
	})
