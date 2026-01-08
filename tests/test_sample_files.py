"""Validate sample data files used for unit tests.

These quick smoke-tests ensure the sample payloads that mimic the attributes
of the Solcast PV forecast and the EPEX spot price sensors did not get moved
or corrupted. They intentionally avoid external dependencies like `PyYAML`
so that they run even in bare environments.
"""

from pathlib import Path


SAMPLE_DIR = Path(__file__).parent / "fixtures" / "sample_files"

PV_FILE = SAMPLE_DIR / "sensor.solcast_pv_forecast_forecast_today.attributes.detailedHourly.txt"
PRICE_FILE = SAMPLE_DIR / "sensor.epex_spot_data_price.attributes.data.txt"


def test_sample_files_exist():
    """Both sample files should exist in the repository."""
    assert PV_FILE.exists(), f"Missing PV sample file at {PV_FILE}"
    assert PRICE_FILE.exists(), f"Missing price sample file at {PRICE_FILE}"


def test_pv_sample_contains_hourly_data():
    """The PV forecast sample must include the `detailedHourly` section."""
    content = PV_FILE.read_text()
    assert "detailedHourly:" in content, "Expected 'detailedHourly:' header missing"
    assert "pv_estimate:" in content, "Expected 'pv_estimate:' keys missing in hourly list"


def test_price_sample_contains_prices():
    """The price forecast sample must include a list of hourly prices."""
    content = PRICE_FILE.read_text()
    assert "price_per_kwh:" in content, "Expected 'price_per_kwh:' entries missing"