from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from .validators import validate_iin_bin, validate_vin

BCC_PATTERNS = (
    "bcc leasing", "бисиcи лизинг", "бисиси лизинг", "банк центркредит",
    "АО «БИ-СИ-СИ ЛИЗИНГ»", "АО \"БИ-СИ-СИ ЛИЗИНГ\"",
)
CLIENT_FIELD_PRIORITY = (
    "lessee_name", "borrower_name", "principal_name", "customer_name",
    "recipient_name", "subsidy_recipient_name", "gps_customer",
)
CLIENT_ID_PRIORITY = (
    "lessee_iin_bin", "borrower_iin_bin", "principal_iin_bin",
    "customer_iin_bin", "recipient_iin_bin", "recipient_bin",
    "subsidy_recipient_bin", "gps_customer_iin_bin",
)
CONTRACT_FIELDS = {
    "contract_number", "agreement_number", "lease_contract_number",
    "purchase_contract_number", "linked_purchase_contract", "act_number",
    "policy_number", "insurance_policy_number", "guarantee_number",
}
VIN_KEYS = ("vin", "номер кузова", "кузов", "шасси", "chassis")
EQUIPMENT_TABLE_NAMES = {
    "asset_vin_rows", "equipment_rows", "vehicles", "transport_rows",
    "financing_objects", "asset_rows", "equipment",
}


def _text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _digits(value: Any) -> str:
    return re.sub(r"\D", "", str(value or ""))


def _is_bcc(value: Any) -> bool:
    low = _text(value).casefold()
    return low == "bcc" or any(token.casefold() in low for token in BCC_PATTERNS)


def _valid_party_name(value: Any) -> bool:
    text = _text(value).strip(" ,.;:-")
    if not text or _is_bcc(text) or text.casefold() in {
        "не определён", "не определено", "лизингополучатель", "клиент",
    }:
        return False
    letters = sum(ch.isalpha() for ch in text)
    if letters < 3 or len(text) > 180:
        return False
    if re.search(r"\b(?:далее именуем|определение термин|участник сделки)\b", text, re.I):
        return False
    return True


def _warn(document: dict, field: str, message: str, severity: str = "medium") -> None:
    warnings = document.setdefault("warnings", [])
    normalized = _text(message).casefold()
    for existing in warnings:
        existing_message = existing.get("message_ru") or existing.get("message") if isinstance(existing, dict) else existing
        if _text(existing_message).casefold() == normalized:
            return
    warnings.append({"severity": severity, "field": field, "message": message, "message_ru": message})


def _iter_fields(result: dict):
    for document in result.get("documents", []):
        for item in document.get("fields", []):
            yield document, item


def normalize_contract_number(value: Any) -> str:
    text = _text(value)
    text = re.sub(r"(?i)\s+(?:от|dated)\s*$", "", text)
    text = re.sub(r"\s*([/\\-])\s*", r"\1", text)
    text = re.sub(r"[,:;]+$", "", text).strip()
    # Join an OCR line break before a short numeric suffix.
    text = re.sub(r"([/\-])\s+(\d{1,4})$", r"\1\2", text)
    return text


def harden_contract_numbers(result: dict) -> None:
    for document, item in _iter_fields(result):
        if str(item.get("name") or "").lower() not in CONTRACT_FIELDS:
            continue
        value = item.get("value")
        if isinstance(value, list):
            cleaned = [normalize_contract_number(v) for v in value]
            item["value"] = [v for v in dict.fromkeys(cleaned) if v]
        elif value not in (None, ""):
            cleaned = normalize_contract_number(value)
            if cleaned and cleaned != value:
                item.setdefault("original_value", value)
                item["value"] = cleaned
                item["normalized_value"] = cleaned
                item["status"] = "corrected"


