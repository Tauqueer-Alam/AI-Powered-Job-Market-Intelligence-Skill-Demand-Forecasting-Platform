"""CPU-only all-MiniLM-L6-v2 for the hosted career guide index."""
from hashlib import sha256
from pathlib import Path

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
WEIGHTS = "model_quint8_avx2.onnx"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    f"onnx/{WEIGHTS}": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}


def download_model(directory: Path) -> None:
    """Fetch and verify public model files during the Docker build only."""
    import httpx

    directory.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=90, follow_redirects=True, transport=httpx.HTTPTransport(retries=2)) as client:
        for name, checksum in FILES.items():
            response = client.get(f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}")
            response.raise_for_status()
            if sha256(response.content).hexdigest() != checksum:
                raise ValueError(f"Unexpected MiniLM file checksum for {name}")
            (directory / Path(name).name).write_bytes(response.content)


class MiniLMEncoder:
    def __init__(self, directory: Path):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        self.session = ort.InferenceSession(
            str(directory / WEIGHTS), sess_options=options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts: list[str]):
        import numpy as np

        # Keep peak memory bounded even when new guides are added.
        batches = []
        for start in range(0, len(texts), 4):
            tokens = self.tokenizer.encode_batch(texts[start:start + 4])
            mask = np.asarray([t.attention_mask for t in tokens], dtype=np.int64)
            hidden = self.session.run(None, {
                "input_ids": np.asarray([t.ids for t in tokens], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.asarray([t.type_ids for t in tokens], dtype=np.int64),
            })[0]
            # Mean-pool real tokens and normalize for cosine ranking in FAISS.
            weights = mask[:, :, None].astype(np.float32)
            pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1).clip(min=1)
            batches.append(pooled / np.linalg.norm(pooled, axis=1, keepdims=True).clip(min=1e-12))
        return np.concatenate(batches)


if __name__ == "__main__":
    import sys

    download_model(Path(sys.argv[1]))
