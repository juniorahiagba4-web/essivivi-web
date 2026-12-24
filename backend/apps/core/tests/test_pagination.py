from typing import Any, cast

from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.core.pagination import TAILLE_MAX_PAGE, PaginationStandard


def _page(params: str) -> list[int]:
    requete = Request(APIRequestFactory().get(f"/x?{params}"))
    # DRF pagine aussi les listes ; les stubs n'annoncent que des QuerySet.
    page: list[int] | None = PaginationStandard().paginate_queryset(
        cast("Any", list(range(1000))), requete
    )
    assert page is not None
    return list(page)


def test_taille_par_defaut() -> None:
    assert len(_page("")) == 20


def test_taille_plafonnee_a_100() -> None:
    assert len(_page("page_size=5000")) == TAILLE_MAX_PAGE
