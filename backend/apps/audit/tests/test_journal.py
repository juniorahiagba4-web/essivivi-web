"""Journal d'audit : écriture, immuabilité (modèle, queryset, base), consultation."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction
from django.test import RequestFactory

from apps.accounts.tests.factories import AdminFactory, ClientFactory
from apps.audit.models import ActionAudit, JournalAudit, JournalImmuable
from apps.audit.services import journaliser

pytestmark = pytest.mark.django_db


@pytest.fixture
def entree() -> JournalAudit:
    return journaliser(
        ActionAudit.CONNEXION,
        auteur=ClientFactory(),
        entite="User",
        entite_id="42",
        details={"mfa": False},
        requete=RequestFactory().get("/", REMOTE_ADDR="203.0.113.7"),
    )


def test_journaliser_enregistre_l_auteur_l_ip_et_les_details(entree: JournalAudit) -> None:
    entree.refresh_from_db()
    assert entree.action == "CONNEXION"
    assert entree.adresse_ip == "203.0.113.7"
    assert entree.details == {"mfa": False}
    assert "CONNEXION User:42" in str(entree)


def test_ip_invalide_ignoree() -> None:
    requete = RequestFactory().get("/", REMOTE_ADDR="pas-une-ip")
    assert (
        journaliser(ActionAudit.CONNEXION, auteur=None, entite="User", requete=requete).adresse_ip
        is None
    )


def test_modification_interdite_par_le_modele(entree: JournalAudit) -> None:
    entree.action = "FALSIFIE"
    with pytest.raises(JournalImmuable):
        entree.save()
    with pytest.raises(JournalImmuable):
        entree.delete()


def test_modification_interdite_par_le_queryset(entree: JournalAudit) -> None:
    with pytest.raises(JournalImmuable):
        JournalAudit.objects.filter(pk=entree.pk).update(action="FALSIFIE")
    with pytest.raises(JournalImmuable):
        JournalAudit.objects.filter(pk=entree.pk).delete()


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit_journalaudit SET action = 'FALSIFIE' WHERE id = %s",
        "DELETE FROM audit_journalaudit WHERE id = %s",
    ],
)
def test_modification_interdite_par_la_base(entree: JournalAudit, sql: str) -> None:
    """Même en SQL direct (contournement de l'ORM), le trigger refuse."""
    with (
        pytest.raises(DatabaseError, match="ajout seul"),
        transaction.atomic(),
        connection.cursor() as curseur,
    ):
        curseur.execute(sql, [entree.pk])
    entree.refresh_from_db()
    assert entree.action == "CONNEXION"


def test_consultation_par_l_admin_avec_filtres(client_de: Any) -> None:
    admin = AdminFactory()
    journaliser(ActionAudit.CONNEXION, auteur=admin, entite="User", entite_id=admin.pk)
    journaliser(ActionAudit.ROLE_CHANGE, auteur=admin, entite="User", entite_id="x")

    reponse = client_de(admin).get("/api/v1/audit/", {"action": "ROLE_CHANGE"})

    assert reponse.status_code == 200
    resultats = reponse.json()["results"]
    assert [r["action"] for r in resultats] == ["ROLE_CHANGE"]
    assert resultats[0]["auteur_nom"] == str(admin)


def test_consultation_d_une_entree_sans_auteur(client_de: Any) -> None:
    entree = journaliser(ActionAudit.CONNEXION, auteur=None, entite="User")
    corps = client_de(AdminFactory()).get(f"/api/v1/audit/{entree.pk}/").json()
    assert corps["auteur_nom"] is None


def test_le_journal_n_est_pas_modifiable_par_l_api(client_de: Any) -> None:
    api = client_de(AdminFactory())
    entree = journaliser(ActionAudit.CONNEXION, auteur=None, entite="User")
    assert api.delete(f"/api/v1/audit/{entree.pk}/").status_code == 405
    assert (
        api.patch(f"/api/v1/audit/{entree.pk}/", {"action": "X"}, format="json").status_code == 405
    )
