import frappe
from frappe.utils import add_days, getdate, nowdate

from contract_te.portal_common import base_context

login_required = True
no_cache = 1

# États terminaux d'une demande contractuelle (Contract Request Workflow).
_ETATS_DEMANDE_TERMINAUX = {"Clôturée", "Rejetée"}
_NIVEAUX_RISQUE_ELEVES = {"Élevé", "Critique"}


def get_context(context):
	base_context(context, active_page="contrats", title="Contrats — Tableau de bord")

	demandes = frappe.get_all(
		"Contract Request",
		fields=["name", "objet", "workflow_state", "categorie_criticite", "modified"],
		order_by="modified desc", page_length=500, ignore_permissions=True,
	)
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
