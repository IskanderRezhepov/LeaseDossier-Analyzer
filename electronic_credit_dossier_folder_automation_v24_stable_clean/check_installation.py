from __future__ import annotations

import importlib
import sys
from pathlib import Path

REQUIRED = {
    'flask': 'Flask',
    'fitz': 'PyMuPDF',
    'openpyxl': 'openpyxl',
    'PIL': 'Pillow',
    'pytesseract': 'pytesseract',
    'docx': 'python-docx',
}

version = Path(__file__).with_name('VERSION.txt').read_text(encoding='utf-8').strip()
print(f'Анализатор: {version}')
missing = []
for module, package in REQUIRED.items():
    try:
        importlib.import_module(module)
        print(f'[OK] {package}')
    except Exception as exc:
        missing.append(package)
        print(f'[НЕТ] {package}: {exc}')

try:
    from app.services.final_reconciliation import reconcile_final_warnings
    from app.services.folder_batch import mark_ambiguous_single_asset_vins

    sample = {
        'client': {'name': 'ТОО «Тест»', 'iin_bin': '123456789012'},
        'documents': [{
            'document_type': 'lease_contract',
            'page_texts': [],
            'fields': [{
                'name': 'vin', 'label_ru': 'VIN',
                'value': 'MXHJC81DDTK463302',
                'quote': 'MXHJC81DDTK463302 KMHJC81DDTU463302',
                'status': 'extracted', 'confidence': .99,
            }],
            'tables': [{'name': 'asset_vin_rows', 'rows': [{'vin': 'MXHJC81DDTK463302'}]}],
            'warnings': [],
        }],
    }
    mark_ambiguous_single_asset_vins(sample)
    reconcile_final_warnings(sample, version=version)
    field = sample['documents'][0]['fields'][0]
    assert field['status'] == 'candidate'
    assert str(field['value']).startswith('Требует проверки:')
    assert len(sample['documents'][0]['blocking_warnings']) == 1
    print('[OK] Защита конфликтующего VIN и удаление дублей')

    clean = {
        'client': {'name': 'ТОО «Тест»', 'iin_bin': '123456789012'},
        'documents': [{
            'document_type': 'lease_contract', 'page_texts': [], 'fields': [], 'tables': [],
            'warnings': [{'severity': 'high', 'field': 'Неопределённые ИИН/БИН',
                          'message': 'Значение требует ручного подтверждения.'}],
        }],
    }
    reconcile_final_warnings(clean, version=version)
    assert clean['analysis']['result_readiness'] == 'ready'
    print('[OK] Очистка общего ложного предупреждения ИИН/БИН')

    from app.services.production_hardening import apply_production_hardening
    sample2 = {
        'client': {'name': 'Короткое', 'iin_bin': '123456789012'},
        'documents': [{
            'document_type': 'lease_contract',
            'page_texts': [{'page': 1, 'text': 'Товарищество с ограниченной ответственностью "Короткое Полное Имя", БИН 123456789012. БАРЛЫҒЫ/ИТОГО: 26 400 000,00'}],
            'fields': [{'name': 'act_total_amount_kzt', 'label_ru': 'Общая стоимость по акту, тенге', 'value': 400000, 'quote': 'БАРЛЫҒЫ/ИТОГО: 26 400 000,00'}],
            'tables': [], 'warnings': [],
        }],
    }
    apply_production_hardening(sample2, version=version)
    assert sample2['client']['name'] == 'ТОО «Короткое Полное Имя»'
    assert float(sample2['documents'][0]['fields'][0]['value']) == 26400000.0
    print('[OK] Полное имя клиента и сумма ИТОГО')
except Exception as exc:
    print(f'[ОШИБКА] Внутренняя проверка: {exc}')
    sys.exit(2)

if missing:
    print('\nУстановите зависимости: python -m pip install -r requirements.txt')
    sys.exit(1)
print('\nУстановка и основные внутренние проверки в порядке.')
