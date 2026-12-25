# 🎛️ StreamDeck Python

**Transforme n'importe quel écran (téléphone, tablette ou PC) en Stream Deck tactile et en tableau de bord pour ton ordinateur.**
Volume, applications, raccourcis clavier, multimédia, mais aussi météo, température, stats du PC, Pomodoro… : tout se pilote d'un toucher et tout se personnalise depuis l'écran lui-même.

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-compatible-FCC624?logo=linux&logoColor=black)
![macOS](https://img.shields.io/badge/macOS-partiel-999999?logo=apple&logoColor=white)
![Licence MIT](https://img.shields.io/badge/licence-MIT-green)
![Dépendances front](https://img.shields.io/badge/front-0%20d%C3%A9pendance-blueviolet)

<p align="center">
  <img src="docs/screenshots/telephone_paysage.png" alt="Interface sur un téléphone en paysage" width="49%">
  <img src="docs/screenshots/infos_telephone.png" alt="Page Infos : météo, température, stats du PC" width="49%">
</p>

---

## ✨ Fonctionnalités

| | |
|---|---|
| 🔊 **Son** | Volume +/− (avec répétition en appui long), muet, **curseur de volume** glissable, niveau réel affiché en direct |
| 🚀 **Lanceurs** | Applications installées sur le PC (choisies dans une liste), programmes, dossiers, fichiers, sites web |
| ⌨️ **Raccourcis clavier** | N'importe quelle combinaison : `ctrl+shift+m`, `win+shift+s`, `alt+tab`… |
| 🎵 **Multimédia** | Lecture/pause, piste précédente, piste suivante |
| 🖼️ **Vraies icônes** | Le logo de chaque application est extrait directement de Windows (PNG jusqu'à 256 px), plus une bibliothèque de 60 icônes, les emojis ou ta propre image |
| 📄 **Pages** | Autant de pages que tu veux, navigation par balayage ou par bouton dédié |
| 🎨 **Thèmes** | 8 thèmes prêts (Nuit, Néon, OLED, Océan, Coucher de soleil, Forêt, Clair, Verre) + couleurs, **fond d'écran image**, style plein / contour / verre, arrondi, espacement, police, taille des icônes et du texte |
| 📐 **Mise en page** | Grille de 1 à 8 colonnes, tuiles de 1 à 8 cases de large **et 1 à 4 de haut** |
| 🌦️ **Météo** | Temps actuel, ressenti, humidité, vent, lever/coucher du soleil et **prévisions 5 jours** (Open-Meteo, gratuit, sans compte) |
| 🌡️ **Température** | Widget compact de la température extérieure |
| 📊 **Stats du PC** | Processeur, mémoire, disque, débit réseau, batterie du PC, en direct (jauges circulaires) |
| ⏱️ **Minuteur / Pomodoro** | Enchaîne travail et pause avec signal sonore ; chronomètre, compteur, compte à rebours (« J-12 »), note |
| 🕰️ **Horloges** | Numérique, **analogique** ou calendrier ; appui = horloge plein écran ; écran de veille automatique |
| ⚙️ **Paramètres sur l'écran** | Tout se règle depuis le bouton ⚙ de l'interface, avec aperçu en direct |
| 💾 **Profils** | Export / import de la configuration en JSON (profil jeu, travail, stream…) |
| 🔄 **Multi-écrans** | Plusieurs téléphones / tablettes en même temps, synchronisés automatiquement |
| 📦 **Léger** | Un seul script Python côté PC, interface web en JavaScript pur (aucun framework, aucun build) |

---

## 📱 Sur quels appareils ?

Le PC fait tourner un petit serveur ; l'écran de contrôle n'est qu'une **page web**. N'importe quel appareil avec un navigateur fait l'affaire :

| Appareil | Comment | Idéal pour |
|---|---|---|
| 📱 **Téléphone** (même un vieux) | Ouvrir `http://<IP-du-PC>:8765` dans Chrome, sur le même WiFi | Recycler un ancien smartphone en Stream Deck à 0 € |
| 📟 **Tablette** | Même adresse, grandes cases très lisibles | Un vrai panneau de contrôle de bureau |
| 💻 **Le PC lui-même** | `http://localhost:8765`, ou en fenêtre d'application (voir ci-dessous) | Un 2ᵉ écran, un écran tactile de PC portable |
| 🖥️ **Un autre PC** | `http://<IP-du-PC>:8765` depuis le réseau local | Piloter le PC de stream depuis un autre poste |

<p align="center">
  <img src="docs/screenshots/tablette_theme_verre.png" alt="Tablette, thème Verre" width="44%">
  <img src="docs/screenshots/pc_navigateur.png" alt="Dans le navigateur d'un PC" width="38%">
  <img src="docs/screenshots/telephone_portrait.png" alt="Téléphone en portrait" width="14%">
</p>

---

## 🚀 Installation

**Prérequis :** Python 3.9 ou plus récent ([python.org](https://www.python.org/downloads/) — cocher *Add python.exe to PATH*).

```bash
git clone https://github.com/yacinehrc/StreamDeck_Python.git
cd StreamDeck_Python
pip install -r requirements.txt
```

> Sous Windows, si `pip` n'est pas reconnu : `py -m pip install -r requirements.txt`

Dépendances : `pycaw` + `comtypes` (volume Windows), `psutil` (stats du PC) et `pyserial` (boîtier USB optionnel). L'interface web n'a **aucune** dépendance.

---

## ▶️ Lancer / ⏹️ arrêter

```bash
py deck_companion.py            # Windows  (Linux / macOS : python3 deck_companion.py)
```

La console affiche :

```
[21:17:15] Sur ce PC             : http://localhost:8765
[21:17:15] Téléphone / tablette  : http://192.168.1.42:8765  (même réseau WiFi)
[21:17:15] Ctrl+C pour arrêter.
```

| Action | Commande |
|---|---|
| Lancer (fenêtre visible) | `py deck_companion.py` |
| Lancer + ouvrir l'interface sur ce PC | `py deck_companion.py --open` |
| Lancer en arrière-plan (sans fenêtre) | `pyw deck_companion.py` |
| Arrêter (fenêtre visible) | `Ctrl + C` ou fermer la fenêtre |
| Arrêter (arrière-plan) | `powershell -c "Get-CimInstance Win32_Process \| ? CommandLine -like '*deck_companion*' \| Invoke-CimMethod -Name Terminate"` |

Ou en double-cliquant dans le dossier [`scripts/`](scripts) : `lancer.bat`, `lancer_arriere_plan.bat`, `arreter.bat`.

<details>
<summary><b>Toutes les options</b></summary>

| Option | Effet |
|---|---|
| `--open` | Ouvre l'interface dans le navigateur du PC |
| `--web-port 8765` | Change le port de l'interface web |
| `--host 127.0.0.1` | Interface accessible **uniquement** depuis ce PC |
| `--config chemin.json` | Utilise un autre fichier de configuration (profils) |
| `--serial` / `--port COM5` | Active aussi un boîtier physique USB (ESP32 / Arduino), voir plus bas |
| `--no-web` | Boîtier USB seul, sans interface web |

</details>

### Démarrage automatique avec Windows
1. `Win + R` → `shell:startup` → Entrée
2. Y placer un **raccourci** vers `scripts\lancer_arriere_plan.bat`

---

## 🧭 Prise en main

1. Lance le script et ouvre l'adresse affichée sur ton téléphone / ta tablette.
2. Touche **⚙** (en haut à droite) pour ouvrir les paramètres.
3. **Boutons** : touche un bouton de l'aperçu pour le modifier, ou *Ajouter un bouton* → *Choisir une application* : la liste de tes applis s'affiche avec leurs vrais logos.
4. **Météo** : cherche ta ville (et choisis °C ou °F).
5. **Apparence** : choisis un thème, une image de fond, ajuste couleurs, arrondis, tailles… L'aperçu se met à jour en direct.
6. **Enregistrer** : tous les écrans connectés se mettent à jour.

Par défaut, 4 pages : **Principal** (son, applis, multimédia), **Raccourcis** et **Infos** (météo, température, horloge analogique, processeur, mémoire, Pomodoro, compte à rebours, réseau). Balaye l'écran pour passer de l'une à l'autre.

<p align="center">
  <img src="docs/screenshots/parametres_bouton.png" alt="Édition d'un bouton" width="49%">
  <img src="docs/screenshots/parametres_apparence.png" alt="Réglages d'apparence" width="49%">
</p>

### Page Homelab

La 4ᵉ page affiche le dashboard **Y-LAB Monitor** : totaux du homelab, ports du switch, électricité, et pour chaque machine CPU, RAM, disques et température de chaque composant. Un nouvel appareil branché au switch ouvre une alerte sur tous les écrans, où tu peux le nommer.

1. Lance le dashboard (`ylab-monitor/Demarrer-Windows.bat`, ou `Lancer_Tout.bat` qui démarre les deux).
2. Touche une case de la page Homelab, ou **⚙ → Homelab**, puis entre l'adresse et le mot de passe du dashboard.

Le mot de passe n'est pas enregistré. Le jeton obtenu est gardé dans `homelab.json`, jamais envoyé aux écrans. Comme le reste du deck, la page est visible par tous les appareils du réseau local.

### Types de boutons

| Type | Action sur le PC |
|---|---|
| Application du PC | Lance une appli du menu Démarrer (classique ou Microsoft Store), avec son logo |
| Programme, fichier ou dossier | Ouvre un `.exe`, un `.lnk`, un dossier, un fichier, une commande (`code`) ou un lien d'appli (`steam://`, `spotify:`) |
| Site web | Ouvre l'URL dans le navigateur par défaut du PC |
| Raccourci clavier | Envoie la combinaison au PC (`ctrl`, `shift`, `alt`, `win`, `a–z`, `0–9`, `f1–f24`, `esc`, `enter`, `tab`, `space`, flèches, `printscreen`…) |
| Volume − / + / Muet | Règle le son du PC (appui long = répétition) |
| Curseur de volume | Glisser pour régler le volume au pourcentage près |
| Lecture / Précédent / Suivant | Touches multimédia (Spotify, YouTube, VLC…) |
| Aller à une page | Navigation entre pages (dossiers de boutons) |
| Case vide | Espace pour aérer la grille |

### Widgets

| Widget | Affichage | Toucher |
|---|---|---|
| Météo | 1×1 : icône + température · 2×1 : + ciel, min/max · **2×2** : + ressenti, humidité, vent, soleil, prévisions 5 jours | Actualiser |
| Température extérieure | Température, ressenti, humidité | Actualiser |
| Stats du PC | Processeur, Mémoire, Disque, Réseau (↓/↑) ou Batterie du PC | — |
| Minuteur / Pomodoro | Anneau de progression + temps restant ; mode Pomodoro travail/pause | Démarrer/pause · appui long = zéro |
| Chronomètre | Temps au dixième | Démarrer/arrêter · appui long = zéro |
| Compte à rebours | « J-12 », « Jour J » avant une date | — |
| Compteur | Nombre (mémorisé sur l'écran) | +1 · appui long = zéro |
| Note | Texte libre | — |
| Batterie | Batterie du téléphone / de la tablette | — |
| Horloge | Numérique, analogique ou calendrier | Horloge plein écran (numérique) |

<p align="center">
  <img src="docs/screenshots/infos_tablette.png" alt="Page Infos sur tablette" width="49%">
  <img src="docs/screenshots/parametres_meteo.png" alt="Choix de la ville" width="49%">
</p>

<p align="center">
  <img src="docs/screenshots/page_stream.png" alt="Page Stream avec curseur de volume" width="49%">
  <img src="docs/screenshots/horloge.png" alt="Horloge plein écran" width="49%">
</p>
<p align="center">
  <img src="docs/screenshots/tablette_theme_neon.png" alt="Thème Néon" width="49%">
  <img src="docs/screenshots/bibliotheque_icones.png" alt="Bibliothèque d'icônes" width="49%">
</p>

### Astuces d'affichage

- **Téléphone / tablette en plein écran :** l'interface passe en plein écran au premier toucher. Pour une vraie « appli kiosque » (écran toujours allumé, lancement au démarrage) : [Fully Kiosk Browser](https://play.google.com/store/apps/details?id=de.ozerov.fully) sur Android.
- **Écran toujours allumé :** options développeur Android → *Rester activé* (pendant la charge).
- **Sur le PC, en fenêtre d'application** (sans barre d'adresse) :
  ```bash
  start brave --app=http://localhost:8765      # ou: start msedge --app=... / start chrome --app=...
  ```

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Écrans["Écrans de contrôle (navigateur)"]
        T["📱 Téléphone"]
        A["📟 Tablette"]
        P["💻 PC / navigateur"]
    end
    subgraph PC["PC — deck_companion.py"]
        H["Serveur HTTP<br/>API JSON + fichiers web"]
        E["Moteur d'actions<br/>(thread unique)"]
        C["config.json"]
        I["Extraction d'icônes<br/>(shell Windows, cache)"]
    end
    OS["🔊 Volume · 🚀 Applis · ⌨️ Clavier · 🎵 Média"]
    T & A & P -- "WiFi / réseau local" --> H
    H --> E --> OS
    H <--> C
    H --> I
```

- **Front** (`web/`) : HTML/CSS/JS sans framework ni build. Les widgets (`widgets.js`) dessinent leurs icônes météo et jauges en SVG. Le rendu s'adapte à la taille de l'écran (grille CSS, tailles d'icônes calculées), les réglages sont édités sur une copie avec aperçu en direct puis envoyés au PC.
- **Back** (`deck_companion.py`) : `http.server` de la bibliothèque standard, un thread unique pour toutes les actions système (nécessaire pour COM sous Windows), validation stricte de la configuration, météo Open-Meteo mise en cache 10 min, échantillonnage des stats PC chaque seconde (`psutil`).
- **Windows natif** (`winshell.py`, ctypes uniquement) : liste des applis via `Get-StartApps`, logos via `IShellItemImageFactory` (méthode de l'Explorateur, applis Store comprises) avec repli sur la liste d'images système, encodage PNG fait main, raccourcis clavier via `keybd_event`.

### Structure

```
StreamDeck_Python/
├── deck_companion.py     # serveur + moteur d'actions (volume, applis, raccourcis…)
├── winshell.py           # Windows : applis du menu Démarrer, icônes PNG, raccourcis clavier
├── requirements.txt
├── web/
│   ├── index.html
│   ├── app.js            # interface + éditeur de paramètres (vanilla JS)
│   ├── style.css         # thèmes via variables CSS
│   ├── widgets.js        # météo, stats, minuteur, horloges… (SVG)
│   ├── icons.js          # 60 icônes SVG dessinées pour le projet
│   └── manifest.webmanifest
├── scripts/              # lancer / lancer en arrière-plan / arrêter (Windows)
├── docs/screenshots/
└── config.json           # créé au 1er lancement (non versionné : tes réglages)
```

### API

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/api/config` | Configuration (pages, boutons, thème, ville) |
| `GET` | `/api/state` | Volume, muet, stats du PC, révision de config |
| `GET` | `/api/weather` | Météo actuelle + prévisions (cache 10 min) |
| `GET` | `/api/geocode?q=Lyon` | Recherche de ville |
| `POST` | `/api/press` `{id}` | Exécute le bouton `id` enregistré |
| `POST` | `/api/volume` `{level}` | Règle le volume (0–100) |
| `POST` | `/api/config` `{config}` | Enregistre la configuration |
| `GET` | `/api/apps` | Applications installées sur le PC |
| `GET` | `/api/icon?kind=app&id=…` | Logo PNG d'une application |

---

## 🔒 Sécurité

- L'écran n'envoie **que l'identifiant d'un bouton** : le PC n'exécute que les actions déjà enregistrées dans `config.json`, jamais une commande arbitraire.
- La configuration reçue est **validée champ par champ** (types de boutons, couleurs, URL `http(s)` uniquement, raccourcis reconnus, taille des images…).
- Les paramètres ne sont pas protégés par mot de passe : toute personne **sur ton réseau local** peut ouvrir la page et modifier les boutons. Sur un réseau partagé (colocation, école…), lance avec `--host 127.0.0.1` (ce PC uniquement) ou n'utilise que ton WiFi privé.
- Conçu pour le **réseau local** : ne jamais exposer le port 8765 sur Internet.

---

## 💻 Compatibilité

| Fonction | Windows 10/11 | Linux | macOS |
|---|:---:|:---:|:---:|
| Volume + niveau affiché | ✅ pycaw | ✅ `pactl` | ✅ AppleScript |
| Multimédia | ✅ | ✅ `playerctl` | ⚠️ Spotify |
| Liste des applis | ✅ menu Démarrer + Store | ✅ fichiers `.desktop` | ✅ `/Applications` |
| Vrais logos | ✅ | ✅ (thème d'icônes) | ❌ pictogrammes |
| Raccourcis clavier | ✅ | ✅ `xdotool` | ⚠️ partiel |

---

## 🛠️ Dépannage

| Problème | Solution |
|---|---|
| `pip` / `python` non reconnu | Réinstaller Python en cochant *Add python.exe to PATH*, ou utiliser `py -m pip` / `py` |
| La page ne s'ouvre pas sur le téléphone | Même WiFi que le PC ? Profil réseau Windows en **Privé** ? Python autorisé dans le pare-feu ? `http://` (pas `https`) et `:8765` |
| « Port 8765 indisponible » | Le script tourne déjà : l'arrêter ou utiliser `--web-port 8766` |
| `can't open file … deck_companion.py` | Lancer la commande **depuis le dossier du projet** (`cd` dedans) |
| Un logo ne s'affiche pas | Un pictogramme de remplacement est utilisé ; supprimer `icons_cache/` puis relancer |
| « Météo indisponible » | Le **PC** doit avoir accès à Internet (api.open-meteo.com) ; vérifier la ville dans ⚙ → Météo |
| Stats du PC à « – » | `py -m pip install psutil` puis relancer |

---

## 🗺️ Pistes d'évolution

- [x] Widgets : météo, température, stats PC, Pomodoro, compte à rebours… (v3)
- [ ] Widget « en cours de lecture » (titre et pochette Spotify / YouTube)
- [ ] Boutons « multi-actions » (macro : plusieurs actions à la suite)
- [ ] Bouton à état (micro coupé / actif) lu depuis le PC
- [ ] Profils automatiques selon l'application au premier plan
- [ ] Intégration OBS (WebSocket) : scènes, enregistrement, live
- [ ] Version matérielle autonome : écran tactile ESP32-S3 7" relié en WiFi au même serveur

---

## 🙏 Inspiration

Les widgets de la v3 s'inspirent de [PhoneBox](https://github.com/ersinkoc/phonebox), qui transforme un vieux téléphone Android en tableau de bord de bureau. StreamDeck Python reprend l'idée dans une version 100 % navigateur, sans appli à installer.

---

## 📄 Licence

[MIT](LICENSE) — libre de l'utiliser, de le modifier et de le partager.

---

## 🐙 Publier sur GitHub

Dépôt : **https://github.com/yacinehrc/StreamDeck_Python**

Envoyer une mise à jour, depuis le dossier du projet :

```bash
git add .
git commit -m "Description de la modification"
git push
```

<details>
<summary>Premier envoi / nouveau PC</summary>

```bash
git init
git add .
git commit -m "StreamDeck Python"
git branch -M main
git remote add origin https://github.com/yacinehrc/StreamDeck_Python.git
git push -u origin main
```

Récupérer le projet sur un autre PC : `git clone https://github.com/yacinehrc/StreamDeck_Python.git`

</details>
