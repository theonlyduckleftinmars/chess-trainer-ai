import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

Infer = Callable[
    [NDArray[np.float32], NDArray[np.int64], NDArray[np.int64]], NDArray[np.float32]
]


def open_model(path: Path, threads: int = 1) -> Infer:
    """One ONNX file as a function from boards and rating groups to one logit per move,
    on the CPU like the app's worker. ONNX Runtime 1.32 sends usage events to Microsoft
    on Linux unless told not to before it is imported.
    """
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    import onnxruntime as ort

    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(
        str(path), options, providers=["CPUExecutionProvider"]
    )

    def infer(
        boards: NDArray[np.float32],
        self_buckets: NDArray[np.int64],
        oppo_buckets: NDArray[np.int64],
    ) -> NDArray[np.float32]:
        (logits,) = session.run(
            ["logits"],
            {"boards": boards, "elo_self": self_buckets, "elo_oppo": oppo_buckets},
        )
        return np.asarray(logits, dtype=np.float32)

    return infer
