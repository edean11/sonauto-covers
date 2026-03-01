# Commands

```bash
uv sync                        # install deps
uv run sonauto-covers --help   # run CLI
uv run ruff check src/         # lint
uv run ruff format --check src/ # format check
uv run pyright src/            # type check
```

# Verify

Run all checks before completing any task:

```bash
uv run ruff check src/ && uv run ruff format --check src/ && uv run pyright src/
```
