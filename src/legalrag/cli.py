"""Command-line entry point for data, retrieval, and evaluation tasks."""

import typer

app = typer.Typer(no_args_is_help=True, help="Local legal question-answering tools.")


def _download_models(only: str | None) -> None:
    from scripts.download_models import main as download_main

    download_main(only)


def _not_implemented(command: str) -> None:
    typer.echo(f"Command '{command}' is not implemented yet.", err=True)
    raise typer.Exit(code=2)


@app.command("download-models")
def download_models(
    only: str | None = typer.Option(None, help="Download only llm, embed, or rerank models."),
) -> None:
    """Download only missing local model files."""
    if only not in (None, "llm", "embed", "rerank"):
        raise typer.BadParameter("Choose one of: llm, embed, rerank.")
    _download_models(only)


@app.command()
def data() -> None:
    """Normalize the locally staged legal dataset."""
    from scripts.prepare_data import main as prepare_data

    prepare_data()


@app.command()
def split() -> None:
    """Create deterministic evaluation splits and corpus subsets."""
    from scripts.prepare_splits import main as prepare_splits

    prepare_splits()


@app.command()
def index() -> None:
    """Build retrieval indexes."""
    _not_implemented("index")


@app.command()
def calibrate() -> None:
    """Calibrate the refusal threshold."""
    _not_implemented("calibrate")


@app.command("eval-ret")
def eval_ret() -> None:
    """Evaluate retrieval."""
    _not_implemented("eval-ret")


@app.command("chat-data")
def chat_data() -> None:
    """Create conversation evaluation data."""
    _not_implemented("chat-data")


@app.command("eval-gen")
def eval_gen() -> None:
    """Evaluate answer generation."""
    _not_implemented("eval-gen")


@app.command("eval-conv")
def eval_conv() -> None:
    """Evaluate multi-turn conversations."""
    _not_implemented("eval-conv")


@app.command()
def report() -> None:
    """Generate experiment reports."""
    _not_implemented("report")


@app.command()
def benchmark() -> None:
    """Measure local model performance."""
    from scripts.benchmark_speed import main as benchmark_main

    benchmark_main()


if __name__ == "__main__":
    app()
