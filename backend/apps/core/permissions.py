"""Permissions transverses."""

from __future__ import annotations

from django.conf import settings
from rest_framework.exceptions import NotFound
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView


class DocumentationActivee(BasePermission):
    """La documentation OpenAPI n'existe pas (404) quand elle est désactivée."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        if not settings.API_DOCS_ENABLED:
            raise NotFound
        return True
