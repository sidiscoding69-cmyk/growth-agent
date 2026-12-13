"""CLI entrypoint: doctor, status, run, intake."""

from __future__ import annotations

from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app import __version__
from app.config.loader import load_app_config, load_env_settings
from app.db.session import init_db, session_scope
from app.db.seed import seed_from_config
from app.orchestrator.runner import BatchRunner, VALID_BATCHES
from app.paths import db_path
from app.services.doctor import run_doctor

app = typer.Typer(
    name="oldo-growth",
    help="Oldo Growth Agent — local research and assisted publishing",
    add_completion=False,
    no_args_is_help=True,
)
console = Console()


@app.command("doctor")
def doctor(
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON"),
) -> None:
    """Validate settings, paths and prerequisites without collection."""
    report = run_doctor()
    if json_output:
        console.print_json(data=report.to_dict())
    else:
        console.print(f"[bold]Oldo Growth Agent doctor[/bold] v{__version__}")
        console.print(f"Project: {report.project_root}")
        console.print(f"Overall: [bold]{report.overall}[/bold]\n")
        table = Table(show_header=True, header_style="bold")
        table.add_column("Check")
        table.add_column("Status")
        table.add_column("Message")
        for check in report.checks:
            color = {
                "ok": "green",
                "warning": "yellow",
                "error": "red",
                "needs_setup": "cyan",
            }.get(check.status, "white")
            table.add_row(check.name, f"[{color}]{check.status}[/{color}]", check.message)
        console.print(table)
        console.print(
            "\n[dim]Warnings/needs_setup are actionable and non-fatal. "
            "Errors should be fixed before live runs.[/dim]"
        )
    if report.overall == "error":
        raise typer.Exit(code=1)


@app.command("status")
def status() -> None:
    """Show high-level local status."""
    config = load_app_config()
    settings = load_env_settings()
    init_db()
    console.print(f"App: {config.app.name}")
    console.print(f"Mode: {config.models.mode.value}")
    console.print(f"Timezone: {config.app.timezone}")
    console.print(f"DB: {db_path()}")
    console.print(f"OpenRouter configured: {settings.has_openrouter()}")
    console.print(f"YouTube API key configured: {settings.has_youtube_key()}")
    console.print(f"Reddit live collection: {config.reddit.live_collection_enabled}")
    console.print(f"Campaigns enabled: {sum(1 for c in config.campaigns if c.enabled)}")


@app.command("init-db")
def init_db_cmd() -> None:
    """Create/migrate SQLite schema and seed defaults."""
    config = load_app_config()
    path = init_db()
    with session_scope() as session:
        seed_from_config(session, config)
    console.print(f"Database initialized at {path}")
    console.print("Seeded campaigns and four team identity placeholders (disabled until consent).")


@app.command("run")
def run_batch(
    batch: str = typer.Option("manual", "--batch", help="morning|afternoon|evening|manual"),
    dry_run: bool = typer.Option(True, "--dry-run/--live", help="Fixture/dry-run mode (default)"),
) -> None:
    """Run one batch. Default is dry-run (fixtures only, no live collection, no cloud spend)."""
    if batch not in VALID_BATCHES:
        console.print(f"[red]Invalid batch:[/red] {batch}. Choose from {sorted(VALID_BATCHES)}")
        raise typer.Exit(code=2)

    mode_label = "DRY-RUN" if dry_run else "LIVE"
    console.print(f"[bold]Starting {mode_label} batch[/bold] name={batch}")
    if not dry_run:
        console.print(
            "[yellow]Live mode:[/yellow] discovery adapters beyond fixtures are still "
            "needs_setup until later milestones. Cloud quality may spend budget if hybrid+key."
        )

    result = BatchRunner().run(batch_name=batch, dry_run=dry_run)
    console.print_json(data=result.to_dict())

    if result.skipped_overlap:
        console.print("[yellow]Skipped: another batch is already running.[/yellow]")
        raise typer.Exit(code=3)
    if result.status == "failed":
        raise typer.Exit(code=1)
    if result.status == "deadline_exceeded":
        raise typer.Exit(code=4)
    console.print(
        f"[green]Done.[/green] opportunities={result.opportunities_created} "
        f"drafts={result.drafts_created} status={result.status}"
    )


@app.command("intake")
def intake(
    platform: str = typer.Option(..., "--platform", help="reddit|youtube|instagram|..."),
    url: str = typer.Option(..., "--url"),
    title: Optional[str] = typer.Option(None, "--title"),
    excerpt: Optional[str] = typer.Option(None, "--excerpt"),
    campaign_id: Optional[str] = typer.Option(None, "--campaign-id"),
    community: Optional[str] = typer.Option(None, "--community", help="e.g. r/anime"),
    notes: Optional[str] = typer.Option(None, "--notes"),
) -> None:
    """Manual URL intake (Reddit while live collection is gated; any allowlisted platform)."""
    from app.services.manual_intake import ingest_manual_url

    config = load_app_config()
    init_db()
    with session_scope() as session:
        result = ingest_manual_url(
            session,
            config,
            platform=platform,
            url=url,
            title=title,
            excerpt=excerpt,
            campaign_id=campaign_id,
            community_name=community,
            notes=notes,
        )
    console.print_json(data=result.to_dict())
    if result.status in {"error", "blocked"}:
        raise typer.Exit(code=1)
    if result.status == "duplicate":
        console.print("[yellow]Duplicate URL — existing opportunity kept.[/yellow]")
        raise typer.Exit(code=0)
    console.print(
        f"[green]Intake ok.[/green] opportunity={result.opportunity_id} draft={result.draft_id}"
    )


@app.command("version")
def version_cmd() -> None:
    console.print(__version__)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
