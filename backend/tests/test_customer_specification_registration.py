from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "register_customer_quality_specification.py"
SPEC = spec_from_file_location("register_customer_quality_specification", SCRIPT)
MODULE = module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_product_scope_requires_product_code():
    with pytest.raises(ValueError, match="requires --product-code"):
        MODULE.validate_scope("PRODUCT", None)


def test_global_scope_rejects_product_code():
    with pytest.raises(ValueError, match="must not include"):
        MODULE.validate_scope("GLOBAL", "NS-CHIPS")


def test_global_and_product_scopes_are_valid():
    MODULE.validate_scope("GLOBAL", None)
    MODULE.validate_scope("PRODUCT", "NS-CHIPS")
