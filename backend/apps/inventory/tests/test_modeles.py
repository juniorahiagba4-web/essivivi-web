"""Garanties portées par la base : soldes valides, mouvements en ajout seul, emplacements."""

from __future__ import annotations

import importlib

import pytest
from django.apps import apps
from django.db import DatabaseError, IntegrityError, connection, transaction

from apps.accounts import services as comptes
from apps.accounts.models import Role
from apps.accounts.tests.factories import AdminFactory, GestionnaireFactory, LivreurFactory
from apps.catalog.tests.factories import ProduitFactory
from apps.inventory.models import (
    Emplacement,
    MouvementImmuable,
    MouvementStock,
    Stock,
    TypeEmplacement,
    TypeMouvement,
)
from apps.inventory.services import emplacement_de, magasin

pytestmark = pytest.mark.django_db


@pytest.fixture
def mouvement() -> MouvementStock:
    return MouvementStock.objects.create(
        article=ProduitFactory(),
        type=TypeMouvement.ENTREE,
        quantite=5,
        destination=magasin(),
        destination_quantite_avant=0,
        destination_quantite_apres=5,
        destination_reserve_avant=0,
        destination_reserve_apres=0,
        auteur=GestionnaireFactory(),
    )


def test_rg12_la_base_refuse_un_stock_negatif() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Stock.objects.create(emplacement=magasin(), article=ProduitFactory(), quantite=-1)


def test_rg12_la_base_refuse_un_reserve_superieur_a_la_quantite() -> None:
    with pytest.raises(IntegrityError, match="stock_reserve_couvert"), transaction.atomic():
        Stock.objects.create(emplacement=magasin(), article=ProduitFactory(), quantite=2, reserve=3)


def test_stock_libre() -> None:
    stock = Stock.objects.create(
        emplacement=magasin(), article=ProduitFactory(nom="Eau"), quantite=5, reserve=2
    )
    assert stock.libre == 3
    assert str(stock) == "Eau @ Magasin : 5 (réservé 2)"


def test_rg13_mouvement_immuable_par_le_modele(mouvement: MouvementStock) -> None:
    mouvement.quantite = 50
    with pytest.raises(MouvementImmuable):
        mouvement.save()
    with pytest.raises(MouvementImmuable):
        mouvement.delete()


def test_rg13_mouvement_immuable_par_le_queryset(mouvement: MouvementStock) -> None:
    with pytest.raises(MouvementImmuable):
        MouvementStock.objects.filter(pk=mouvement.pk).update(quantite=50)
    with pytest.raises(MouvementImmuable):
        MouvementStock.objects.filter(pk=mouvement.pk).delete()


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE inventory_mouvementstock SET quantite = 50 WHERE id = %s",
        "DELETE FROM inventory_mouvementstock WHERE id = %s",
    ],
)
def test_rg13_mouvement_immuable_par_la_base(mouvement: MouvementStock, sql: str) -> None:
    with (
        pytest.raises(DatabaseError, match="ajout seul"),
        transaction.atomic(),
        connection.cursor() as curseur,
    ):
        curseur.execute(sql, [mouvement.pk])
    mouvement.refresh_from_db()
    assert mouvement.quantite == 5
    assert str(mouvement).startswith("ENTREE 5 x ")


def test_un_seul_magasin() -> None:
    assert magasin() == magasin()
    with pytest.raises(IntegrityError, match="emplacement_magasin_unique"), transaction.atomic():
        Emplacement.objects.create(type=TypeEmplacement.MAGASIN, nom="Second magasin")


def test_un_emplacement_livreur_exige_un_livreur() -> None:
    with pytest.raises(IntegrityError, match="emplacement_livreur_coherent"), transaction.atomic():
        Emplacement.objects.create(type=TypeEmplacement.LIVREUR, nom="Sans livreur")


def test_emplacement_de_est_stable() -> None:
    profil = LivreurFactory().profil_livreur
    assert emplacement_de(profil) == emplacement_de(profil)
    assert str(emplacement_de(profil)) == f"Livreur {profil.matricule}"


def test_creer_un_compte_livreur_cree_son_emplacement() -> None:
    livreur = comptes.creer_compte(
        AdminFactory(),
        comptes.DonneesCompte(
            email="koffi@exemple.tg",
            prenom="Koffi",
            nom="A.",
            role=Role.LIVREUR,
            telephone=None,
            matricule="LIV-900",
        ),
    )
    assert Emplacement.objects.get(livreur=livreur.profil_livreur).type == TypeEmplacement.LIVREUR


def test_creer_un_gestionnaire_ne_cree_pas_d_emplacement() -> None:
    comptes.creer_compte(
        AdminFactory(),
        comptes.DonneesCompte(
            email="g@exemple.tg",
            prenom="G",
            nom="G",
            role=Role.GESTIONNAIRE,
            telephone=None,
            matricule=None,
        ),
    )
    assert not Emplacement.objects.filter(type=TypeEmplacement.LIVREUR).exists()


def test_la_migration_couvre_les_livreurs_existants() -> None:
    profil = LivreurFactory().profil_livreur
    migration = importlib.import_module("apps.inventory.migrations.0003_emplacements_initiaux")
    migration.creer(apps, None)
    migration.creer(apps, None)  # rejouable
    assert Emplacement.objects.get(livreur=profil).nom == f"Livreur {profil.matricule}"
    assert Emplacement.objects.filter(type=TypeEmplacement.MAGASIN).count() == 1
