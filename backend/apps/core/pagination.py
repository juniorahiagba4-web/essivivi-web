"""Pagination standard : jamais plus de 100 éléments par page."""

from rest_framework.pagination import PageNumberPagination

TAILLE_MAX_PAGE = 100


class PaginationStandard(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = TAILLE_MAX_PAGE
