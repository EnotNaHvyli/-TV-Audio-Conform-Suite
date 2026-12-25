import numpy as np


def downmix_51_to_20(input_51: np.ndarray) -> np.ndarray:
    """
    Downmix 5.1 (L, R, C, LFE, Ls, Rs) to 2.0 (L, R).
    Requirements:
    - Explicit pan matrix
    - LFE off by default
    - Preserve/Safe Export (no auto-limiter)
    - math.isfinite checks
    - No _Library dependency
    """
    if input_51.ndim != 2 or input_51.shape[1] != 6:
        raise ValueError("Input must be [samples, 6] channels (L, R, C, LFE, Ls, Rs)")

    # 1. Check finiteness
    if not np.all(np.isfinite(input_51)):
        raise ValueError("Input data contains NaN or Inf")

    # 2. Pan Matrix (5.1 -> 2.0)
    # L = 1.0*L + 0.707*C + 0.707*Ls
    # R = 1.0*R + 0.707*C + 0.707*Rs
    # LFE is ignored

    pan_matrix = np.array([
        [1.0, 0.0, 0.707, 0.0, 0.707, 0.0],
        [0.0, 1.0, 0.707, 0.0, 0.0, 0.707]
    ])

    # 3. Apply matrix
    output_20 = np.dot(input_51, pan_matrix.T)

    # 4. Final finiteness check
    if not np.all(np.isfinite(output_20)):
        raise ValueError("Output data contains NaN or Inf")

    return output_20.astype(np.float32)
