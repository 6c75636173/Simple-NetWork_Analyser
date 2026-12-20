# NetScope — prototype local

Visualise les appareils du réseau local (ping, ARP, DNS inverse, mDNS, NetBIOS, UPnP).

## Lancement

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux / macOS:
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Ouvrir http://127.0.0.1:5050 puis cliquer sur « Scanner le réseau ».

## Fonctions

- **Détection** : ping, puis table ARP pour retrouver les appareils qui bloquent le ping (marqués « Détecté via ARP »).
- **Noms** : DNS inverse (via la box), mDNS, NetBIOS (UDP 137) et UPnP. Le détail indique la source du nom.
- **Modèle** : découverte UPnP (fabricant, modèle) et titre de la page web de l'appareil (ex. « Tapo C200 »).
- **Fabricant** : déduit de l'adresse MAC avec la table locale `data/oui.json`.
- **Type et icône** : devinés d'après le nom, le fabricant, le modèle, la page web, les ports et les services. Le détail
  affiche la raison du choix. Modifiable à la main.
- **Renommage** : choisis le nom et le type de chaque appareil. Retenus par adresse MAC dans `data/custom.json`.
- **Nouveaux appareils** : un bandeau signale tout appareil jamais vu (historique dans `data/history.json`). Le premier scan sert de référence.
- **Hors ligne** : les appareils déjà vus mais absents restent dans la liste (« Oublier » pour les retirer).
- **Actualisation auto** : rescan rapide toutes les minutes. Le bouton « Scanner » refait une analyse complète.
- **Latence** : courbe des dernières mesures par appareil.
- **Carte** : molette pour zoomer, glisser pour déplacer, boutons +, − et recentrer. Les appareils du même type sont regroupés.
- **Recherche et filtres** : champ de recherche et filtres par type. La carte grise ce qui ne correspond pas.
- **Topologie** : dans le panneau de détails, « Connecté via » rattache un appareil à un autre (ex. les caméras au routeur TP-Link).

## Plusieurs réseaux (ex. routeur TP-Link derrière la box)

Si le TP-Link crée son propre sous-réseau, ajoute-le dans `data/config.json` :

```json
{ "extra_networks": ["192.168.0.0/24"] }
```

Le scan ne le verra que si ton PC peut joindre ce réseau (route statique). Les appareils trouvés dans ce
réseau se rattachent automatiquement à un appareil de type « Routeur » (autre que la box).
Si le TP-Link est en mode point d'accès, tout est déjà dans le même réseau : rattache les caméras à la main.

## Confidentialité

Le serveur n'écoute que sur `127.0.0.1`. Aucune donnée n'est envoyée sur Internet. Le DNS inverse utilise le
résolveur de ton PC (en général la box). Le scan teste une vingtaine de ports courants sur les appareils de ton
réseau et lit leur page d'accueil web (sans proxy ni redirection hors de l'appareil), ce qu'un antivirus peut signaler. Utilise-le uniquement sur ton propre réseau.

## Limites

- Sous-réseau principal supposé en `/24`.
- Un appareil qui bloque le ping n'est détecté que s'il apparaît dans la table ARP (une entrée récente d'un appareil parti peut persister un moment).
- Les téléphones utilisent souvent une adresse MAC aléatoire : pas de fabricant.
- Les types sont des estimations.