# English version

# 🥽 Meta Quest 3 VR application: video stream + SSVEP targets

[![Unity](https://img.shields.io/badge/Unity-6000.7.0f1-black.svg)](https://unity.com/)
[![OpenXR](https://img.shields.io/badge/XR-OpenXR-purple.svg)](https://www.khronos.org/openxr/)
[![Meta Quest 3](https://img.shields.io/badge/headset-Meta%20Quest%203-blue.svg)](https://www.meta.com/quest-3/)

Standalone Unity application for **Meta Quest 3** displaying in a VR scene
(world-space):

* the **MJPEG/HTTP video stream** from a remote camera (main screen);
* **4 flashing SSVEP panels** at 8 / 10 / 12 / 15 Hz, labeled
  `forward` / `left` / `right` / `stop`: fixating on a panel produces the
  SSVEP response decoded on the EEG acquisition side;
* a **textual feedback of the last command** received over TCP/JSON (port 8081).

![In-game VR interface: camera screen + 4 SSVEP panels + HUD](docs/interface-vr.png)

> Navigation: [🏠 Main project](../README.md) · [🧠 Brick 1: EEG decoder](../brique1/README.md) · [🤖 Brick 3: ESP32 rover](../brique3/README.md)

---

## 1. Correspondence with the project (chapter 3)

| Requirement | Implementation |
| --- | --- |
| ESP32-CAM stream in the headset, floating **or curved** screen (§3.3.2) | `MjpegStreamPlayer` + `CurvedScreen` (60° cylinder, 1.2 m to 2 m), `SsvepConfig.CurvedScreen` to switch flat/curved |
| 4 SSVEP targets in the Unity scene, distinct frequencies without harmonics (§3.2.2) | 8/10/12/15 Hz → FORWARD/LEFT/RIGHT/STOP (`SsvepStimulus`, black/white flashing synchronized by cycle parity on the 90 Hz refresh, frames colored per command, ~15° separation anti-crosstalk, FR labels) |
| Visual sobriety, limit visual load and the risk of cybersickness (§3.3.2) | plain dark background, discreet title + instruction, static colored frames, translucent dark HUD bar |
| Video stream loss handling (§3.3.3) | "CAMERA STREAM LOST" banner + automatic stream reconnection |
| Command feedback + clock sync (§3.3.4) | `CommandFeedback`: TCP :8081 (`{"command": ...}`) + `pong` reply to `ping` (offset measured by the orchestrator) |
| Video transport dominant in the latency budget (§3.3.4) | MJPEG reading on a dedicated thread, one texture per frame, no heavy processing on the render side |

### Scientific & technological choices (foundations, cf. chapter 3)

* **OpenXR**: open standard, native Quest 3 support by Meta: no proprietary SDK.
* **URP** (Universal Render Pipeline): under Unity 6 the built-in pipeline is deprecated; URP leverages
  Vulkan (Quest 3) at minimal cost. The video stream goes through an **URP Unlit**
  material (simple texture copy, no lighting computed).
* **Black/white flashing** of the targets: maximal contrast → maximal SSVEP SNR on the EEG side.
  The colored frame around each panel is **static** (visual cue without degrading the signal).
* **Flash cadence** by cycle parity (`floor(t×f) % 2`): locked to the headset
  frames (90 Hz), without temporal jitter.
* **~15° angular separation between panels** (at 2 m): avoids *crosstalk*: looking at one
  panel must not stimulate the neighboring retina with another panel (§3.2.2).
* **World-space canvas at 2 m** with `dynamicPixelsPerUnit = 8`: the UI occupies ~48° of the
  field of view and is rendered at very high density for the Quest 3's 2064×2208 panels (sharp text).
* **MJPEG video over HTTP**: imposed by the ESP32-CAM camera (brick 3); reading on a dedicated
  thread, one texture per frame, auto reconnection + stream-loss banner (§3.3.3).
* **TCP/JSON :8081 commands + ping/pong**: command feedback for the HUD and bidirectional
  clock sync (Cristian offset, §3.3.4).

## 2. Scene architecture

```
Quest 3 headset ──OpenXR──▶ Main.unity ──VrRigBuilder──▶ camera + light + VR canvas
                                                              │
              ┌───────────────────────────┼───────────────────────────┐
              ▼                       ▼                           ▼
    MjpegStreamPlayer         4 × SsvepStimulus              CommandFeedback
    (RawImage, thread         (flashing 8/10/12/15 Hz,       (listening TCP :8081,
     MJPEG over HTTP)         cycle parity, stable at      JSON {"command": ...},
                              90 Hz refresh)                 ping/pong clock reply)
```

* `SsvepStimulus` toggles the panel color by **cycle parity**
  (`floor(t × f) % 2`): the flashing stays locked to the headset frames, even
  at 90 Hz (8 Hz = 11.25 frames/cycle → 5/6 frame alternation, without jitter).
* `MjpegStreamPlayer` reads the stream in the background (thread), extracts the
  JPEG frames (FFD8…FFD9 markers) and applies them to a `RawImage`.
* The `Main.unity` scene contains the static content (generated via the menu
  **Brique2 → Generer le contenu de Main.unity**, or automatically on first
  launch by `Assets/Editor/Brique2AutoSetup.cs`): `RigFactory` builds the XR rig
  (XR Origin + camera + `TrackedPoseDriver`), the curved video screen, the 4 SSVEP
  panels and the HUD. `VrRigBuilder` (Bootstrap GameObject) is only a safety net:
  it rebuilds the rig only if the scene is empty.

## 3. Project structure

```text
├── Assets/
│   ├── Scenes/Main.unity        # Minimal scene (Bootstrap GameObject)
│   └── Scripts/
│       ├── SsvepConfig.cs       # Constants: target frequencies, stream URL, port
│       ├── MjpegStreamPlayer.cs # MJPEG/HTTP reading + JPEG decoding → RawImage
│       ├── SsvepStimulus.cs     # SSVEP flashing at a given frequency
│       ├── CommandFeedback.cs   # Display of received command (TCP/JSON :8081)
│       └── VrRigBuilder.cs      # VR scene construction at startup
├── ProjectSettings/ProjectVersion.txt
└── .gitignore                   # ignore Library/, Temp/, *.csproj...
```

## 4. Prerequisites: Unity development environment (to modify the project)

| Tool | Version | Installation (all OS, see multi-OS note above) |
| --- | --- | --- |
| **Unity Hub** | latest | `https://unity.com/download` (AppImage) → `chmod +x UnityHub.AppImage && ./UnityHub.AppImage` |
| **Unity Editor** | **6000.7.0f1 (Unity 6.7 LTS)** | Unity Hub → Installs → Add → 6000.7.0f1, with the **Android Build Support** (IL2CPP) and **OpenXR** modules |
| **Android SDK/NDK + JDK** | via Unity Hub | Unity Hub installs OpenJDK automatically; SDK/NDK via *Edit → Preferences → External Tools* (see multi-OS note) |
| **Meta Quest 3** | - | developer mode (Meta Quest app → settings), USB-C cable or Air Link; `adb` for `adb devices` / `adb install` (see multi-OS note) |
| **Git** | - | see multi-OS note |
| **Code editor** | VS Code or Rider | VS Code + C# extension (opening the project and building remain in Unity Editor) |

Quick check:
```bash
unity-editor --version 2>/dev/null || ls ~/Unity/Hub/Editor/
adb devices              # the Quest 3 must appear
```

> 🌍 **Multi-OS**: Unity Hub + editor 6000.7.0f1 install the same way on **Fedora / Arch / other Linux / macOS / Windows**
> (Unity Hub downloadable from unity.com, or `sudo dnf install unityhub` / `yay -S unityhub` on Linux).
> The auto-configuration (`Brique2AutoSetup`) and the **Brique2 →** menu work identically everywhere.

## 5. Runtime prerequisites (to run the app)

* **Unity Hub + Unity Editor 6000.7.0f1 (Unity 6.7 LTS)** with the **Android Build
  Support** and **OpenXR** modules;
* **Meta Quest 3** headset in developer mode, paired over USB (`adb devices`);
* VS Code can edit the C# scripts (C# extension), but opening the project
  and building are done in Unity Editor.

## 6. Installation & configuration

### 6.1 OpenXR plugin compatible with Unity 6.7 (6000.7.0f1)

⚡ **Automatic**: on first launch after a clone, `Assets/Editor/Brique2AutoSetup.cs` does everything by itself (URP asset + Graphics/Quality assignment, Input System, OpenXR Android loader, generated + saved `Main.unity` content), see the `[Brique2AutoSetup]` logs in the Console. Manually, the detailed procedure below:

The OpenXR plugin is taken from the **Unity Registry** (Package Manager), not from an external asset:

1. Unity Editor 6000.7.0f1 → **Window → Package Manager** → top left, choose **Unity Registry**;
2. search **"OpenXR Plugin"** → install the latest **1.x** version (the repo's `Packages/manifest.json` already pins `com.unity.xr.openxr` **1.19.0**, compatible with Unity 6.7);
3. close/reopen the project if asked (editor restart after XR plugin install);
4. **Project Settings → XR Plug-in Management → OpenXR**:
   - **Android** tab: check **OpenXR**, and in *Interaction Profiles* check **Meta Quest Touch Controller** (and/or Touch Pro);
   - **PC** tab: OpenXR for Play Mode testing (Link/Air Link).
5. **Enable URP (non-deprecated pipeline under Unity 6)**:
   - in the **Project** window: right-click in `Assets/` → **Create → Rendering → URP Asset (with Universal Renderer)**; name it `URP_Quest`;
   - **Edit → Project Settings → Graphics**: **Scriptable Render Pipeline Settings** field → drag the `URP_Quest` asset;
   - **Edit → Project Settings → Quality**: **Render Pipeline** field → drag `URP_Quest`;
   - restart the editor if asked. The "Built-in Render Pipeline deprecated" warning disappears.
6. **Project Settings → Player → Other Settings → Active Input Handling**: choose **Input System Package (New)** only (removes the deprecation warning of the old Input Manager; `TrackedPoseDriver` reads poses via the XR subsystems, it does not use the old Input Manager).

Check: `Packages/manifest.json` must contain `"com.unity.xr.openxr": "1.14.1"` (or newer 1.x) and `"com.unity.xr.management": "4.5.1"`.



```bash
git clone https://github.com/TechartdrV2/projet1.git
cd projet1/brique2   # this brick inside the monorepo
```
1. Unity Hub → **Add** → select the repo folder (6000.7.0f1, LTS).
   > **Automatic**: on first launch, the script `Assets/Editor/Brique2AutoSetup.cs` configures everything by itself (URP asset + Graphics/Quality assignment, Input System, OpenXR Android loader, generated and saved `Main.unity` content). See the `[Brique2AutoSetup]` logs in the Console. Manual fallback: menu **Brique2 → Generer le contenu de Main.unity**.
2. In the editor, menu **Brique2 → Generer le contenu de Main.unity**: statically builds in the scene all the brick 2 content (XR rig + camera, curved video screen, 4 SSVEP panels 8/10/12/15 Hz, HUD) visible in the hierarchy, then **save the scene (Ctrl+S)**.
2. *Player Settings*: platform **Android**, architecture **ARM64**, XR:
   **OpenXR** with Meta Quest profile.
3. Edit `Assets/Scripts/SsvepConfig.cs`: `StreamUrl` = camera MJPEG URL
   (e.g. `http://192.168.4.2/stream`).

## 7. Run guide

1. Open `Assets/Scenes/Main.unity`.
2. **Play** in the editor (Link/Air Link) or build the APK:
   `File > Build Settings > Build` → `adb install -r build.apk`.
3. In the headset: video screen of the remote camera + 4 flashing panels
   below + "Command: …" line fed by TCP :8081.

## 8. Input protocol (commands)

The "Command" panel listens on **TCP port 8081** and expects JSON lines:

```json
{"command": "forward"}
```

The app also replies to clock sync pings: `{"ping": <t>}` → `{"pong": <Time.time>}`.

## 9. Troubleshooting

* **Black video screen**: check `StreamUrl` (camera on, same Wi-Fi network),
  and that the stream is really MJPEG (`GET /stream` returns `multipart/x-mixed-replace`).
* **Panels "beating" strangely**: non-integer frequency relative to the
  refresh → the cycle-parity locking is intentional, it is normal.
* **Empty command feedback**: check that the sender sends to port 8081 in the
  format `{"command": "..."}\n`.
* **Cybersickness**: reduce the video screen size in `VrRigBuilder`
  (`videoRect.sizeDelta`) and keep the panels discreet.

---

# Version française

# 🥽 Application VR Meta Quest 3 : flux vidéo + cibles SSVEP

[![Unity](https://img.shields.io/badge/Unity-6000.7.0f1-black.svg)](https://unity.com/)
[![OpenXR](https://img.shields.io/badge/XR-OpenXR-purple.svg)](https://www.khronos.org/openxr/)
[![Meta Quest 3](https://img.shields.io/badge/casque-Meta%20Quest%203-blue.svg)](https://www.meta.com/quest-3/)

Application Unity autonome pour **Meta Quest 3** affichant dans une scène VR
(world-space) :

* le **flux vidéo MJPEG/HTTP** d'une caméra distante (écran principal) ;
* **4 panneaux clignotants SSVEP** à 8 / 10 / 12 / 15 Hz, étiquetés
  `forward` / `left` / `right` / `stop` : la fixation d'un panneau produit la
  réponse SSVEP décodée côté acquisition EEG ;
* un **retour textuel de la dernière commande** reçue en TCP/JSON (port 8081).

![Interface VR en jeu : écran caméra + 4 panneaux SSVEP + HUD](docs/interface-vr.png)

> Navigation : [🏠 Projet principal](../README.md) · [🧠 Brique 1 : décodeur EEG](../brique1/README.md) · [🤖 Brique 3 : rover ESP32](../brique3/README.md)

---

## 1. Correspondance avec le projet (chapitre 3)

| Exigence | Implémentation |
| --- | --- |
| Flux ESP32-CAM dans le casque, écran flottant **ou incurvé** (§3.3.2) | `MjpegStreamPlayer` + `CurvedScreen` (cylindre 60°, 1,2 m à 2 m), `SsvepConfig.CurvedScreen` pour bascule plat/incurvé |
| 4 cibles SSVEP dans la scène Unity, fréquences distinctes sans harmoniques (§3.2.2) | 8/10/12/15 Hz → AVANT/GAUCHE/DROITE/STOP (`SsvepStimulus`, clignotement N/B calé par parité de cycle sur le refresh 90 Hz, cadres colorés par commande, ~15° de séparation anti-crosstalk, labels FR) |
| Sobriété visuelle, limiter la charge visuelle et le risque de cybercinétose (§3.3.2) | fond sombre uni, titre + consigne discrètes, cadres colorés statiques, HUD en barre sombre translucide |
| Gestion de la perte de flux vidéo (§3.3.3) | bannière « PERTE DU FLUX CAMÉRA » + reconnexion auto du stream |
| Retour de commande + synchro d'horloge (§3.3.4) | `CommandFeedback` : TCP :8081 (`{"command": ...}`) + réponse `pong` aux `ping` (offset mesuré par l'orchestrateur) |
| Transport vidéo dominant dans le budget de latence (§3.3.4) | lecture MJPEG en thread, une texture par frame, aucun traitement lourd côté rendu |

### Choix scientifiques & technologiques (fondements, cf. chapitre 3)

* **OpenXR** : standard ouvert, support natif du Quest 3 par Meta : pas de SDK propriétaire.
* **URP** (Universal Render Pipeline) : sous Unity 6 le built-in est déprécié ; URP tire parti
  de Vulkan (Quest 3) avec un coût minimal. Le flux vidéo passe par un matériau **URP Unlit**
  (simple copie de texture, aucun éclairage calculé).
* **Clignotement noir/blanc** des cibles : contraste maximal → SNR SSVEP maximal côté EEG.
  Le cadre coloré autour de chaque panneau est **statique** (repère visuel sans dégrader le signal).
* **Cadencement du clignotement** par parité de cycle (`floor(t×f) % 2`) : verrouillé sur les
  frames du casque (90 Hz), sans gigue temporelle.
* **Séparation angulaire ~15° entre panneaux** (à 2 m) : évite le *crosstalk* : le regard sur un
  panneau ne doit pas stimuler la rétine voisine d'un autre panneau (§3.2.2).
* **Canvas world-space à 2 m** avec `dynamicPixelsPerUnit = 8` : l'UI occupe ~48° du champ de
  vision et est rendue à très haute densité pour les dalles 2064×2208 du Quest 3 (texte net).
* **Vidéo MJPEG over HTTP** : imposé par la caméra ESP32-CAM (brique 3) ; lecture sur thread
  dédié, une texture par frame, reconnexion auto + bannière de perte de flux (§3.3.3).
* **Commandes TCP/JSON :8081 + ping/pong** : retour de commande pour le HUD et synchro
  d'horloge bidirectionnelle (offset de Cristian, §3.3.4).

## 2. Architecture de la scène

```
Casque Quest 3 ──OpenXR──▶ Main.unity ──VrRigBuilder──▶ caméra + lumière + canvas VR
                                                              │
              ┌───────────────────────────┼───────────────────────────┐
              ▼                       ▼                           ▼
    MjpegStreamPlayer         4 × SsvepStimulus              CommandFeedback
    (RawImage, thread         (clignotement 8/10/12/15 Hz,   (écoute TCP :8081,
     MJPEG over HTTP)         parité de cycle, stable au     JSON {"command": ...},
                              refresh 90 Hz)                 réponse ping/pong horloge)
```

* `SsvepStimulus` bascule la couleur du panneau par **parité de cycle**
  (`floor(t × f) % 2`) : le clignotement reste calé sur les frames du casque, même
  à 90 Hz (8 Hz = 11,25 frames/cycle → alternance 5/6 frames, sans gigue).
* `MjpegStreamPlayer` lit le flux en arrière-plan (thread), extrait les frames
  JPEG (marqueurs FFD8…FFD9) et les applique à un `RawImage`.
* La scène `Main.unity` contient le contenu statique (généré via le menu
  **Brique2 → Generer le contenu de Main.unity**, ou automatiquement au premier
  lancement par `Assets/Editor/Brique2AutoSetup.cs`) : `RigFactory` construit le rig XR
  (XR Origin + caméra + `TrackedPoseDriver`), l'écran vidéo courbé, les 4 panneaux SSVEP
  et le HUD. `VrRigBuilder` (GameObject `Bootstrap`) n'est qu'un filet de sécurité :
  il ne reconstruit le rig que si la scène est vide.

## 3. Structure du projet

```text
├── Assets/
│   ├── Scenes/Main.unity        # Scène minimale (GameObject Bootstrap)
│   └── Scripts/
│       ├── SsvepConfig.cs       # Constantes : fréquences cibles, URL flux, port
│       ├── MjpegStreamPlayer.cs # Lecture MJPEG/HTTP + décodage JPEG → RawImage
│       ├── SsvepStimulus.cs     # Clignotement SSVEP à fréquence donnée
│       ├── CommandFeedback.cs   # Affichage commande reçue (TCP/JSON :8081)
│       └── VrRigBuilder.cs      # Construction de la scène VR au démarrage
├── ProjectSettings/ProjectVersion.txt
└── .gitignore                   # ignorer Library/, Temp/, *.csproj...
```

## 4. Prérequis : Environnement de développement Unity (pour modifier le projet)

| Outil | Version | Installation (tous OS, voir note multi-OS ci-dessus) |
| --- | --- | --- |
| **Unity Hub** | dernier | `https://unity.com/download` (AppImage) → `chmod +x UnityHub.AppImage && ./UnityHub.AppImage` |
| **Unity Editor** | **6000.7.0f1 (Unity 6.7 LTS)** | Unity Hub → Installs → Add → 6000.7.0f1, avec les modules **Android Build Support** (IL2CPP) et **OpenXR** |
| **Android SDK/NDK + JDK** | via Unity Hub | Unity Hub installe automatiquement OpenJDK ; SDK/NDK via *Edit → Preferences → External Tools* (voir note multi-OS) |
| **Meta Quest 3** | - | mode développeur (app Meta Quest → paramètres), câble USB-C ou Air Link ; `adb` pour `adb devices` / `adb install` (voir note multi-OS) |
| **Git** | - | voir note multi-OS |
| **Éditeur de code** | VS Code ou Rider | VS Code + extension C# (l'ouverture du projet et le build restent dans Unity Editor) |

Vérification rapide :
```bash
unity-editor --version 2>/dev/null || ls ~/Unity/Hub/Editor/
adb devices              # le Quest 3 doit apparaître
```

> 🌍 **Multi-OS** : Unity Hub + éditeur 6000.7.0f1 s'installent de la même façon sur **Fedora / Arch / autres Linux / macOS / Windows**
> (Unity Hub téléchargeable sur unity.com, ou `sudo dnf install unityhub` / `yay -S unityhub` sur Linux).
> L'auto-configuration (`Brique2AutoSetup`) et le menu **Brique2 →** fonctionnent identiquement partout.

## 5. Prérequis runtime (pour faire tourner l'app)

* **Unity Hub + Unity Editor 6000.7.0f1 (Unity 6.7 LTS)** avec les modules **Android Build
  Support** et **OpenXR** ;
* casque **Meta Quest 3** en mode développeur, appairé en USB (`adb devices`) ;
* VS Code peut éditer les scripts C# (extension C#), mais l'ouverture du projet
  et le build se font dans Unity Editor.

## 6. Installation & configuration

### 6.1 Plugin OpenXR compatible Unity 6.7 (6000.7.0f1)

⚡ **Automatique** : au premier lancement après un clone, `Assets/Editor/Brique2AutoSetup.cs` fait tout tout seul (asset URP + assignation Graphics/Quality, Input System, loader OpenXR Android, contenu de `Main.unity` généré + sauvegardé), voir les logs `[Brique2AutoSetup]` dans la Console. En manuel, la procédure détaillée ci-dessous :

Le plugin OpenXR se prend dans le **Unity Registry** (Package Manager), pas en asset externe :

1. Unity Editor 6000.7.0f1 → **Window → Package Manager** → en haut à gauche, choisir **Unity Registry** ;
2. chercher **« OpenXR Plugin »** → installer la dernière version **1.x** (le `Packages/manifest.json` du dépôt épingle déjà `com.unity.xr.openxr` **1.19.0**, compatible Unity 6.7) ;
3. fermer/réouvrir le projet si demandé (restart de l'éditeur après install du plugin XR) ;
4. **Project Settings → XR Plug-in Management → OpenXR** :
   - onglet **Android** : cocher **OpenXR**, et dans *Interaction Profiles* cocher **Meta Quest Touch Controller** (et/ou Touch Pro) ;
   - onglet **PC** : OpenXR pour le test en Play Mode (Link/Air Link).
5. **Activer URP (pipeline non déprécié sous Unity 6)** :
   - dans la fenêtre **Project** : clic droit dans `Assets/` → **Create → Rendering → URP Asset (with Universal Renderer)** ; nommer `URP_Quest` ;
   - **Edit → Project Settings → Graphics** : champ **Scriptable Render Pipeline Settings** → glisser l'asset `URP_Quest` ;
   - **Edit → Project Settings → Quality** : champ **Render Pipeline** → glisser `URP_Quest` ;
   - redémarrer l'éditeur si demandé. Le warning « Built-in Render Pipeline obsolète » disparaît.
6. **Project Settings → Player → Other Settings → Active Input Handling** : choisir **Input System Package (New)** uniquement (supprime l'avertissement de dépréciation de l'ancien Input Manager ; `TrackedPoseDriver` lit les poses via les sous-systèmes XR, il n'utilise pas l'ancien Input Manager).

Vérification : `Packages/manifest.json` doit contenir `"com.unity.xr.openxr": "1.14.1"` (ou plus récent 1.x) et `"com.unity.xr.management": "4.5.1"`.



```bash
git clone https://github.com/TechartdrV2/projet1.git
cd projet1/brique2   # cette brique dans le monorepo
```
1. Unity Hub → **Add** → sélectionner le dossier du dépôt (6000.7.0f1, LTS).
   > **Automatique** : au premier lancement, le script `Assets/Editor/Brique2AutoSetup.cs` configure tout tout seul (asset URP + assignation Graphics/Quality, Input System, loader OpenXR Android, contenu de `Main.unity` généré et sauvegardé). Voir les logs `[Brique2AutoSetup]` dans la Console. En secours manuel : menu **Brique2 → Generer le contenu de Main.unity**.
2. Dans l'éditeur, menu **Brique2 → Generer le contenu de Main.unity** : construit statiquement dans la scène tout le contenu de la brique 2 (rig XR + caméra, écran vidéo courbé, 4 panneaux SSVEP 8/10/12/15 Hz, HUD) visible dans la hiérarchie, puis **sauvegarder la scène (Ctrl+S)**.
2. *Player Settings* : plateforme **Android**, architecture **ARM64**, XR :
   **OpenXR** avec profil Meta Quest.
3. Éditer `Assets/Scripts/SsvepConfig.cs` : `StreamUrl` = URL MJPEG de la caméra
   (ex. `http://192.168.4.2/stream`).

## 7. Guide d'exécution

1. Ouvrir `Assets/Scenes/Main.unity`.
2. **Play** dans l'éditeur (Link/Air Link) ou build APK :
   `File > Build Settings > Build` → `adb install -r build.apk`.
3. Dans le casque : écran vidéo de la caméra distante + 4 panneaux clignotants en
   dessous + ligne « Commande: … » alimentée par le TCP :8081.

## 8. Protocole d'entrée (commandes)

Le panneau « Commande » écoute le port **TCP 8081** et attend des lignes JSON :

```json
{"command": "forward"}
```

L'app répond aussi aux pings de synchronisation d'horloge : `{"ping": <t>}` → `{"pong": <Time.time>}`.

## 9. Dépannage

* **Écran vidéo noir** : vérifier `StreamUrl` (caméra allumée, même réseau Wi-Fi),
  et que le flux est bien MJPEG (`GET /stream` renvoie `multipart/x-mixed-replace`).
* **Panneaux qui « battent » bizarrement** : fréquence non entière par rapport au
  refresh → le calage par parité de cycle est volontaire, c'est normal.
* **Retour de commande vide** : vérifier que l'émetteur envoie sur le port 8081 au
  format `{"command": "..."}\n`.
* **Cybercinétose** : réduire la taille de l'écran vidéo dans `VrRigBuilder`
  (`videoRect.sizeDelta`) et garder les panneaux discrets.
