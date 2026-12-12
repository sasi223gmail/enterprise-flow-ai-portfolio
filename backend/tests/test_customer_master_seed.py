from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "seed_customer_master.py"
SPEC = spec_from_file_location("seed_customer_master", SCRIPT)
MODULE = module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_customer_code_uses_first_four_alphanumeric_characters_and_sequence():
    assert MODULE.customer_code("Mars") == "MARS01"
    assert MODULE.customer_code("The Hershey Company") == "THEH01"
    assert MODULE.customer_code("Ferrero") == "FERR01"
    assert MODULE.customer_code("Mondelez International") == "MOND01"


def test_customer_code_supports_multiple_records_with_same_prefix():
    assert MODULE.customer_code("Mars", 2) == "MARS02"
