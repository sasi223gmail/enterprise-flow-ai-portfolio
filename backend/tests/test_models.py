# Paste the Python code below into vi, then save and exit:

import pytest

from enterprise_flow_ai_api import models
from enterprise_flow_ai_api.db.session import Base

EXPECTED_SCHEMAS = (
    "identity",
    "platform",
    "documents",
    "workflow",
    "o2c",
    "s2p",
    "mqt",
    "ai",
    "audit",
)


def test_model_package_exports_shared_base():
    assert models.Base is Base


@pytest.mark.parametrize("schema", EXPECTED_SCHEMAS)
def test_schema_model_packages_are_imported(schema):
    schema_package = getattr(models, schema)
    assert schema_package.__name__ == (f"enterprise_flow_ai_api.models.{schema}")


def test_metadata_naming_convention_is_configured():
    convention = Base.metadata.naming_convention

    assert convention["pk"] == "pk_%(table_name)s"
    assert convention["uq"] == "uq_%(table_name)s_%(column_0_N_name)s"
    assert convention["ck"] == "ck_%(table_name)s_%(constraint_name)s"
    assert convention["ix"] == "ix_%(table_name)s_%(column_0_N_name)s"
    assert convention["fk"] == (
        "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s"
    )
