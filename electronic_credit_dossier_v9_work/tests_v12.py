from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
from app.services.folder_batch import (
    BatchItem, mark_ambiguous_single_asset_vins, repair_client_identity,
    propagate_client_names, result_client_identity,
)
from app.services.exporter import save_excel


def ecology_result():
    return {
        'client': {'name':'Ecology Service','iin_bin':'231140021828','role_label_ru':'Лизингополучатель'},
        'documents':[{
            'document_type_label_ru':'Договор',
            'fields':[{'name':'vin','label_ru':'VIN','value':'MXHJC81DDTK463302','quote':'MXHJC81DDTK463302, KMHJC81DDTU463302','page':9,'confidence':0.99,'status':'extracted'}],
            'tables':[
                {'name':'asset_vin_rows','label_ru':'Техника','columns':[{'key':'vin','label_ru':'VIN'}],'rows':[{'vin':'MXHJC81DDTK463302','additional_identifier':'KMHJC81DDTU463302','confidence':0.99,'status':'extracted'}],'row_count':1},
                {'name':'all_identifiers','label_ru':'Все идентификаторы','columns':[], 'rows':[{'type':'VIN','value':'MXHJC81DDTK463302'},{'type':'VIN','value':'KMHJC81DDTU463302'}], 'row_count':2},
            ], 'warnings':[],
        }],
        'analysis': {'compact_export':True,'folder_document_count':2,'folder_document_count_label':'Документов этого клиента','show_dossier_sheet':False},
        'dossier': {},
    }

r=ecology_result(); mark_ambiguous_single_asset_vins(r)
f=r['documents'][0]['fields'][0]
assert f['status']=='candidate' and f['confidence'] <= .45
assert 'MXHJC81DDTK463302' in f['value'] and 'KMHJC81DDTU463302' in f['value']
assert r['documents'][0]['tables'][0]['rows'][0]['status']=='Требует проверки'

kbk={
 'client': {'name':None,'iin_bin':'030412650123','role_label_ru':'Лизингополучатель'},
 'documents':[{'fields':[
   {'name':'lessee_iin_bin','value':'030412650123','status':'extracted','quote':'Бұдан кейін «Лизинг алушы» деп аталатын "KBK BETON" Жеке кәсіпкер, ЖСН 030412650123'},
   {'name':'lessee_name','value':'BCC Leasing','status':'candidate','quote':'ТОО BCC Leasing'},
 ],'tables':[],'warnings':[]}]
}
repair_client_identity(kbk)
assert kbk['client']['name']=='ИП «KBK BETON»', kbk['client']

unknown={
 'client': {'name':None,'iin_bin':'110540008580','role_label_ru':'Лизингополучатель'},
 'documents':[{'fields':[{'name':'lessee_iin_bin','value':'110540008580','status':'extracted','quote':'«СИДА ПАРТНЕР» жауапкершілігі шектеулі серіктестік БСН 110540008580'}],'tables':[],'warnings':[]}]
}
known={
 'client': {'name':'ТОО «СИДА ПАРТНЕР»','iin_bin':'110540008580','role_label_ru':'Лизингополучатель'},
 'documents':[]
}
items=[BatchItem(Path('a.pdf'),matched=True,result=unknown),BatchItem(Path('b.pdf'),matched=True,result=known)]
propagate_client_names(items)
assert unknown['client']['name']=='ТОО «СИДА ПАРТНЕР»'

r=ecology_result()
mark_ambiguous_single_asset_vins(r)
with TemporaryDirectory() as td:
    path=Path(td)/'result.xlsx'; save_excel(r,path)
    wb=load_workbook(path,data_only=True)
    ws=wb['Сводка']
    vals={ws.cell(i,1).value:ws.cell(i,2).value for i in range(1,ws.max_row+1)}
    assert vals['Готовность результата']=='Можно использовать после проверки отмеченных полей'
    assert any('Конфликт VIN' in str(ws.cell(i,2).value) for i in range(1,ws.max_row+1))
print('v12 tests passed')
