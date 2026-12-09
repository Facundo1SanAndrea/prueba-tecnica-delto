def main() -> None:
    """Entry point of `uv run nimbo`: the terminal chat."""
    # Imported here so that importing the package does not load the whole app.
    from nimbo.channels.terminal import main as terminal_main

    terminal_main()
