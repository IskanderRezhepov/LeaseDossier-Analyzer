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

missing=[]
for module, package in REQUIRED.items():
    try:
        importlib.import_module(module)
        print(f'[OK] {package}')
    except Exception as exc:
        missing.append(package)
        print(f'[НЕТ] {package}: {exc}')

try:
    from app.services.folder_batch import mark_ambiguous_single_asset_vins
    sample={
        'documents':[{
            'fields':[{'name':'vin','label_ru':'VIN','value':'MXHJC81DDTK463302','quote':'MXHJC81DDTK463302 KMHJC81DDTU463302','status':'extracted','confidence':.99}],
            'tables':[{'name':'asset_vin_rows','rows':[{'vin':'MXHJC81DDTK463302'}]}],
            'warnings':[],
        }]
    }
    mark_ambiguous_single_asset_vins(sample)
    field=sample['documents'][0]['fields'][0]
    assert field['status']=='candidate' and str(field['value']).startswith('Требует проверки:')
    print('[OK] Проверка безопасного VIN')
except Exception as exc:
    print(f'[ОШИБКА] Внутренняя проверка: {exc}')
    sys.exit(2)

if missing:
    print('\nУстановите зависимости: python -m pip install -r requirements.txt')
    sys.exit(1)
print('\nУстановка и основные внутренние проверки в порядке.')
