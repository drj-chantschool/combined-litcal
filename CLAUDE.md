# Working on this repo

- Every change goes through a pull request: push the branch, always open a PR, and turn on squash auto-merge so it merges once CI passes
  (`gh api -X PUT repos/drj-chantschool/combined-litcal/pulls/{n}/ccr/auto_merge -f merge_method=squash` from a cloud session).
- CI (`.github/workflows/ci.yml`, check name `tests`) runs the unit tests and a full build on every PR. Merging to `main` deploys the site
  (`.github/workflows/pages.yml`).
- Local build: `python -m generator.build --out _site --cache .cache`; tests: `python -m unittest discover -s tests -t .`
