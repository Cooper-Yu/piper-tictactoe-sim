# Piper TicTacToe Simulation

A browser application for drawing, calibration and tic-tac-toe in the Piper Gazebo simulation.

- Canvas: freehand strokes and drawing assets.
- Calibration: camera region, draw height and board corners.
- Arena: Tic-Tac-Toe and Four-in-a-Row, with Click and Freehand input.
- X/O detection using the separately downloaded YOLO model.

This release is simulation-only.

## Demonstrations

Videos shown at 8× playback.

### Tic-tac-toe with live detection

The simulated robot draws the grid and plays a game, with live X/O detections in the camera view.

https://github.com/user-attachments/assets/2c56c195-379e-4510-b2d8-7e52bc9b3645

### Freehand drawing

A heart drawn in Canvas and traced on the simulated tablet.

https://github.com/user-attachments/assets/84678f48-59c4-4111-a341-774c038ea0d1

## Requirements

- `linux/amd64` image.
- Windows with Docker Desktop in Linux-container mode and WSLg display support.
- For Ubuntu WSL commands, enable Docker Desktop integration for Ubuntu 22.04.
- The supplied Compose setup allocates 8 CPU / 8 GB to simulation and 3 CPU / 4 GB to application. Ensure Docker Desktop has sufficient resources for both.
- **Model download:** Windows PowerShell uses Python and the Hugging Face CLI. Ubuntu WSL uses Python 3 and Windows PowerShell interop.

## Quick start

Download the repository, then run the following commands from its root directory:

```bash
git clone https://github.com/Cooper-Yu/piper-tictactoe-sim.git
cd piper-tictactoe-sim
```

Git is required for this download method. You can also download and extract the
repository ZIP from GitHub.

### 1. Download the model

**Windows PowerShell:**

```powershell
python -m pip install --upgrade huggingface_hub
```

```powershell
hf download Cooper1112/yolo26n-xo-detection xo_newest.pt --local-dir models
```

**Ubuntu WSL:**

```bash
python3 download_model_wsl.py
```

The WSL helper uses the Windows network connection through PowerShell, avoiding WSL direct-network failures. Windows interop must be enabled. It verifies the checkpoint checksum and preserves any existing different model file.

The model is saved in `models/xo_newest.pt` and mounted read-only. Weights are not included in this image. A verified existing model does not need to be downloaded again.

### 2. Start both services

Compose automatically downloads both published images if they are missing locally.

The Compose files select application `build-13-1753858018f7` and simulation `0.2.2-cpu-ogre1`.

**Windows PowerShell:**

```powershell
docker compose -f compose.windows.yaml up -d --no-build
```

**Ubuntu WSL:**

```bash
docker compose -f compose.yaml up -d --no-build
```

**Open using the default ports:**

- Calibration: http://localhost:20880
- Canvas: http://localhost:20881
- Arena: http://localhost:20881/game

If you configured custom ports in `.env`, replace the ports in these URLs accordingly.

For Freehand recognition and detection previews, first start a game to draw its grid, then select the four game-grid corners in the Calibration RGB view. Click input can be used before RGB calibration.

The simulation server and camera start in the background. These commands do not open the Gazebo GUI.

### Port conflicts (optional)

If startup reports that a port is already allocated or unavailable, choose two unused ports. Create a file named `.env` beside the Compose files, for example:

```dotenv
PIPER_CALIBRATION_PORT=21880
PIPER_CANVAS_PORT=21881
```

Run the same Compose startup command again. Open Calibration at `http://localhost:21880`, Canvas at `http://localhost:21881`, and Arena at `http://localhost:21881/game`. All three navigation tabs follow these settings automatically. Internal container ports remain unchanged.

Use two different integer ports between 1 and 65535. Changing the settings recreates the services; application records remain in the named volume and the simulation scene starts fresh. If a selected port is also unavailable, choose another pair.

### 3. Logs and session control

Use the same Compose file selected above. For Ubuntu WSL:

**View logs**

```bash
docker compose -f compose.yaml logs --tail 50
```

**Stop services and keep the containers**

Compose allows up to 20 seconds for service shutdown.

```bash
docker compose -f compose.yaml stop
```

**Start the existing stopped containers**

```bash
docker compose -f compose.yaml start
```

**Stop services and remove the containers and Compose network**

```bash
docker compose -f compose.yaml down
```

After `down`, use the `up -d --no-build` command above to recreate and start the services.

For PowerShell, replace `compose.yaml` with `compose.windows.yaml`. These commands keep the images and named data volume, including application records and calibration. Restarting the simulation starts a fresh scene; `start` does not resume an interrupted drawing or game.

## Update an existing installation

From the same project directory, update the deployment files:

```bash
git pull --ff-only
```

If you downloaded a ZIP, replace `compose.yaml` and `compose.windows.yaml` in your
existing project directory with the current repository versions instead.

**Windows PowerShell:**

```powershell
docker compose -f compose.windows.yaml pull application
docker compose -f compose.windows.yaml up -d --no-build
```

**Ubuntu WSL:**

```bash
docker compose -f compose.yaml pull application
docker compose -f compose.yaml up -d --no-build
```

The named data volume retains calibration and application records. Starting the
simulation again begins a fresh scene.

## Repository structure

| Path | Contents |
| --- | --- |
| simulation/ | Scene generation, drawing plugin, controller, camera and simulation Docker recipes |
| application/ | Browser interface, calibration, games, perception and application Docker recipes |
| compose.yaml / compose.windows.yaml | Start the two published images together |
| compose.source.yaml | Optional override for locally built images |
| download_model_wsl.py | Checksum-verified model download through Windows networking |
| docs/ | Source provenance, build and verification notes |

## Build from source

In Ubuntu WSL, from the repository root:

```bash
python3 tools/package_source.py
docker compose -f compose.yaml -f compose.source.yaml build
```

After downloading the model:

```bash
docker compose -f compose.yaml -f compose.source.yaml up -d --no-build
```

For PowerShell, use `python` and replace `compose.yaml` with `compose.windows.yaml`.
Use the same pair of Compose files for stop/start/down commands.
These builds compile the project against pinned public runtime images. They do
not reinstall all system dependencies. See [verification scope](docs/VERIFICATION.md).

## Related releases

- [Simulation image](https://hub.docker.com/r/cooper992/piper-tictactoe-simulation)
- [Application image](https://hub.docker.com/r/cooper992/piper-tictactoe-application)
- [YOLO model](https://huggingface.co/Cooper1112/yolo26n-xo-detection)
- [X/O dataset](https://huggingface.co/datasets/Cooper1112/xo-detection)

## License

Simulation software: PolyForm Noncommercial 1.0.0. Application software: AGPL-3.0-only.
Third-party notices remain applicable. See [license scopes](LICENSE.md).
