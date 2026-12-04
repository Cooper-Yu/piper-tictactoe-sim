# Piper TicTacToe Simulation

A Gazebo simulation of a Piper robotic arm with a pen, holder and writing tablet, for robotic drawing and tic-tac-toe experiments.

The image includes ROS 2 Humble, Gazebo Fortress, MoveIt, a simulated camera, a trajectory controller and simulated ink rendering. The simulation server and camera use CPU software rendering with Ogre1; the optional GUI uses CPU rendering with Ogre2.

## Requirements

**Tested environments**

| Environment | Terminal | Verified |
| --- | --- | :---: |
| Windows + Docker Desktop | PowerShell | Yes |
| Ubuntu 22.04 (WSL2) + Docker Desktop | Bash | Yes |

Both options use Docker Desktop's Linux-container backend and WSLg display support.

- **Image:** `linux/amd64`
- **Resources:** 8 CPU cores and 8 GB RAM recommended when using the GUI. Server-only operation can use 4 CPU cores and 6 GB RAM.
- **Rendering:** CPU software rendering: Ogre1 for the server and camera, Ogre2 for the optional GUI; no GPU passthrough required.
- **Display:** WSLg/X11 socket, mounted using the command for your terminal below.

Start Docker Desktop in Linux-container mode. For Ubuntu WSL, also enable Docker Desktop's WSL integration for that distribution.

## Quick start

Choose **one** of the following options. Both start the same image and name the container `piper-simulation`.

### Option 1: Windows PowerShell

Run these commands in Windows PowerShell:

**1. Download the image**

```powershell
docker pull cooper992/piper-tictactoe-simulation:0.2.2-cpu-ogre1
```

**2. Start the simulation**

```powershell
docker run -d --name piper-simulation --init `
  --cpus 8 --memory 8g --pids-limit 512 --shm-size 512m `
  --cap-drop ALL --security-opt no-new-privileges:true `
  --mount "type=bind,source=/run/desktop/mnt/host/wslg/.X11-unix,target=/tmp/.X11-unix,readonly" `
  -e ROS_DOMAIN_ID=189 `
  cooper992/piper-tictactoe-simulation:0.2.2-cpu-ogre1
```

This option does not require opening an Ubuntu terminal. It still uses Docker Desktop's Linux backend and WSLg display support.

### Option 2: Ubuntu WSL

Run these commands in the Ubuntu WSL terminal:

**1. Download the image**

```bash
docker pull cooper992/piper-tictactoe-simulation:0.2.2-cpu-ogre1
```

**2. Start the simulation**

```bash
docker run -d --name piper-simulation --init \
  --cpus 8 --memory 8g --pids-limit 512 --shm-size 512m \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --mount type=bind,source=/tmp/.X11-unix,target=/tmp/.X11-unix,readonly \
  -e ROS_DOMAIN_ID=189 \
  cooper992/piper-tictactoe-simulation:0.2.2-cpu-ogre1
```

### Open the Gazebo GUI (optional)

The **Start the simulation** commands above start the simulation server, camera, ROS bridge, MoveIt and trajectory controller in the background. They do **not** open a Gazebo GUI window or a webpage.

After the simulation server has started, run this command in either Windows PowerShell or the Ubuntu WSL terminal:

```bash
docker exec -it piper-simulation bash support/open-gui.bash
```

The GUI opens with a close view of the arm, writing tablet and camera stand. It uses CPU rendering with Ogre2 while the server and camera continue using Ogre1. Opening the GUI adds CPU load and can reduce camera frame rate.

Closing the GUI window returns to your terminal and leaves the simulation server running.

### Verify startup

The following read-only checks work in **either terminal**. They run inside the container and wait up to 15 seconds for a message.

**1. Check joint feedback**

```bash
docker exec -e ROS_LOCALHOST_ONLY=1 piper-simulation bash -lc 'source /opt/ros/humble/setup.bash && timeout 15 ros2 topic echo /joint_states sensor_msgs/msg/JointState --once --field position'
```

Expected output immediately after startup:

```text
array('d', [0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
---
```

**2. Check camera output**

```bash
docker exec -e ROS_LOCALHOST_ONLY=1 piper-simulation bash -lc 'source /opt/ros/humble/setup.bash && timeout 15 ros2 topic echo /camera1/image_raw sensor_msgs/msg/Image --once --field width'
```

Expected output (image width in pixels):

```text
848
---
```

These checks confirm joint feedback and camera messages without moving the arm. If no message arrives, check the startup logs below.

### Logs and session control

The following commands work in either terminal.

**View startup logs**

```bash
docker logs --tail 50 piper-simulation
```

**Restart the simulation**

The simulation has **no default time limit**. Use this command to restart it with a fresh scene:

```bash
docker restart piper-simulation
```

**Stop the simulation**

```bash
docker stop --timeout 15 piper-simulation
```

**Remove the stopped container**

```bash
docker rm piper-simulation
```

The startup command does not mount a persistent data volume. Copy any logs or calibration files you want to keep before removing the container. Restarting begins a new scene; it does not resume a previous trajectory.

## License

Independently authored simulation software is licensed under **[PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0)**. Noncommercial use is permitted under its terms; commercial use requires separate permission.

Upstream Piper files retain their MIT license, Copyright (c) 2024 RosenYin. ROS, Gazebo and other third-party components retain their respective licenses.

Project license files are included at `/opt/piper-platform/docs/licenses/`. System dependency notices are retained under `/usr/share/doc/`.

## Changelog

### 0.2.2-cpu-ogre1

- Added a CPU Ogre2 GUI launcher with a close initial view.
- Added an illustrative camera housing and stand without changing the camera sensor pose or settings.
- Updated GUI startup examples to use 8 CPU cores and 8 GB RAM.
- Existing containers must be recreated to use the new version.

### 0.2.1-cpu-ogre1

- Removed the default 30-minute session limit.
- Simulation now runs until manually stopped.
- Existing containers must be recreated to use the new version.

### 0.2.0-cpu-ogre1

- Initial release.
