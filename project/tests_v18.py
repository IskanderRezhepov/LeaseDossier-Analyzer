from app.services.production_hardening import apply_production_hardening


def base_result(text, client=None, fields=None, warnings=None, tables=None):
    return {
        "client": client or {},
        "documents": [{
            "page_texts": [{"page": 1, "text": text}],
            "fields": fields or [],
            "warnings": warnings or [],
            "tables": tables or [],
        }],
    }

# 1. Final-stage recovery of a flattened multiline specification.
xcmg = """
СПЕЦИФИКАЦИЯ
Наименование Описание Цена за единицу (тенге), с учетом НДС Количество, штук Сумма (тенге)
Погрузчик фронтальный XCMG модель LW330KZ 2025 г. в.
Двигатель: WEICHAI WP6G125E22.
16 155 000,00
2
32 310 000,00
ИТОГО: 2 32 310 000,00
"""
r = base_result(xcmg, client={"name":"ТОО «СИДА ПАРТНЕР»","iin_bin":"110540008580"})
apply_production_hardening(r)
rows=[row for t in r['documents'][0]['tables'] if t.get('name')=='asset_vin_rows' for row in t.get('rows',[])]
assert len(rows)==1, rows
assert rows[0]['model']=='LW330KZ', rows
assert rows[0]['quantity']==2, rows
assert rows[0]['unit_price_kzt']==16155000.0, rows
assert rows[0]['total_amount_kzt']==32310000.0, rows

# 2. Signature IIN is removed from unresolved candidates/warnings.
sig = "Подпись №1 Дата формирования подписи. Подписал(а): ИСТЕЛИЕВА АСЕЛЬ, ИИН 900311450923. Documentolog"
r = base_result(sig, client={"name":"ТОО «Арай Агрохим»","iin_bin":"120140017100"}, fields=[
    {"name":"unresolved_iin_bins","value":["900311450923"],"status":"candidate","quote":"Неопределенные идентификаторы"}
], warnings=[{"field":"Неопределённые ИИН/БИН","message_ru":"Неопределённые ИИН/БИН: 900311450923"}])
apply_production_hardening(r)
assert all(f.get('status')=='rejected' for f in r['documents'][0]['fields'] if '900311450923' in str(f.get('value')))
assert not any('900311450923' in str(w) for w in r['documents'][0]['warnings'])

# 3. Bilingual Kazakhstan party block recovers the real client, not BCC.
client_text = """
Заявление к ТОО «BCC Leasing».
Бұдан кейін «Лизинг алушы» деп аталатын Калиев А.К. Жеке кәсіпкер, ЖСН 680602301863,
Талоны негізінде іс-әрекет ететін Калиев Абилгазы Кадырович.
"""
r = base_result(client_text, client={"name":"BCC","iin_bin":"680602301863"}, fields=[
    {"name":"lessee_iin_bin","value":"680602301863","status":"extracted","quote":client_text},
    {"name":"lessee_name","value":"BCC","status":"candidate","quote":client_text},
])
apply_production_hardening(r)
assert 'Калиев' in r['client']['name'], r['client']
assert 'BCC' not in r['client']['name'].upper(), r['client']

# 4. A short candidate already contained in the confirmed name does not warn.
r = base_result("", client={"name":"ТОО «Бастау»","iin_bin":"980622301250"}, fields=[
    {"name":"lessee_name","label_ru":"Лизингополучатель","value":"Бастау","status":"candidate"}
], warnings=[{"field":"Лизингополучатель","message_ru":"Лизингополучатель: значение требует ручного подтверждения"}])
apply_production_hardening(r)
f=r['documents'][0]['fields'][0]
assert f['value']=='ТОО «Бастау»' and f['status']=='corrected', f
assert not r['documents'][0]['warnings'], r['documents'][0]['warnings']

print('v18 tests passed')
