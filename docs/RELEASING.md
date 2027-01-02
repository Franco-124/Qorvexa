# Releasing

A tag `vX.Y.Z` publishes the SDK to PyPI and the two images to GHCR, all with the same version
([ARCHITECTURE §10](ARCHITECTURE.md#10-versioning-and-compatibility)). The work is in
[`release.yml`](../.github/workflows/release.yml).

## Dry run

The workflow builds and checks the package and the images for `amd64` and `arm64`, and publishes nothing, when it runs:

- on a pull request that changes the workflow, a Dockerfile or the metadata of the package;
- by hand: `gh workflow run release.yml`.

## Before the first release

An owner does this once:

1. In GitHub, create the environment `release` with a required reviewer, and allow only tags `v*` in it. Without it, any tag
   publishes with no approval.
2. In PyPI, add a [pending trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) for the
   project `qorvexa`: owner `Franco-124`, repository `Qorvexa`, workflow `release.yml`, environment `release`.
3. After the first run, check that `docker pull` of both images works without a login. If it does not, make the two packages
   public in their settings on GitHub.

## Release

1. In a pull request, give the version and date to `Unreleased` in `CHANGELOG.md`, and set the version in `sdk/python/pyproject.toml`, `backend/pyproject.toml` and `frontend/package.json`, and
   update the lock files with `uv lock`. Set it also in `.env.example`, `README.md` and `docs/QUICKSTART.md`. A pre-release is `0.1.0rc1` in Python and `0.1.0-rc.1` in npm.
2. Merge it, and tag that commit: `git tag v0.1.0 && git push origin v0.1.0`.
3. Approve the environment when the checks pass. A stable version also becomes `latest`; a pre-release does not.
4. Check it: install the platform with that `QORVEXA_VERSION`, and the SDK with `pip install qorvexa==0.1.0`.
5. Publish the release in GitHub with its notes from `docs/releases/`, without the line that says that it is a draft.

PyPI never accepts the same version twice. If a release is wrong, publish a new one.
