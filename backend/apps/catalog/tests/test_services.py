"""Services du catalogue : une lecture périmée n'écrase jamais une modification."""

from __future__ import annotations

import pytest
from rest_framework.exceptions import ValidationError

from apps.accounts.tests.factories import GestionnaireFactory
from apps.catalog.models import Emballage, Produit
from apps.catalog.services import modifier_emballage, modifier_produit
from apps.catalog.tests.factories import EmballageFactory, ProduitFactory

pytestmark = pytest.mark.django_db


def test_modification_sur_lecture_perimee_conserve_l_autre_changement() -> None:
    auteur, produit = GestionnaireFactory(), ProduitFactory(nom="Eau", prix=500)
    perime = Produit.objects.get(pk=produit.pk)
    modifier_produit(auteur, produit, {"prix": 600, "actif": False})
    rendu = modifier_produit(auteur, perime, {"nom": "Eau 1 L"})
    relu = Produit.objects.get(pk=produit.pk)
    assert (relu.nom, relu.prix, relu.actif) == ("Eau 1 L", 600, False)
    assert (rendu.nom, rendu.prix, rendu.actif) == ("Eau 1 L", 600, False)


def test_consigne_verifiee_sur_les_valeurs_actuelles() -> None:
    auteur = GestionnaireFactory()
    produit = ProduitFactory(emballage=EmballageFactory(), emballages_par_unite=1)
    perime = Produit.objects.get(pk=produit.pk)
    modifier_produit(auteur, produit, {"emballage": None, "emballages_par_unite": None})
    with pytest.raises(ValidationError):
        modifier_produit(auteur, perime, {"emballages_par_unite": 2})


def test_emballage_sur_lecture_perimee_conserve_l_autre_changement() -> None:
    auteur, emballage = GestionnaireFactory(), EmballageFactory(montant_consigne=2500)
    perime = Emballage.objects.get(pk=emballage.pk)
    modifier_emballage(auteur, emballage, {"montant_consigne": 3000})
    modifier_emballage(auteur, perime, {"nom": "Casier 24"})
    relu = Emballage.objects.get(pk=emballage.pk)
    assert (relu.nom, relu.montant_consigne) == ("Casier 24", 3000)