def harden_client_identity(result: dict) -> None:
    client = result.setdefault("client", {})
    current_name = client.get("name")
    current_id = _digits(client.get("iin_bin"))

    names: list[tuple[int, str]] = []
    ids: list[tuple[int, str]] = []
    for document, item in _iter_fields(result):
        name = str(item.get("name") or "").lower()
        status = str(item.get("status") or "")
        if status in {"rejected", "candidate"}:
            continue
        if name in CLIENT_FIELD_PRIORITY and _valid_party_name(item.get("value")):
            score = len(CLIENT_FIELD_PRIORITY) - CLIENT_FIELD_PRIORITY.index(name)
            names.append((score, _text(item.get("value"))))
        if name in CLIENT_ID_PRIORITY:
            identifier = _digits(item.get("value"))
            if len(identifier) == 12:
                score = len(CLIENT_ID_PRIORITY) - CLIENT_ID_PRIORITY.index(name)
                ids.append((score, identifier))

    if not _valid_party_name(current_name) and names:
        client["name"] = sorted(names, reverse=True)[0][1]
    elif _is_bcc(current_name):
        client["name"] = sorted(names, reverse=True)[0][1] if names else None

    if len(current_id) != 12 and ids:
        client["iin_bin"] = sorted(ids, reverse=True)[0][1]
    elif len(current_id) == 12:
        client["iin_bin"] = current_id

    if not _valid_party_name(client.get("name")):
        for document in result.get("documents", []):
            _warn(document, "Клиент", "Наименование клиента не подтверждено в реквизитах документа.", "high")

    identifier = _digits(client.get("iin_bin"))
    if len(identifier) != 12:
        for document in result.get("documents", []):
            _warn(document, "ИИН/БИН клиента", "ИИН/БИН клиента не найден или содержит не 12 цифр.", "high")
    else:
        # Keep a structurally valid 12-digit identifier even when the checksum
        # cannot be confirmed. Real source systems and historical datasets may
        # contain legacy/synthetic identifiers. Checksum is advisory and must
        # never erase a value that is explicitly present in the document or
        # supplied by the client-folder name.
        validation = validate_iin_bin(identifier)
        client["iin_bin_validation"] = validation
        client["iin_bin"] = identifier
        if not validation.get("valid"):
            client["iin_bin_validation_note"] = (
                "Формат 12 цифр подтверждён; контрольная сумма не подтверждена. "
                "Значение сохранено по документу/папке и не блокирует результат."
            )


def _decimal(value: Any) -> Decimal | None:
    text = _text(value).replace("\u00a0", " ")
    text = re.sub(r"[^0-9,.-]", "", text.replace(" ", ""))
    if not text:
        return None
    if text.count(",") == 1 and text.count(".") == 0:
        text = text.replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _row_meaningful(row: dict) -> bool:
    blob = " ".join(_text(v) for v in row.values())
    if not blob or re.search(r"\b(?:doc id|подписант|руководитель|итого|всего)\b", blob, re.I):
        return False
    keys = {str(k).casefold() for k in row}
    values = [_text(v) for v in row.values() if _text(v)]
    signals = 0
    if any(any(t in k for t in (
        "модель", "марка", "производ", "вид техник", "наименование",
        "model", "brand", "manufacturer", "equipment_name", "asset_type", "vehicle_type"
    )) for k in keys):
        if any(re.search(r"[A-Za-zА-Яа-я]\w{2,}", v) for v in values):
            signals += 1
    if any("колич" in k or k in {"qty", "quantity", "count"} for k in keys):
        signals += 1
    if any(any(t in k for t in (
        "цен", "стоим", "сумм", "price", "amount", "unit_price", "total_amount"
    )) for k in keys):
        signals += 1
    if any(any(t in k for t in ("vin", "шасси", "серийн", "serial", "chassis")) for k in keys):
        signals += 1
    return signals >= 2


