import click
import json
import os
import sys
import subprocess
from datetime import datetime
from pathlib import Path
from .core.bundle import ATFBundleManager
from .adapters.antigravity import AntigravityAdapter
from .adapters.claude import ClaudeCodeAdapter

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

@click.group()
def main():
    """ATF (Agent Thread Format) Command Line Tool."""
    pass

@main.command("info")
@click.argument("bundle_path", type=click.Path(exists=True, dir_okay=False))
def info(bundle_path):
    """Summarizes an ATF bundle."""
    try:
        bundle = ATFBundleManager.load(bundle_path)
        metadata = bundle.metadata
        events = bundle.events
        
        # Calculate statistics
        message_count = sum(1 for e in events if e.type == "message")
        tool_call_count = sum(1 for e in events if e.type == "tool_call")
        tool_result_count = sum(1 for e in events if e.type == "tool_result")
        error_count = sum(1 for e in events if e.type == "error")
        
        total_input_tokens = sum(e.token_usage.input for e in events if e.token_usage and e.token_usage.input is not None)
        total_output_tokens = sum(e.token_usage.output for e in events if e.token_usage and e.token_usage.output is not None)
        
        click.secho(f"=== ATF Bundle Info ===", fg="blue", bold=True)
        click.echo(f"Thread ID:    {metadata.thread_id}")
        click.echo(f"Version:      {metadata.atf_version}")
        click.echo(f"Created At:   {metadata.created_at}")
        click.echo(f"Updated At:   {metadata.updated_at}")
        
        click.secho(f"\n--- Source ---", fg="cyan")
        click.echo(f"Agent:        {metadata.source.agent} (v{metadata.source.agent_version})")
        click.echo(f"Model:        {metadata.source.model}")
        if metadata.source.converter:
            click.echo(f"Converter:    {metadata.source.converter}")
            
        click.secho(f"\n--- Workspace ---", fg="cyan")
        click.echo(f"Root URI:     {metadata.workspace.root_uri}")
        if metadata.workspace.vcs:
            click.echo(f"VCS:          {metadata.workspace.vcs.type} ({metadata.workspace.vcs.branch} @ {metadata.workspace.vcs.commit[:8] if metadata.workspace.vcs.commit else 'N/A'})")
        click.echo(f"Snapshots:    {len(metadata.workspace.snapshots)} files packaged")
        
        click.secho(f"\n--- Event Graph Stats ---", fg="cyan")
        click.echo(f"Total Events: {len(events)}")
        click.echo(f"  - Messages:      {message_count}")
        click.echo(f"  - Tool Calls:    {tool_call_count}")
        click.echo(f"  - Tool Results:  {tool_result_count}")
        click.echo(f"  - Errors:        {error_count}")
        
        # Calculate forks/branches
        parents = [e.parent_id for e in events if e.parent_id]
        forks_count = len(parents) - len(set(parents))
        click.echo(f"Forks/Branches: {forks_count}")
        
        click.secho(f"\n--- Token Usage ---", fg="cyan")
        click.echo(f"Prompt (Input):  {total_input_tokens:,} tokens")
        click.echo(f"Completion (Out): {total_output_tokens:,} tokens")
        click.echo(f"Total:           {total_input_tokens + total_output_tokens:,} tokens")
        
    except Exception as e:
        click.secho(f"Error loading ATF bundle: {str(e)}", fg="red", err=True)

@main.command("validate")
@click.argument("bundle_path", type=click.Path(exists=True, dir_okay=False))
def validate(bundle_path):
    """Validates an ATF bundle structure."""
    try:
        ATFBundleManager.load(bundle_path)
        click.secho("[OK] File is a valid Agent Thread Format (ATF) bundle.", fg="green", bold=True)
    except Exception as e:
        click.secho("[FAIL] Validation Failed:", fg="red", bold=True)
        click.echo(str(e))
        raise click.Abort()

@main.command("convert")
@click.option("--from-agent", type=click.Choice(["antigravity", "claude"]), required=True, help="Source agent type")
@click.option("--session-dir", type=click.Path(exists=True), required=True, help="Source session directory or file path")
@click.option("--output-path", type=click.Path(), required=True, help="Destination .atf file path")
@click.option("--workspace-root", type=click.Path(exists=True, file_okay=False), required=True, help="Path to project workspace root")
def convert(from_agent, session_dir, output_path, workspace_root):
    """Converts a local agent session log to an ATF bundle."""
    try:
        click.echo(f"Converting {from_agent} session from {session_dir}...")
        
        if from_agent == "antigravity":
            AntigravityAdapter.to_atf(
                session_dir=session_dir,
                output_atf_path=output_path,
                workspace_root=workspace_root
            )
        elif from_agent == "claude":
            ClaudeCodeAdapter.to_atf(
                session_dir=session_dir,
                output_atf_path=output_path,
                workspace_root=workspace_root
            )
            
        click.secho(f"[OK] Successfully created ATF bundle: {output_path}", fg="green", bold=True)
    except Exception as e:
        click.secho(f"[FAIL] Conversion Failed: {str(e)}", fg="red", bold=True)
        raise click.Abort()

