from app.services.production_hardening import apply_production_hardening, normalize_contract_number


def test_contract_cleanup():
    assert normalize_contract_number('328 / BL / 26 - 01 от') == '328/BL/26-01'


def test_client_bcc_rejected_and_bin_checksum_is_advisory():
    result={"client":{"name":"BCC","iin_bin":"123456789012"},"documents":[{"fields":[
        {"name":"lessee_name","value":"ТОО «Тест Клиент»","status":"extracted"},
        {"name":"lessee_iin_bin","value":"123456789012","status":"extracted"},
    ],"tables":[],"warnings":[]}]}
    apply_production_hardening(result)
    assert result['client']['name']=='ТОО «Тест Клиент»'
    assert result['client']['iin_bin'] == '123456789012'
    assert result['client']['iin_bin_validation']['valid'] is False
    assert not any('Контрольная сумма' in (w.get('message') or '') for w in result['documents'][0]['warnings'])


def test_equipment_noise_removed():
    result={"client":{"name":"ТОО «Тест»","iin_bin":"990140000001"},"documents":[{"fields":[],"warnings":[],"tables":[{"name":"equipment_rows","rows":[
        {"Наименование":"руководитель"},
        {"Модель":"XCMG LW330KZ","Количество":2,"Цена":16155000,"Общая стоимость":32310000},
    ]}]}]}
    apply_production_hardening(result)
    rows=result['documents'][0]['tables'][0]['rows']
    assert len(rows)==1 and rows[0]['Количество']==2

if __name__=='__main__':
    test_contract_cleanup(); test_client_bcc_rejected_and_bin_checksum_is_advisory(); test_equipment_noise_removed(); print('OK')
