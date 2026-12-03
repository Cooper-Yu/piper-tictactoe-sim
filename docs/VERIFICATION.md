# Verification scope — 2026-12-03

## This repository

| Check | Result |
| --- | --- |
| Python parsing and Bash syntax | Passed |
| WSL, Windows and source-build Compose configuration | Passed |
| Application source checksums against the published release source | Passed, no mismatches |
| Source bundle generation | Passed |
| Simulation Dockerfile: project C++ rebuild and world generation | Passed |
| Application Dockerfile: six ROS packages rebuilt | Passed |
| Both source-built images started together | Passed |
| Fresh joint feedback and Canvas backend ready | Passed |
| Stop with the configured grace period | Passed; both exit 143, OOM=false |
| Test containers, network, data volume and temporary model cleaned | Passed |

Source-build smoke testing used Ubuntu 22.04 WSL with Docker Desktop on Windows.
It did not repeat the complete drawing/game/GUI acceptance suite or independently
test a native Linux/macOS host. The model used for this smoke test was a local
copy of the already verified checkpoint, removed after testing.

## Published image workflow

Application 0.1.2 and simulation 0.2.2 were previously tested together on
Windows Docker Desktop / WSL2 / WSLg, including model download, startup, fresh
camera and joint feedback, stop/start, down/up and configurable ports.
Those tests are separate from the source-build smoke test above.

## Build boundary

Default Dockerfiles reuse pinned public runtime/dependency images and rebuild
project code. The alternative Dockerfile.dependencies recipes are supplied as
clean reconstruction routes; their complete dependency installation was not
run in this check. A byte-identical rebuild is not promised. These checks preceded GitHub publication. No new Docker Hub release was created
by this source-layout task.

## Preserved formatting findings

git diff --cached --check reports inherited trailing whitespace in two application
setup.py files and the simulation GUI config. These release files were retained
without mass formatting; application source checksums still match the release.
This is a formatting finding, separate from the passing build/runtime checks.