@main.command("export")
@click.option("--to-agent", type=click.Choice(["antigravity", "claude"]), required=True, help="Destination agent type")
@click.option("--bundle-path", type=click.Path(exists=True, dir_okay=False), required=True, help="Source .atf file path")
@click.option("--output-dir", type=click.Path(), required=True, help="Destination output directory path")
def export(to_agent, bundle_path, output_dir):
    """Exports an ATF bundle back to the native agent format."""
    try:
        click.echo(f"Exporting {bundle_path} to {to_agent} format...")
        
        if to_agent == "antigravity":
            exported_path = AntigravityAdapter.from_atf(
                bundle_path=bundle_path,
                output_dir=output_dir
            )
        elif to_agent == "claude":
            exported_path = ClaudeCodeAdapter.from_atf(
                bundle_path=bundle_path,
                output_dir=output_dir
            )
            
        click.secho(f"[OK] Exported successfully to: {exported_path}", fg="green", bold=True)
    except Exception as e:
        click.secho(f"[FAIL] Export Failed: {str(e)}", fg="red", bold=True)
        raise click.Abort()

@main.command("view")
@click.option("--bundle-path", type=click.Path(exists=True, dir_okay=False), help="Optionally pre-load an ATF file path")
def view(bundle_path):
    """Launches the Streamlit ATF Web Viewer Dashboard."""
    try:
        app_path = Path(__file__).parent / "viewer" / "app.py"
        if not app_path.exists():
            click.secho(f"[FAIL] Viewer application file not found at: {app_path}", fg="red", bold=True)
            raise click.Abort()
            
        click.echo("Launching Streamlit ATF Explorer Dashboard...")
        
        cmd = [sys.executable, "-m", "streamlit", "run", str(app_path)]
        if bundle_path:
            cmd.extend(["--", "--bundle-path", str(Path(bundle_path).resolve())])
            
        # Launch subprocess. Since it blocks terminal, click run command will wait
        subprocess.run(cmd, check=True)
    except KeyboardInterrupt:
        click.echo("\nViewer stopped.")
    except Exception as e:
        click.secho(f"[FAIL] Failed to launch viewer: {e}", fg="red", bold=True)
        raise click.Abort()

@main.command("lint")
@click.argument("bundle_path", type=click.Path(exists=True, dir_okay=False))
def lint(bundle_path):
    """Lints the structural and logical integrity of an ATF bundle."""
    try:
        click.echo(f"Linting {bundle_path}...")
        bundle = ATFBundleManager.load(bundle_path)
        events = bundle.events
        event_ids = {e.event_id for e in events}
        
        warnings = 0
        errors = 0
        
        # 1. Check for orphans
        for e in events:
            if e.parent_id and e.parent_id not in event_ids:
                click.secho(f"  [WARN] Event '{e.event_id}' has parent_id '{e.parent_id}' which does not exist in bundle.", fg="yellow")
                warnings += 1
                
        # 2. Check tool call/result parity
        tool_calls = {e.tool.call_id: e.event_id for e in events if e.type == "tool_call" and e.tool}
        tool_results = {e.tool.call_id for e in events if e.type == "tool_result" and e.tool}
        
        for call_id, event_id in tool_calls.items():
            if call_id not in tool_results:
                click.secho(f"  [WARN] Tool call event '{event_id}' (call_id: {call_id}) does not have a corresponding tool result.", fg="yellow")
                warnings += 1
                
        if errors == 0 and warnings == 0:
            click.secho("[OK] Bundle passes linting without warnings or errors.", fg="green", bold=True)
        else:
            click.secho(f"\nLinting completed: {errors} error(s), {warnings} warning(s).", fg="cyan")
            if errors > 0:
                raise click.Abort()
    except Exception as e:
        click.secho(f"[FAIL] Structural validation failed with error: {e}", fg="red", bold=True)
        raise click.Abort()

@main.command("schema")
@click.option("--output", "-o", type=click.Path(), default="atf-schema.json", help="Destination path for JSON Schema export")
def schema(output):
    """Exports the official JSON Schema for ATF ThreadBundle validation."""
    try:
        from .core.models import ThreadBundle
        schema_dict = ThreadBundle.model_json_schema()
        with open(output, "w", encoding="utf-8") as f:
            json.dump(schema_dict, f, indent=2)
        click.secho(f"[OK] Exported ATF JSON Schema to: {output}", fg="green", bold=True)
    except Exception as e:
        click.secho(f"[FAIL] Failed to generate JSON Schema: {e}", fg="red", bold=True)
        raise click.Abort()

@main.command("handoff")
@click.argument("bundle_path", type=click.Path(exists=True, dir_okay=False))
def handoff(bundle_path):
    """Generates a structured Markdown handoff briefing from an ATF bundle."""
    try:
        from .sdk import load as load_sdk
        thread = load_sdk(bundle_path)
        brief = thread.generate_handoff_brief()
        click.echo(brief)
    except Exception as e:
        click.secho(f"[FAIL] Failed to generate handoff brief: {e}", fg="red", bold=True)
        raise click.Abort()

@main.command("serve-mcp")
def serve_mcp():
    """Runs the ATF Model Context Protocol (MCP) stdio server."""
    try:
        from .mcp_server import ATFMcpServer
        server = ATFMcpServer()
        server.run_stdio()
    except KeyboardInterrupt:
        pass
    except Exception as e:
        click.secho(f"[FAIL] MCP Server exited with error: {e}", fg="red", bold=True, err=True)
        raise click.Abort()

if __name__ == "__main__":
    main()
