# STARR-OMOP Documentation

Internal documentation for the STARR-OMOP v5.4 Data Model.

## Overview

This repository contains the source code for the STARR-OMOP documentation website, built with [Quarto](https://quarto.org/) as a [Quarto website](https://quarto.org/docs/websites/). It provides:

- **STARR-OMOP v5.4 Data Model** — Auto-generated documentation of OMOP CDM tables from the [starr-data-lake](https://github.com/susom/starr-data-lake) repository
- **Frequently Asked Questions (FAQs)** — Practical guides and answers for working with STARR-OMOP data
- **`llms.txt` / `llms-full.txt`** — Auto-generated machine-readable summaries of the site for LLM tooling

### Related Documentation

- [STARR-Common Documentation](https://github.com/susom/starr-docs-common) — Stanford's native Clarity-derived EHR schema documentation

## Repository Structure

```text
Dockerfile              # Dev container image (R + uv + Quarto)
post_create.sh          # Dev container post-create setup (uv sync + Jupyter kernel)
pyproject.toml          # Python dependencies (managed with uv)
install.R               # R packages installed into the image
scripts/
  generate_docs.py      # Builds omop_data_model.qmd from starr-data-lake dbt YMLs
  generate_exports.py   # Builds the data dictionary page and Excel workbook
  generate_faq.py       # Builds faq.qmd from docs/faqs/q*.qmd entries
  generate_release_notes.py  # Builds both release pages from the catalog and entries
  release_pipeline.py  # Validates source notes, freezes releases, imports fixed bundles
  release_catalog.py   # Shared public dataset-availability record and validation
  build_site.py        # Optional fixed-release synchronization followed by rendering
  generate_llms_txt.py  # Builds llms.txt and llms-full.txt from the rendered site
docs/
  _freeze/              # Committed Quarto execution snapshots (reused when FAQs don't change)
  _quarto.yml           # Quarto site config (pages, navbar, pre-render hooks)
  *.qmd                 # Site pages (about, getting_access, starr_omop54, ...)
  assets/               # Hand-written site scripts (data dictionary grid, release notes sections)
  downloads/            # Generated downloadable artifacts (not committed)
  faqs/                 # Individual FAQ entries (see docs/faqs/README.md)
  release_notes/        # One entry per dataset release (see CONTRIBUTING.md)
  styles.css, fonts/    # Stanford theme assets
data/
  dictionary_baseline.json  # Last released field signatures (see below)
  releases/            # One versioned availability record per dataset snapshot
tests/                  # Escaping, workbook-layout and release-notes invariants
```

## How the Site Is Built

The pages `omop_data_model.qmd`, `omop_data_dictionary.qmd`, `faq.qmd`, `release_notes.qmd`, `released_datasets.qmd`, `llms.txt`, `llms-full.txt`, and the Excel workbook `downloads/starr_omop_data_dictionary.xlsx` are **generated** — do not edit them by hand.

The generated pages are committed so that a diff shows what a dbt change did to the docs. The workbook is not: it is a binary, nothing can be read out of its diff, and the same hooks rebuild it on every render and publish. Expect `docs/downloads/` to be empty in a fresh clone until you render.

They are produced automatically by the `pre-render` hooks declared in [docs/_quarto.yml](docs/_quarto.yml), which run every time you `quarto preview`, `quarto render`, or `quarto publish`, in this order:

1. `scripts/generate_docs.py omop` — sparse-clones [starr-data-lake](https://github.com/susom/starr-data-lake) and writes one section per table into `docs/omop_data_model.qmd`: what the table holds, and how many fields it has. It also rewrites the per-table list under **Data Model Tables** in `docs/_quarto.yml` (see below).
2. `scripts/generate_exports.py omop` — sparse-clones the same repo and flattens the same models into `docs/omop_data_dictionary.qmd` and `docs/downloads/starr_omop_data_dictionary.xlsx`.
3. `scripts/generate_faq.py` — collects every `docs/faqs/q*.qmd` entry into `docs/faq.qmd` (see [docs/faqs/README.md](docs/faqs/README.md)).
4. `scripts/generate_release_notes.py` — checks every entry against its fixed availability record in `data/releases/`, then generates both `release_notes.qmd` and `released_datasets.qmd`. Notes remain newest first and grouped by year and month. Missing records, missing entries, checksum mismatches, and invalid content stop the render (see [the release guide](CONTRIBUTING.md#publish-release-notes)).
5. `scripts/generate_llms_txt.py` — builds `docs/llms.txt` and `docs/llms-full.txt` from the site structure.

The order matters twice: step 5 reads the pages written by steps 1–4, and step 2 must run before it or `llms-full.txt` describes the previous dictionary.

You can also run any of these scripts manually while iterating (see below).

### The sidebar's table list is generated too

`docs/_quarto.yml` is hand-maintained, with one exception: the run of `- text:`/`href: omop_data_model.qmd#…` pairs under **Data Model Tables**. Step 1 rewrites that block from the models it just parsed.

It has to, because that list used to be typed by hand and went stale the moment dbt gained a table — by the time this was noticed the page documented 43 tables and the sidebar offered 30. Quarto re-reads its config after the pre-render hooks, so a repair takes effect in the same render, and the hook is a no-op when the list already matches.

Edit any other part of `_quarto.yml` freely; the rewrite is textual and touches only those lines.

### Why rebuilding a binary every render is safe

Step 2 rewrites a `.xlsx` on every preview, which would normally leave a binary diff in every `git status`. It does not, because both artifacts are byte-reproducible: every timestamp in them — the workbook's `created` property, the provenance block on the page — is derived from the dbt source commit, never from the wall clock. Re-rendering against unchanged models writes identical bytes, so `git status` stays clean and a diff appears only when the dbt models actually move.

The page is committed, so a fresh clone reads correctly before anything is built; the workbook is rebuilt on demand. When a render does produce a diff, commit it: that is the dbt change reaching the site. The page also carries a provenance block naming the dbt commit it was generated from, so a stale checkout is visible on the site itself.

Steps 1 and 2 each clone the dbt repo (~3 s, ~3 MB, shallow and sparse), so the dictionary costs one extra clone per render.

### Two pages from the same models, with different jobs

`omop_data_model.qmd` and `omop_data_dictionary.qmd` are built from the same dbt YMLs, so they used to say the same thing twice: the data model page spelled out every column in a `<details>` block, and the dictionary put the same 504 fields in a grid that also sorts, filters and exports them.

They are split by what each is good at. The **data model** page carries the narrative — what a table is for and how Stanford populates it — one section per table, ending in a link to that table's fields. The **dictionary** carries the fields: type, requiredness, foreign keys and per-field description, searchable across all 43 tables at once. Neither repeats the other, and a reader who lands on either has one click to the other.

The field count in each data model section is the one thing that crosses the boundary: `generate_docs.py` writes it and `generate_llms_txt.py` reads it back to build the **Data Model Tables** list in `llms.txt`. The format and the pattern that parses it sit next to each other in `generate_docs.py` for that reason.

### The data dictionary is tabs of grids

Every table on that page is written into the `.qmd` as an ordinary HTML `<table>`, and [docs/assets/data-dictionary.js](docs/assets/data-dictionary.js) upgrades each one into a [Tabulator](https://tabulator.info) grid after the page loads — search, per-column filters, sorting, resizing, and CSV export of whatever is currently filtered.

The same script also turns the page's 45 sections into tabs: a filterable rail on the left, one panel visible at a time. Each grid is built the first time its tab is opened, because a grid built inside a hidden panel has no layout to measure and would size its columns to zero.

The upgrade is additive, so the static tables are what Quarto's search index, `llms-full.txt`, printing, and a no-JavaScript visitor see — with JavaScript off the page is the plain long scroll it was written as, and `@media print` un-hides every panel so ⌘P still yields the whole dictionary. Tabulator itself is loaded from jsDelivr, pinned to an exact version with an SRI hash; both the version and the hashes live in `scripts/generate_exports.py`, which writes them into the page's front matter. That page also widens itself past the site's usual body column (`grid: body-width:` in the same front matter) so all six columns fit.

Each grid's toolbar carries a **Columns** button — a checklist of every column with reorder arrows and three named presets (Default, Compact, Everything) — plus **Group by**, a density toggle, and expand-all for the clamped descriptions. Choices persist per layout in `localStorage` and are mirrored into the URL fragment, so a filtered, narrowed view can be pasted to a colleague. Phones and laptops keep separate stores: under 768px a grid starts on the Compact set, because four columns is what fits. Clicking any row opens a detail drawer listing every column including the hidden ones, which is what makes hiding a column cheap.

### Adding a column to the dictionary

One entry in `COLUMN_REGISTRY` at the top of `scripts/generate_exports.py`, plus the key that fills it in `build_rows`. Everything else follows from the registry: the `<th>` carries its entry as `data-dd-*` attributes, `data-dictionary.js` configures the grid column by reading them, `styles.css` styles cells by the classes the registry implies, and the workbook takes its width, its wrapping and its About-sheet glossary line from the same place. Nothing in the JavaScript or the stylesheet needs to know the column exists.

`tests/test_workbook_layout.py` pins the half of that contract which used to be positional — a column added after Description once stole its text wrapping, silently.

### Flagging what changed since the last release

`data/dictionary_baseline.json` records one signature per field (`TYPE|Required`) as of the last release. Each run compares the current models against it and writes the difference into the page: a one-line summary in the intro callout, `new` / `changed` badges in the grid, and a "changed only" filter. When the baseline and the models agree the page says so and no badges appear.

The baseline is a committed file and is never updated by an ordinary run — otherwise every render would quietly redefine "since the last release" as "since the last render" and nothing would ever be flagged. Refresh it deliberately, as part of cutting a release:

```bash
python scripts/generate_exports.py omop --update-baseline
```

Commit the result together with the page it produces.

### Where release notes come from

Release notes are committed snapshot text in `docs/release_notes/`, backed by
versioned availability records in `data/releases/`. The build validates both and
generates the release pages without live PR lookups. Authoring belongs in
[starr-data-lake](https://github.com/susom/starr-data-lake/blob/main/docs/getting_started/dbt_pr_template.md).
See [CONTRIBUTING.md](CONTRIBUTING.md#publish-release-notes) for validation,
manual import, corrections, and the pending upstream contract follow-up.

### Generator configuration

`docs/_quarto.yml` is the single source for generator inputs. Its `starr` section
holds source/model paths, export settings, FAQ paths, and release catalog/product
settings. Python scripts share `scripts/site_config.py`; the LLM generator reads
`website.site-url`. Keep credentials outside this file. CLI flags describe the
specific operation (for example, a bundle path or source commit); they do not
duplicate site defaults. Validation rules and format versions remain in code.

### Tests

`tests/` holds the invariants that are cheap to break and expensive to notice: HTML escaping on the generated page, the workbook's registry-driven column formatting, and what the release-notes generator refuses. They need no fixtures and no network.

```bash
python tests/test_html_escaping.py
python tests/test_workbook_layout.py
python tests/test_release_notes.py
python tests/test_release_pipeline.py
# or, if you have pytest: pytest tests
```

Run these checks in the existing dev container after its setup completes:

```bash
source .venv/bin/activate
for test in tests/test_*.py; do python "$test" || exit 1; done
python scripts/generate_release_notes.py --check
python scripts/build_site.py --offline
```

For an interactive preview use `quarto preview` as described below. The offline
build uses committed model pages (without cloning `starr-data-lake`) and skips
FAQ execution/freeze restoration (`--no-execute`); it is for reviewing site
changes offline. The Excel download requires a prior dictionary build.

## Developer Guide

### Prerequisites

#### Dev container (recommended)

1. **Docker Desktop** — [Download and install Docker](https://www.docker.com/products/docker-desktop/)
2. **Visual Studio Code** — [Download VS Code](https://code.visualstudio.com/)
3. **Dev Containers extension** — Install from the [VS Code marketplace](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers)
4. **Google Cloud authentication** — Authenticate with the `gcloud` CLI on your host when editing FAQ entries (`docs/faqs/q*.qmd`) or refreshing BigQuery-backed FAQ snapshots. Your `~/.config/gcloud` directory is mounted read-only into the container and created automatically if absent (see [.devcontainer/devcontainer.json](.devcontainer/devcontainer.json)). Unchanged FAQ computations are served from `docs/_freeze/` without needing live BigQuery access.

When you open the folder in the dev container, [post_create.sh](post_create.sh) runs automatically and:

- Initializes and syncs the Python environment with `uv` (`.venv/`)
- Registers a Jupyter kernel named `starr-docs` used to execute FAQ code cells

#### Local development (without Docker)

1. **Quarto CLI 1.7.29+** — [Download from quarto.org](https://quarto.org/docs/get-started/) or `brew install --cask quarto`
2. **Python 3.12+**
3. **[uv](https://docs.astral.sh/uv/)** for dependency management
4. **Google Cloud authentication** (when editing FAQs or refreshing query snapshots) — `gcloud auth application-default login`

```bash
git clone https://github.com/susom/starr-docs-omop.git
cd starr-docs-omop
uv sync
uv run python -m ipykernel install --user --name=starr-docs
```

### Previewing the Site Locally

```bash
uv sync  # run on first setup or after pyproject.toml changes
source .venv/bin/activate
cd docs
quarto preview
```

This runs the pre-render hooks (regenerating the OMOP, FAQ, and llms.txt content) and serves the site with live reload.

[docs/_quarto.yml](docs/_quarto.yml) enables project-level `execute.cache: true` (backed by `jupyter-cache` in gitignored `.jupyter_cache/` for Python, or `*_cache/` for R/knitr) and `execute.freeze: auto` (stored in committed `docs/_freeze/`). Because `docs/faq.qmd` is the only page with executable code cells:

- When `docs/faqs/q*.qmd` entries are unchanged, `quarto preview`, `quarto render`, and `quarto publish` reuse `docs/_freeze/` without launching Jupyter or requiring `gcloud` credentials.
- When any `docs/faqs/q*.qmd` changes, `freeze: auto` invalidates the committed freeze, re-renders `docs/faq.qmd`, and updates `docs/_freeze/`. Because `jupyter-cache` caches at the whole-notebook level in gitignored `.jupyter_cache/`, prose-only edits reuse cached outputs without hitting BigQuery only when a matching local notebook cache already exists; on a fresh checkout (without a matching local `.jupyter_cache/` entry), or whenever any code cell is added or edited, all code cells in `docs/faq.qmd` execute and require `gcloud` / BigQuery credentials. Commit the regenerated `docs/faq.qmd` and updated `docs/_freeze/` alongside your FAQ changes.
- To force a live BigQuery refresh of FAQ outputs without editing `q*.qmd` (requires `gcloud` credentials; note this also runs project `pre-render` hooks including cloning `starr-data-lake`, so review `git status` and commit the updated `docs/_freeze/` files afterward), run:

  ```bash
  cd docs && quarto render faq.qmd --cache-refresh
  ```

- **Scope:** Quarto `cache` and `freeze` only skip Jupyter/BigQuery cell execution; `pre-render` hooks (`generate_docs.py` and `generate_exports.py` cloning `starr-data-lake`) and Pandoc HTML rendering still run on every render.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to author content (updating the OMOP data model, adding FAQ entries, editing pages) and our conventions for branches, [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/#summary), and pull requests.

## Publishing the Website

An authorized maintainer publishes manually from the authenticated dev container
after changes are merged:

```bash
git checkout main
git pull
source .venv/bin/activate
cd docs
quarto publish gh-pages
```

`quarto publish gh-pages` runs the pre-render hooks (regenerating all generated content), builds the site, and pushes the output to the `gh-pages` branch, which GitHub Pages serves.

## Questions?

For questions or issues, please [open an issue](https://github.com/susom/starr-docs-omop/issues/new?title=Documentation%20Issue) in the repository or contact the STARR team.
