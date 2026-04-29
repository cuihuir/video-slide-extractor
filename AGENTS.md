# Repository Guidelines

## Project Structure & Module Organization

This repository is currently a Python tool workspace for extracting clean slide images from course videos and assembling them into PDF files. The current checked-in asset directory is:

- `videos/`: local sample videos for development and manual testing, such as `videos/1-1.mp4`.

Use this structure as the project grows:

- `src/video2pdf/`: application code.
- `tests/`: automated tests mirroring `src/video2pdf/`.
- `outputs/`: generated images, reports, and PDF files. Do not commit generated output.
- `docs/`: design notes, usage documentation, and algorithm decisions.

Treat `.superpowers/` as local agent scratch space; it should not be part of deliverable source.

## Build, Test, and Development Commands

No package metadata or test runner is committed yet. Once `pyproject.toml` exists, prefer these commands:

- `python -m video2pdf --input videos/1-1.mp4 --output-dir outputs/1-1`: run the CLI locally.
- `pytest`: run the full test suite.
- `ruff check src tests`: lint Python code.
- `ruff format src tests`: format Python code.

For video inspection during development, use:

- `ffprobe -v error -show_streams videos/1-1.mp4`: inspect video streams and metadata.

## Coding Style & Naming Conventions

Write Python 3 code with 4-space indentation and type hints for public functions. Keep modules focused by responsibility, for example `frame_sampling.py`, `slide_grouping.py`, `clean_frame_selection.py`, and `pdf_export.py`.

Use `snake_case` for modules, functions, variables, and CLI options. Use `PascalCase` for classes. Prefer explicit names such as `select_cleanest_frame()` over abbreviations.

## Testing Guidelines

Use `pytest` for automated tests. Name test files `test_<module>.py` and test functions `test_<behavior>()`.

Avoid relying on the full sample video in unit tests. Use small generated fixtures or short clips where possible. Reserve `videos/1-1.mp4` for integration tests or manual verification because it is large.

## Commit & Pull Request Guidelines

This directory is not currently a git repository, so no existing commit convention is available. When git is initialized, use concise Conventional Commit-style messages, for example `feat: add frame sampler` or `test: cover clean frame scoring`.

Pull requests should include a short problem statement, summary of changes, commands run, and before/after output examples when slide extraction behavior changes. Include screenshots or sample exported PDF pages for visual algorithm changes.

## Security & Configuration Tips

Do not commit private course videos, generated PDF files, or temporary frame dumps. Keep large local assets in `videos/` or external storage, and document any required sample data separately.
