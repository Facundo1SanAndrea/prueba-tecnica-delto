from nimbo.config import data_dir, load_env


def main() -> None:
    """Setup check: load .env and show where the data is read from. No API calls."""
    load_env()
    directory = data_dir()
    clients_file = directory / "clientes.json"
    print(f"Data directory: {directory}")
    print(f"clientes.json: {'found' if clients_file.is_file() else 'NOT found'}")
