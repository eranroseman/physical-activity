# Test a change

Run these checks from the root of the repository. Neither makes model calls.

## Verify the installation

This check needs no development packages. For each host, it installs the local
plugin in a disposable home and checks that all seven skills are available.
It logs a 20-minute walk, reopens it from a different folder and runs the
[45-minute demonstration](examples/demo.md) in a separate temporary record.
It also verifies that the installed package stayed unchanged.

```sh
python3 tests/smoke_install.py codex
python3 tests/smoke_install.py claude
```

Each check needs that host's CLI, so continuous integration leaves them out.
Run both yourself before a release.

## Run the offline tests

Use a Python virtual environment. Installing the development group needs
pip 25.1 or newer. [`pyproject.toml`](pyproject.toml) holds the test and lint
settings. Tests and installation checks set `PHYSICAL_ACTIVITY_HOME`
for you. For manual script runs, set it to a fresh temporary folder
first, as in the [demo](examples/demo.md#try-the-conversation).

```sh
python3 -m pip install --upgrade pip
python3 -m pip install --group dev
ruff check .
python3 -m pytest -q -n auto
git diff --check
```

[GitHub Actions](.github/workflows/tests.yml) runs the same lint and tests on
every pull request and every push to `main`, without credentials or model calls.
It covers Python 3.10 and the current stable release on Linux, macOS and
Windows. On Windows, use `python` in your virtual environment and add
`--ignore=tests/test_evals.py` to pytest. The evaluation runner needs Linux
or macOS.

## Evaluate conversations

The checks above verify local behavior. Release also requires a review of the
actual conversations.

- [Cases and release rubric](docs/evals.md)
- [Run the live evaluations](evals/README.md)
- [Review the results](evals/review.md)
