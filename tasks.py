"""Windows-friendly task runner for Docker Compose workflows."""

import argparse
import subprocess
import sys


def run(command: list[str]) -> int:
    """Run a command in the repository root and return its exit code."""
    return subprocess.run(command, check=False).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "target",
        choices=(
            "build",
            "up",
            "down",
            "logs",
            "models",
            "data",
            "split",
            "chunk",
            "index",
            "calibrate",
            "ask",
            "benchmark",
            "eval-ret",
            "eval-gen",
            "eval-conv",
            "report",
            "test",
            "lint",
            "clean",
        ),
    )
    args, command_args = parser.parse_known_args()
    if command_args and args.target not in {"chunk", "index", "eval-ret", "ask", "benchmark"}:
        parser.error(f"unexpected arguments for {args.target}: {' '.join(command_args)}")
    compose = ["docker", "compose"]
    commands = {
        "build": compose + ["build"],
        "up": compose + ["up", "-d"],
        "down": compose + ["down"],
        "logs": compose + ["logs", "-f"],
        "models": compose + ["run", "--rm", "tools", "download-models"],
        "data": compose + ["run", "--rm", "tools", "data"],
        "split": compose + ["run", "--rm", "tools", "split"],
        "chunk": compose + ["run", "--rm", "tools", "chunk"],
        "index": compose + ["run", "--rm", "tools", "index"],
        "calibrate": compose + ["run", "--rm", "tools", "calibrate"],
        "ask": compose + ["run", "--rm", "tools", "ask"],
        "benchmark": compose + ["run", "--rm", "tools", "benchmark"],
        "eval-ret": compose + ["run", "--rm", "tools", "eval-ret"],
        "eval-gen": compose + ["run", "--rm", "tools", "eval-gen"],
        "eval-conv": compose + ["run", "--rm", "tools", "eval-conv"],
        "report": compose + ["run", "--rm", "tools", "report"],
        "test": compose + ["run", "--rm", "--entrypoint", "pytest", "tools", "-q"],
        "lint": compose
        + [
            "run",
            "--rm",
            "--entrypoint",
            "ruff",
            "tools",
            "check",
            "src",
            "scripts",
            "tests",
        ],
        "clean": compose + ["down"],
    }
    command = commands[args.target] + command_args
    result = run(command)
    if result != 0 or args.target != "lint":
        return result
    return run(
        compose
        + [
            "run",
            "--rm",
            "--entrypoint",
            "ruff",
            "tools",
            "format",
            "--check",
            "src",
            "scripts",
            "tests",
        ]
    )


if __name__ == "__main__":
    sys.exit(main())
