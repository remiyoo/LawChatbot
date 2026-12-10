"""Disk cache behavior tests."""

from legalrag.generation.cache import cached, configure_cache


def test_cache_hits_and_argument_changes_miss(tmp_path) -> None:
    configure_cache(tmp_path, enabled=True)
    calls = []

    @cached("test")
    def request(model, messages, temperature=0):
        calls.append((model, messages, temperature))
        return len(calls)

    assert request("local-model", [{"role": "user", "content": "hello"}]) == 1
    assert request("local-model", [{"role": "user", "content": "hello"}]) == 1
    assert request("local-model", [{"role": "user", "content": "hello"}], temperature=0.1) == 2
    assert len(calls) == 2
    configure_cache(tmp_path, enabled=False)
