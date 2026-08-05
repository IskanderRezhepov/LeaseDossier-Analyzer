from app.services.production_hardening import apply_production_hardening


def doc(fields=None, tables=None, warnings=None):
    return {"filename":"x.pdf","fields":fields or [],"tables":tables or [],"warnings":warnings or []}

# 1. English-keyed equipment rows must survive filtering.
r={"client":{"name":"ТОО «СИДА ПАРТНЕР»","iin_bin":"110540008580"},"documents":[doc(tables=[{"name":"asset_vin_rows","rows":[{
    "equipment_name":"Погрузчик фронтальный XCMG LW330KZ",
    "model":"LW330KZ","manufacturer":"XCMG","quantity":2,
    "unit_price_kzt":16155000,"total_amount_kzt":32310000
}]}])]}
apply_production_hardening(r)
rows=r["documents"][0]["tables"][0]["rows"]
assert len(rows)==1, rows
assert rows[0]["quantity"]==2

# 2. Signature IIN must disappear together with its warning.
r={"client":{"name":"ТОО «Арай Агрохим»","iin_bin":"120140017100"},"documents":[doc(
 fields=[{"name":"unresolved_iin_bins","value":["900311450923"],"quote":"Электронный документ подписан, ИИН 900311450923","status":"candidate"}],
 warnings=[{"field":"Неопределённые ИИН/БИН","message_ru":"Неопределённые ИИН/БИН: 900311450923"}]
)]}
apply_production_hardening(r)
assert r["documents"][0]["fields"][0]["status"]=="rejected"
assert not r["documents"][0]["warnings"], r["documents"][0]["warnings"]

# 3. Recover IP client name from evidence next to exact IIN.
r={"client":{"name":"BCC","iin_bin":"680602301863"},"documents":[doc(fields=[{
 "name":"lessee_iin_bin","value":"680602301863",
 "quote":"Индивидуальный предприниматель Калиев А.К., ИИН 680602301863, именуемый далее Лизингополучатель",
 "status":"confirmed"
}])]}
apply_production_hardening(r)
assert "Калиев" in r["client"]["name"], r["client"]
assert "BCC" not in r["client"]["name"]

# 4. Confirmed client suppresses placeholder-role warning.
r={"client":{"name":"ТОО «Бастау»","iin_bin":"231140021828"},"documents":[doc(
 fields=[{"name":"lessee_name","label_ru":"Лизингополучатель","value":"Лизингополучатель","status":"candidate"}],
 warnings=[{"field":"Лизингополучатель","message_ru":"Лизингополучатель: значение похоже на определение роли"}]
)]}
apply_production_hardening(r)
assert not r["documents"][0]["warnings"], r["documents"][0]["warnings"]

# 5. Existing equipment signal with unknown kind must block readiness through warning.
r={"client":{"name":"ТОО «Маңғыстау-Тазалық»","iin_bin":"100440005302"},"documents":[doc(fields=[
 {"name":"equipment_quantity","value":1,"status":"confirmed"},
 {"name":"equipment_model","value":"Не определено","status":"candidate"},
])]}
apply_production_hardening(r)
assert any("не определены" in (w.get("message_ru") or "") for w in r["documents"][0]["warnings"]), r
print("v17 tests passed")
