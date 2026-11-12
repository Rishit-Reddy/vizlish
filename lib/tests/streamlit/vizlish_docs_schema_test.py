"""Tests for the generated JSON Schema of study.yaml."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from vizlish._docs import schema

_ROOT = Path(__file__).resolve().parents[3]


def test_schema_shape():
    result = schema.schema()
    assert result["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert result["additionalProperties"] is False
    assert result["required"] == ["vizlish", "page"]
    assert result["properties"]["vizlish"]["const"] == 1


def test_tagged_unions_are_one_of_with_const_tags():
    source = schema.schema()["properties"]["sources"]["additionalProperties"]
    kinds = [m["properties"]["kind"]["const"] for m in source["oneOf"]]
    assert kinds == ["volume", "labels", "table", "map", "colormap"]


def test_shorthand_models_accept_text():
    title = schema.schema()["properties"]["page"]["properties"]["title"]
    assert {"type": "string"} in title["oneOf"]


def test_licence_alias_is_allowed():
    credits_schema = schema.schema()["properties"]["page"]["properties"]["credits"]
    assert "licence" in credits_schema["properties"]


@pytest.mark.parametrize("study", ["facets", "gwas", "page", "t2d_organ", "t2d_voxel"])
def test_examples_validate(study):
    jsonschema = pytest.importorskip("jsonschema")
    data = yaml.safe_load(
        (_ROOT / "examples" / study / "study.yaml").read_text(encoding="utf-8")
    )
    jsonschema.Draft202012Validator(schema.schema()).validate(data)


def test_schema_rejects_unknown_keys():
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(schema.schema())
    assert not validator.is_valid({"vizlish": 1, "page": {"title": "T"}, "oops": 1})
