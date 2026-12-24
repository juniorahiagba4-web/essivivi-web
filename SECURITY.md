# Politique de sécurité

## Signaler une vulnérabilité

**Ne publiez jamais une vulnérabilité dans une issue, une PR ou une discussion publique.**

Utilisez le signalement privé de GitHub : onglet **Security → Report a vulnerability**
de ce dépôt. Indiquez :

- le composant (API, front, infra) et la version ou le commit ;
- les étapes de reproduction et l'impact estimé ;
- le `request_id` d'une réponse concernée si vous en avez un.

N'accédez pas aux données d'autres utilisateurs au-delà du strict nécessaire à la
démonstration, ne dégradez pas le service et ne testez pas l'environnement de production
sans accord écrit.

## Engagements

| Étape | Délai |
|---|---|
| Accusé de réception | 3 jours ouvrés |
| Évaluation initiale (gravité CVSS) | 7 jours ouvrés |
| Correctif d'une faille critique ou haute | 30 jours |

Les auteurs de signalements de bonne foi sont crédités (s'ils le souhaitent) dans
l'avis de sécurité publié.

## Versions supportées

Seule la dernière version déployée depuis `main` reçoit des correctifs.

## Référentiels

OWASP ASVS niveau 2, OWASP API Security Top 10, OWASP Top 10. La correspondance entre
exigences, code et tests est tenue dans [docs/securite.md](docs/securite.md).
