# English version

# 🚗 Project 1: Thought Teleoperation (Full Loop)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Unity 6.7 LTS](https://img.shields.io/badge/Unity-6000.7.0f1-black.svg)](https://unity.com/)
[![ESP32-CAM](https://img.shields.io/badge/ESP32--CAM-AI--Thinker-brown.svg)](https://docs.ai-thinker.com/en/esp32-cam)
[![Meta Quest 3](https://img.shields.io/badge/Meta%20Quest%203-blue.svg)](https://www.meta.com/quest-3/)

Monorepo project composed of **3 independent bricks** (each with its own code, README and lifecycle) orchestrated by a **main program** (`orchestrateur.py`):

```
🧠 Muse headset (2 / S Athena)
   |  BLE -> muselsl -> LSL (EEG 256 Hz + PPG/ACC/GYRO if Athena)
   v
+------------------+              +------------------+              +--------------------+
| BRICK 1          |              |                  |              | BRICK 2            |
| EEG decoding     |              | BRICK 3          |              | VR Meta Quest 3    |
| (ssvep_pipeline  |              | ESP32-CAM rover  |              | video + 4 panels   |
|  + main.py)      |              | motors+watchdog  |              | SSVEP + command    |
+------------------+              +------------------+              +--------------------+
   |-- TCP/JSON commands :8080 -->|-- MJPEG /stream (camera) -->|-- TCP/JSON relay :8081 -->|
   v                               v                             v
 orchestrateur.py: preflight, clock sync (ping/pong), launch brick 1,
 command relay -> VR, watchdog stop, latency summary (logs/session_*.csv)
```

Full loop: the user wears the EEG headset, sees the rover camera and the SSVEP panels in the VR headset, stares at a panel → brick 1 decodes → command → the rover moves → its camera sends the video back into the VR headset. Latency logged per command and **safety stop** in case of link loss.

![Mindbot presentation](readme_media/affiche_Mindbot.jpg)

## 1. Navigation

- [🧠 Brick 1: real-time EEG decoder](brique1/README.md)
- [🥽 Brick 2: Meta Quest 3 VR application](brique2/README.md)
- [🤖 Brick 3: ESP32-CAM rover firmware](brique3/README.md)

## 2. Scientific foundations & objectives

**Research question**, thought teleoperation: driving a distant physical vehicle solely by fixating on SSVEP targets, with immersive video feedback, tests the **reliability condition** for the incorporation of a technical object. A system only becomes an "extension of the self" if it responds reliably and quickly.

Each brick details its own **scientific & technological choices** in its README (section "Scientific & technological choices (foundations, cf. chapter 3)").

### The 4 challenges addressed

| Challenge | Stakes | Handling in the project |
| --- | --- | --- |
| **End-to-end latency** | beyond ~200–300 ms perceived, the causal link breaks | budget per step, 4 timestamps/command, clock sync (ping/pong), measured and logged latency |
| **Reliability without training** | the model must work from the 1st session on a consumer headset | SSVEP (no long calibration), confidence threshold + temporal smoothing, parsimonious classifier |
| **Localization** | driving a rover requires knowing where it is going | immersive video feedback in the VR headset (brick 2) |
| **Irreversibility** | a collision cannot be "reset" | automatic stop on link loss / low confidence (watchdogs brick 1, 3 and orchestrator) |

### Application stakes

* **Accessibility**: controlling a full interface by thought (BrainGate precedent, 2006);
* **Space exploration**: a Martian rover cannot be piloted in real time from Earth (delay of several minutes), a local EEG loop with immersive feedback foreshadows near-zero-latency control;
* **Telemedicine**: remote ultrasound and computer-assisted remote surgery.

### Comparative table V1.0 → V2.0 (this repo)

**V1.0** was a monolithic prototype: `BCI_predict.py` script + offline-trained EEGNet model, **WebSocket** commands to an Arduino/ESP32, **separate** ESP32-CAM camera with web page, "optional" VR headset, hard-coded IP.

| Criterion | V1.0 | V2.0 |
| --- | --- | --- |
| Architecture | 1 monolithic repo, scattered scripts | **3 independent bricks** + orchestrator (preflight, sync, relay, summary) |
| EEG decoding | **Motor imagery** via EEGNet (deep learning, `.pth` model to train) | **3 paradigms**: real-time SSVEP (PSD 8/10/12/15 Hz, threshold + SNR + smoothing), P300, motor imagery, no training required |
| Headset | Muse 2 only, manual `muselsl stream` | **Muse 2 + Muse S Athena auto-detected**, LSL with reconnection, PPG/ACC/GYRO streams |
| VR app | simple VR app with immersive video feedback | **Unity 6.7 LTS (OpenXR) on Quest 3**: curved MJPEG screen + 4 SSVEP panels + command HUD |
| Rover protocol | WebSocket, raw commands | **TCP/JSON :8080** + **1 s watchdog** (safety stop on link loss) |
| Video stream | separate ESP32-CAM + web page | MJPEG integrated into the rover (`/stream`), displayed in the headset |
| Latency / clocks | not measured | **4 timestamps/command** + ping/pong clock sync (Cristian offset) |
| Session tracking | - | timestamped CSV logs, **live graphical dashboard** (`--gui`, PyQt6), terminal monitor |
| Recording | raw `recorder.py` | **3 paradigms** (SSVEP / P300 / motor imagery) + `all` mode (everything + PPG/ACC/GYRO), CSV markers |
| Tests / doc | README only | **17 unit tests**, detailed READMEs per brick (scientific foundations, chapter 3) |

### Version history (documented iterations)

1. **Proof of concept**: raw EEG command → rover: the signal → command → physical movement link is validated, but artifacts and spurious commands without filtering or smoothing;
2. **V2 immersion**: control screen replaced by the VR headset: reveals the cumulative latency of the video stream and the risk of cybersickness;
3. **V3 full loop**: short per-subject calibration, structured session protocol, connection loss handling (reconnection + automatic motor stop);
4. **Final system**: real-time architecture, per-step latency budget, clock sync, per-command logging (this repo).

## 3. Project structure

```text
├── orchestrateur.py          # Main program: launches and synchronizes the 3 bricks
├── config.example.json       # Rover / Quest IP, paradigm, duration → copy to config.json
├── brique1/                  # Real-time EEG decoder (Python, Muse 2 / S Athena)
│   ├── main.py  calibrate.py  record.py
│   ├── ssvep_pipeline/       # acquisition, filters, features, decoders, transport, logs
│   └── tests/
├── brique2/                  # Unity VR application for Meta Quest 3
│   └── Assets/Scripts/       # MJPEG stream, 4 SSVEP panels, command feedback
└── brique3/                  # ESP32-CAM rover firmware (PlatformIO)
    └── src/main.cpp          # TCP :8080, H-bridge motors, watchdog, MJPEG /stream
```

Each brick remains **independent**: usable on its own (see its README), the orchestrator only launches them and relays data.

## 4. Prerequisites

* PC with Bluetooth (paired Muse 2 or S Athena headset), installation per your OS in §4.1;
* **Meta Quest 3** in developer mode with the brick 2 APK installed, on the same Wi-Fi;
* **ESP32-CAM rover** flashed with brick 3, on the same Wi-Fi;
* Python 3.10+ with **all** the project's Python dependencies (brick 1 + orchestrator) in a venv:
  ```bash
  python3 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt        # root = UI (rich) + brick 1 (numpy, scipy, pylsl, muselsl, bitstring<4)
  pip install platformio                  # to flash brick 3 (ESP32)
  ```
  (brick 2 is a Unity project, no pip dependency)

### 4.1 Installation by system (Fedora, Arch, other Linux, macOS, Windows)

The project needs **Python 3.10+**, a **Bluetooth stack (BlueZ)** for the Muse headset, and **PlatformIO** to flash brick 3. Open a terminal and run the commands adapted to your distribution:

### 🐧 Option A: Fedora / RHEL / CentOS (`dnf` package manager)
```bash
sudo dnf install python3 python3-pip python3-devel bluez dbus
sudo systemctl enable --now bluetooth
```

### 🐧 Option B: Arch Linux (KDE / GNOME)
```bash
sudo pacman -S python python-pip bluez bluez-utils dbus
sudo systemctl enable --now bluetooth
```

### 🐧 Option C: Debian / Ubuntu / Linux Mint & others (`apt` package manager)
```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip python3-dev bluez bluez-tools dbus
sudo systemctl enable --now bluetooth
```

### 🍎 Option D: macOS
```bash
brew install python@3.12        # Bluetooth built-in, nothing else to install
```

### 🪟 Option E: Windows
Install Python from python.org, then use **WSL2** for `muselsl` (not native on Windows):
```powershell
wsl --install -d Fedora         # then repeat Option A in the WSL terminal
```

Then, whatever the OS, create the virtual environment at the repo root:
```bash
python3 -m venv .venv
source .venv/bin/activate         # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt   # rich, numpy, scipy, pylsl, muselsl, bitstring<4, PyQt6, pyqtgraph
pip install platformio            # flashing brick 3 (ESP32)
```
Brick 2 (Unity) does not depend on the OS: Unity Hub installs the same way everywhere (see brick 2 README).

## 5. Run guide

### Step 1: Configure (interactive interface)
No manual copying: on first launch, the orchestrator opens an interface that only asks for what the bricks do not detect automatically (the Muse headset is detected on its own):

```bash
pip install -r requirements.txt     # all Python deps (see §2)
python3 orchestrateur.py            # the UI asks: rover IP, Quest IP, paradigm, duration
```
The UI also offers to **disable the duration limit** (continuous session until Ctrl+C), with the thesis warning: prolonged fixation on flashing stimuli is visually fatiguing, bound the session and plan breaks. The answers are saved in `config.json` (reused afterwards; `--no-ui` to disable the UI, `--config <path>` for another file).

### Step 2: Launch the full loop (from the repo root)
```bash
cd projet1          # monorepo root, orchestrateur.py is here
python3 orchestrateur.py
```
The orchestrator **waits for the bricks** (up to `wait_sec`, default 60 s, `--wait` to change): rover reachable (video stream) then Quest (TCP :8081), with retries every 3 s and an explicit message, before launching anything. The headset, however, is searched automatically by brick 1 (Bluetooth scan up to 30 s).

Brick 1 can also run on its own with its live graphical dashboard (`python brique1/main.py --muse-auto --gui`, PyQt6/pyqtgraph window: 4-channel EEG traces, SSVEP targets, confidence, commands — see brick 1 README).

Then it performs the clock sync (ping/pong), then launches brick 1 in `--muse-auto` (auto headset connection + decoding + sending commands to the rover :8080), **relays each command to the Quest :8081** (visual feedback in the headset), monitors the decoder process (safety stop if it crashes) and summarizes the session (average/max latency, commands issued) in `logs/session_<paradigm>_<timestamp>.csv`.

### Step 3: VR headset side
Launch the brick 2 app on the Quest 3 before or during the session: it displays the rover camera and the 4 flashing panels (8/10/12/15 Hz = forward/left/right/stop).

### Demo mode without hardware
```bash
python3 orchestrateur.py --simulate --duration 30
```
(brick 1 in simulation, no rover/Quest required)

## 6. Data flow (per command)

```
panel fixation ──▶ SSVEP ──▶ brick 1 (decode, t_brain/t_decode) ──▶ TCP :8080 rover (t_send/t_exec)
                                                          └─▶ TCP relay :8081 ──▶ VR display
```
Each command is logged with its 4 timestamps (t_brain, t_decode, t_send, t_exec); the brick 3 watchdog stops the motors if no command arrives for more than 1 s.
**Clock synchronization**: at startup, the orchestrator measures the clock offset of the rover and the Quest via bidirectional ping/pong echo (3 samples, median, Cristian's algorithm); the offsets are written as metadata (`# offset_rover_s=...`) in the session CSV and applied to correct `t_exec`.

<video width="640" height="360" controls>
  <source src="readme_media/demo.mp4" type="video/mp4">
  Your browser does not support the video tag.
</video>

## 7. Troubleshooting

* **Rover preflight KO**: check the IP in `config.json`, that brick 3 is flashed and Wi-Fi is connected (`pio device monitor` shows the IP).
* **Quest preflight KO**: is the brick 2 app running on the Quest? (`adb shell netstat` or test `nc <quest_ip> 8081`).
* **Headset not detected**: see §8 of the brick 1 README (blinking LED, `bitstring<4`, USB autosuspend).
* **Standalone brick**: each `briqueN/` folder is self-contained, see its README.

---

# Version française

# 🚗 Projet 1 : Téléopération par la pensée (boucle complète)

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Unity 6.7 LTS](https://img.shields.io/badge/Unity-6000.7.0f1-black.svg)](https://unity.com/)
[![ESP32-CAM](https://img.shields.io/badge/ESP32--CAM-AI--Thinker-brown.svg)](https://docs.ai-thinker.com/en/esp32-cam)
[![Meta Quest 3](https://img.shields.io/badge/Meta%20Quest%203-blue.svg)](https://www.meta.com/quest-3/)

Projet monorepo composé de **3 briques indépendantes** (chacune avec son propre code, README et cycle de vie) orchestrées par un **programme principal** (`orchestrateur.py`) :

```
🧠 Casque Muse (2 / S Athena)
   |  BLE -> muselsl -> LSL (EEG 256 Hz + PPG/ACC/GYRO si Athena)
   v
+------------------+              +------------------+              +--------------------+
| BRIQUE 1         |              |                  |              | BRIQUE 2           |
| décodage EEG     |              | BRIQUE 3         |              | VR Meta Quest 3    |
| (ssvep_pipeline  |              | rover ESP32-CAM  |              | video + 4 panneaux |
|  + main.py)      |              | moteurs+watchdog |              |  SSVEP + commande  |
+------------------+              +------------------+              +--------------------+
   |-- commandes TCP/JSON :8080 -->|-- MJPEG /stream (camera) -->|-- relay TCP/JSON :8081 -->|
   v                               v                             v
 orchestrateur.py : preflight, synchro horloges (ping/pong), lancement brique 1,
 relay commandes -> VR, watchdog stop, resume latence (logs/session_*.csv)
```

Boucle complète : l'utilisateur porte le casque EEG, voit la caméra du rover et les panneaux SSVEP dans le casque VR, fixe un panneau → la brique 1 décode → commande → le rover se déplace → sa caméra renvoie la vidéo dans le casque VR. Latence journalisée par commande et **stop de sécurité** en cas de perte de lien.

![Mindbot presentation](readme_media/affiche_Mindbot.jpg)

## 1. Navigation

- [🧠 Brique 1 : décodeur EEG temps réel](brique1/README.md)
- [🥽 Brique 2 : application VR Meta Quest 3](brique2/README.md)
- [🤖 Brique 3 : firmware rover ESP32-CAM](brique3/README.md)

## 2. Fondements scientifiques & objectifs

**Question de recherche**, la téléopération par la pensée : Piloter un véhicule physique distant uniquement par fixation de cibles SSVEP, avec retour vidéo immersif, teste la **condition de fiabilité** de l'incorporation d'un objet technique. Un
système ne devient « extension de soi » que s'il répond de façon fiable et rapide.

Chaque brique détaille ses propres **choix scientifiques & technologiques** dans son README (section « Choix scientifiques & technologiques (fondements, cf. chapitre 3) »).

### Les 4 défis relevés

| Défi | Enjeu | Traitement dans le projet |
| --- | --- | --- |
| **Latence de bout en bout** | au-delà de ~200–300 ms perçus, le lien de causalité se brise | budget par étape, 4 timestamps/commande, synchro d'horloges (ping/pong), latence mesurée et loguée |
| **Fiabilité sans entraînement** | le modèle doit marcher dès la 1ʳᵉ session sur casque consumer | SSVEP (sans calibration longue), seuil de confiance + lissage temporel, classifieur parcimonieux |
| **Localisation** | piloter un rover exige de savoir où il va | retour vidéo immersif dans le casque VR (brique 2) |
| **Irréversibilité** | une collision ne se « reset » pas | arrêt automatique sur perte de lien/faible confiance (watchdogs brique 1, 3 et orchestrateur) |

### Enjeux applicatifs

* **Accessibilité** : commander une interface complète par la pensée (précédent BrainGate, 2006) ;
* **Exploration spatiale** : un rover martien ne se pilote pas en temps réel depuis la Terre (délai de plusieurs minutes), une boucle EEG locale avec retour immersif préfigure un pilotage à latence quasi nulle ;
* **Télé-médecine** : télé-échographie et chirurgie assistée à distance.

### Tableau comparatif V1.0 → V2.0 (ce dépôt)

La **V1.0** était un prototype monolithique : script `BCI_predict.py` + modèle EEGNet entraîné hors ligne, commandes **WebSocket** vers un Arduino/ESP32, caméra ESP32-CAM **séparée** avec page web, casque VR « optionnel », IP codée en dur.

| Critère | V1.0 | V2.0 |
| --- | --- | --- |
| Architecture | 1 repo monolithique, scripts épars | **3 briques indépendantes** + orchestrateur (préflight, synchro, relay, résumé) |
| Décodage EEG | **Imagerie motrice** via EEGNet (deep learning, modèle `.pth` à entraîner) | **3 paradigmes** : SSVEP temps réel (PSD 8/10/12/15 Hz, seuil + SNR + lissage), P300, imagerie motrice, pas d'entraînement requis |
| Casque | Muse 2 seul, `muselsl stream` manuel | **Muse 2 + Muse S Athena auto-détectés**, LSL avec reconnexion, flux PPG/ACC/GYRO |
| App VR | Application VR simple avec retour vidéo immersif | **Unity 6.7 LTS (OpenXR) sur Quest 3** : écran courbé MJPEG + 4 panneaux SSVEP + HUD commande |
| Protocole rover | WebSocket, commandes brutes | **TCP/JSON :8080** + **watchdog 1 s** (stop sécurité sur perte de lien) |
| Flux vidéo | ESP32-CAM séparé + page web | MJPEG intégré au rover (`/stream`), affiché dans le casque |
| Latence / horloges | non mesurée | **4 timestamps/commande** + synchro d'horloges ping/pong (offset de Cristian) |
| Suivi de session | - | logs CSV horodatés, **tableau de bord graphique live** (`--gui`, PyQt6), moniteur terminal |
| Enregistrement | `recorder.py` brut | **3 paradigmes** (SSVEP / P300 / imagerie motrice) + mode `all` (tout + PPG/ACC/GYRO), marqueurs CSV |
| Tests / doc | README seul | **17 tests unitaires**, READMEs détaillés par brique (fondements scientifiques, chapitre 3) |

### Historique des versions (itérations documentées)

1. **Preuve de concept** : Commande brute EEG → rover : le lien signal → commande →
   mouvement physique est validé, mais artefacts et commandes parasites sans filtrage
   ni lissage ;
2. **V2 immersion** : Ecran de contrôle remplacé par le casque VR : révèle la latence
   cumulée du flux vidéo et le risque de cybercinétose ;
3. **V3 boucle complète** : Calibration courte par sujet, protocole de session structuré,
   gestion de la perte de connexion (reconnexion + arrêt moteur automatique) ;
4. **Système final** : Architecture temps réel, budget de latence par étape, synchro
   d'horloges, journalisation par commande (ce dépôt).

## 3. Structure du projet

```text
├── orchestrateur.py          # Programme principal : lance et synchronise les 3 briques
├── config.example.json       # IP rover / Quest, paradigme, durée → copier en config.json
├── brique1/                  # Décodeur EEG temps réel (Python, Muse 2 / S Athena)
│   ├── main.py  calibrate.py  record.py
│   ├── ssvep_pipeline/       # acquisition, filtres, features, décodeurs, transport, logs
│   └── tests/
├── brique2/                  # Application VR Unity pour Meta Quest 3
│   └── Assets/Scripts/       # flux MJPEG, 4 panneaux SSVEP, retour de commande
└── brique3/                  # Firmware rover ESP32-CAM (PlatformIO)
    └── src/main.cpp          # TCP :8080, moteurs pont en H, watchdog, MJPEG /stream
```

Chaque brique reste **indépendante** : utilisable seule (voir son README), l'orchestrateur ne fait que les lancer et relayer les données.

## 4. Prérequis

* PC avec Bluetooth (casque Muse 2 ou S Athena appairé), installation selon votre OS en §4.1 ;
* **Meta Quest 3** en mode développeur avec l'APK de la brique 2 installée, sur le même Wi-Fi ;
* **rover ESP32-CAM** flashé avec la brique 3, sur le même Wi-Fi ;
* Python 3.10+ avec **toutes** les dépendances Python du projet (brique 1 + orchestrateur) dans un venv :
  ```bash
  python3 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt        # racine = UI (rich) + brique 1 (numpy, scipy, pylsl, muselsl, bitstring<4)
  pip install platformio                  # pour flasher la brique 3 (ESP32)
  ```
  (la brique 2 est un projet Unity, aucune dépendance pip)

### 4.1 Installation selon votre système (Fedora, Arch, autres Linux, macOS, Windows)

Le projet a besoin de **Python 3.10+**, d'une **pile Bluetooth (BlueZ)** pour le casque Muse, et de **PlatformIO** pour flasher la brique 3. Ouvrez un terminal et exécutez les commandes adaptées à votre distribution :

### 🐧 Option A : Fedora / RHEL / CentOS (gestionnaire `dnf`)
```bash
sudo dnf install python3 python3-pip python3-devel bluez dbus
sudo systemctl enable --now bluetooth
```

### 🐧 Option B : Arch Linux (KDE / GNOME)
```bash
sudo pacman -S python python-pip bluez bluez-utils dbus
sudo systemctl enable --now bluetooth
```

### 🐧 Option C : Debian / Ubuntu / Linux Mint & autres (gestionnaire `apt`)
```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip python3-dev bluez bluez-tools dbus
sudo systemctl enable --now bluetooth
```

### 🍎 Option D : macOS
```bash
brew install python@3.12        # Bluetooth intégré, rien d'autre à installer
```

### 🪟 Option E : Windows
Installez Python depuis python.org, puis utilisez **WSL2** pour `muselsl` (non natif Windows) :
```powershell
wsl --install -d Fedora         # puis répétez l'Option A dans le terminal WSL
```

Puis, quel que soit l'OS, créez l'environnement virtuel à la racine du dépôt :
```bash
python3 -m venv .venv
source .venv/bin/activate         # Windows PowerShell : .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt   # rich, numpy, scipy, pylsl, muselsl, bitstring<4, PyQt6, pyqtgraph
pip install platformio            # flash de la brique 3 (ESP32)
```
La brique 2 (Unity) ne dépend pas de l'OS : Unity Hub s'installe pareil partout (voir README brique 2).

## 5. Guide d'exécution

### Étape 1 : Configurer (interface interactive)
Aucune copie manuelle : au premier lancement, l'orchestrateur ouvre une interface qui ne demande que ce que les briques ne détectent pas automatiquement (le casque Muse est détecté seul) :

```bash
pip install -r requirements.txt     # toutes les deps Python (voir §2)
python3 orchestrateur.py            # l'UI demande: IP rover, IP Quest, paradigme, durée
```
L'UI propose aussi de **désactiver la limite de durée** (session en continu jusqu'au Ctrl+C), avec l'avertissement de la thèse : la fixation prolongée de stimuli clignotants fatigue visuellement, borner la session et prévoir des pauses. Les réponses sont enregistrées dans `config.json` (réutilisé ensuite ; `--no-ui`
pour désactiver l'UI, `--config <chemin>` pour un autre fichier).

### Étape 2 : Lancer la boucle complète (depuis la racine du dépôt)
```bash
cd projet1          # racine du monorepo, orchestrateur.py est ici
python3 orchestrateur.py
```
L'orchestrateur **attend les briques** (jusqu'à `wait_sec`, défaut 60 s, `--wait` pour changer) : rover joignable (stream vidéo) puis Quest (TCP :8081), avec réessais toutes les 3 s et message explicite, avant de lancer quoi que ce soit. Le casque, lui, est recherché automatiquement par la brique 1 (scan Bluetooth jusqu'à 30 s).

La brique 1 peut aussi tourner seule avec son tableau de bord graphique live (`python brique1/main.py --muse-auto --gui`, fenêtre PyQt6/pyqtgraph : traces EEG 4 canaux, cibles SSVEP, confiance, commandes — voir README brique 1).

Puis il fait la synchro d'horloges (ping/pong), puis lance la brique 1 en `--muse-auto` (connexion auto du casque + décodage +
envoi des commandes au rover :8080), **relaye chaque commande vers le Quest :8081** (retour visuel dans le casque), surveille le process décodeur (stop de sécurité si panne) et résume la session (latence moyenne/max, commandes émises) dans `logs/session_<paradigme>_<horodatage>.csv`.

### Étape 3 : Côté casque VR
Lancer l'app brique 2 sur le Quest 3 avant ou pendant la session : elle affiche la caméra du rover et les 4 panneaux clignotants (8/10/12/15 Hz = forward/left/right/stop).

### Mode démo sans matériel
```bash
python3 orchestrateur.py --simulate --duration 30
```
(brique 1 en simulation, pas de rover/Quest requis)

## 6. Flux de données (par commande)

```
fixation panneau ──▶ SSVEP ──▶ brique 1 (décode, t_brain/t_decode) ──▶ TCP :8080 rover (t_send/t_exec)
                                                          └─▶ relay TCP :8081 ──▶ affichage VR
```
Chaque commande est loguée avec ses 4 timestamps (t_brain, t_decode, t_send, t_exec) ;
le watchdog de la brique 3 arrête les moteurs si plus de commande pendant 1 s.
**Synchronisation des horloges** : au démarrage, l'orchestrateur mesure l'offset des
horloges du rover et du Quest par echo bidirectionnel ping/pong (3 échantillons, médiane,
algorithme de Cristian) ; les offsets sont écrits en métadonnées (`# offset_rover_s=...`)
dans le CSV de session et appliqués pour corriger `t_exec`.

<video width="640" height="360" controls>
  <source src="readme_media/demo.mp4" type="video/mp4">
  Your browser does not support the video tag.
</video>

## 7. Dépannage

* **Preflight rover KO** : vérifier l'IP dans `config.json`, que la brique 3 est flashée et le Wi-Fi connecté (`pio device monitor` affiche l'IP).
* **Preflight Quest KO** : l'app brique 2 tourne-t-elle sur le Quest ? (`adb shell netstat` ou test `nc <ip_quest> 8081`).
* **Casque non détecté** : voir le §8 du README de la brique 1 (LED clignotante, `bitstring<4`, autosuspend USB).
* **Brique seule** : chaque dossier `briqueN/` est autonome, voir son README.
