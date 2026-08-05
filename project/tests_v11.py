from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
from app.services.folder_batch import mark_ambiguous_single_asset_vins, result_client_identity
from app.services.exporter import save_excel


def sample_result():
    return {
        'client': {'name':'Ecology Service','iin_bin':'231140021828','role_label_ru':'Лизингополучатель'},
        'documents':[{
            'document_type_label_ru':'Заявление',
            'fields':[{'name':'vin','label_ru':'VIN','value':'MXHJC81DDTK463302','quote':'VIN MXHJC81DDTK463302; шасси KMHJC81DDTU463302','page':1,'confidence':0.99,'status':'extracted'}],
            'tables':[{'name':'asset_vin_rows','label_ru':'Техника','columns':[{'key':'vin','label_ru':'VIN'}],'rows':[{'vin':'MXHJC81DDTK463302','confidence':0.99,'status':'extracted'}],'row_count':1}],
            'warnings':[],
        }],
        'analysis': {'compact_export':True,'folder_document_count':2,'folder_document_count_label':'Документов этого клиента','show_dossier_sheet':False},
        'dossier': {},
    }

r=sample_result()
assert result_client_identity(r)[0]=='231140021828'
mark_ambiguous_single_asset_vins(r)
field=r['documents'][0]['fields'][0]
assert field['status']=='candidate' and field['confidence']<=0.55
assert 'MXHJC81DDTK463302' in field['value'] and 'KMHJC81DDTU463302' in field['value']
with TemporaryDirectory() as td:
    path=Path(td)/'result.xlsx'
    save_excel(r,path)
    wb=load_workbook(path)
    assert wb.sheetnames[0] == 'Сводка' and 'Заявление' in wb.sheetnames
    labels=[wb['Сводка'].cell(row,1).value for row in range(1,wb['Сводка'].max_row+1)]
    assert 'Документов этого клиента' in labels
    assert labels.count('Проверка 1') == 1
    values=[wb['Заявление'].cell(row,2).value for row in range(2,wb['Заявление'].max_row+1)]
    assert any(str(value).startswith('Требует проверки:') for value in values)
print('v11 tests passed')
