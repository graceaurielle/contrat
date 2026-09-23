"""Répare le chaînon manquant entre un compte client et sa fiche tiers (Phase 16).

`api.importer_tiers_client` matérialisait un cocontractant du portail en `Tiers` sans reporter son
adresse. Le portail se mordait donc la queue : un client qu'il connaissait *par son e-mail* donnait
un tiers sans e-mail, et la transmission à la signature échouait sur « ce tiers n'a pas d'e-mail de
contact » — le contrat affichait « En attente de signature » alors que personne n'avait accès à son
espace.

Deux réparations, dans cet ordre :

1. compléter l'adresse des tiers créés depuis le portail (jamais écraser une adresse existante) ;
2. rejouer la mise à disposition des contrats bloqués — ceux qui sont à la signature sans
   `client_utilisateur`. `ouvrir_signature` étant idempotente, la rejouer ne produit ni doublon de
   compte ni second PDF.

Idempotent : relancé, il ne trouve plus rien à réparer.
"""

import frappe

from contract_te.contract_te import clients, signature_engine


def execute():
	completes = _completer_adresses()
	repris = _rejouer_transmissions()

	if completes or repris:
		frappe.db.commit()

	print(f"contract_te — phase 16 : {len(completes)} tiers complété(s), "
		  f"{len(repris)} transmission(s) rejouée(s)")
	for nom, email in completes:
		print(f"   tiers {nom} → {email}")
	for nom, etat in repris:
		print(f"   contrat {nom} → {etat}")


def _completer_adresses():
	"""Reporte l'adresse du compte client sur le tiers homonyme resté sans contact.

	Le rapprochement se fait par le nom parce que c'est exactement la règle qu'a suivie l'import :
	`Tiers` est nommé `field:raison_sociale`, et l'import y a écrit le `full_name` du compte."""
	completes = []
	for c in clients.clients_connus():
		nom, email = c["nom"], c["email"]
		if not frappe.db.exists("Tiers", nom):
			continue
		if frappe.db.get_value("Tiers", nom, "contact_email"):
			continue
		frappe.db.set_value("Tiers", nom, "contact_email", email, update_modified=False)
		completes.append((nom, email))
	return completes


def _rejouer_transmissions():
	"""Contrats à la signature dont l'accès client n'a jamais pu s'ouvrir."""
	repris = []
	bloques = frappe.get_all("Contract",
							 filters={"statut": signature_engine.ETAT_SIGNATURE,
									  "client_utilisateur": ["in", ["", None]]},
							 pluck="name")
	for nom in bloques:
		contrat = frappe.get_doc("Contract", nom)
		resultat = signature_engine.ouvrir_signature(contrat)
		repris.append((nom, resultat["client"] or "toujours sans accès — "
					   + "; ".join(resultat["avertissements"])))
	return repris
