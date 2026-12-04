# Contributing to beysim

Bug reports, measurements from real beys and pull requests are all welcome.

## Report a bug

Open an issue with what you did, what you expected and what happened. Attach the latest lines of the log (`python3 beysim.py logs -n 50`) and, if a design is involved, a `.bey` package of it (**File › Share as .bey File**).

## Share measurements

Real spin times, phone recordings, overhead videos and match results make the simulation better for everyone. Open an issue with the beys, the stadium, the launcher and your numbers or files.

## Set up for development

```
git clone https://github.com/arnavbonigala/beysim.git
cd beysim
python3 -m venv venv
venv/bin/pip install -r requirements.txt pytest
venv/bin/python beysim.py gui
```

## Layout

| Path | What lives there |
| --- | --- |
| `beysim.py` | Entry point: the app, the command line and the MCP server |
| `src/` | The Python modules: physics engine, API, server, analysis, CAD, manufacturing, competitive play |
| `gui/` | The app's HTML, CSS and JavaScript, and the in-app help (`help.json`) |
| `catalog/raw/` | Stock part and bey data from the Beyblade Wiki |
| `examples/` | Sample beys copied into every new workspace |
| `tests/` | The test suite |
| `docs/` | The documentation site, built from `docs/` and `gui/help.json` |

## Before you open a pull request

- Run the tests. Each file uses its own temporary workspace, so run them one file at a time:
  `for f in tests/test_*.py; do venv/bin/python -m pytest "$f" -q; done`
- Try the change in the app itself.
- Document new features in `gui/help.json`. The help panel and the documentation site both read it. Build the site with `node docs/build.mjs` and open `docs/_site/index.html`.
- Keep the user interface keyboard accessible and readable at WCAG AA contrast.

## License

By contributing you agree that your contribution is licensed under the [GNU AGPL v3](LICENSE).
