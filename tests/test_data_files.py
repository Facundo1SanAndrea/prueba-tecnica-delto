from pathlib import Path

import pytest

from nimbo.config import PROJECT_ROOT

FAQ_DIR = PROJECT_ROOT / "data" / "faq"

# Each FAQ file must start with the title of its own topic. This catches
# files whose contents got swapped (it already happened once in this repo).
EXPECTED_FAQ_TITLES = {
    "atencion.md": "# Atención al cliente",
    "seguridad.md": "# Seguridad",
    "tarjetas.md": "# Tarjetas",
    "transferencias.md": "# Transferencias",
}


@pytest.mark.parametrize(("filename", "expected_title"), EXPECTED_FAQ_TITLES.items())
def test_faq_file_starts_with_its_title(filename: str, expected_title: str) -> None:
    path: Path = FAQ_DIR / filename

    first_line = path.read_text(encoding="utf-8").splitlines()[0].strip()

    assert first_line == expected_title


def test_faq_folder_has_exactly_the_expected_files() -> None:
    assert {p.name for p in FAQ_DIR.glob("*.md")} == set(EXPECTED_FAQ_TITLES)
