# Approved image delivery and documentation synchronization

`Delivery.Jenkinsfile` runs in the local Jenkins job `piper-image-release` on
`piper-wsl22`. These trusted helper scripts are installed in
`/home/cooper/piper-tictactoe-ci/tools/`; the pipeline file is saved in the job.
They are not executed from the candidate application checkout.

After a successful CI build is selected and publication approved, the job:

1. Publishes the exact tested candidate and verifies its registry digest.
2. Clones current GitHub main into a temporary Linux directory.
3. Updates both Compose image references, README version information, and the
   versioned Docker Hub Overview sources in `docs/dockerhub/`.
4. Checks both Compose files, commits and pushes the changed deployment files.
5. Synchronizes both public Docker Hub Overviews and verifies read-back.
6. Archives `docs-sync.json` alongside the publication evidence.

A new release receives a changelog entry linking its tested source revision.
Detailed human-written release notes can be edited in the versioned Overview
files; automation preserves the existing history and unrelated text.
The update commands pull both services, so either component can be upgraded.

Identical releases produce no extra commit. Older build-number defaults are
rejected. Concurrent main pushes fail without force pushing; rerun after review.
Remote Overview edits since the last verified synchronization stop the job for
review. The Git commit and Docker Hub update are separate transactions: if the
latter fails, the image may already be published and GitHub already updated.
The archived report identifies the phase; rerunning the same release safely
finishes the remaining synchronization without duplicating a changelog entry.

Jenkins binds `dockerhub-cooper992` only for publication/synchronization. Secrets
are read from environment or the existing Docker credential helper, never from
source control or command-line arguments. Normal agent SSH authentication pushes
GitHub main. The management UI remains local.

The trusted local deployment prerequisites are the existing Jenkins controller,
agent, proxy on localhost:21809, source build archives, Git identity/SSH access,
and synchronization baselines under `state/docs-sync/` (initially the verified
`*-dockerhub/overview-synced.md` snapshots). A fresh machine must provision these;
copying this folder alone does not install Jenkins or credentials.

GitHub main pushes trigger the CI job through the existing Webhook. The release
job remains manually started and approved, so a docs commit does not recursively
publish another release or update running user containers.

Run helper checks with `python3 -m unittest test_release_image test_sync_release_docs`.
