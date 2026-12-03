# Application source

Simulation-only browser interface, calibration, drawing, game logic and X/O perception.
`source/app/` contains the ROS packages; `source/support/` provides application startup
and build scripts. `source/simulation/` contains application-side support helpers.

See [BUILD.md](BUILD.md) for rebuilding and the [root README](../README.md) for running.
Model weights are downloaded separately and mounted read-only.

Application code is licensed under AGPL-3.0-only; see LICENSE and source/NOTICE.
Retained upstream notices are in source/licenses/.
