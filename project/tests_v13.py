from app.services.document_reader import PageContent, ReadDocument
from app.services.safe_regression_fixes import postprocess_fields, postprocess_tables
from app.services.candidate_resolver import resolve_candidates


def doc(text: str):
    page = PageContent(8, text, 'digital', len(text), 0.99)
    return ReadDocument('sample.pdf', 1, 'pdf', [page])

text = '''
ТОО «СИДА ПАРТНЕР» БИН 110540008580
Погрузчик фронтальный XCMG модель LW330KZ 2025 г. в.
Двигатель: WEICHAI WP6G125E22. Объем ковша: 2,1 м³. Тип двигателя: дизельный.
16 155 000,00 2 32 310 000,00 БАРЛЫҒЫ/ИТОГО: 2 32 310 000,00
'''
d = doc(text)
fields = [
    {'name': 'lease_asset_value_kzt', 'label_ru': 'Стоимость предмета лизинга', 'value': 32310000.0},
]
fixed_fields, amount = postprocess_fields(d, 'lease_contract', fields, [])
tables = postprocess_tables(d, 'lease_contract', fixed_fields, [], amount)
eq = next(t for t in tables if t.get('name') == 'asset_vin_rows')
assert eq['row_count'] == 1, eq
row = eq['rows'][0]
assert row['equipment_type'] == 'Фронтальный погрузчик'
assert row['model'] == 'LW330KZ'
assert row['quantity'] == 2
assert row['unit_price_kzt'] == 16155000.0
assert row['total_amount_kzt'] == 32310000.0

text2 = '''
Акт приема-передачи по Договору купли-продажи №349/BL/30-
01 от 30 января 2026 года.
ЛИЗИНГОДАТЕЛЬ: ТОО BCC Leasing БИН 020140001503
'''
d2 = doc(text2)
fields2 = [
    {'name': 'linked_purchase_contract', 'label_ru': 'Связанный договор купли-продажи', 'value': '349/BL/30-', 'confidence': .8},
]
fixed2, _ = postprocess_fields(d2, 'acceptance_act', fields2, [])
linked = next(x for x in fixed2 if x.get('name') == 'linked_purchase_contract')
assert linked['value'] == '349/BL/30-01', linked

# A certificate signer is not an unresolved contractual party.
text3 = '''
ЛИЗИНГОПОЛУЧАТЕЛЬ ТОО Тест БИН 110540008580
проверить подписанный документ --> подписано на sigex.kz
Подписал(а): ИСТЕЛИЕВА АСЕЛЬ БАКТЫБЕКОВНА, ИИН 900311450923
Дочерняя компания АО "Банк ЦентрКредит" АО "BCC Leasing", БИН 020140001503
'''
d3 = doc(text3)
resolved = resolve_candidates(d3, [], 'lease_contract')
unknown = [x for x in resolved if x.get('name') == 'iin_bin_candidates']
assert not unknown or '900311450923' not in unknown[0].get('value', []), unknown

print('v13 tests passed')
