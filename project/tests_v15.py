from app.services.final_quality import apply_final_quality_gate


def test_contract_and_model_cleanup():
    result={"client":{"name":"ТОО «Тест»","iin_bin":"123456789012"},"documents":[{"fields":[
        {"name":"lease_contract_number","value":"328/BL/26-01 от","status":"extracted"},
        {"name":"equipment_model","value":"CATERPILLAR 31","quote":"Стоимость 31 820 250 тенге","status":"extracted"},
    ],"tables":[],"warnings":[]}]}
    apply_final_quality_gate(result)
    f={x['name']:x for x in result['documents'][0]['fields']}
    assert f['lease_contract_number']['value']=='328/BL/26-01'
    assert f['equipment_model']['value']=='CATERPILLAR'


def test_signature_id_does_not_warn():
    result={"client":{"name":"ТОО «Тест»","iin_bin":"123456789012"},"documents":[{"fields":[
        {"name":"unresolved_iin_bins","value":["900311450923"],"quote":"Электронной цифровой подписью подписал 900311450923","status":"candidate"}
    ],"tables":[],"warnings":[]}]}
    apply_final_quality_gate(result)
    assert result['documents'][0]['fields']==[]
    assert result['documents'][0]['warnings']==[]


def test_amount_mismatch_blocks():
    result={"client":{"name":"ТОО «Тест»","iin_bin":"123456789012"},"documents":[{"fields":[],"tables":[{"name":"asset_vin_rows","rows":[{"quantity":2,"unit_price_kzt":10,"total_amount_kzt":25}]}],"warnings":[]}]}
    apply_final_quality_gate(result)
    assert result['documents'][0]['warnings']
    assert result['documents'][0]['tables'][0]['rows'][0]['status']=='Требует проверки'

if __name__=='__main__':
    test_contract_and_model_cleanup(); test_signature_id_does_not_warn(); test_amount_mismatch_blocks(); print('v15 OK')
