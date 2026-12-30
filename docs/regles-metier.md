# Règles métier (RG01 à RG25)

Texte du cahier des charges, fourni par le porteur du projet le 2026-12-29.
Les règles sont regroupées par thème ; chacune doit être vérifiée côté serveur,
jamais seulement dans l'interface.

Les interprétations retenues sont dans [questions-ouvertes.md](questions-ouvertes.md).

## Commande et répartition

- **RG01** — Une commande appartient à un client et contient au moins une ligne.
- **RG02** — montantTotal = montantProduits + fraisLivraison + montantConsigne.
- **RG03** — Une commande n'est acceptée que si le stock libre total (magasin + livreurs) couvre chaque ligne, et, pour un client à paiement à la commande obligatoire, si un paiement est CONFIRME.
- **RG04** — Pour chaque produit, la somme des quantités des affectations actives (PROPOSEE, ACCEPTEE, EN_ROUTE, LIVREE) ne dépasse jamais la quantité commandée.
- **RG05** — Une affectation ne porte que sur des quantités que sa source peut couvrir en stock libre au moment de l'affectation.
- **RG06** — La commande est AFFECTEE quand toutes ses quantités sont couvertes ; LIVREE quand toutes ses affectations actives sont LIVREES ; PARTIELLEMENT_LIVREE si au moins une l'est et pas toutes.
- **RG07** — Les frais de livraison sont calculés une seule fois pour la commande, quel que soit le nombre de livreurs ; ils sont nuls pour un retrait au magasin.

## Livreurs et refus

- **RG08** — Un livreur n'est proposé que s'il est DISPONIBLE ou EN_LIVRAISON avec de la capacité, non SUSPENDU, et n'a pas déjà refusé cette commande.
- **RG09** — Un refus exige un motif choisi dans une liste ; au plus 3 refus par livreur et par jour (expirations comprises) ; au-delà, refuser est impossible.
- **RG10** — Chaque refus crée une entrée « à examiner » pour le gestionnaire, qui peut appliquer une sanction ; une suspension rend le livreur SUSPENDU jusqu'à sa date de fin.
- **RG11** — Une affectation sans réponse expire après le délai paramétré (10 minutes).

## Stock et emballages

- **RG12** — Aucun stock ne devient négatif ; un mouvement qui le rendrait négatif est refusé.
- **RG13** — Un mouvement n'est jamais modifié ni supprimé ; une erreur se corrige par un mouvement inverse avec motif.
- **RG14** — Chaque mouvement enregistre article, quantité, source, destination, stock avant et après, auteur, heure, et l'affectation concernée le cas échéant.
- **RG15** — À la livraison, quantiteDue de vides = nombre d'emballages consignés livrés ; écart = due − récupérée ; un écart positif s'ajoute au solde d'emballages du client, ou est facturé au prix de consigne si le client n'a pas de compte emballages.
- **RG16** — Après chaque mouvement, si le stock libre d'un article dans un emplacement passe sous son seuil, une alerte STOCK_BAS est créée (une seule active à la fois) et notifiée au gestionnaire, et au livreur s'il s'agit de son stock ; elle est résolue automatiquement quand le stock repasse au-dessus.

## Paiement et frais

- **RG17** — fraisLivraison = max(fraisMinimum, arrondi(distanceKm × prixKm)) ; la distance est l'itinéraire routier magasin → client.
- **RG18** — Un paiement en ligne est EN_ATTENTE jusqu'à confirmation du gestionnaire ; un paiement en espèces saisi par le livreur est CONFIRME et s'ajoute à la somme qu'il doit remettre le soir.
- **RG19** — statutPaiement de la commande : NON_PAYEE, PARTIELLEMENT_PAYEE ou PAYEE selon la somme des paiements CONFIRMES.

## Annulation et traçabilité

- **RG20** — Le client peut annuler tant qu'aucune part n'est EN_ROUTE ; toutes les réservations sont libérées ; un paiement confirmé donne lieu à un remboursement à traiter par le gestionnaire.
- **RG21** — Chaque changement de statut est journalisé et publié dans la conversation de la commande sous forme de message système.

## Retrait au magasin

- **RG22** — Une commande en retrait n'a qu'une part, dont la source est le magasin, sans livreur ni frais de livraison.
- **RG23** — Le stock du magasin est réservé dès l'acceptation ; la part et la commande passent PRETE quand le gestionnaire a préparé la commande, et le client est notifié.
- **RG24** — La remise au comptoir suit les mêmes règles qu'une livraison : code du client, vides rendus, paiement, mouvements LIVRAISON et RECUPERATION_VIDES depuis le magasin.
- **RG25** — Une commande non retirée après le délai paramétré (delaiRetraitJours) est relancée par la messagerie, puis peut être annulée par le gestionnaire avec libération du stock.
