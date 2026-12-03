# Application build

From the repository root:

```bash
python3 tools/package_source.py
docker build -t piper-application:source ./application
```

`package_source.py` packages the complete tracked-source layout, including the
Compose files and both license scopes, for the application source-download link.
The default build reuses the pinned public 0.1.2 dependency environment,
removes its old project tree, installs this source and rebuilds its ROS packages.

An alternative clean dependency recipe is included as Dockerfile.dependencies.
Its complete dependency installation has not been independently rebuilt here;
package repositories may change and byte-identical rebuild is not promised.
