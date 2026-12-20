# Changelog

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Versions suivant [SemVer](https://semver.org/lang/fr/).

## [1.0.0] - 2026-12-20

### Ajouté
- Scan du réseau local (ping + table ARP) et carte interactive (zoom, déplacement, regroupement par type).
- Noms des appareils via DNS inverse, mDNS, NetBIOS et UPnP ; fabricant d'après la MAC (table locale).
- Type d'appareil deviné avec la raison affichée, modifiable ; noms et rattachements personnalisés.
- Nouveaux appareils, appareils hors ligne, historique de latence, actualisation automatique.
- Badge « À vérifier » pour Telnet, FTP, RDP, VNC et caméras en HTTP.
- Alertes réseau : MAC de la box modifiée, IP réattribuée ou instable, même MAC sur plusieurs IP.
- Recherche, filtres, exécutable Windows, vérification manuelle des mises à jour via GitHub.

### Sécurité
- Serveur limité à `127.0.0.1`, contrôle de l'en-tête Host / Origin, en-têtes CSP.
