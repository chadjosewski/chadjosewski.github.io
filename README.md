# chadjosewski.github.io

Contributor activity across Chad Josewski's repositories, published with GitHub Pages at
<https://chadjosewski.github.io/>. The organization's Overview page shows the same data as
an image that links here.

## How it works

A scheduled workflow (`.github/workflows/build.yml`, daily and on every push to `main`)
runs `scripts/build.py`, which:

1. lists the organization's repositories, leaving out forks and the repositories named in
   `EXCLUDE` in `scripts/build.py` (IfcOpenShell and mp1-bonsai-help-chatbot);
2. reads each repository's contributor statistics from the GitHub REST API: commits on the
   default branch, without merge commits or empty commits;
3. writes `site/data.json` for the interactive page and `site/activity-light.svg` /
   `site/activity-dark.svg` for the Overview page, and adds a per-build version to the
   page's `app.js` and `style.css` links so browsers never pair a new page with an old script;
4. publishes `site/` to GitHub Pages.

Nothing generated is committed: every run rebuilds from the API.

## Private repositories

The page and the images are public. Private repositories are counted, but as one combined
series labelled "Private repositories", and their names never appear. A contributor who
appears only in private repositories is not listed by name.

## Access token

Private repositories are counted only when the workflow can read them. Add a repository
secret named `ORG_READ_TOKEN`: a fine-grained personal access token with the organization
as its resource owner, access to all repositories, and the "Metadata" repository
permission set to read-only. Without the secret the workflow falls back to its own token
and counts public repositories only.

## Run it locally

```sh
GH_TOKEN=$(gh auth token) ORG=chadjosewski python scripts/build.py
python -m http.server -d site 8000
```