def harden_equipment_tables(result: dict) -> None:
    for document in result.get("documents", []):
        for table in document.get("tables", []):
            name = str(table.get("name") or "").casefold()
            if name not in EQUIPMENT_TABLE_NAMES and not any(t in name for t in ("equipment", "asset", "vehicle", "transport", "техник")):
                continue
            rows = [r for r in table.get("rows", []) if isinstance(r, dict)]
            cleaned: list[dict] = []
            seen: set[tuple] = set()
            for row in rows:
                if not _row_meaningful(row):
                    continue
                # Remove obvious numeric spill from model names.
                for key in list(row):
                    if any(t in str(key).casefold() for t in ("модель", "марка", "наименование")):
                        value = _text(row.get(key))
                        value = re.sub(r"\s+\d{1,3}(?=\s*$)", "", value) if re.search(r"[A-Za-zА-Яа-я]", value) else value
                        row[key] = value
                signature = tuple((str(k), _text(v).casefold()) for k, v in sorted(row.items()) if str(k) not in {"page", "confidence", "status"})
                if signature in seen:
                    continue
                seen.add(signature)
                # Arithmetic validation.
                quantity = next((_decimal(v) for k, v in row.items() if any(t in str(k).casefold() for t in ("колич", "quantity", "qty", "count"))), None)
                unit_price = next((_decimal(v) for k, v in row.items() if any(t in str(k).casefold() for t in ("цена", "unit_price", "unit price")) and "общ" not in str(k).casefold()), None)
                total = next((_decimal(v) for k, v in row.items() if any(t in str(k).casefold() for t in ("общая стоимость", "итоговая стоимость", "сумма", "total_amount", "total amount"))), None)
                if quantity and unit_price and total:
                    tolerance = max(Decimal("1"), abs(total) * Decimal("0.001"))
                    if abs(quantity * unit_price - total) > tolerance:
                        row["status"] = "Требует проверки"
                        row["validation_message"] = "Количество × цена не равно общей стоимости."
                        _warn(document, "Техника", "Количество × цена не равно общей стоимости в строке техники.", "high")
                cleaned.append(row)
            table["rows"] = cleaned




def _document_full_text(document: dict) -> str:
    parts: list[str] = []
    for page in document.get("page_texts", []):
        if isinstance(page, dict):
            parts.append(str(page.get("text") or ""))
        else:
            parts.append(str(page or ""))
    for item in document.get("fields", []):
        parts.extend([str(item.get("quote") or ""), str(item.get("raw_value") or "")])
    return "\n".join(parts)


def _equipment_rows(document: dict) -> list[dict]:
    rows: list[dict] = []
    for table in document.get("tables", []):
        name = str(table.get("name") or "").casefold()
        if name in EQUIPMENT_TABLE_NAMES or any(token in name for token in ("equipment", "asset", "vehicle", "transport", "техник")):
            rows.extend(row for row in table.get("rows", []) if isinstance(row, dict))
    return rows


def _asset_table(rows: list[dict], note: str) -> dict:
    return {
        "name": "asset_vin_rows",
        "label_ru": "Техника / транспорт",
        "columns": [
            {"key": "equipment_type", "label_ru": "Вид техники"},
            {"key": "equipment_name", "label_ru": "Наименование"},
            {"key": "model", "label_ru": "Модель / комплектация"},
            {"key": "manufacture_year", "label_ru": "Год выпуска"},
            {"key": "vin", "label_ru": "VIN"},
            {"key": "engine_model", "label_ru": "Модель двигателя"},
            {"key": "quantity", "label_ru": "Количество"},
            {"key": "unit_price_kzt", "label_ru": "Цена за единицу, тенге"},
            {"key": "total_amount_kzt", "label_ru": "Стоимость, тенге"},
            {"key": "page", "label_ru": "Страница"},
        ],
        "rows": rows,
        "row_count": len(rows),
        "notes": note,
        "confidence": 0.98,
    }


