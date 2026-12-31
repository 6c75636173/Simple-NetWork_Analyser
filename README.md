<div align="center">

# NetScope

**Voyez ce qui est connecté chez vous, et ce qui mérite d'être vérifié.**
Un analyseur de réseau local qui tourne entièrement sur votre ordinateur.

[![Télécharger](https://img.shields.io/badge/T%C3%A9l%C3%A9charger-NetScope-3D86FF?style=for-the-badge)](https://github.com/6c75636173/Simple-NetWork_Analyser/releases/latest)

![Windows 10 et 11](https://img.shields.io/badge/Windows-10%20et%2011-3D86FF)
![Python 3.10 ou plus récent](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Licence MIT](https://img.shields.io/badge/licence-MIT-22A35A)
[![Tests](https://github.com/6c75636173/Simple-NetWork_Analyser/actions/workflows/publier.yml/badge.svg)](https://github.com/6c75636173/Simple-NetWork_Analyser/actions/workflows/publier.yml)

<img src="docs/carte.webp" alt="La carte du réseau : la box au centre, neuf appareils autour, et une caméra signalée à vérifier" width="860">

</div>

> [!NOTE]
> **Projet entièrement généré par IA.** NetScope a été conçu et écrit par Claude (Anthropic), sans code écrit à la main. Le code a été relu et testé avant publication, mais il est fourni **tel quel, sans garantie**.

> [!IMPORTANT]
> Ne scannez que **votre propre réseau**, ou un réseau dont vous avez l'accord du propriétaire.

## Fonctions

- **Trouve les appareils**, même ceux qui ne répondent pas au ping : ils sont repérés par la table ARP.
- **Les nomme** : DNS de la box, mDNS, NetBIOS et UPnP. La source du nom est indiquée, et vous pouvez en choisir un autre.
- **Devine leur type** (routeur, ordinateur, téléphone, caméra, imprimante, TV, NAS, objet connecté) et dit pourquoi. Le fabricant vient de l'adresse MAC.
- **Signale ce qui est à vérifier** : Telnet, FTP, bureau à distance, VNC, caméra sans HTTPS. Chaque alerte vient avec un conseil et peut être ignorée.
- **Surveille le réseau** : adresse MAC de la box qui change, adresse IP instable, même MAC sur plusieurs adresses.
- **Garde l'historique** : nouveaux appareils, appareils hors ligne, courbe de latence, actualisation automatique.

### Vue 3D

<img src="docs/vue-3d.webp" alt="Le plan 3D : l'arrivée fibre, la box et les appareils, reliés par des câbles de couleur" width="760">

Le bouton **Vue 3D** transforme la carte en plan de votre installation. Glissez les appareils pour les placer, puis reliez-les avec **Poser un câble** : fibre jaune, Ethernet bleu, rouge, vert ou blanc. Le plan est enregistré.

<sub>Captures faites avec des appareils inventés.</sub>

## Installation

### Windows, sans rien d'autre à installer

1. Téléchargez `NetScope-vX.Y.Z-windows.exe` dans la [dernière version](https://github.com/6c75636173/Simple-NetWork_Analyser/releases/latest).
2. Lancez-le : une fenêtre s'ouvre, puis NetScope s'affiche dans votre navigateur. Fermez la fenêtre pour quitter.

L'exécutable n'est pas signé : Windows ou votre antivirus peut afficher un avertissement (« Informations complémentaires », puis « Exécuter quand même »). Autorisez l'accès au réseau privé si le pare-feu le demande.

<details>
<summary>Vérifier le fichier téléchargé</summary>
<br>

Comparez le résultat de cette commande avec `SHA256SUMS.txt`, publié à côté de l'exécutable :

```powershell
Get-FileHash NetScope-vX.Y.Z-windows.exe -Algorithm SHA256
```

</details>

### Depuis le code (Python 3.10 ou plus récent)

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate      Linux, macOS : source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

NetScope s'ouvre sur http://127.0.0.1:5050. Variables facultatives : `NETSCOPE_PORT`, `NETSCOPE_NO_BROWSER=1`.

## Plusieurs réseaux

Pour un second réseau, par exemple derrière un autre routeur, ajoutez-le dans `data/config.json` :

```json
{ "extra_networks": ["192.168.0.0/24"] }
```

Il n'est visible que si votre PC peut le joindre. Ses appareils se rattachent à un appareil de type « Routeur » autre que la box. Si ce routeur est en mode point d'accès, tout est déjà dans le même réseau.

## Vie privée et sécurité

- **Rien n'est envoyé sur Internet**, sauf si vous cliquez sur « Rechercher une mise à jour » : NetScope interroge alors GitHub.
- **Accessible seulement depuis votre PC** : le serveur n'écoute que sur `127.0.0.1` et refuse les demandes venues d'autres sites web (en-têtes `Host` et `Origin`, CSP).
- **Vos données restent dans le dossier `data/`**, à côté du programme : noms, historique, plan 3D, réglages. Elles sont exclues de Git.
- Le scan teste une vingtaine de ports courants et lit la page d'accueil web des appareils. Un antivirus peut le signaler.

## Limites

- Le réseau principal est supposé en `/24`.
- Un appareil parti peut rester affiché un moment, tant que la table ARP le garde.
- Les téléphones changent souvent d'adresse MAC : leur fabricant est alors inconnu.
- Un répéteur Wi-Fi peut déclencher sans danger l'alerte « même MAC sur plusieurs adresses ».

## Licence

[MIT](LICENSE). La vue 3D utilise [three.js](https://threejs.org) (MIT). Fabricants : registre public IEEE (OUI). [Nouveautés](CHANGELOG.md) · [Publier une version](RELEASING.md)
