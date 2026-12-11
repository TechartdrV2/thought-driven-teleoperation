# English version

# 🧠 Real-time EEG decoder: Compatible with Muse 2 **and** Muse S Athena

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![LSL](https://img.shields.io/badge/streaming-LSL-green.svg)](https://labstreaminglayer.org/)
[![Muse](https://img.shields.io/badge/headset-Muse%202%20%2F%20S%20Athena-orange.svg)](https://choosemuse.com/)

> Works indifferently with a **Muse 2** or a **Muse S Athena**: the model
> is detected automatically over Bluetooth and the results adapt (see §7).

Autonomous Python pipeline for real-time EEG acquisition and decoding: acquisition of the LSL stream from a Muse headset (4-channel EEG TP9/AF7/AF8/TP10 @ 256 Hz), preprocessing, decoding with a choice of **3 paradigms** (SSVEP, P300, motor imagery), emission of 4 commands (`forward`, `left`, `right`, `stop`) to a remote receiver over TCP/JSON, with confidence threshold, temporal smoothing, safety stop, terminal monitoring of measurements, and timestamped CSV logging of each window and each command.

> Navigation: [🏠 Main project](../README.md) · [🥽 Brick 2: Quest 3 VR](../brique2/README.md) · [🤖 Brick 3: ESP32 rover](../brique3/README.md)

---

## 1. Foundations & decoding paradigms

A single paradigm is loaded at a time (`--paradigm`):

| Paradigm | Physiological principle | Decision | Stimulus input |
| --- | --- | --- | --- |
| **SSVEP** (default) | Fixating on a flashing panel → the visual cortex responds at the panel's frequency (readable on TP9/TP10, no-occipital montage) | Relative PSD power at targets 8/10/12/15 Hz + harmonic, SNR; confidence = best score / sum ≥ 0.40 and SNR ≥ 2; smoothing over 2 windows | 4 flashing panels 8/10/12/15 Hz |
| **P300** | Rare (target) stimulus → evoked wave ~300 ms on TP9/TP10 | Mean amplitude of the 250–500 ms post-marker epoch, accumulated per command; argmax every 8 stimulations | Random flashes + LSL `Markers` stream |
| **Motor imagery** | Imagining a movement → mu (8–12 Hz) desynchronization contralateral (proxy AF7/AF8) | mu power AF7 vs AF8: AF7 > AF8 → `left`, inverse → `right`, low → `stop` | Motor imagery |

### Scientific & technological choices (foundations, cf. chapter 3)

* **Headset**: Muse 2 or Muse S Athena auto-detected (BLE `Muse-XXXX` / `MuseS-XXXX`).
  4 EEG channels TP9/AF7/AF8/TP10 at **256 Hz** (no-occipital montage, suited to SSVEP).
  The Athena adds auxiliary streams **PPG (64 Hz), ACC and GYRO (52 Hz)** via `muselsl --ppg --acc --gyro`.
* **Transport**: BLE → `muselsl` → **LSL** (Lab Streaming Layer), read in a loop with reconnection.
  `bitstring<4` is pinned: muselsl uses `Bits(bytes=...)`, removed in bitstring 4.
* **Preprocessing** (§3.2.1): **1–40 Hz** band-pass, **50 Hz notch** (European mains),
  **Savitzky-Golay 0.02 s** smoothing; a 0.1 s window would have killed the 15 Hz signal.
* **Windowing** (§3.2.2): sliding window **2 s, step 0.5 s**, latency/SNR trade-off:
  512 samples at 256 Hz give enough frequency resolution to separate 8/10/12/15 Hz.
* **Decision**: confidence = best relative score ≥ **0.40** and **SNR ≥ 2**, +
  **temporal smoothing over 2 windows** (avoids spurious commands).
* **Traceability** (§3.3.4): 4 timestamps per command, `t_brain`, `t_decode`, `t_send`, `t_exec`
  (`t_exec` comes from the rover's ack, corrected by the clock offset measured via ping/pong).
* **Safety**: watchdog, automatic `stop` on loss of EEG stream or confidence.
* **Re-emission**: the stable command is re-sent every **1 s** (`resend_interval_sec`),
  the rover's watchdog (1 s) never triggers as long as the fixation is maintained.

## 2. Pipeline architecture

```
Muse (BLE) ──muselsl──▶ LSL EEG stream ──▶ preprocessing ──▶ sliding window 2 s (step 0.5 s)
                                                           │
                              band-pass 1–40 Hz, 50 Hz notch, Savitzky-Golay, sensor quality
                                                           ▼
                                              features (PSD / bands / epochs)
                                                           ▼
                                     decoder of the chosen paradigm (make_decoder)
                                                           ▼
                          confidence + smoothing over 2 windows ──▶ TCP/JSON command + CSV log
                                                           ▼
                                     watchdog: stop on loss of stream / confidence
```

## 3. Project structure

```text
├── main.py                  # Real-time decoding (--muse-auto, --paradigm, --monitor...)
├── calibrate.py             # Subject reference phase → calibration.json
├── record.py                # Raw CSV recording + markers (4 paradigms)
├── ssvep_pipeline/
│   ├── acquisition.py       # LSL sources (EEG, PPG/ACC/GYRO, Markers), simulated source
│   ├── muse.py              # Auto Bluetooth connection + model detection + supervised muselsl
│   ├── preprocessing.py     # Filters + sensor quality control
│   ├── features.py          # PSD, relative power, SNR
│   ├── decoding.py          # SSVEPDecoder / P300Decoder / MotorImageryDecoder + make_decoder
│   ├── transport.py         # TCP/JSON commands + safety stop
│   ├── logging_utils.py     # CSV per window + per command (header metadata #)
│   ├── monitor.py           # Terminal monitoring of measurements
│   └── pipeline.py          # Real-time loop, watchdog, heartbeat
├── tests/test_pipeline.py   # 14 unit tests
├── .vscode/                 # VS Code launch configs
├── requirements.txt         # numpy, scipy
└── requirements-hardware.txt# pylsl, muselsl, bitstring<4 (mandatory, see §8)
```

## 4. Installation by system (Fedora, Arch, other Linux, macOS, Windows)

Decoding needs **Python 3.10+**, a **Bluetooth stack (BlueZ)** for the Muse 2 / S Athena headset, and **muselsl** (LSL stream). Open a terminal and run the commands adapted to your distribution:

### 🐧 Option A: Fedora / RHEL / CentOS (`dnf` package manager)
```bash
sudo dnf install python3 python3-pip python3-devel bluez bluez-tools dbus
sudo systemctl enable --now bluetooth
```

### 🐧 Option B: Arch Linux (KDE / GNOME)
```bash
sudo pacman -S python python-pip bluez bluez-utils python-virtualenv dbus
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
brew install python@3.12        # Bluetooth built-in; muselsl works natively
```

### 🪟 Option E: Windows
`muselsl` does not run natively on Windows: install **WSL2** then follow Option A inside WSL.
```powershell
wsl --install -d Fedora
```
(the venv, pip and the PyQt6 `--gui` window also work natively on Windows)

Then, from `brique1/`, create the venv at the monorepo root (because `record.py` imports `main.py`):
```bash
python3 -m venv ../.venv
source ../.venv/bin/activate        # Windows PowerShell: ..\.venv\Scripts\Activate.ps1
pip install -r ../requirements.txt   # numpy, scipy, rich, pylsl, muselsl, bitstring<4, PyQt6, pyqtgraph
```
### Hardware prerequisites
* Charged **Muse 2** or **Muse S Athena** headset, BLE Bluetooth active (`systemctl status bluetooth`).

### Dependencies
```bash
git clone https://github.com/TechartdrV2/projet1.git
cd projet1/brique1   # this brick inside the monorepo
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-hardware.txt   # pylsl + muselsl + bitstring<4
```
> ⚠️ `bitstring<4` is **mandatory**: muselsl crashes with bitstring ≥ 4
> (`Bits(bytes=...)` removed), which cut the BLE stream every ~15 s.

## 5. Run guide

### ⚠️ All commands below are run **from the `brique1/` folder**:
```bash
cd projet1/brique1
```

### Step 1: Real-time decoding (auto headset connection)
```bash
python main.py --muse-auto --no-link --duration 60 --paradigm ssvep
```
The program detects the headset (Muse 2 / Muse S Athena), pairs it (`bluetoothctl`),
launches `muselsl stream --ppg --acc --gyro`, waits for the LSL stream, then decodes. Terminal
monitoring is on by default (`--no-monitor` to disable). With command sending:
```bash
python main.py --muse-auto --host 192.168.4.1 --port 8080 --duration 60
```
Other paradigms: `--paradigm motor-imagery` or `--paradigm p300` (P300 requires an LSL `Markers`
stream for the stimulations).

### Step 2: Subject calibration (recommended before each session)
```bash
python calibrate.py --duration 20 --out calibration.json
python main.py --muse-auto --no-link --duration 60 --calibration calibration.json
python main.py --muse-auto --no-link --duration 0        # unlimited duration, Ctrl+C to stop
                                                             # (visual fatigue from flashing stimuli in long sessions: bound the session)
```

### Step 3: Raw recording (4 options)
```bash
python record.py --paradigm ssvep --duration 60           # ssvep markers: 8/10/12/15
python record.py --paradigm p300 --duration 60            # p300 markers: target/nontarget
python record.py --paradigm motor-imagery --duration 60   # mi markers: left/right/rest
python record.py --paradigm all --duration 60             # everything + PPG/ACC/GYRO (Athena)
python record.py --simulate --paradigm all --duration 10 --monitor   # demo without hardware
```

### Live visual monitoring (graphical dashboard)

Add **`--gui`** to `main.py` or `record.py` to open a live monitoring window
(included in `pip install -r requirements.txt`: PyQt6 (>=6.8) + pyqtgraph, 100% pip, no system package):

```bash
python main.py --muse-auto --no-link --duration 60 --paradigm ssvep --gui
python record.py --muse-auto --paradigm ssvep --duration 60 --gui   # auto headset connection like main.py
python record.py --simulate --paradigm ssvep --duration 60 --gui     # test without hardware
```

![Live graphical dashboard (`--gui`): 4-channel EEG traces, SSVEP targets, confidence, commands](docs/gui-dashboard.png)

The window displays in real time:
* the **4 EEG traces** (TP9/AF7/AF8/TP10, preprocessed, µV) scrolling;
* the **relative powers at the 4 targets** 8/10/12/15 Hz (bars + 0.40 confidence threshold);
* the **confidence** and the **command** detected window by window;
* the **history of issued commands**;
* the status bar (headset model, paradigm, fs, samples received).

The terminal keeps printing text logs in parallel. Closing the window stops the session cleanly.

### VS Code
Open the folder, F5 → "SSVEP decoding (simulation)", "EEG decoding (Muse auto)", etc.

```bash
python -m unittest discover -s tests -v                   # 14 tests
```

## 6. Reading the results

* **Decoding** → `results/<model>_<paradigm>_<YYYYMMDD-HHMMSS>.csv`: metadata
  `# model=... paradigm=... date=... fs_hz=... channels=...`, then one line per
  window (`t_brain, t_decode, label, confidence, rel_*`) and `commande_emise`
  filled at each send (+ `t_send`, `t_exec`).
* **Recording** → `logs/eeg_<paradigm>.csv`:
  `timestamp,TP9,AF7,AF8,TP10,marker[,ppg_1..3,acc_x/y/z,gyro_x/y/z]`.
* The terminal summary shows: number of windows, mean/max decoding latency,
  and each command issued with its confidence.

## 7. Automatic headset adaptation

Detection from the Bluetooth name (`Muse-…` → `muse_2`, `MuseS-Athena-…` →
`muse_s_athena`), recorded in the file name and the CSV metadata.

* **Muse 2**: 4-channel EEG @ 256 Hz (12 bits); PPG/ACC/GYRO columns empty in `all` mode.
* **Muse S Athena**: same EEG @ 256 Hz but **14 bits** (more precision), plus
  **3-channel PPG @ 64 Hz** (IR/NIR/Red), **3-axis ACC and GYRO @ 52 Hz** recorded
  → more complete results. fNIRS available via `--optics` on the muselsl side.

## 8. Troubleshooting

* **`no LSL EEG stream found`**: rerun with `--muse-auto`, or manual `muselsl stream`; check `muselsl list`.
* **Headset not detected**: blinking LED (pairing mode, power button), `rfkill unblock bluetooth`, or `--muse-mac AA:BB:...`.
* **Old powered-off headset blocking detection**: the program tests each known Muse headset, forgets (`remove`) those that do not respond, and takes the first live one; just turn on the new headset and rerun.
* **BLE dropouts / `Stream transmission broke off`**: `pip install "bitstring<4"` (cause #1), move the headset closer, disable USB autosuspend (`echo -1 | sudo tee /sys/bus/usb/devices/*/power/autosuspend`), avoid 2.4 GHz Wi-Fi interference.
* **Erratic commands**: redo the calibration, check electrode contact TP9/AF7/AF8/TP10.
* **Latency**: read `t_decode - t_brain` in the results CSV (observed ~40–90 ms in real conditions).

## 9. Output protocol (interfacing)

JSON lines `{"command": "forward|left|right|stop"}` over TCP, identical regardless of
headset (Muse 2 or Muse S Athena).

---

# Version française

# 🧠 Décodeur EEG temps réel : Compatible Muse 2 **et** Muse S Athena

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![LSL](https://img.shields.io/badge/streaming-LSL-green.svg)](https://labstreaminglayer.org/)
[![Muse](https://img.shields.io/badge/casque-Muse%202%20%2F%20S%20Athena-orange.svg)](https://choosemuse.com/)

> Fonctionne indifféremment avec un **Muse 2** ou un **Muse S Athena** : le modèle
> est détecté automatiquement en Bluetooth et les résultats s'adaptent (voir §7).

Pipeline Python autonome d'acquisition et de décodage EEG temps réel : acquisition du flux LSL d'un casque Muse (EEG 4 canaux TP9/AF7/AF8/TP10 @ 256 Hz), prétraitement, décodage au choix parmi **3 paradigmes** (SSVEP, P300, imagerie motrice), émission de 4 commandes (`forward`, `left`, `right`, `stop`) vers un récepteur distant en TCP/JSON, avec seuil de confiance, lissage temporel, arrêt de sécurité, suivi terminal des mesures et journalisation CSV horodatée de chaque fenêtre et de chaque commande.

> Navigation : [🏠 Projet principal](../README.md) · [🥽 Brique 2 : VR Quest 3](../brique2/README.md) · [🤖 Brique 3 : rover ESP32](../brique3/README.md)

---

## 1. Fondements & paradigmes de décodage

Un seul paradigme est chargé à la fois (`--paradigm`) :

| Paradigme | Principe physiologique | Décision | Entrée stimulus |
| --- | --- | --- | --- |
| **SSVEP** (défaut) | Fixation d'un panneau clignotant → le cortex visuel répond à la fréquence du panneau (lisible sur TP9/TP10, montage sans occipital) | Puissance relative PSD aux cibles 8/10/12/15 Hz + harmonique, SNR ; confiance = meilleur score / somme ≥ 0,40 et SNR ≥ 2 ; lissage 2 fenêtres | 4 panneaux clignotants 8/10/12/15 Hz |
| **P300** | Stimulus rare (cible) → onde évoquée ~300 ms sur TP9/TP10 | Amplitude moyenne de l'epoch 250–500 ms post-marqueur, accumulée par commande ; argmax toutes les 8 stimulations | Flashs aléatoires + flux LSL `Markers` |
| **Imagerie motrice** | Imagination d'un mouvement → désynchronisation mu (8–12 Hz) controlatérale (proxy AF7/AF8) | Puissance mu AF7 vs AF8 : AF7 > AF8 → `left`, inverse → `right`, faible → `stop` | Imagination motrice |

### Choix scientifiques & technologiques (fondements, cf. chapitre 3)

* **Casque** : Muse 2 ou Muse S Athena détecté automatiquement (BLE `Muse-XXXX` / `MuseS-XXXX`).
  4 canaux EEG TP9/AF7/AF8/TP10 à **256 Hz** (montage sans occipital, adapté au SSVEP).
  L'Athena ajoute les flux auxiliaires **PPG (64 Hz), ACC et GYRO (52 Hz)** via `muselsl --ppg --acc --gyro`.
* **Transport** : BLE → `muselsl` → **LSL** (Lab Streaming Layer), lu en boucle avec reconnexion.
  `bitstring<4` est épinglé : muselsl utilise `Bits(bytes=...)`, supprimé en bitstring 4.
* **Prétraitement** (§3.2.1) : passe-bande **1–40 Hz**, **notch 50 Hz** (secteur européen),
  lissage **Savitzky-Golay 0,02 s**, une fenêtre de 0,1 s aurait tué le signal à 15 Hz.
* **Fenêtrage** (§3.2.2) : fenêtre glissante **2 s, pas 0,5 s**, compromis latence/SNR :
  512 échantillons à 256 Hz donnent assez de résolution fréquentielle pour séparer 8/10/12/15 Hz.
* **Décision** : confiance = meilleur score relatif ≥ **0,40** et **SNR ≥ 2**, +
  **lissage temporel sur 2 fenêtres** (évite les commandes parasites).
* **Traçabilité** (§3.3.4) : 4 horodatages par commande, `t_brain`, `t_decode`, `t_send`, `t_exec`
  (le `t_exec` vient de l'ack du rover, corrigé de l'offset d'horloge mesuré par ping/pong).
* **Sécurité** : watchdog, `stop` automatique si perte de flux EEG ou de confiance.
* **Réémission** : la commande stable est réémise toutes les **1 s** (`resend_interval_sec`),
  le watchdog du rover (1 s) ne s'arrête jamais tant que la fixation est maintenue.

## 2. Architecture du pipeline

```
Muse (BLE) ──muselsl──▶ flux LSL EEG ──▶ prétraitement ──▶ fenêtre glissante 2 s (pas 0,5 s)
                                                           │
                              passe-bande 1–40 Hz, notch 50 Hz, Savitzky-Golay, qualité capteurs
                                                           ▼
                                              features (PSD / bandes / epochs)
                                                           ▼
                                     décodeur du paradigme choisi (make_decoder)
                                                           ▼
                          confiance + lissage 2 fenêtres ──▶ commande TCP/JSON + log CSV
                                                           ▼
                                     watchdog : stop si perte de flux / confiance
```

## 3. Structure du projet

```text
├── main.py                  # Décodage temps réel (--muse-auto, --paradigm, --monitor...)
├── calibrate.py             # Phase de référence sujet → calibration.json
├── record.py                # Enregistrement brut CSV + marqueurs (4 paradigmes)
├── ssvep_pipeline/
│   ├── acquisition.py       # Sources LSL (EEG, PPG/ACC/GYRO, Markers), source simulée
│   ├── muse.py              # Connexion Bluetooth auto + détection modèle + muselsl supervisé
│   ├── preprocessing.py     # Filtres + contrôle qualité capteurs
│   ├── features.py          # PSD, puissance relative, SNR
│   ├── decoding.py          # SSVEPDecoder / P300Decoder / MotorImageryDecoder + make_decoder
│   ├── transport.py         # Commandes TCP/JSON + stop de sécurité
│   ├── logging_utils.py     # CSV par fenêtre + par commande (métadonnées # en tête)
│   ├── monitor.py           # Suivi terminal des mesures
│   └── pipeline.py          # Boucle temps réel, watchdog, heartbeat
├── tests/test_pipeline.py   # 14 tests unitaires
├── .vscode/                 # Configs de lancement VS Code
├── requirements.txt         # numpy, scipy
└── requirements-hardware.txt# pylsl, muselsl, bitstring<4 (obligatoire, voir §8)
```

## 4. Installation selon votre système (Fedora, Arch, autres Linux, macOS, Windows)

Le décodage a besoin de **Python 3.10+**, d'une **pile Bluetooth (BlueZ)** pour le casque Muse 2 / S Athena, et de **muselsl** (flux LSL). Ouvrez un terminal et exécutez les commandes adaptées :

### 🐧 Option A : Fedora / RHEL / CentOS (gestionnaire `dnf`)
```bash
sudo dnf install python3 python3-pip python3-devel bluez bluez-tools dbus
sudo systemctl enable --now bluetooth
```

### 🐧 Option B : Arch Linux (KDE / GNOME)
```bash
sudo pacman -S python python-pip bluez bluez-utils python-virtualenv dbus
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
brew install python@3.12        # Bluetooth intégré ; muselsl fonctionne nativement
```

### 🪟 Option E : Windows
`muselsl` ne tourne pas nativement sous Windows : installez **WSL2** puis suivez l'Option A dans WSL.
```powershell
wsl --install -d Fedora
```
(le venv, pip et la fenêtre graphique PyQt6 du `--gui` fonctionnent aussi en natif Windows)

Puis, depuis `brique1/`, créez le venv à la racine du monorepo (car `record.py` importe `main.py`) :
```bash
python3 -m venv ../.venv
source ../.venv/bin/activate        # Windows PowerShell : ..\.venv\Scripts\Activate.ps1
pip install -r ../requirements.txt   # numpy, scipy, rich, pylsl, muselsl, bitstring<4, PyQt6, pyqtgraph
```
### Prérequis matériel
* Casque **Muse 2** ou **Muse S Athena** chargé, Bluetooth BLE actif (`systemctl status bluetooth`).

### Dépendances
```bash
git clone https://github.com/TechartdrV2/projet1.git
cd projet1/brique1   # cette brique dans le monorepo
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-hardware.txt   # pylsl + muselsl + bitstring<4
```
> ⚠️ `bitstring<4` est **obligatoire** : muselsl plante avec bitstring ≥ 4
> (`Bits(bytes=...)` supprimé), ce qui coupait le flux BLE toutes les ~15 s.

## 5. Guide d'exécution

### ⚠️ Toutes les commandes ci-dessous se lancent **depuis le dossier `brique1/`** :
```bash
cd projet1/brique1
```

### Étape 1 : Décodage temps réel (connexion auto du casque)
```bash
python main.py --muse-auto --no-link --duration 60 --paradigm ssvep
```
Le programme détecte le casque (Muse 2 / Muse S Athena), l'appaire (`bluetoothctl`),
lance `muselsl stream --ppg --acc --gyro`, attend le flux LSL, puis décode. Le suivi
terminal est actif par défaut (`--no-monitor` pour couper). Avec envoi des commandes :
```bash
python main.py --muse-auto --host 192.168.4.1 --port 8080 --duration 60
```
Autres paradigmes : `--paradigm motor-imagery` ou `--paradigm p300` (P300 requiert un
flux LSL `Markers` pour les stimulations).

### Étape 2 : Calibration sujet (recommandé avant chaque session)
```bash
python calibrate.py --duration 20 --out calibration.json
python main.py --muse-auto --no-link --duration 60 --calibration calibration.json
python main.py --muse-auto --no-link --duration 0        # duree illimitee, Ctrl+C pour arreter
                                                             # (fatigue visuelle des stimuli clignotants en session prolongee: borner la session)
```

### Étape 3 : Enregistrement brut (4 options)
```bash
python record.py --paradigm ssvep --duration 60           # marqueurs ssvep:8/10/12/15
python record.py --paradigm p300 --duration 60            # marqueurs p300:target/nontarget
python record.py --paradigm motor-imagery --duration 60   # marqueurs mi:left/right/rest
python record.py --paradigm all --duration 60             # tout + PPG/ACC/GYRO (Athena)
python record.py --simulate --paradigm all --duration 10 --monitor   # démo sans matériel
```

### Suivi visuel live (tableau de bord graphique)

Ajoute **`--gui`** à `main.py` ou `record.py` pour ouvrir une fenêtre de monitoring en direct
(inclus dans `pip install -r requirements.txt` : PyQt6 (>=6.8) + pyqtgraph, 100% pip, aucun paquet systeme) :

```bash
python main.py --muse-auto --no-link --duration 60 --paradigm ssvep --gui
python record.py --muse-auto --paradigm ssvep --duration 60 --gui   # auto-connexion du casque comme main.py
python record.py --simulate --paradigm ssvep --duration 60 --gui     # test sans materiel
```

![Tableau de bord graphique live (`--gui`) : traces EEG 4 canaux, cibles SSVEP, confiance, commandes](docs/gui-dashboard.png)

La fenêtre affiche en temps réel :
* les **4 traces EEG** (TP9/AF7/AF8/TP10, prétraitées, µV) défilantes ;
* les **puissances relatives aux 4 cibles** 8/10/12/15 Hz (barres + seuil de confiance 0,40) ;
* la **confiance** et la **commande** détectées fenêtre par fenêtre ;
* l'**historique des commandes** émises ;
* la barre de statut (modèle de casque, paradigme, fs, échantillons reçus).

Le terminal continue d'afficher les logs texte en parallèle. Fermer la fenêtre arrête la session proprement.

### VS Code
Ouvrir le dossier, F5 → « Décodage SSVEP (simulation) », « Décodage EEG (Muse auto) », etc.

```bash
python -m unittest discover -s tests -v                   # 14 tests
```

## 6. Lire les résultats

* **Décodage** → `results/<modele>_<paradigme>_<AAAAMMJJ-HHMMSS>.csv` : métadonnées
  `# modele=... paradigme=... date=... fs_hz=... canaux=...`, puis une ligne par
  fenêtre (`t_brain, t_decode, label, confidence, rel_*`) et `commande_emise`
  remplie à chaque envoi (+ `t_send`, `t_exec`).
* **Enregistrement** → `logs/eeg_<paradigme>.csv` :
  `timestamp,TP9,AF7,AF8,TP10,marker[,ppg_1..3,acc_x/y/z,gyro_x/y/z]`.
* Le résumé terminal affiche : nombre de fenêtres, latence de décodage moyenne/max,
  et chaque commande émise avec sa confiance.

## 7. Adaptation automatique au casque

Détection depuis le nom Bluetooth (`Muse-…` → `muse_2`, `MuseS-Athena-…` →
`muse_s_athena`), renseignée dans le nom de fichier et les métadonnées CSV.

* **Muse 2** : EEG 4 canaux @ 256 Hz (12 bits) ; colonnes PPG/ACC/GYRO vides en mode `all`.
* **Muse S Athena** : même EEG @ 256 Hz mais **14 bits** (plus de précision), plus
  **PPG 3 canaux @ 64 Hz** (IR/NIR/Rouge), **ACC et GYRO 3 axes @ 52 Hz** enregistrés
  → résultats plus complets. fNIRS disponible via `--optics` côté muselsl.

## 8. Dépannage

* **`no LSL EEG stream found`** : relancer avec `--muse-auto`, ou `muselsl stream` manuel ; vérifier `muselsl list`.
* **Casque non détecté** : LED clignotante (mode appairage, bouton power), `rfkill unblock bluetooth`, ou `--muse-mac AA:BB:...`.
* **Ancien casque éteint qui bloque la détection** : le programme teste chaque casque Muse connu, oublie (`remove`) ceux qui ne répondent pas, et prend le premier vivant, allume juste le nouveau casque et relance.
* **Coupures BLE / `Stream transmission broke off`** : `pip install "bitstring<4"` (cause #1), rapprocher le casque, couper l'autosuspend USB (`echo -1 | sudo tee /sys/bus/usb/devices/*/power/autosuspend`), éviter les interférences Wi-Fi 2,4 GHz.
* **Commandes erratiques** : refaire la calibration, vérifier le contact des électrodes TP9/AF7/AF8/TP10.
* **Latence** : lire `t_decode - t_brain` dans le CSV de résultats (observé ~40–90 ms en conditions réelles).

## 9. Protocole de sortie (interfaçage)

Lignes JSON `{"command": "forward|left|right|stop"}` en TCP, identique quel que soit
le casque (Muse 2 ou Muse S Athena).
