"""The observed NVIDIA driver version is recorded in NVIDIA's public form on every host."""

from __future__ import annotations

import pytest

from scenelab.workers.gpu import normalise_nvidia_driver


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("31.0.15.4630", "546.30"),  # Windows WMI four-part form
        ("546.30", "546.30"),  # Windows nvidia-smi
        (" 546.30\n", "546.30"),
        ("580.95.05", "580.95.05"),  # Linux nvidia-smi keeps its third part
        ("TEST", "TEST"),
    ],
)
def test_driver_versions_normalise_to_the_public_form(raw, expected):
    assert normalise_nvidia_driver(raw) == expected
