# NetScope

Analyseur de réseau local : liste les appareils de votre réseau, les nomme, devine leur type, signale les ports à risque et les anomalies, le tout dans une carte interactive. Tout tourne sur votre ordinateur.

> **Projet entièrement généré par IA.** NetScope a été conçu et écrit par Claude (Anthropic),
> sans code écrit à la main. Le code a été relu et testé avant publication (tests automatisés, analyse statique), mais il
> est fourni **tel quel, sans garantie**. Relisez-le avant de l'utiliser, et **ne scanner que votre propre réseau**.

## Installation

### Option 1 : exécutable Windows

1. Téléchargez `NetScope-vX.Y.Z-windows.exe` (ou le `.zip`) dans les [Releases](../../releases).
2. Vérifiez l'empreinte : `Get-FileHash NetScope-vX.Y.Z-windows.exe -Algorithm SHA256` et comparer avec `SHA256SUMS.txt`.
3. Lancez le fichier : une fenêtre s'ouvre et votre navigateur affiche NetScope. Fermer la fenêtre pour quitter.

L'exécutable n'est **pas signé** : Windows SmartScreen ou votre antivirus peut afficher un avertissement (« Informations
complémentaires » puis « Exécuter quand même »). Autoriser aussi l'accès réseau privé si le pare-feu le demande.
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
- **Noms** : DNS inverse (via le routeur), mDNS, NetBIOS et UPnP ; la source du nom est indiquée.
- **Fabricant** d'après la MAC (table locale `data/oui.json`, issue du registre public IEEE) ; **modèle** via UPnP et titre de la page web.
- **Type et icône** devinés (routeur, ordinateur, téléphone, caméra, imprimante, TV, NAS, objet connecté) avec la raison affichée ; modifiables.
- **Noms personnalisés**, rattachement d'un appareil à un autre (ex. caméras → routeur TP-Link), appareils hors ligne, nouveaux appareils.
- **Carte** : zoom, déplacement, regroupement par type. **Recherche et filtres.** Actualisation automatique, courbe de latence.
- **Ports à risque** : badge « À vérifier » pour Telnet, FTP, RDP, VNC et les caméras en HTTP, avec conseils et possibilité d'ignorer.
- **Alertes réseau** : MAC de la box modifiée, IP réattribuée ou instable, même MAC sur plusieurs IP.


## Plusieurs réseaux (ex. routeur TP-Link derrière le routeur Principal)

Ajouter le second réseau dans `data/config.json` :

```json
{ "extra_networks": ["192.168.0.0/24"] }
```

Il n'est visible que si votre PC peut le joindre. Les appareils trouvés se rattachent à un appareil de type « Routeur »
(autre que la box). Si le TP-Link est en mode point d'accès, tout est déjà dans le même réseau.

## Confidentialité et sécurité

- Le serveur n'écoute que sur `127.0.0.1`, vérifier l'en-tête `Host` et `Origin` (protection contre les pages web
  malveillantes et le DNS rebinding) et envoie des en-têtes CSP.
- Aucune donnée n'est envoyée sur Internet, sauf la vérification de mise à jour demandée par l'utilisateur.
- Le DNS inverse utilise le résolveur de votre PC (en général la box).
- Le scan teste une vingtaine de ports courants et lit la page d'accueil web des appareils (sans proxy ni redirection
  hors de l'appareil). Un antivirus peut le signaler.
- Vos données personnelles (`data/custom.json`, `history.json`, `ipmap.json`, `alerts.json`, `config.json`) sont exclues
  de Git par le `.gitignore`.

## Limites

- Sous-réseau principal supposé en `/24`.
- Un appareil qui bloque le ping n'est détecté que s'il apparaît dans la table ARP ; une entrée récente d'un appareil
  parti peut persister un moment.
- Les téléphones utilisent souvent une MAC aléatoire : pas de fabricant. Les types sont des estimations.
- Un répéteur Wi-Fi ou un routeur en proxy ARP peut déclencher l'alerte « même MAC sur plusieurs IP » sans danger.

## Licence

[MIT](LICENSE). Données des fabricants : registre public IEEE (OUI).
