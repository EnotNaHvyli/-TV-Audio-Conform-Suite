import os
import sys

import numpy as np
import pytest

# Add src to path for test execution
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from downmix_dsp import downmix_51_to_20


def test_downmix_basic():
    # 5.1 input: 1 sample
    # L=1, R=1, C=1, LFE=1, Ls=1, Rs=1
    input_signal = np.array([[1.0, 1.0, 1.0, 1.0, 1.0, 1.0]], dtype=np.float32)
    # L = 1*1 + 0.707*1 + 0.707*1 = 2.414
    # R = 1*1 + 0.707*1 + 0.707*1 = 2.414

    output = downmix_51_to_20(input_signal)

    expected = np.array([[2.41421356, 2.41421356]], dtype=np.float32)
    assert np.allclose(output, expected, atol=1e-6)

def test_lfe_enabled():
    input_signal = np.array([[1.0, 1.0, 1.0, 1.0, 1.0, 1.0]], dtype=np.float32)

    # Custom pan to include LFE
    pan = {'C': 0.707, 'Ls': 0.707, 'Rs': 0.707, 'LFE': 0.5}
    output = downmix_51_to_20(input_signal, lfe_enabled=True, pan_coefficients=pan)

    # L = 1*1 + 0.707*1 + 0.5*1 + 0.707*1 = 2.914
    expected = np.array([[2.914, 2.914]], dtype=np.float32)
    assert np.allclose(output, expected, atol=1e-3)

def test_invalid_input():
    # Too few channels
    input_signal = np.array([[1.0, 1.0]], dtype=np.float32)
    with pytest.raises(ValueError):
        downmix_51_to_20(input_signal)

def test_nan_input():
    input_signal = np.array([[1.0, np.nan, 1.0, 1.0, 1.0, 1.0]], dtype=np.float32)
    with pytest.raises(ValueError):
        downmix_51_to_20(input_signal)

def test_downmix_side_surrounds():
    # Side surrounds (Ls=1, Rs=1)
    # L = 1 * 0.70710678118 = 0.70710678118
    # R = 1 * 0.70710678118 = 0.70710678118
    input_signal = np.array([[0.0, 0.0, 0.0, 0.0, 1.0, 1.0]], dtype=np.float32)
    output = downmix_51_to_20(input_signal)
    expected = np.array([[0.70710678, 0.70710678]], dtype=np.float32)
    assert np.allclose(output, expected, atol=1e-6)

def test_preserve_safe_export():
    # Test high amplitude signal that exceeds 1.0, ensuring no limiter applied.
    # L=1, R=1, C=1, Ls=1, Rs=1 -> Sums to ~2.414, should not be clipped.
    input_signal = np.array([[1.0, 1.0, 1.0, 0.0, 1.0, 1.0]], dtype=np.float32)
    output = downmix_51_to_20(input_signal)
    assert output[0, 0] > 1.0
    assert np.allclose(output, np.array([[2.41421356, 2.41421356]], dtype=np.float32), atol=1e-6)
