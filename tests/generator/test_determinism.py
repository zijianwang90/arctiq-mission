from __future__ import annotations

import json

from generator.cli import EXPECTED_CHECKSUMS, generate


def test_same_seed_produces_identical_files(generated, tmp_path):
    again = generate(tmp_path)
    assert again["checksums"] == generated.manifest["checksums"]


def test_files_match_committed_checksums(generated):
    """Catches drift across machines and Python versions.

    After an intended change to the generator or config, refresh the
    expectation with ``uv run kestrel-generate --update-expected``.
    """
    expected = json.loads(EXPECTED_CHECKSUMS.read_text(encoding="utf-8"))
    assert generated.manifest["checksums"] == expected


def test_different_seed_changes_data(generated, tmp_path):
    other = generate(tmp_path, seed=generated.manifest["seed"] + 1)
    assert other["checksums"] != generated.manifest["checksums"]


def test_defect_rates_do_not_change_truth(generated, tmp_path):
    config = tmp_path / "config.toml"
    text = (EXPECTED_CHECKSUMS.with_name("config.toml")).read_text(encoding="utf-8")
    config.write_text(text.replace("freight_currency_string = 0.05",
                                   "freight_currency_string = 0.20"), encoding="utf-8")
    other = generate(tmp_path / "out", config=config)
    for name in ("truth/shipments.csv", "truth/order_lines.csv",
                 "reference/month_end_margin.csv"):
        assert other["checksums"][name] == generated.manifest["checksums"][name]
    def shipment_files(manifest):
        return {name: digest for name, digest in manifest["checksums"].items()
                if name.startswith("raw/distribution/shipments/")}
    assert shipment_files(other) != shipment_files(generated.manifest)
