"""Command-line entry point for data, retrieval, and evaluation tasks."""

import json
from pathlib import Path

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
def chunk(
    corpus_size: str = typer.Option("small", help="Build chunks for small or tiny."),
    strategy: str = typer.Option("both", help="Chunk fixed, structure, or both."),
) -> None:
    """Create reproducible chunks from a corpus subset."""
    from scripts.chunk_corpus import main as chunk_corpus

    chunk_corpus(corpus_size, strategy)


@app.command()
def index(
    corpus_size: str = typer.Option("small", help="Build small or tiny only."),
    strategy: str | None = typer.Option(None, help="Override the configured chunk strategy."),
    resume: bool = typer.Option(True, "--resume/--no-resume", help="Reuse complete indexes."),
) -> None:
    """Build both retrieval indexes for a selected corpus subset."""
    from scripts.build_index import main as build_index

    build_index(corpus_size, strategy, resume)


@app.command()
def calibrate() -> None:
    """Calibrate the refusal threshold."""
    from scripts.calibrate import main as calibrate_main

    calibrate_main()


@app.command()
def ask(question: str) -> None:
    """Run one retrieval-and-answer request."""
    from scripts.ask import main as ask_main

    ask_main(question)


@app.command("eval-ret")
def eval_ret(
    config: str = typer.Option(
        "configs/experiments/e01_retrieval.yaml",
        help="Experiment YAML configuration.",
    ),
    split: str = typer.Option("dev", help="Evaluation split: dev, test, or tiny."),
    sample: int | None = typer.Option(None, min=1, help="Evaluate a deterministic sample."),
    resume: bool = typer.Option(True, "--resume/--no-resume", help="Reuse cached predictions."),
    final: bool = typer.Option(False, help="Required to evaluate the official test split."),
    corpus_size: str | None = typer.Option(None, help="Override corpus size."),
    strategy: str | None = typer.Option(None, help="Override chunk strategy."),
) -> None:
    """Evaluate configured retrieval backends with resumable results."""
    from scripts.run_retrieval_experiment import main as run_experiment

    run_experiment(Path(config), split, sample, resume, final, corpus_size, strategy)


@app.command("chat-data")
def chat_data(
    count: int = typer.Option(60, min=1, help="Number of candidates to create."),
    resume: bool = typer.Option(True, "--resume/--no-resume", help="Continue existing output."),
) -> None:
    """Create resumable local-LLM conversation candidates."""
    import os

    from legalrag.config import load_settings
    from legalrag.data.conversations import generate
    from legalrag.generation.llm_client import LLMClient
    from legalrag.generation.model_info import gguf_file_info, llama_server_model_name

    settings = load_settings()
    gguf = gguf_file_info(
        Path(settings["paths"]["models"]) / "llm",
        str(settings["generation"]["llm_gguf"]),
    )
    base_url = os.environ.get("LLM_BASE_URL", "http://llm:8080/v1")
    client = LLMClient(
        base_url,
        llama_server_model_name(base_url),
        cache_dir=Path(settings["cache"]["directory"]) / "llm",
        cache_enabled=bool(settings["cache"]["enabled"]),
        read_timeout=120,
    )
    try:
        result = generate(
            pool_path=Path(settings["paths"]["data"])
            / "processed"
            / "questions_pool_in_small.jsonl",
            test_path=Path(settings["paths"]["data"]) / "processed" / "questions_test300.jsonl",
            oos_path=Path(settings["paths"]["data"]) / "processed" / "oos_questions.jsonl",
            output_path=Path(settings["paths"]["data"]) / "processed" / "conversations_raw.jsonl",
            client=client,
            count=count,
            seed=int(settings["seed"]),
            resume=resume,
            model=Path(str(gguf["name"])).stem,
            gguf_file=gguf,
        )
    finally:
        client.close()
    typer.echo(json.dumps(result, ensure_ascii=False))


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
def benchmark(
    llm_only: bool = typer.Option(False, "--llm-only", help="Benchmark only the local LLM."),
) -> None:
    """Measure local model performance."""
    from scripts.benchmark_speed import main as benchmark_main

    benchmark_main(llm_only=llm_only)


if __name__ == "__main__":
    app()
