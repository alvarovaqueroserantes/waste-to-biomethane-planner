"""Tests for the S1 country-pack loader."""
from __future__ import annotations

import pytest

from src.agentic_layer.services.country_pack import (
    CountryPack,
    CountryPackUnapprovedError,
    has_approved_pack,
    list_approved_packs,
    list_draft_packs,
    load_country_pack,
    pack_path,
    reset_cache,
)


@pytest.fixture(autouse=True)
def _clean_caches():
    reset_cache()
    yield
    reset_cache()


# ── Happy path ───────────────────────────────────────────────────────────────


def test_my_pack_loads():
    pack = load_country_pack("MY")
    assert isinstance(pack, CountryPack)
    assert pack.country_iso2 == "MY"
    assert pack.country_name == "CountryA"
    assert pack.schema_version == "1.0.0"
    assert pack.is_overlay is False


def test_my_currency():
    pack = load_country_pack("MY")
    assert pack.currency.iso == "MYR"
    assert pack.currency.eur_local_exchange_rate == 4.70


def test_my_border_pair_with_countryc():
    pack = load_country_pack("MY")
    sg = pack.border_with("SG")
    assert sg is not None
    assert sg.border_latitude == 1.45


def test_my_no_border_with_unknown():
    pack = load_country_pack("MY")
    assert pack.border_with("BR") is None


def test_my_languages():
    pack = load_country_pack("MY")
    assert pack.languages.primary.code == "ms"
    assert pack.languages.primary.name == "Bahasa Melayu"
    assert set(s.code for s in pack.languages.secondary) == {"en", "zh", "ta", "hi"}
    assert "ms" in pack.languages.all_codes()
    assert "zh" in pack.languages.all_codes()


# ── Registries ───────────────────────────────────────────────────────────────


def test_my_registry_count():
    pack = load_country_pack("MY")
    ids = sorted(r.id for r in pack.registries)
    assert ids == ["agencys", "bodya", "bodyb", "bodyc", "bodyd"]


def test_my_registry_pome_filter():
    pack = load_country_pack("MY")
    # BODYB, BODYA, AGENCYS explicitly cover pome; BODYC + BODYD cover all
    pome_registries = pack.registries_for("pome")
    assert len(pome_registries) == 5


def test_my_registry_poultry_filter():
    pack = load_country_pack("MY")
    # Only BODYC + BODYD (multi-category) cover poultry
    poultry_registries = pack.registries_for("poultry")
    assert set(r.id for r in poultry_registries) == {"bodyc", "bodyd"}


def test_my_agencys_conversion_block():
    pack = load_country_pack("MY")
    agencys = pack.registry_by_id("agencys")
    assert agencys is not None
    assert agencys.conversion["pome_density_t_per_m3"] == 1.0
    assert agencys.conversion["pome_per_ffb"] == 0.65
    assert agencys.conversion["operating_hours_per_day"] == 16


def test_my_match_thresholds_uniform():
    pack = load_country_pack("MY")
    for reg in pack.registries:
        assert reg.match.haversine_threshold_km == 0.5
        assert reg.match.name_jaccard_threshold == 0.6


# ── Categories ───────────────────────────────────────────────────────────────


def test_my_six_categories():
    pack = load_country_pack("MY")
    assert set(pack.categories.keys()) == {
        "pome", "poultry", "food_waste",
        "municipal_organic", "agro_industrial", "horeca_basin",
    }


def test_my_pome_isic():
    pack = load_country_pack("MY")
    assert pack.factors_for("pome").isic == "1030"


def test_my_pome_sentinel_bands():
    pack = load_country_pack("MY")
    bands = pack.factors_for("pome").sentinel2_size_bands
    assert len(bands) == 5
    assert bands[0]["max_ha"] == 2.0
    assert bands[0]["ffb_t_per_hour"] == 15.0
    assert bands[-1]["ffb_t_per_hour"] == 75.0


def test_my_pome_biogas_to_ffb():
    pack = load_country_pack("MY")
    biogas = pack.factors_for("pome").biogas_to_ffb
    assert biogas["ffb_t_per_hour_per_mw"] == 30.0


def test_my_horeca_density_coefficients():
    pack = load_country_pack("MY")
    coeffs = pack.factors_for("horeca_basin").density_coefficients
    assert coeffs["restaurant_kg_per_day"] == 25.0
    assert coeffs["hotel_kg_per_room_per_day"] == 1.2


# ── Unknown country blocks ───────────────────────────────────────────────────


def test_unknown_country_raises():
    with pytest.raises(CountryPackUnapprovedError) as exc_info:
        load_country_pack("BR")
    assert "BR" in str(exc_info.value)
    assert "approve_country_pack.py BR" in str(exc_info.value)


def test_unknown_country_message_includes_draft_hint_when_draft_exists(tmp_path, monkeypatch):
    """When `_drafts/<ISO2>.yaml` exists, the error message points at it."""
    # Synthesise a fake draft for `XX`
    from src.agentic_layer.services import country_pack as pack_module
    drafts = pack_module._packs_dir() / "_drafts"
    drafts.mkdir(parents=True, exist_ok=True)
    fake_draft = drafts / "XX.yaml"
    fake_draft.write_text("schema_version: '1.0.0'\n", encoding="utf-8")
    try:
        with pytest.raises(CountryPackUnapprovedError) as exc_info:
            load_country_pack("XX")
        assert "draft exists" in str(exc_info.value)
        assert exc_info.value.has_draft is True
    finally:
        fake_draft.unlink(missing_ok=True)


def test_empty_country_iso_blocks():
    with pytest.raises(CountryPackUnapprovedError):
        load_country_pack("")


# ── Listing helpers ──────────────────────────────────────────────────────────


def test_list_approved_includes_my():
    assert "MY" in list_approved_packs()


def test_has_approved_pack_for_my():
    assert has_approved_pack("MY") is True


def test_has_approved_pack_false_for_unknown():
    assert has_approved_pack("BR") is False


def test_list_draft_packs_returns_tuple():
    drafts = list_draft_packs()
    assert isinstance(drafts, tuple)


# ── Path resolution ──────────────────────────────────────────────────────────


def test_pack_path_normalises_lowercase():
    p = pack_path("my")
    assert p.name == "MY.yaml"


def test_pack_path_drafts():
    p = pack_path("BR", in_drafts=True)
    assert p.parent.name == "_drafts"
    assert p.name == "BR.yaml"


def test_pack_path_overrides():
    p = pack_path("MY", in_overrides=True)
    assert p.parent.name == "_overrides"


# ── Cache behavior ───────────────────────────────────────────────────────────


def test_load_country_pack_is_cached():
    a = load_country_pack("MY")
    b = load_country_pack("MY")
    assert a is b   # LRU-cached


def test_reset_cache_drops_singleton():
    a = load_country_pack("MY")
    reset_cache()
    b = load_country_pack("MY")
    assert a is not b
