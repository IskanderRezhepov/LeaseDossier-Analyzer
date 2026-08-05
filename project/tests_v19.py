from pathlib import Path
from tempfile import TemporaryDirectory

from app.services.folder_batch import BatchItem, apply_folder_identity_fallback, source_folder_iin_bin
from app.services.production_hardening import apply_production_hardening


def base_result():
    return {
        "client": {"name": "ТОО «Тестовый клиент»", "iin_bin": None},
        "documents": [{"fields": [], "tables": [], "warnings": [], "page_texts": []}],
        "analysis": {},
    }


def test_folder_identity_is_preserved_even_when_checksum_is_not_confirmed():
    with TemporaryDirectory() as td:
        root = Path(td)
        client_folder = root / "120140017100"
        client_folder.mkdir()
        source = client_folder / "contract.pdf"
        source.touch()
        result = base_result()
        item = BatchItem(source=source, result=result)
        assert source_folder_iin_bin(source, root) == "120140017100"
        apply_folder_identity_fallback(item, root)
        apply_production_hardening(result)
        assert result["client"]["iin_bin"] == "120140017100"
        assert result["analysis"]["quality_pipeline_version"] == "19.0"
        messages = [str(w.get("message_ru") or w.get("message")) for w in result["documents"][0]["warnings"]]
        assert not any("контрольная сумма" in m.casefold() for m in messages)
        assert not any("не найден" in m.casefold() and "иин/бин клиента" in m.casefold() for m in messages)


def test_existing_document_identity_wins_over_folder_name():
    with TemporaryDirectory() as td:
        root = Path(td)
        client_folder = root / "120140017100"
        client_folder.mkdir()
        source = client_folder / "contract.pdf"
        source.touch()
        result = base_result()
        result["client"]["iin_bin"] = "230640029254"
        item = BatchItem(source=source, result=result)
        apply_folder_identity_fallback(item, root)
        assert result["client"]["iin_bin"] == "230640029254"


def test_explicit_filter_can_supply_missing_identity():
    with TemporaryDirectory() as td:
        root = Path(td)
        source = root / "contract.pdf"
        source.touch()
        result = base_result()
        item = BatchItem(source=source, result=result)
        apply_folder_identity_fallback(item, root, "030412650123")
        assert result["client"]["iin_bin"] == "030412650123"
        assert result["client"]["iin_bin_source"] == "explicit_filter"


if __name__ == "__main__":
    test_folder_identity_is_preserved_even_when_checksum_is_not_confirmed()
    test_existing_document_identity_wins_over_folder_name()
    test_explicit_filter_can_supply_missing_identity()
    print("v19 tests passed")
