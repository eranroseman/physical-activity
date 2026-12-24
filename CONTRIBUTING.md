# Test a change

Run these checks from the root of the repository. Neither makes model calls.

## Verify the installation

This check needs no development packages. It uses a disposable Codex home
and two temporary Git workspaces. It checks skill discovery, reopens the
quick log and runs the [45-minute demonstration](examples/demo.md) through
the installed scripts.

```sh
python3 tests/smoke_install.py
```

The check needs the Codex CLI, so continuous integration leaves it out. Run it
yourself before a release.

## Run the offline tests

Use a Python virtual environment. Installing the development group needs
pip 25.1 or newer. [`pyproject.toml`](pyproject.toml) holds the test and lint
settings.

```sh
python3 -m pip install --upgrade pip
python3 -m pip install --group dev
ruff check .
python3 -m pytest -q -n auto
git diff --check
```

[GitHub Actions](.github/workflows/tests.yml) runs the same lint and tests on
every pull request and every push to `main`, without credentials or model calls.

## Evaluate conversations

A passing installation check verifies local behavior. Release still requires
review of the actual conversations.

- [Cases and release rubric](docs/evals.md)
- [Run the live evaluations](evals/README.md)
- [Review the results](evals/review.md)