def recover_single_specification_equipment(result: dict) -> None:
    """Recover one multiline specification row at the final JSON stage.

    Some PDF tables are flattened into text and later enrichment replaces the
    earlier table.  This final-stage recovery is deliberately conservative: it
    runs only when no useful equipment row survived, the document contains an
    explicit specification header, a recognised manufacturer/model, quantity,
    unit price and total that reconcile arithmetically.
    """
    brand_model = re.compile(
        r"\b(XCMG|SANY|SHANTUI|LIUGONG|SDLG|CATERPILLAR|CAT|KOMATSU|HYUNDAI|DOOSAN|JAC|HOWO|SHACMAN|SITRAK|ZOOMLION)"
        r"(?:\s+модель)?\s+([A-Z0-9][A-Z0-9._/-]{2,30})\b", re.I
    )
    money_re = re.compile(r"(?<!\d)(\d{1,3}(?:[ \u00a0]\d{3})+(?:[,.]\d{2})?)(?!\d)")
    for document in result.get("documents", []):
        if any(_row_meaningful(row) for row in _equipment_rows(document)):
            continue
        raw = _document_full_text(document)
        upper = raw.upper()
        if not any(token in upper for token in ("СПЕЦИФИКАЦ", "ЦЕНА ЗА ЕДИНИЦ", "КОЛИЧЕСТВО, ШТУК", "САНЫ, ДАНАСЫ")):
            continue
        match = brand_model.search(raw)
        if not match:
            continue
        brand, model = match.group(1).upper(), match.group(2).upper().strip(" .,-")
        region = raw[match.start(): match.start() + 2600]
        amounts: list[Decimal] = []
        for token in money_re.findall(region):
            number = _decimal(token)
            if number is not None and number >= 100000:
                amounts.append(number)
        unique_amounts = sorted(set(amounts))
        if len(unique_amounts) < 2:
            continue
        unit_price, total = unique_amounts[0], unique_amounts[-1]
        if unit_price <= 0 or total < unit_price:
            continue
        ratio = total / unit_price
        quantity = int(ratio) if ratio == ratio.to_integral_value() and 1 <= ratio <= 1000 else None
        if not quantity:
            continue
        # Require an explicit isolated quantity close to the prices.
        if not re.search(rf"(?:^|\s){quantity}(?:\s|$)", region):
            continue
        before = raw[max(0, match.start() - 160):match.start()]
        equipment_type = "Техника"
        if re.search(r"погрузчик\s+фронталь", before, re.I):
            equipment_type = "Фронтальный погрузчик"
        elif re.search(r"автокран", before, re.I):
            equipment_type = "Автокран"
        elif re.search(r"экскаватор", before, re.I):
            equipment_type = "Экскаватор"
        elif re.search(r"бульдозер", before, re.I):
            equipment_type = "Бульдозер"
        year_match = re.search(r"\b(20\d{2})\s*(?:г|ж)", region, re.I)
        engine_match = re.search(r"(?:Двигатель|Қозғалтқыш)\s*[:：]\s*([A-Z0-9][A-Z0-9 ._/-]{3,35}?)(?=[.\n;]|\s{2,})", region, re.I)
        page = 1
        for page_item in document.get("page_texts", []):
            if isinstance(page_item, dict) and model in str(page_item.get("text") or "").upper():
                page = int(page_item.get("page") or 1)
                break
        row = {
            "equipment_type": equipment_type,
            "equipment_name": f"{equipment_type} {brand} {model}",
            "manufacturer": brand,
            "brand": brand,
            "model": model,
            "manufacture_year": year_match.group(1) if year_match else None,
            "engine_model": engine_match.group(1) if engine_match else None,
            "vin": None,
            "quantity": quantity,
            "unit_price_kzt": float(unit_price),
            "total_amount_kzt": float(total),
            "page": page,
            "source_method": "final_specification_recovery",
            "status": "corrected",
            "raw": f"{brand} {model}; количество {quantity}; цена {unit_price}; сумма {total}",
        }
        document.setdefault("tables", []).append(_asset_table(
            [row],
            "Многострочная спецификация восстановлена на финальном этапе; количество и цены прошли арифметическую проверку.",
        ))
        # Remove the completeness warning that this recovery resolves.
        document["warnings"] = [
            warning for warning in document.get("warnings", [])
            if "вид или модель предмета лизинга не определены" not in _text(
                warning.get("message_ru") or warning.get("message") if isinstance(warning, dict) else warning
            ).casefold()
        ]


