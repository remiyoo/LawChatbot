from concurrent.futures import ThreadPoolExecutor

from legalrag.api.db import Database
from legalrag.api.repository import Repository


def test_conversation_crud_cascades_and_preserves_messages(tmp_path) -> None:
    repository = Repository(Database(tmp_path / "var" / "app.db"))
    conversation = repository.create_conversation()
    repository.add_message(conversation["id"], "user", "Câu hỏi")
    repository.add_message(conversation["id"], "assistant", "Câu trả lời")

    loaded = repository.get_conversation(conversation["id"])
    assert loaded is not None
    assert loaded["title"] == "Câu hỏi"
    assert [message["role"] for message in loaded["messages"]] == ["user", "assistant"]
    assert repository.rename_conversation(conversation["id"], "Tên mới")["title"] == "Tên mới"
    assert repository.delete_conversation(conversation["id"])
    assert repository.get_conversation(conversation["id"]) is None


def test_sqlite_wal_supports_concurrent_reads_and_writes(tmp_path) -> None:
    database = Database(tmp_path / "var" / "app.db")
    database.initialize()
    repository = Repository(database)
    conversation = repository.create_conversation()

    def write_message(index: int) -> None:
        repository.add_message(conversation["id"], "user", f"question {index}")

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(write_message, range(32)))
        reads = list(
            executor.map(lambda _: repository.get_conversation(conversation["id"]), range(32))
        )

    assert all(item is not None for item in reads)
    assert len(repository.get_conversation(conversation["id"])["messages"]) == 32
    with database.connect() as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
