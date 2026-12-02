"""Shared exact dependencies must resolve in every standalone Cargo consumer."""
import tomllib
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ZEROIZE_MANIFESTS = (
    "crates/hoyadb-bindings/Cargo.toml",
    "crates/hoyadb-storage-sqlite/Cargo.toml",
    "spikes/cross-platform/native/Cargo.toml",
    "spikes/storage-browser/Cargo.toml",
)
ZEROIZE_LOCKS = (
    "Cargo.lock",
    "benchmarks/native/Cargo.lock",
    "crates/hoyadb-native/Cargo.lock",
    "crates/hoyadb-web/Cargo.lock",
    "examples/Cargo.lock",
    "spikes/cross-platform/native/Cargo.lock",
    "spikes/storage-browser/Cargo.lock",
)


def load(relative):
    return tomllib.loads((ROOT / relative).read_text())


class SharedDependencyPins(unittest.TestCase):
    def test_zeroize_exact_pins_agree_across_shared_consumers(self):
        expected = load("crates/hoyadb-storage-sqlite/Cargo.toml")["dependencies"]["zeroize"]
        self.assertTrue(expected.startswith("="), "the reviewed zeroize version must stay exact")
        for manifest in ZEROIZE_MANIFESTS:
            with self.subTest(manifest=manifest):
                self.assertEqual(load(manifest)["dependencies"]["zeroize"], expected)

    def test_zeroize_locks_agree_with_the_shared_adapter(self):
        expected = load("crates/hoyadb-storage-sqlite/Cargo.toml")["dependencies"]["zeroize"][1:]
        reference = next(package for package in load("Cargo.lock")["package"] if package["name"] == "zeroize")
        self.assertEqual(reference["version"], expected)
        for lock in ZEROIZE_LOCKS:
            with self.subTest(lock=lock):
                packages = [package for package in load(lock)["package"] if package["name"] == "zeroize"]
                self.assertEqual(packages, [reference])


if __name__ == "__main__":
    unittest.main()
