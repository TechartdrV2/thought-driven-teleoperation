# English version

# 🤖 ESP32-CAM rover: TCP/JSON commands + motors + MJPEG stream

[![ESP32-CAM](https://img.shields.io/badge/board-ESP32--CAM%20AI--Thinker-brown.svg)](https://docs.ai-thinker.com/en/esp32-cam)
[![PlatformIO](https://img.shields.io/badge/build-PlatformIO-orange.svg)](https://platformio.org/)
[![Arduino](https://img.shields.io/badge/framework-Arduino-teal.svg)](https://www.arduino.cc/)

Standalone firmware for an **ESP32-CAM (AI-Thinker)** based rover:

* **Command**: TCP server on port **8080**, receives `{"command": "forward|left|right|stop"}` and returns a JSON acknowledgment;
* **Motor control**: 2 DC motors via an H-bridge (L298N or DRV8833);
* **Safety**: automatic motor stop if no command received for
  more than one second (watchdog), never any uncontrolled drift;
* **Video**: **MJPEG/HTTP** stream on `GET /stream` (VGA), consumed by the
  VR application (main screen).

> ⚠️ This repo is **public**: never commit secrets. Wi-Fi credentials and pins are in `src/config.h`, **not versioned** (see §3).

> Navigation: [🏠 Main project](../README.md) · [🧠 Brick 1: EEG decoder](../brique1/README.md) · [🥽 Brick 2: Quest 3 VR](../brique2/README.md)

---

## 1. Architecture

```
EEG decoder ──TCP :8080──▶ WiFiServer ──▶ applyCommand() ──▶ motors (H-bridge)
                                │  ack {"ack": ..., "t": millis}   │
                                ▼  ping → pong (clock sync)      ▼ watchdog 1 s → stop
        ESP32-CAM camera ──HTTP /stream (MJPEG)──▶ VR application (brick 2)
```

### Scientific & technological choices (foundations, cf. chapter 3)

* **ESP32-CAM (AI-Thinker, OV2640 sensor)**: integrated camera + Wi-Fi, low cost/power,
  perfectly suited to an onboard rover.
* **H-bridge on GPIO 12–15**: direct control of the 2 motors (forward/backward by
  rotation direction) without an external library, simple and deterministic.
* **1 s watchdog**: if no command arrives within 1 s, the rover switches to `stop`
  (**safety stop on link loss**, cf. thesis §3.3.3).
* **TCP/JSON on port 8080** (`{"command": "forward|left|right|stop"}`): readable protocol,
  one line per command, immediate ack with `"t": millis()` for **clock sync** (§3.3.4).
* **MJPEG over HTTP `/stream`**: continuous video stream consumed as-is by the VR
  application (brick 2); video dominates the latency budget, hence a transport without re-encoding.

## 2. Project structure

```text
├── platformio.ini            # env:esp32cam, Arduino framework, esp32-camera lib
├── src/
│   ├── main.cpp              # Wi-Fi, command server, watchdog, motors, camera, MJPEG
│   ├── config.example.h      # Configuration example (SSID, pins, timeout)
│   └── config.h              # Real configuration, NOT versioned (.gitignore)
└── .gitignore                # .pio/, .vscode/, src/config.h
```

## 3. Installation by system (Fedora, Arch, other Linux, macOS, Windows)

PlatformIO installs via **pip**, identical on all OS; only USB port access rules change. Open a terminal:

### 🐧 Option A: Fedora / RHEL / CentOS (`dnf` package manager)
```bash
sudo dnf install python3-pip
pip install platformio
sudo usermod -aG dialout $USER    # then LOG OUT and back in
```

### 🐧 Option B: Arch Linux
```bash
sudo pacman -S python-pip
pip install platformio
sudo usermod -aG uucp $USER      # then log back in
```

### 🐧 Option C: Debian / Ubuntu / Linux Mint & others (`apt` package manager)
```bash
sudo apt update
sudo apt install python3-pip
pip install platformio
sudo usermod -aG dialout $USER  # then log back in
```

### 🍎 Option D: macOS
```bash
brew install python@3.12
pip install platformio           # /dev/cu.usbserial-* port, no rule required
```

### 🪟 Option E: Windows
Install Python from python.org, then in PowerShell:
```powershell
pip install platformio          # COMx port, CP210x drivers if needed
```

Then, from `brique3/`: `cp src/config.example.h src/config.h` (edit Wi-Fi/pins), then `pio run -t upload`.
### Hardware prerequisites
* ESP32-CAM AI-Thinker + USB-TTL adapter (for flashing), Li-Po power supply, H-bridge
  **L298N** or **DRV8833**, 2 DC motors.

### Wiring

| ESP32-CAM | H-bridge | Role |
| --- | --- | --- |
| GPIO 12 | IN1 left motor | direction |
| GPIO 13 | IN2 left motor | direction |
| GPIO 14 | IN1 right motor | direction |
| GPIO 15 | IN2 right motor | direction |

Camera: default AI-Thinker pins (`camera_pins.h`).

### Flash
```bash
# PlatformIO installation per your OS: see §3 above (Options A-E)
git clone https://github.com/TechartdrV2/projet1.git
cd projet1/brique3   # this brick inside the monorepo
cp src/config.example.h src/config.h   # edit: WIFI_SSID, WIFI_PASSWORD, pins
pio run -t upload                        # flash via USB-TTL
pio device monitor                       # serial console (115200 baud) → rover IP
```

## 4. Run guide

1. Power the rover, wait for Wi-Fi connection (the IP is printed on the console);
2. test a command:
   ```bash
   echo '{"command": "forward"}' | nc <ROVER_IP> 8080
   # → {"ack":"forward"}
   ```
3. test the video: open `http://<ROVER_IP>/stream` in a browser.

## 5. Protocol

| Direction | Format | Example |
| --- | --- | --- |
| Input (TCP :8080) | JSON line | `{"command": "left"}\n` |
| Input (TCP :8080) | sync ping | `{"ping": 1700000000.0}` → `{"pong": <millis>, "echo": <t>}` |
| Output (ack) | JSON line | `{"ack":"left","t":<millis>}` (t = ESP32 clock for recalibration) |
| Video | multipart MJPEG | `GET /stream` |

Commands: `forward`, `left`, `right`, `stop`. Without a command for
`WATCHDOG_TIMEOUT_MS` (1000 ms) → automatic `stop`.

## 6. Troubleshooting

* **`pio run -t upload` fails**: hold **IO0 to GND** during reset to enter flash mode; check the baud rate (921600) and the USB-TTL port.
* **No Wi-Fi**: check `src/config.h` (SSID/password); the serial console prints the IP on success.
* **Motors not spinning**: check the Li-Po power supply of the H-bridge (the ESP32's 5 V is not enough), and the pins in `config.h`.
* **Choppy video stream**: reduce `jpeg_quality`/`frame_size` in `main.cpp`, move closer to the Wi-Fi access point.
* **Lost commands**: the watchdog switches to `stop` after 1 s without a command, intentional safety behavior.

---

# Version française

# 🤖 Rover ESP32-CAM : commandes TCP/JSON + moteurs + stream MJPEG

[![ESP32-CAM](https://img.shields.io/badge/carte-ESP32--CAM%20AI--Thinker-brown.svg)](https://docs.ai-thinker.com/en/esp32-cam)
[![PlatformIO](https://img.shields.io/badge/build-PlatformIO-orange.svg)](https://platformio.org/)
[![Arduino](https://img.shields.io/badge/framework-Arduino-teal.svg)](https://www.arduino.cc/)

Firmware autonome pour rover à base d'**ESP32-CAM (AI-Thinker)** :

* **Commande** : serveur TCP port **8080**, reçoit `{"command": "forward|left|right|stop"}` et renvoie un acquittement JSON ;
* **Motorisation** : 2 moteurs DC via pont en H (L298N ou DRV8833) ;
* **Sécurité** : arrêt automatique des moteurs si aucune commande reçue depuis
  plus d'une seconde (watchdog), jamais de dérive incontrôlée ;
* **Vidéo** : flux **MJPEG/HTTP** sur `GET /stream` (VGA), consommé par l'application
  VR (écran principal).

> ⚠️ Ce dépôt est **public** : ne commitez jamais de secrets. Le Wi-Fi et les
> broches sont dans `src/config.h`, **non versionné** (voir §3).

> Navigation : [🏠 Projet principal](../README.md) · [🧠 Brique 1 : décodeur EEG](../brique1/README.md) · [🥽 Brique 2 : VR Quest 3](../brique2/README.md)

---

## 1. Architecture

```
décodeur EEG ──TCP :8080──▶ WiFiServer ──▶ applyCommand() ──▶ moteurs (pont en H)
                                │  ack {"ack": ..., "t": millis}   │
                                ▼  ping → pong (synchro horloge)  ▼ watchdog 1 s → stop
        caméra ESP32-CAM ──HTTP /stream (MJPEG)──▶ application VR (brique 2)
```

### Choix scientifiques & technologiques (fondements, cf. chapitre 3)

* **ESP32-CAM (AI-Thinker, capteur OV2640)** : caméra + Wi-Fi intégrés, faible coût/consommation,
  parfaitement adaptée à un rover embarqué.
* **Pont en H sur GPIO 12–15** : commande directe des 2 moteurs (avant/arrière par sens de
  rotation) sans bibliothèque externe, simple et déterministe.
* **Watchdog 1 s** : si aucune commande n'arrive en 1 s, le rover passe en `stop`
  (**arrêt de sécurité sur perte de lien**, cf. §3.3.3 de la thèse).
* **TCP/JSON sur le port 8080** (`{"command": "forward|left|right|stop"}`) : protocole lisible,
  une ligne par commande, ack immédiat avec `"t": millis()` pour la **synchro d'horloge** (§3.3.4).
* **MJPEG sur HTTP `/stream`** : flux vidéo continu consommé tel quel par l'application VR
  (brique 2), la vidéo domine le budget de latence, d'où un transport sans réencodage.

## 2. Structure du projet

```text
├── platformio.ini            # env:esp32cam, framework Arduino, lib esp32-camera
├── src/
│   ├── main.cpp              # Wi-Fi, serveur de commandes, watchdog, moteurs, caméra, MJPEG
│   ├── config.example.h      # Exemple de configuration (SSID, broches, timeout)
│   └── config.h              # Configuration réelle, NON versionnée (.gitignore)
└── .gitignore                # .pio/, .vscode/, src/config.h
```

## 3. Installation selon votre système (Fedora, Arch, autres Linux, macOS, Windows)

PlatformIO s'installe en **pip**, identique sur tous les OS ; seules les règles d'accès au port USB changent. Ouvrez un terminal :

### 🐧 Option A : Fedora / RHEL / CentOS (gestionnaire `dnf`)
```bash
sudo dnf install python3-pip
pip install platformio
sudo usermod -aG dialout $USER    # puis RECONNEXION de la session
```

### 🐧 Option B : Arch Linux
```bash
sudo pacman -S python-pip
pip install platformio
sudo usermod -aG uucp $USER      # puis reconnexion
```

### 🐧 Option C : Debian / Ubuntu / Linux Mint & autres (gestionnaire `apt`)
```bash
sudo apt update
sudo apt install python3-pip
pip install platformio
sudo usermod -aG dialout $USER  # puis reconnexion
```

### 🍎 Option D : macOS
```bash
brew install python@3.12
pip install platformio           # port /dev/cu.usbserial-*, aucune règle requise
```

### 🪟 Option E : Windows
Installez Python depuis python.org, puis dans PowerShell :
```powershell
pip install platformio          # port COMx, pilotes CP210x si nécessaire
```

Puis, depuis `brique3/` : `cp src/config.example.h src/config.h` (éditer Wi-Fi/broches), puis `pio run -t upload`.
### Prérequis matériel
* ESP32-CAM AI-Thinker + adaptateur USB-TTL (flash), alimentation Li-Po, pont en H
  **L298N** ou **DRV8833**, 2 moteurs DC.

### Câblage

| ESP32-CAM | Pont en H | Rôle |
| --- | --- | --- |
| GPIO 12 | IN1 moteur gauche | direction |
| GPIO 13 | IN2 moteur gauche | direction |
| GPIO 14 | IN1 moteur droit | direction |
| GPIO 15 | IN2 moteur droit | direction |

Caméra : broches AI-Thinker par défaut (`camera_pins.h`).

### Flash
```bash
# installation de PlatformIO selon votre OS : voir §3 ci-dessus (Options A-E)
git clone https://github.com/TechartdrV2/projet1.git
cd projet1/brique3   # cette brique dans le monorepo
cp src/config.example.h src/config.h   # éditer : WIFI_SSID, WIFI_PASSWORD, broches
pio run -t upload                        # flash via USB-TTL
pio device monitor                       # console série (115200 bauds) → IP du rover
```

## 4. Guide d'exécution

1. Alimenter le rover, attendre la connexion Wi-Fi (l'IP s'affiche sur la console) ;
2. tester la commande :
   ```bash
   echo '{"command": "forward"}' | nc <IP_DU_ROVER> 8080
   # → {"ack":"forward"}
   ```
3. tester la vidéo : ouvrir `http://<IP_DU_ROVER>/stream` dans un navigateur.

## 5. Protocole

| Sens | Format | Exemple |
| --- | --- | --- |
| Entrée (TCP :8080) | ligne JSON | `{"command": "left"}\n` |
| Entrée (TCP :8080) | ping synchro | `{"ping": 1700000000.0}` → `{"pong": <millis>, "echo": <t>}` |
| Sortie (ack) | ligne JSON | `{"ack":"left","t":<millis>}` (t = horloge ESP32 pour le recalage) |
| Vidéo | MJPEG multipart | `GET /stream` |

Commandes : `forward`, `left`, `right`, `stop`. Sans commande depuis
`WATCHDOG_TIMEOUT_MS` (1000 ms) → `stop` automatique.

## 6. Dépannage

* **`pio run -t upload` échoue** : maintenir **IO0 à GND** pendant le reset pour entrer en mode flash ; vérifier le baud (921600) et le port USB-TTL.
* **Pas de Wi-Fi** : vérifier `src/config.h` (SSID/mot de passe), la console série affiche l'IP en cas de succès.
* **Moteurs ne tournent pas** : vérifier l'alimentation Li-Po du pont en H (le 5 V de l'ESP32 ne suffit pas), et les broches dans `config.h`.
* **Flux vidéo saccadé** : réduire `jpeg_quality`/`frame_size` dans `main.cpp`, rapprocher le point d'accès Wi-Fi.
* **Commandes perdues** : le watchdog passe en `stop` après 1 s sans commande, comportement de sécurité volontaire.
