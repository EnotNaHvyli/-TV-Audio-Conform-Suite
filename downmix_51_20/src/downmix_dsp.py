import numpy as np


def downmix_51_to_20(
    input_51: np.ndarray,
    lfe_enabled: bool = False,
    pan_coefficients: dict | None = None,
) -> np.ndarray:
    """
    Downmix 5.1 (L, R, C, LFE, Ls, Rs) to 2.0 (L, R).
    Requirements:
    - Explicit pan matrix (coeffs can be customized).
    - LFE off by default.
    - Preserve/Safe Export (no auto-limiter).
    - Rigid finiteness validation using math.isfinite/np.isfinite.
    - No _Library dependency.
    """
    if input_51.ndim != 2 or input_51.shape[1] != 6:
        raise ValueError("Input must be [samples, 6] channels (L, R, C, LFE, Ls, Rs)")

    # 1. Strict finiteness check
    if not np.all(np.isfinite(input_51)):
        raise ValueError("Input data contains NaN or Inf")

    # 2. Pan Matrix Configuration (L, R, C, LFE, Ls, Rs)
    # Default values based on standard ITU downmix
    # Note: Coefficients are explicit float values.
    pan = pan_coefficients or {
        'C': 0.70710678118,  # -3dB
        'Ls': 0.70710678118, # -3dB
        'Rs': 0.70710678118, # -3dB
        'LFE': 0.0
    }

    if not lfe_enabled:
        pan['LFE'] = 0.0

    # Matrix Construction:
    # Row 0 (Left Out):  L + C*panC + Ls*panLs
    # Row 1 (Right Out): R + C*panC + Rs*panRs
    pan_matrix = np.array([
        [1.0, 0.0, pan['C'], pan['LFE'], pan['Ls'], 0.0],
        [0.0, 1.0, pan['C'], pan['LFE'], 0.0, pan['Rs']]
    ], dtype=np.float32)

    # 3. Apply matrix
    output_20 = np.dot(input_51, pan_matrix.T)

    # 4. Final finiteness check (Safe Export policy: no limiter/clipping here)
    if not np.all(np.isfinite(output_20)):
        raise ValueError("Output data contains NaN or Inf")

    return output_20.astype(np.float32)
