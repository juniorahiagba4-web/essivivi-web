"""Configuration du projet Django ESSIVIVI."""

from config.celery import app as celery_app

__all__ = ["celery_app"]