def harden_vins(result: dict) -> None:
    vin_pattern = re.compile(r"(?<![A-Z0-9])[A-Z0-9]{17}(?![A-Z0-9])", re.I)
    for document in result.get("documents", []):
        candidates: dict[str, dict] = {}
        for item in document.get("fields", []):
            name = (str(item.get("name") or "") + " " + str(item.get("label_ru") or "")).casefold()
            if not any(key in name for key in VIN_KEYS):
                continue
            for source in (item.get("value"), item.get("raw_value"), item.get("quote")):
                for token in vin_pattern.findall(_text(source).upper()):
                    candidates[token] = validate_vin(token)
            validation = validate_vin(item.get("value"))
            if _text(item.get("value")) and not validation.get("valid"):
                item["status"] = "candidate"
                item["confidence"] = min(float(item.get("confidence") or 1), 0.45)
                item["validation"] = validation
        invalid = [vin for vin, check in candidates.items() if not check.get("valid")]
        if invalid:
            _warn(document, "VIN", "Найдены 17-значные идентификаторы, не прошедшие проверку VIN: " + "; ".join(invalid[:8]), "high")


def remove_signature_party_noise(result: dict) -> None:
    """Exclude electronic-signature holders from deal-party warnings.

    Signature IINs are discovered from full page text and identifier-table
    context, not only from the unresolved field quote. This matches real
    Documentolog/Sigex exports where the unresolved field itself may carry a
    generic quote while the signature context is stored elsewhere.
    """
    signature_terms = (
        "подписал", "подписано", "подпись №", "дата формирования подписи",
        "электронный документ", "электронной цифровой", "эцп",
        "сертификат", "sigex", "documentolog", "қол қой",
    )
    for document in result.get("documents", []):
        signature_values: set[str] = set()
        full_text = _document_full_text(document)
        # Look in bounded contexts around every 12-digit identifier.
        for match in re.finditer(r"(?<!\d)(\d{12})(?!\d)", full_text):
            context = full_text[max(0, match.start()-220):match.end()+220].casefold()
            if any(term in context for term in signature_terms):
                signature_values.add(match.group(1))
        for table in document.get("tables", []):
            for row in table.get("rows", []):
                if not isinstance(row, dict):
                    continue
                context = " ".join(str(v or "") for v in row.values())
                if any(term in context.casefold() for term in signature_terms):
                    for identifier in re.findall(r"(?<!\d)\d{12}(?!\d)", context):
                        signature_values.add(identifier)

        if not signature_values:
            continue
        kept_fields: list[dict] = []
        for item in document.get("fields", []):
            name = str(item.get("name") or "").casefold()
            values = item.get("value")
            value_list = list(values) if isinstance(values, (list, tuple, set)) else [values]
            cleaned_values = [v for v in value_list if _digits(v) not in signature_values]
            noise_field = any(t in name for t in (
                "unknown", "unresolved", "identifier", "party",
                "guarantor", "lessee", "borrower"
            ))
            if noise_field and len(cleaned_values) != len(value_list):
                if cleaned_values:
                    item["value"] = cleaned_values if isinstance(values, (list, tuple, set)) else cleaned_values[0]
                    item["notes"] = "ИИН подписанта ЭЦП исключён из кандидатов сторон сделки."
                    kept_fields.append(item)
                else:
                    item["status"] = "rejected"
                    item["notes"] = "ИИН относится к подписанту электронной подписи, а не к стороне сделки."
                    kept_fields.append(item)
                continue
            kept_fields.append(item)
        document["fields"] = kept_fields

        filtered_warnings = []
        for warning in document.get("warnings", []):
            text = _text((warning.get("message_ru") or warning.get("message")) if isinstance(warning, dict) else warning)
            if any(value in _digits(text) for value in signature_values):
                continue
            filtered_warnings.append(warning)
        document["warnings"] = filtered_warnings

        # Keep the identifier for traceability, but classify it correctly.
        for table in document.get("tables", []):
            for row in table.get("rows", []):
                if not isinstance(row, dict):
                    continue
                row_value = _digits(row.get("Значение") or row.get("value") or row.get("identifier"))
                if row_value in signature_values:
                    for key in list(row):
                        if str(key).casefold() in {"роль по контексту", "role", "context_role"}:
                            row[key] = "Подписант электронной подписи"


