# NetScope

Analyseur de réseau local : liste les appareils de ton réseau, les nomme, devine leur type, signale les ports à risque et
les anomalies, le tout dans une carte interactive. Tout tourne sur ton ordinateur.

> **Projet entièrement généré par IA.** NetScope a été conçu et écrit par Claude (Anthropic) à la demande de l'auteur,
> sans code écrit à la main. Le code a été relu et testé avant publication (tests automatisés, analyse statique), mais il
> est fourni **tel quel, sans garantie**. Relis-le avant de l'utiliser, et **ne scanne que ton propre réseau**.

## Installation

### Option 1 : exécutable Windows

1. Télécharge `NetScope-vX.Y.Z-windows.exe` (ou le `.zip`) dans les [Releases](../../releases).
2. Vérifie l'empreinte : `Get-FileHash NetScope-vX.Y.Z-windows.exe -Algorithm SHA256` et compare avec `SHA256SUMS.txt`.
3. Lance le fichier : une fenêtre s'ouvre et ton navigateur affiche NetScope. Ferme la fenêtre pour quitter.

L'exécutable n'est **pas signé** : Windows SmartScreen ou ton antivirus peut afficher un avertissement (« Informations
complémentaires » puis « Exécuter quand même »). Autorise aussi l'accès réseau privé si le pare-feu le demande.
Les données (noms, historique) sont enregistrées dans un dossier `data/` à côté de l'exécutable.

### Option 2 : depuis le code (Python 3.10+)

```bash
python -m venv .venv
# Windows :  .venv\Scripts\activate        Linux / macOS :  source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

L'interface s'ouvre sur http://127.0.0.1:5050. Variables facultatives : `NETSCOPE_PORT`, `NETSCOPE_NO_BROWSER=1`.

## Fonctions

- **Détection** : ping, puis table ARP pour retrouver les appareils qui bloquent le ping.
- **Noms** : DNS inverse (via la box), mDNS, NetBIOS et UPnP ; la source du nom est indiquée.
- **Fabricant** d'après la MAC (table locale `data/oui.json`, issue du registre public IEEE) ; **modèle** via UPnP et titre de la page web.
- **Type et icône** devinés (routeur, ordinateur, téléphone, caméra, imprimante, TV, NAS, objet connecté) avec la raison affichée ; modifiables.
- **Noms personnalisés**, rattachement d'un appareil à un autre (ex. caméras → routeur TP-Link), appareils hors ligne, nouveaux appareils.
- **Carte** : zoom, déplacement, regroupement par type. **Recherche et filtres.** Actualisation automatique, courbe de latence.
- **Ports à risque** : badge « À vérifier » pour Telnet, FTP, RDP, VNC et les caméras en HTTP, avec conseils et possibilité d'ignorer.
- **Alertes réseau** : MAC de la box modifiée, IP réattribuée ou instable, même MAC sur plusieurs IP.

## Mises à jour

En bas de la page, **« Rechercher une mise à jour »** compare ta version à la dernière release GitHub. C'est le seul
moment où NetScope contacte Internet (une requête vers `api.github.com`), et uniquement quand tu cliques. Le
téléchargement reste manuel. Avant de publier, remplace `GITHUB_REPO` dans `app.py` par ton dépôt.

## Plusieurs réseaux (ex. routeur TP-Link derrière la box)

Ajoute le second réseau dans `data/config.json` :

```json
{ "extra_networks": ["192.168.0.0/24"] }
```

Il n'est visible que si ton PC peut le joindre. Les appareils trouvés se rattachent à un appareil de type « Routeur »
(autre que la box). Si le TP-Link est en mode point d'accès, tout est déjà dans le même réseau.

## Confidentialité et sécurité

- Le serveur n'écoute que sur `127.0.0.1`, vérifie l'en-tête `Host` et `Origin` (protection contre les pages web
  malveillantes et le DNS rebinding) et envoie des en-têtes CSP.
- Aucune donnée n'est envoyée sur Internet, sauf la vérification de mise à jour demandée par l'utilisateur.
- Le DNS inverse utilise le résolveur de ton PC (en général la box).
- Le scan teste une vingtaine de ports courants et lit la page d'accueil web des appareils (sans proxy ni redirection
  hors de l'appareil). Un antivirus peut le signaler.
- Tes données personnelles (`data/custom.json`, `history.json`, `ipmap.json`, `alerts.json`, `config.json`) sont exclues
  de Git par le `.gitignore`.

## Limites

- Sous-réseau principal supposé en `/24`.
- Un appareil qui bloque le ping n'est détecté que s'il apparaît dans la table ARP ; une entrée récente d'un appareil
  parti peut persister un moment.
- Les téléphones utilisent souvent une MAC aléatoire : pas de fabricant. Les types sont des estimations.
- Un répéteur Wi-Fi ou un routeur en proxy ARP peut déclencher l'alerte « même MAC sur plusieurs IP » sans danger.

## Développement

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pyflakes app.py tests
python -m pytest -q
```

Construire l'exécutable sous Windows : `build_exe.bat` (résultat dans `dist\NetScope.exe`).
Publier une release : voir [RELEASING.md](RELEASING.md).

## Licence

[MIT](LICENSE). Données des fabricants : registre public IEEE (OUI).
