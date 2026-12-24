from apps.core.logging import MASQUE, masquer_donnees_sensibles


def _masquer(**evenement: object) -> dict[str, object]:
    return dict(masquer_donnees_sensibles(None, "info", dict(evenement)))


def test_cles_sensibles_masquees() -> None:
    resultat = _masquer(
        event="connexion",
        password="Secret123!",
        refresh="abc",
        authorization="Bearer x",
        code_confirmation="123456",
        email="a@b.tg",
    )
    for cle in ("password", "refresh", "authorization", "code_confirmation", "email"):
        assert resultat[cle] == MASQUE
    assert resultat["event"] == "connexion"


def test_valeurs_reconnaissables_masquees_sous_cle_anodine() -> None:
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2lnbmF0dXJl"
    resultat = _masquer(
        event="detail",
        info=f"client kofi@exemple.tg tel +228 90 12 34 56 jeton {jwt}",
        entete="Bearer abc.def-ghi",
    )
    texte = str(resultat["info"])
    assert "kofi@exemple.tg" not in texte
    assert "90 12 34 56" not in texte
    assert jwt not in texte
    assert resultat["entete"] == MASQUE


def test_structures_imbriquees_masquees() -> None:
    resultat = _masquer(event="x", donnees={"profil": {"telephone": "+22890000000", "nom": "Ama"}})
    donnees = resultat["donnees"]
    assert isinstance(donnees, dict)
    assert donnees["profil"]["telephone"] == MASQUE
    assert donnees["profil"]["nom"] == "Ama"


def test_champs_techniques_conserves() -> None:
    resultat = _masquer(event="requete", request_id="abc12345", status_code=200, code="VALIDATION")
    assert resultat["request_id"] == "abc12345"
    assert resultat["status_code"] == 200
    assert resultat["code"] == "VALIDATION"


def test_message_event_masque() -> None:
    resultat = _masquer(event="échec pour kofi@exemple.tg")
    assert "kofi@exemple.tg" not in str(resultat["event"])
