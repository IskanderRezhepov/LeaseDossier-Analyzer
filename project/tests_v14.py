from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook

from app.services.document_reader import PageContent, ReadDocument
from app.services.safe_regression_fixes import postprocess_fields, postprocess_tables
from app.services.equipment_precision import improve_equipment_tables
from app.services.exporter import save_excel

text = '''
ТОО «СИДА ПАРТНЕР» БИН 110540008580
Стоимость Предмета лизинга составляет 32 310 000,00 тенге.
Погрузчик фронтальный XCMG модель LW330KZ 2025 г. в.
Двигатель: WEICHAI WP6G125E22. Объем ковша: 2,1 м³. Тип двигателя: дизельный.
16 155 000,00 2 32 310 000,00 БАРЛЫҒЫ/ИТОГО: 2 32 310 000,00
'''
page = PageContent(8, text, 'digital', len(text), 0.99)
doc = ReadDocument('xcmg.pdf', 1, 'pdf', [page])
fields = [{'name':'lease_asset_value_kzt','label_ru':'Стоимость предмета лизинга, тенге','value':32310000.0,'status':'confirmed'}]
fields, amount = postprocess_fields(doc, 'lease_contract', fields, [])
tables = postprocess_tables(doc, 'lease_contract', fields, [], amount)
tables = improve_equipment_tables(doc, fields, tables)
row = next(t for t in tables if t.get('name') == 'asset_vin_rows')['rows'][0]
assert row['quantity'] == 2, row
assert row['unit_price_kzt'] == 16155000.0, row
assert row['total_amount_kzt'] == 32310000.0, row

data = {
    'client': {'name':'ТОО «СИДА ПАРТНЕР»','iin_bin':'110540008580','role_label_ru':'Лизингополучатель'},
    'analysis': {'compact_export': True, 'folder_document_count': 2},
    'documents': [{
        'filename':'xcmg.pdf','document_type':'lease_contract','document_type_label_ru':'Договор финансового лизинга',
        'fields':fields,
        'tables':tables,
        'warnings':[{'field':'Наименование стороны','message':'Не пройдена проверка наименования.'}],
    }],
    'dossier': {'equipment': {'document_record_count':1,'estimated_unique_physical_assets':1,'unique_vin_count':0,'types':{'Фронтальный погрузчик':1}}},
}
with TemporaryDirectory() as td:
    path=Path(td)/'result.xlsx'
    save_excel(data,path)
    wb=load_workbook(path,data_only=True)
    ws=wb['Сводка']
    values={ws.cell(r,1).value:ws.cell(r,2).value for r in range(1,ws.max_row+1)}
    assert values['Количество единиц техники'] == 2, values
    assert values['Подтверждённых VIN'] == 0, values
    assert any('Наименование стороны:' in str(ws.cell(r,2).value or '') for r in range(1,ws.max_row+1))
    tws=next(wb[s] for s in wb.sheetnames if s.startswith('Таблица - Техника'))
    headers={tws.cell(1,c).value:c for c in range(1,tws.max_column+1)}
    assert tws.cell(2,headers['Количество']).value == 2
    assert tws.cell(2,headers['Цена за единицу, тенге']).value == 16155000

# Conflicting VIN summary must show zero confirmed and two review variants.
conflict_table = {
    'name':'asset_vin_rows','label_ru':'Техника - транспорт','columns':[
        {'key':'equipment_type','label_ru':'Вид техники'}, {'key':'vin','label_ru':'VIN'},
        {'key':'quantity','label_ru':'Количество'}, {'key':'status','label_ru':'Статус'}],
    'rows':[{'equipment_type':'Автомобиль','vin':'Требует проверки: MXHJC81DDTK463302 / KMHJC81DDTU463302','quantity':1,'status':'Требует проверки'}],
}
data['documents'][0]['tables']=[conflict_table]
data['documents'][0]['warnings']=[]
data['dossier']['equipment']['unique_vin_count']=1
with TemporaryDirectory() as td:
    path=Path(td)/'conflict.xlsx'; save_excel(data,path)
    wb=load_workbook(path,data_only=True); ws=wb['Сводка']
    values={ws.cell(r,1).value:ws.cell(r,2).value for r in range(1,ws.max_row+1)}
    assert values['Подтверждённых VIN'] == 0, values
    assert values['Вариантов VIN для проверки'] == 2, values

print('v14 tests passed')
