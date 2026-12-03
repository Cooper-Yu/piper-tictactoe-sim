# Simulation source

Original Gazebo Fortress scene generator, drawing plugin, trajectory controller,
camera configuration and ROS 2 Humble / MoveIt integration.
Runtime source was exported from the published 0.2.2-cpu-ogre1 image.
The default server uses CPU + Ogre1; the optional GUI uses CPU + Ogre2.

## Build from the repository root

```bash
docker build -t piper-simulation:source ./simulation
```

This recompiles project C++ and regenerates the world against a pinned public
runtime image. It does not reinstall every operating-system dependency.
`Dockerfile.dependencies` is an alternative clean reconstruction recipe; its
complete dependency installation has not been validated in this repository.
The pinned base supplies MIT Piper geometry at the revision in THIRD_PARTY_NOTICES.md.

Use the root Compose files for the complete application. For a standalone
simulation, see the published [Docker Hub instructions](https://hub.docker.com/r/cooper992/piper-tictactoe-simulation).

## License

Independently authored simulation code: PolyForm Noncommercial 1.0.0.
Upstream Piper files: MIT. See LICENSE, LICENSING.md and THIRD_PARTY_NOTICES.md.
