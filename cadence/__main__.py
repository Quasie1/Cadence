"""Command-line interface for Cadence."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import click
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from cadence import __version__
from cadence.config import list_configs, load_config
from cadence.exporters import to_csv, to_json
from cadence.generator import (
    DEFAULT_MODEL,
    GenerationRequest,
    Generator,
)
from cadence.platforms import available_platforms, get_platform

load_dotenv()
console = Console()


@click.group()
@click.version_option(__version__, prog_name="cadence")
def cli() -> None:
    """Cadence — brand-voice-aware social content generation."""


@cli.command(name="generate")
@click.option(
    "--config", "-c",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Path to a brand voice config (YAML).",
)
@click.option(
    "--platform", "-p",
    default="instagram",
    type=click.Choice(available_platforms(), case_sensitive=False),
    help="Target platform.",
)
@click.option(
    "--count", "-n",
    default=10,
    type=click.IntRange(1, 100),
    help="Number of posts to generate.",
)
@click.option(
    "--output", "-o",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Output file path (.csv or .json). Prints to stdout if omitted.",
)
@click.option(
    "--model", "-m",
    default=DEFAULT_MODEL,
    help="Model to use (Anthropic only for now).",
)
@click.option(
    "--mock",
    is_flag=True,
    help="Use canned responses (no API key required). For demos.",
)
def generate(
    config: Path,
    platform: str,
    count: int,
    output: Path | None,
    model: str,
    mock: bool,
) -> None:
    """Generate a batch of on-voice posts for one client."""
    try:
        brand = load_config(config)
    except Exception as exc:
        console.print(f"[red]Failed to load config:[/red] {exc}")
        sys.exit(1)

    plat = get_platform(platform)
    use_mock = mock or os.getenv("CADENCE_MOCK") == "1"

    console.print(
        Panel.fit(
            f"[bold]Client:[/bold] {brand.client.name}\n"
            f"[bold]Platform:[/bold] {plat.name}\n"
            f"[bold]Count:[/bold] {count}\n"
            f"[bold]Model:[/bold] {model}{' [yellow](mock)[/yellow]' if use_mock else ''}",
            title="Cadence",
            border_style="cyan",
        )
    )

    try:
        gen = Generator(mock=use_mock)
    except Exception as exc:
        console.print(f"[red]Could not initialize generator:[/red] {exc}")
        sys.exit(1)

    request = GenerationRequest(brand=brand, platform=plat, count=count, model=model)

    with console.status(f"Generating {count} {plat.name} posts..."):
        try:
            posts = gen.generate(request)
        except Exception as exc:
            console.print(f"[red]Generation failed:[/red] {exc}")
            sys.exit(1)

    if output:
        suffix = output.suffix.lower()
        if suffix == ".csv":
            path = to_csv(posts, output)
        elif suffix == ".json":
            path = to_json(posts, output)
        else:
            console.print(
                f"[red]Unknown output extension '{suffix}'. Use .csv or .json.[/red]"
            )
            sys.exit(1)
        console.print(f"\n[green]Wrote {len(posts)} posts to[/green] {path}")
    else:
        _print_posts_to_console(posts)


def _print_posts_to_console(posts) -> None:
    for i, post in enumerate(posts, 1):
        body = (
            f"{post.caption}\n\n"
            f"[dim]hashtags:[/dim] {' '.join('#' + h for h in post.hashtags)}\n"
            f"[dim]image:[/dim] {post.image_prompt}\n"
            f"[dim]pillar:[/dim] {post.pillar}\n"
            f"[dim]why:[/dim] {post.reasoning}"
        )
        console.print(
            Panel(
                body,
                title=f"Post {i}/{len(posts)} — {post.platform}",
                border_style="dim",
            )
        )


@cli.command(name="configs")
@click.option(
    "--dir", "directory",
    default="configs",
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory to scan.",
)
def configs_cmd(directory: Path) -> None:
    """List available brand voice configs in a directory."""
    paths = list_configs(directory)
    if not paths:
        console.print(f"[yellow]No configs found in {directory}[/yellow]")
        return

    table = Table(title=f"Brand voice configs in {directory}", show_lines=False)
    table.add_column("File", style="cyan")
    table.add_column("Client", style="white")
    table.add_column("Industry", style="dim")
    table.add_column("Pillars", style="dim")

    for path in paths:
        try:
            brand = load_config(path)
            table.add_row(
                path.name,
                brand.client.name,
                brand.client.industry,
                ", ".join(p.name for p in brand.pillars),
            )
        except Exception as exc:
            table.add_row(path.name, "[red]invalid[/red]", str(exc)[:40], "")
    console.print(table)


@cli.command(name="platforms")
def platforms_cmd() -> None:
    """List supported platforms and their constraints."""
    table = Table(title="Supported platforms")
    table.add_column("Platform", style="cyan")
    table.add_column("Caption range", style="white")
    table.add_column("Target", style="white")
    table.add_column("Hashtags", style="dim")

    from cadence.platforms import PLATFORMS
    for key, p in PLATFORMS.items():
        table.add_row(
            key,
            f"{p.caption_min_chars}-{p.caption_max_chars}",
            str(p.target_chars),
            f"{p.hashtag_min}-{p.hashtag_max}",
        )
    console.print(table)


if __name__ == "__main__":
    cli()