def recover_client_name_from_evidence(result: dict) -> None:
    """Recover the client's legal name next to the confirmed BIN/IIN."""
    client = result.setdefault("client", {})
    if _valid_party_name(client.get("name")):
        return
    identifier = _digits(client.get("iin_bin"))
    if len(identifier) != 12:
        return

    candidates: list[tuple[int, str]] = []
    for document in result.get("documents", []):
        text = _document_full_text(document)
        for occurrence in re.finditer(rf"(?<!\d){re.escape(identifier)}(?!\d)", text):
            context = text[max(0, occurrence.start()-500):occurrence.end()+250]
            patterns = (
                # Russian legal form before the name.
                (r"(?:индивидуальный\s+предприниматель|\bИП\b)\s*[«\"]?([^»\",;\n]{2,100})", "ИП", 120),
                (r"(?:товарищество\s+с\s+ограниченной\s+ответственностью|\bТОО\b|\bЖШС\b)\s*[«\"]?([^»\",;\n]{2,100})", "ТОО", 120),
                # Kazakhstan bilingual templates often put the name first:
                # “Калиев А.К. Жеке кәсіпкер, ЖСН 680...”
                (r"([А-ЯЁӘІҢҒҮҰҚӨҺ][А-Яа-яЁёӘәІіҢңҒғҮүҰұҚқӨөҺһ-]+(?:\s+[А-ЯЁӘІҢҒҮҰҚӨҺ]\.[А-ЯЁӘІҢҒҮҰҚӨҺ]\.)?)\s+Жеке\s+кәсіпкер", "ИП", 150),
                (r"[«\"]([^»\"]{2,100})[»\"]\s+(?:жауапкершілігі\s+шектеулі\s+серіктестік|ЖШС)", "ТОО", 140),
            )
            for pattern, legal, base_score in patterns:
                for match in re.finditer(pattern, context, re.I):
                    name = _text(match.group(1)).strip(" «»\".,;:-")
                    if not name or _is_bcc(name) or not _valid_party_name(name):
                        continue
                    if len(name.split()) > 10:
                        continue
                    formatted = name if re.match(r"^(?:ИП|ТОО|ЖШС)\b", name, re.I) else f"{legal} «{name}»"
                    distance = abs(match.end() - (occurrence.start() - max(0, occurrence.start()-500)))
                    candidates.append((base_score - min(distance // 10, 100), formatted))
    if candidates:
        candidates.sort(key=lambda item: (item[0], len(item[1])), reverse=True)
        client["name"] = candidates[0][1]


def suppress_redundant_party_warnings(result: dict) -> None:
    """Remove role/name candidates already resolved by the confirmed client."""
    client = result.get("client") or {}
    confirmed_name = _text(client.get("name"))
    confirmed_id = _digits(client.get("iin_bin"))
    if not (_valid_party_name(confirmed_name) and len(confirmed_id) == 12):
        return
    normalized_client = re.sub(r"[^a-zа-яәіңғүұқөһ0-9]", "", confirmed_name.casefold())
    for document in result.get("documents", []):
        for item in document.get("fields", []):
            name = str(item.get("name") or "").casefold()
            if name not in {
                "lessee_name", "borrower_name", "principal_name",
                "recipient_name", "customer_name"
            }:
                continue
            value = _text(item.get("value"))
            normalized_value = re.sub(r"[^a-zа-яәіңғүұқөһ0-9]", "", value.casefold())
            if _is_bcc(value) or not _valid_party_name(value):
                item["status"] = "rejected"
            elif normalized_value and (normalized_value in normalized_client or normalized_client in normalized_value):
                item["original_value"] = item.get("original_value", item.get("value"))
                item["value"] = confirmed_name
                item["normalized_value"] = confirmed_name
                item["status"] = "corrected"
                item["notes"] = "Сокращённое наименование приведено к подтверждённому имени клиента."
        party_names = {"lessee_name", "borrower_name", "principal_name", "recipient_name", "customer_name"}
        document["fields"] = [
            item for item in document.get("fields", [])
            if not (item.get("status") == "rejected" and str(item.get("name") or "").casefold() in party_names)
        ]

        filtered = []
        for warning in document.get("warnings", []):
            field = _text(warning.get("field") if isinstance(warning, dict) else "").casefold()
            message = _text((warning.get("message_ru") or warning.get("message")) if isinstance(warning, dict) else warning).casefold()
            role_warning = any(token in field or token in message for token in (
                "лизингополучател", "заёмщик", "заемщик", "получатель", "клиент"
            ))
            already_resolved = (
                "похоже на определение роли" in message
                or "не пройдена проверка наименования" in message
                or "значение требует ручного подтверждения" in message
                or any(
                    token and token in normalized_client
                    for token in re.findall(r"[a-zа-яәіңғүұқөһ]{4,}", message)
                )
            )
            if role_warning and already_resolved:
                continue
            filtered.append(warning)
        document["warnings"] = filtered


def require_identifiable_equipment(result: dict) -> None:
    """Block a ready result when an asset exists but its kind/model is unknown."""
    for document in result.get("documents", []):
        equipment_signal = False
        identified = False
        for item in document.get("fields", []):
            name = str(item.get("name") or "").casefold()
            if any(token in name for token in ("equipment", "asset", "vehicle", "transport")):
                equipment_signal = True
                value = _text(item.get("value"))
                if value and value.casefold() not in {"не определено", "не определён", "unknown"} and _valid_party_name(value):
                    identified = True
        for table in document.get("tables", []):
            table_name = str(table.get("name") or "").casefold()
            if table_name in EQUIPMENT_TABLE_NAMES or any(t in table_name for t in ("equipment", "asset", "vehicle", "transport", "техник")):
                rows = [r for r in table.get("rows", []) if isinstance(r, dict)]
                if rows:
                    equipment_signal = True
                for row in rows:
                    values = [_text(v) for k, v in row.items() if any(t in str(k).casefold() for t in (
                        "model", "модель", "brand", "марка", "equipment_name", "наименование", "asset_type", "вид техник"
                    ))]
                    if any(v and v.casefold() not in {"не определено", "не определён", "unknown"} for v in values):
                        identified = True
        full_text = _document_full_text(document).casefold()
        explicit_specification = any(token in full_text for token in (
            "спецификация", "цена за единицу", "количество, штук",
            "техническая характеристика", "предмет финансирования"
        ))
        if (equipment_signal or explicit_specification) and not identified:
            _warn(document, "Техника", "Вид или модель предмета лизинга не определены.", "high")

def apply_production_hardening(result: dict, version: str = "19.0") -> None:
    harden_contract_numbers(result)
    remove_signature_party_noise(result)
    harden_client_identity(result)
    recover_client_name_from_evidence(result)
    harden_client_identity(result)
    recover_single_specification_equipment(result)
    harden_equipment_tables(result)
    harden_vins(result)
    suppress_redundant_party_warnings(result)
    require_identifiable_equipment(result)
    analysis = result.setdefault("analysis", {})
    analysis["quality_pipeline_version"] = version
    analysis["quality_checked_at_utc"] = datetime.now(timezone.utc).isoformat()
    analysis["quality_policy"] = "Сомнительные ключевые поля блокируются и требуют ручного подтверждения."
