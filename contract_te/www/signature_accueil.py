"""Accueil du cocontractant — /signature-accueil

Ce que le client voit en arrivant : les contrats qui lui ont été transmis pour signature, et ceux
qu'il a déjà signés. Rien d'autre du portefeuille : le périmètre vient de
`signature_engine.contrats_du_client`, seule définition du cloisonnement client (cf. §15.2).

Nom de fichier en *underscore* alors que la route est `/signature-accueil` : Frappe importe le
contrôleur par son chemin Python, où le tiret est illégal.
"""

import frappe
from frappe.utils import fmt_money

from contract_te.contract_te import signature_engine
from contract_te.portal_common import client_context

login_required = True
no_cache = 1


def get_context(context):
	user = client_context(context, active_page="signature-accueil", title="Mes contrats à signer")

	noms = signature_engine.contrats_du_client(user)
	contrats = []
	if noms:
		contrats = frappe.get_all(
			"Contract",
			filters={"name": ["in", noms]},
			fields=["name", "intitule_officiel", "statut", "tiers", "categorie_contrat",
					"montant_engage", "date_prise_effet", "date_expiration", "document_pdf",
					"document_signe", "document_contresigne", "date_transmission_signature",
					"date_depot_signature", "date_signature"],
			order_by="date_transmission_signature desc, modified desc",
			page_length=0, ignore_permissions=True)

	a_signer, historique = [], []
	for c in contrats:
		c["a_signer"] = c.statut == signature_engine.ETAT_SIGNATURE and not c.document_signe
		c["en_attente_verif"] = (c.statut == signature_engine.ETAT_SIGNATURE and bool(c.document_signe)
								 and not c.document_contresigne)
		# L'exemplaire signé des deux parties lui a été retourné : c'est ce qu'il doit voir en premier.
		c["retourne"] = bool(c.document_contresigne)
		c["montant_fmt"] = fmt_money(c.montant_engage, currency="XOF") if c.montant_engage else ""
		(a_signer if c.statut == signature_engine.ETAT_SIGNATURE else historique).append(c)

	context.a_signer = a_signer
	context.historique = historique
	# L'entreprise qui transmet : le client doit reconnaître au premier coup d'œil de qui vient le
	# document. Même source que le PDF — aucune identité en dur (cf. document_engine).
	from contract_te.contract_te import document_engine

	context.nous = document_engine.identite_entreprise()
